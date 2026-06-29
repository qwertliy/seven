#!/usr/bin/env python3
"""Audit frontend page buttons against permission guards."""

from __future__ import annotations

import argparse
import ast
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FRONTEND_PAGES = ROOT / "frontend" / "src" / "pages"
BACKEND_API = ROOT / "backend" / "app" / "api" / "admin"

PERMISSION_RE = re.compile(r"(?:permission=|hasPermission\([^,]+,|require_permission\()\s*[\"']([a-zA-Z0-9:_-]+)[\"']")
ANY_PERMISSION_RE = re.compile(r"require_any_permission\(([^)]*)\)")
BUTTON_RE = re.compile(r"<Button\b|<Dropdown\b")
GUARD_RE = re.compile(
    r"<PermissionControl\b|hasPermission\(|"
    r"\bcan[A-Z][A-Za-z0-9_]*(?:\s*[?(]|\b)|"
    r"\ballow[A-Z][A-Za-z0-9_]*(?:\s*[?(]|\b)|"
    r"\bcanSave\b|\ballowSave\b"
)
LABEL_RE = re.compile(r">\s*([^<>{}]{1,24})\s*<|label:\s*[\"']([^\"']{1,24})[\"']", re.DOTALL)

HIGH_RISK_KEYWORDS = (
    "新增",
    "新建",
    "编辑",
    "修改",
    "删除",
    "保存",
    "提交",
    "审核",
    "审批",
    "导出",
    "导入",
    "上传",
    "下载",
    "同步",
    "分配",
    "领取",
    "领证",
    "支付",
    "付款",
    "退款",
    "确认",
    "作废",
    "红冲",
    "启用",
    "停用",
    "上架",
    "下架",
    "重置密码",
    "登记",
    "填写",
    "维护",
    "安排",
    "生成",
    "发布",
    "执行",
    "复制",
    "发起",
    "退回",
)

LOW_RISK_KEYWORDS = (
    "查询",
    "搜索",
    "重置",
    "刷新",
    "返回",
    "取消",
    "关闭",
    "详情",
    "查看",
    "更多",
    "审批详情",
    "审批记录",
    "审批进程",
    "预览",
    "合同预览",
    "展开全部",
    "收起全部",
    "上一步",
    "下一步",
    "全部",
    "今天",
    "下月",
    "下月上半月",
    "下月下半月",
    "清空选择",
    "清空全部",
    "选择",
    "系统老师匹配",
)

LOW_RISK_PATTERNS = (
    "handleSearch",
    "search",
    "resetSearch",
    "resetFilters",
    "handleReset",
    "ReloadOutlined",
    "RefreshCcw",
    "RotateCcw",
    "SearchOutlined",
    "<Search",
    "ArrowLeft",
    "ArrowLeftOutlined",
    "LeftOutlined",
    "RightOutlined",
    "CalendarOutlined",
    "navigate(",
    "loadData",
    "loadItems",
    "loadPlans",
    "loadRules",
    "loadCalendarSchedules",
    "applyCreatedRange",
    "applyFollowDateRange",
    "applyPaidRange",
    "applyIssuedRange",
    "applyLeadDealStatus",
    "submitSearch",
    "setStatus",
    "setGenerateRange",
    "setExpandedRowKeys",
    "setSelectedOrderIds([])",
    "setQueryKey",
    "setPreview",
    "setPreviewFile",
    "setDetailOpen",
    "setDetailInstanceId",
    "setSelectedLocalUser",
    "openUserMatchModal",
    "selectSystemUser",
    "handlePrevStep",
    "handleNextStep",
    "bindMatchedStudent",
    "form.setFieldsValue",
    "重新填写",
)


@dataclass
class Finding:
    """One suspicious frontend button occurrence."""

    file: Path
    line: int
    text: str
    label: str
    risk: str
    reason: str


def read_text(path: Path) -> str:
    """Read one source file as UTF-8."""
    return path.read_text(encoding="utf-8", errors="ignore")


def extract_label(window: str) -> str:
    """Extract a short visible label near a button or dropdown."""
    labels = [match.group(1) or match.group(2) for match in LABEL_RE.finditer(window)]
    labels = [label.strip() for label in labels if label and label.strip()]
    if not labels:
        return ""
    return labels[-1][:24]


def button_block(lines: list[str], index: int) -> str:
    """Return the source block for a button-like JSX node."""
    collected: list[str] = []
    for line in lines[index : min(len(lines), index + 12)]:
        collected.append(line)
        if "</Button>" in line or "</Dropdown>" in line or "/>" in line:
            break
    return "\n".join(collected)


def is_guarded(lines: list[str], index: int) -> bool:
    """Return whether a line appears to be protected by a permission guard."""
    start = max(0, index - 10)
    end = min(len(lines), index + 4)
    window = "\n".join(lines[start:end])
    if GUARD_RE.search(window):
        return True
    if "permission=" in window or "anyOf=" in window:
        return True
    return False


def classify_risk(label: str, line_text: str) -> tuple[str, str]:
    """Classify one button line by visible text and event attributes."""
    haystack = f"{label} {line_text}"
    if "setApproval" in haystack or "ApprovalDetail" in haystack or "ApprovalStatusTag" in haystack:
        return "低", "审批详情/审批记录查看入口"
    if label in LOW_RISK_KEYWORDS or any(f">{keyword}<" in line_text for keyword in LOW_RISK_KEYWORDS):
        return "低", "常规查询/导航/查看按钮"
    if any(pattern in haystack for pattern in LOW_RISK_PATTERNS):
        return "低", "常规查询/导航/本地表单操作按钮"
    if any(keyword in haystack for keyword in HIGH_RISK_KEYWORDS):
        return "高", "命中写操作/敏感操作关键词"
    if "onClick" in haystack or "htmlType=\"submit\"" in haystack or "danger" in haystack:
        if any(keyword in haystack for keyword in LOW_RISK_KEYWORDS):
            return "低", "常规查询/导航/查看按钮"
        return "中", "有点击事件但未识别为低风险"
    return "低", "未识别为业务写操作"


def scan_frontend_pages() -> list[Finding]:
    """Scan TSX pages and return suspicious unguarded button findings."""
    findings: list[Finding] = []
    for path in sorted(FRONTEND_PAGES.rglob("*.tsx")):
        rel = path.relative_to(ROOT)
        if "/public/" in f"/{rel.as_posix()}/" or "/exception/" in f"/{rel.as_posix()}/":
            continue
        if rel.as_posix().startswith("frontend/src/pages/profile/"):
            continue
        if rel.as_posix().startswith("frontend/src/pages/auth/LoginPage/"):
            continue
        lines = read_text(path).splitlines()
        for index, line in enumerate(lines):
            if not BUTTON_RE.search(line):
                continue
            current_block = button_block(lines, index)
            label = extract_label(current_block)
            risk, reason = classify_risk(label, current_block)
            if risk == "低":
                continue
            if is_guarded(lines, index):
                continue
            findings.append(
                Finding(
                    file=rel,
                    line=index + 1,
                    text=line.strip()[:160],
                    label=label,
                    risk=risk,
                    reason=reason,
                )
            )
    return findings


def extract_frontend_permission_codes() -> set[str]:
    """Extract permission codes referenced by frontend page guards."""
    codes: set[str] = set()
    for path in FRONTEND_PAGES.rglob("*.tsx"):
        text = read_text(path)
        codes.update(PERMISSION_RE.findall(text))
        for array_match in re.finditer(r"anyOf=\{(\[[^\]]+\])\}", text, flags=re.DOTALL):
            try:
                values = ast.literal_eval(array_match.group(1))
            except Exception:
                continue
            codes.update(item for item in values if isinstance(item, str))
    return codes


def extract_backend_permission_codes() -> set[str]:
    """Extract permission codes referenced by backend admin API guards."""
    codes: set[str] = set()
    for path in BACKEND_API.rglob("*.py"):
        text = read_text(path)
        codes.update(PERMISSION_RE.findall(text))
        for match in ANY_PERMISSION_RE.finditer(text):
            codes.update(re.findall(r"[\"']([a-zA-Z0-9:_-]+)[\"']", match.group(1)))
    return codes


def load_db_permission_codes() -> set[str]:
    """Load active permission codes from the local backend database."""
    sys.path.insert(0, str(ROOT / "backend"))
    from app.db.session import SessionLocal  # pylint: disable=import-error,import-outside-toplevel
    from app.models.auth import UnifiedPermission  # pylint: disable=import-error,import-outside-toplevel

    try:
        with SessionLocal() as db:
            return {
                row[0]
                for row in db.query(UnifiedPermission.code)
                .filter(UnifiedPermission.is_deleted.is_(False))
                .all()
            }
    except Exception as exc:  # pragma: no cover - audit script fallback
        print(f"warning: failed to load database permissions: {exc}", file=sys.stderr)
        return set()


def write_report(path: Path, findings: list[Finding], frontend_codes: set[str], backend_codes: set[str], db_codes: set[str]) -> None:
    """Write the permission audit report as Markdown."""
    path.parent.mkdir(parents=True, exist_ok=True)
    missing_frontend = sorted(frontend_codes - db_codes)
    missing_backend = sorted(backend_codes - db_codes)
    high = [item for item in findings if item.risk == "高"]
    medium = [item for item in findings if item.risk == "中"]

    lines = [
        "# 前端按钮权限全量审计报告",
        "",
        "## 汇总",
        "",
        f"- 疑似未加权限保护按钮：{len(findings)} 个",
        f"- 高风险按钮：{len(high)} 个",
        f"- 中风险按钮：{len(medium)} 个",
        f"- 前端引用但权限中心缺失：{len(missing_frontend)} 个",
        f"- 后端接口引用但权限中心缺失：{len(missing_backend)} 个",
        "",
        "## 高风险疑似缺口",
        "",
    ]
    for item in high[:300]:
        lines.append(
            f"- `{item.file}:{item.line}` `{item.label or '未提取文案'}`：{item.reason}；代码 `{item.text}`"
        )
    if len(high) > 300:
        lines.append(f"- 其余 {len(high) - 300} 个高风险项略。")

    lines.extend(["", "## 中风险疑似缺口", ""])
    for item in medium[:300]:
        lines.append(
            f"- `{item.file}:{item.line}` `{item.label or '未提取文案'}`：{item.reason}；代码 `{item.text}`"
        )
    if len(medium) > 300:
        lines.append(f"- 其余 {len(medium) - 300} 个中风险项略。")

    lines.extend(["", "## 前端引用但权限中心缺失", ""])
    lines.extend(f"- `{code}`" for code in missing_frontend)
    lines.extend(["", "## 后端引用但权限中心缺失", ""])
    lines.extend(f"- `{code}`" for code in missing_backend)

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    """Run the frontend permission audit."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="migration-docs/前端按钮权限全量审计报告_20260625.md")
    args = parser.parse_args()

    findings = scan_frontend_pages()
    frontend_codes = extract_frontend_permission_codes()
    backend_codes = extract_backend_permission_codes()
    db_codes = load_db_permission_codes()
    output_path = ROOT / args.output
    write_report(output_path, findings, frontend_codes, backend_codes, db_codes)
    print(f"report={output_path}")
    print(f"findings={len(findings)}")
    print(f"frontend_missing={len(frontend_codes - db_codes)}")
    print(f"backend_missing={len(backend_codes - db_codes)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
