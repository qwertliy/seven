from __future__ import annotations

from datetime import UTC, datetime, timedelta
from html import escape
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from jose import JWTError, jwt

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.services.approval_presenter import build_snapshot_display_items


DETAIL_TOKEN_AUDIENCE = "jh-edu-feishu-approval-detail"
DETAIL_TOKEN_TYPE = "feishu_approval_detail"
DETAIL_TOKEN_EXPIRE_DAYS = 180
DETAIL_TASK_TOKEN_AUDIENCE = "jh-edu-feishu-approval-task-action"
DETAIL_TASK_TOKEN_TYPE = "feishu_approval_task_action"
DETAIL_TASK_TOKEN_EXPIRE_HOURS = 12

STATUS_LABELS = {
    "RUNNING": "审批中",
    "APPROVED": "已通过",
    "REJECTED": "已驳回",
    "CANCELED": "已撤回",
    "TERMINATED": "已终止",
    "SYNC_FAILED": "同步失败",
}

ACTION_LABELS = {
    "SUBMIT": "提交审批",
    "AUTO_SUBMIT": "自动提交审批",
    "AUTO_APPROVE": "自动通过",
    "APPROVE": "审批通过",
    "REJECT": "审批驳回",
    "TRANSFER": "转交审批",
    "CANCEL": "撤回审批",
}


def resolve_feishu_detail_base_url() -> str | None:
    """Resolve the externally reachable Feishu approval detail page URL."""
    settings = get_settings()
    callback_url = (settings.feishu_approval_callback_url or "").strip()
    if callback_url:
        parsed = urlparse(callback_url)
        if parsed.scheme and parsed.netloc:
            return urlunparse((parsed.scheme, parsed.netloc, "/api/public/approval/feishu/detail", "", "", ""))
    base_url = (settings.approval_detail_base_url or "").strip()
    return base_url or None


def create_feishu_detail_token(instance_id: int, *, feishu_user_id: str | None = None) -> str:
    """Create one signed access token for the Feishu public approval detail page."""
    settings = get_settings()
    expires_at = datetime.now(UTC) + timedelta(days=DETAIL_TOKEN_EXPIRE_DAYS)
    payload = {
        "sub": str(instance_id),
        "type": DETAIL_TOKEN_TYPE,
        "iss": settings.jwt_issuer,
        "aud": DETAIL_TOKEN_AUDIENCE,
        "exp": expires_at,
    }
    if feishu_user_id:
        payload["feishuUserId"] = feishu_user_id
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_feishu_detail_token(token: str) -> dict[str, Any]:
    """Decode and validate one Feishu approval detail access token."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            audience=DETAIL_TOKEN_AUDIENCE,
            issuer=settings.jwt_issuer,
        )
    except JWTError as exc:
        raise AppError("FEISHU-APPROVAL-010", "飞书审批详情访问链接已失效", 401) from exc
    if payload.get("type") != DETAIL_TOKEN_TYPE:
        raise AppError("FEISHU-APPROVAL-010", "飞书审批详情访问链接已失效", 401)
    instance_id = str(payload.get("sub") or "").strip()
    if not instance_id.isdigit():
        raise AppError("FEISHU-APPROVAL-010", "飞书审批详情访问链接已失效", 401)
    return {
        "instanceId": int(instance_id),
        "feishuUserId": str(payload.get("feishuUserId") or "").strip() or None,
    }


def create_feishu_task_action_token(*, instance_id: int, task_id: int, feishu_user_id: str) -> str:
    """Create one short-lived token that allows approving one specific task from the public detail page."""
    settings = get_settings()
    expires_at = datetime.now(UTC) + timedelta(hours=DETAIL_TASK_TOKEN_EXPIRE_HOURS)
    payload = {
        "sub": str(task_id),
        "instanceId": str(instance_id),
        "feishuUserId": feishu_user_id,
        "type": DETAIL_TASK_TOKEN_TYPE,
        "iss": settings.jwt_issuer,
        "aud": DETAIL_TASK_TOKEN_AUDIENCE,
        "exp": expires_at,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_feishu_task_action_token(token: str) -> dict[str, Any]:
    """Decode one public Feishu task action token."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            audience=DETAIL_TASK_TOKEN_AUDIENCE,
            issuer=settings.jwt_issuer,
        )
    except JWTError as exc:
        raise AppError("FEISHU-APPROVAL-011", "审批操作凭证已失效，请返回飞书重新打开", 401) from exc
    if payload.get("type") != DETAIL_TASK_TOKEN_TYPE:
        raise AppError("FEISHU-APPROVAL-011", "审批操作凭证已失效，请返回飞书重新打开", 401)
    instance_id = str(payload.get("instanceId") or "").strip()
    task_id = str(payload.get("sub") or "").strip()
    feishu_user_id = str(payload.get("feishuUserId") or "").strip()
    if not instance_id.isdigit() or not task_id.isdigit() or not feishu_user_id:
        raise AppError("FEISHU-APPROVAL-011", "审批操作凭证已失效，请返回飞书重新打开", 401)
    return {
        "instanceId": int(instance_id),
        "taskId": int(task_id),
        "feishuUserId": feishu_user_id,
    }


def build_feishu_detail_url(instance_id: int, *, feishu_user_id: str | None = None) -> str:
    """Build one public approval detail URL suitable for Feishu mobile webview."""
    base_url = resolve_feishu_detail_base_url()
    if not base_url:
        raise AppError("FEISHU-APPROVAL-009", "缺少审批详情访问地址，请先配置 FEISHU_APPROVAL_CALLBACK_URL 或 APPROVAL_DETAIL_BASE_URL", 400)
    token = create_feishu_detail_token(instance_id, feishu_user_id=feishu_user_id)
    parsed = urlparse(base_url)
    query_items = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query_items["token"] = token
    query_items["approvalInstanceId"] = str(instance_id)
    query_items["source"] = "feishu"
    return urlunparse(parsed._replace(query=urlencode(query_items)))


def _format_detail_time(value: Any) -> str:
    """Format one timestamp for the Feishu mobile detail page."""
    if value in {None, ""}:
        return "-"
    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value).strip()
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return text
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    local_dt = parsed.astimezone()
    return local_dt.strftime("%Y-%m-%d %H:%M:%S")


def _format_action_label(action: Any) -> str:
    """Map one approval log action enum into a Chinese label."""
    normalized = str(action or "").strip().upper()
    return ACTION_LABELS.get(normalized, normalized or "-")


def _build_status_badge(status: str | None) -> tuple[str, str]:
    """Return badge label and style for one approval status."""
    normalized = str(status or "").upper()
    if normalized == "APPROVED":
        return STATUS_LABELS.get(normalized, normalized or "-"), "background:#dcfce7;color:#166534;"
    if normalized == "REJECTED":
        return STATUS_LABELS.get(normalized, normalized or "-"), "background:#fee2e2;color:#991b1b;"
    if normalized == "CANCELED":
        return STATUS_LABELS.get(normalized, normalized or "-"), "background:#e2e8f0;color:#334155;"
    if normalized == "SYNC_FAILED":
        return STATUS_LABELS.get(normalized, normalized or "-"), "background:#ffedd5;color:#9a3412;"
    return STATUS_LABELS.get(normalized, normalized or "-"), "background:#dbeafe;color:#1d4ed8;"


def render_feishu_detail_html(detail: dict[str, Any]) -> str:
    """Render one self-contained mobile-friendly approval detail HTML page."""
    instance = detail.get("instance") if isinstance(detail.get("instance"), dict) else {}
    tasks = detail.get("tasks") if isinstance(detail.get("tasks"), list) else []
    logs = detail.get("logs") if isinstance(detail.get("logs"), list) else []
    current_action = detail.get("currentAction") if isinstance(detail.get("currentAction"), dict) else None
    display_items = build_snapshot_display_items(instance.get("snapshotJson"))
    status_label, status_style = _build_status_badge(instance.get("status"))
    current_node_name = escape(str(instance.get("currentNodeName") or "-"))
    applicant_name = escape(str(instance.get("applicantName") or "-"))
    title = escape(str(instance.get("title") or "审批详情"))
    instance_no = escape(str(instance.get("instanceNo") or "-"))
    biz_code = escape(str(instance.get("bizCode") or "-"))

    fields_html = "".join(
        [
            (
                "<div class='field-item'>"
                f"<div class='field-label'>{escape(item['label'])}</div>"
                f"<div class='field-value'>{escape(item['value'])}</div>"
                "</div>"
            )
            for item in display_items
        ]
    ) or "<div class='empty'>暂无审批表单数据</div>"

    task_html = "".join(
        [
            (
                "<div class='timeline-item'>"
                f"<div class='timeline-title'>{escape(str(task.get('nodeName') or '-'))}</div>"
                f"<div class='timeline-meta'>审批人：{escape(str(task.get('assigneeName') or '-'))}</div>"
                f"<div class='timeline-meta'>状态：{escape(STATUS_LABELS.get(str(task.get('status') or '').upper(), str(task.get('status') or '-')))}</div>"
                f"<div class='timeline-meta'>更新时间：{escape(_format_detail_time(task.get('updatedAt')))}</div>"
                "</div>"
            )
            for task in tasks
        ]
    ) or "<div class='empty'>暂无审批节点</div>"

    log_html = "".join(
        [
            (
                "<div class='timeline-item'>"
                f"<div class='timeline-title'>{escape(str(log.get('operatorName') or '系统'))} · {escape(_format_action_label(log.get('action')))}</div>"
                f"<div class='timeline-meta'>{escape(_format_detail_time(log.get('createdAt')))}</div>"
                f"<div class='timeline-desc'>{escape(str(log.get('comment') or ''))}</div>"
                "</div>"
            )
            for log in logs
        ]
    ) or "<div class='empty'>暂无审批轨迹</div>"

    approval_action_html = ""
    if current_action:
        approval_action_html = f"""
      <section class="section">
        <h2 class="section-title">审批操作</h2>
        <div class="action-panel">
          <div class="action-tip">
            当前待你处理的节点：<strong>{escape(str(current_action.get("nodeName") or "-"))}</strong>
          </div>
          <textarea id="approval-comment" class="comment-input" placeholder="请输入审批意见（选填）"></textarea>
          <div class="action-buttons">
            <button class="action-btn reject" type="button" onclick="submitApprovalAction('REJECT')">驳回</button>
            <button class="action-btn approve" type="button" onclick="submitApprovalAction('APPROVE')">同意</button>
          </div>
          <div id="action-feedback" class="action-feedback"></div>
        </div>
      </section>
        """

    return f"""<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
    <title>{title}</title>
    <style>
      :root {{
        color-scheme: light;
        --bg: #f4f7fb;
        --panel: rgba(255, 255, 255, 0.94);
        --text: #0f172a;
        --muted: #64748b;
        --line: rgba(148, 163, 184, 0.2);
        --accent: #2563eb;
        --shadow: 0 18px 48px rgba(15, 23, 42, 0.12);
      }}
      * {{ box-sizing: border-box; }}
      body {{
        margin: 0;
        min-height: 100vh;
        background:
          radial-gradient(circle at top left, rgba(37, 99, 235, 0.14), transparent 36%),
          radial-gradient(circle at bottom right, rgba(14, 165, 233, 0.14), transparent 28%),
          var(--bg);
        color: var(--text);
        font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
      }}
      .page {{
        width: min(100%, 880px);
        margin: 0 auto;
        padding: 20px 16px 40px;
      }}
      .hero, .section {{
        background: var(--panel);
        border: 1px solid var(--line);
        border-radius: 24px;
        box-shadow: var(--shadow);
        backdrop-filter: blur(14px);
      }}
      .hero {{
        padding: 22px;
      }}
      .eyebrow {{
        display: inline-flex;
        align-items: center;
        gap: 8px;
        color: var(--muted);
        font-size: 12px;
        letter-spacing: 0.08em;
        text-transform: uppercase;
      }}
      .hero h1 {{
        margin: 14px 0 10px;
        font-size: 26px;
        line-height: 1.25;
      }}
      .badge {{
        display: inline-flex;
        align-items: center;
        border-radius: 999px;
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 600;
      }}
      .meta-grid {{
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 12px;
        margin-top: 18px;
      }}
      .meta-card {{
        padding: 14px;
        border-radius: 18px;
        background: rgba(248, 250, 252, 0.9);
        border: 1px solid rgba(226, 232, 240, 0.9);
      }}
      .meta-card .label {{
        color: var(--muted);
        font-size: 12px;
      }}
      .meta-card .value {{
        margin-top: 8px;
        font-size: 15px;
        font-weight: 600;
        word-break: break-word;
      }}
      .section {{
        margin-top: 16px;
        padding: 18px;
      }}
      .section-title {{
        margin: 0 0 14px;
        font-size: 18px;
        font-weight: 700;
      }}
      .field-list {{
        display: grid;
        gap: 12px;
      }}
      .field-item {{
        padding: 14px 16px;
        border-radius: 18px;
        background: rgba(248, 250, 252, 0.92);
        border: 1px solid rgba(226, 232, 240, 0.95);
      }}
      .field-label {{
        color: var(--muted);
        font-size: 12px;
      }}
      .field-value {{
        margin-top: 8px;
        font-size: 15px;
        line-height: 1.6;
        white-space: pre-wrap;
        word-break: break-word;
      }}
      .timeline {{
        display: grid;
        gap: 12px;
      }}
      .timeline-item {{
        position: relative;
        padding: 14px 16px;
        border-radius: 18px;
        background: linear-gradient(180deg, rgba(255, 255, 255, 0.98), rgba(248, 250, 252, 0.94));
        border: 1px solid rgba(226, 232, 240, 0.95);
      }}
      .timeline-title {{
        font-size: 15px;
        font-weight: 700;
      }}
      .timeline-meta {{
        margin-top: 6px;
        color: var(--muted);
        font-size: 12px;
      }}
      .timeline-desc {{
        margin-top: 8px;
        color: var(--text);
        font-size: 13px;
        line-height: 1.6;
        white-space: pre-wrap;
      }}
      .empty {{
        padding: 18px;
        border-radius: 18px;
        background: rgba(248, 250, 252, 0.92);
        color: var(--muted);
        text-align: center;
      }}
      .action-panel {{
        display: grid;
        gap: 14px;
      }}
      .action-tip {{
        padding: 14px 16px;
        border-radius: 18px;
        background: rgba(239, 246, 255, 0.92);
        border: 1px solid rgba(191, 219, 254, 0.95);
        color: #1d4ed8;
        font-size: 14px;
      }}
      .comment-input {{
        width: 100%;
        min-height: 112px;
        border-radius: 18px;
        border: 1px solid rgba(203, 213, 225, 0.95);
        background: rgba(255, 255, 255, 0.98);
        padding: 14px 16px;
        font: inherit;
        color: var(--text);
        resize: vertical;
        outline: none;
      }}
      .comment-input:focus {{
        border-color: rgba(59, 130, 246, 0.9);
        box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.12);
      }}
      .action-buttons {{
        display: flex;
        justify-content: flex-end;
        gap: 12px;
      }}
      .action-btn {{
        border: 0;
        border-radius: 999px;
        padding: 12px 18px;
        font-size: 14px;
        font-weight: 700;
        cursor: pointer;
      }}
      .action-btn.reject {{
        background: #fee2e2;
        color: #b91c1c;
      }}
      .action-btn.approve {{
        background: #2563eb;
        color: #fff;
      }}
      .action-btn:disabled {{
        opacity: 0.6;
        cursor: not-allowed;
      }}
      .action-feedback {{
        min-height: 20px;
        font-size: 13px;
        color: var(--muted);
      }}
      .action-feedback.success {{
        color: #166534;
      }}
      .action-feedback.error {{
        color: #b91c1c;
      }}
      @media (max-width: 640px) {{
        .page {{
          padding: 14px 12px 28px;
        }}
        .hero, .section {{
          border-radius: 20px;
        }}
        .hero {{
          padding: 18px;
        }}
        .hero h1 {{
          font-size: 22px;
        }}
        .meta-grid {{
          grid-template-columns: 1fr;
        }}
      }}
    </style>
  </head>
  <body>
    <main class="page">
      <section class="hero">
        <div class="eyebrow">Feishu Approval Detail</div>
        <h1>{title}</h1>
        <span class="badge" style="{status_style}">{escape(status_label)}</span>
        <div class="meta-grid">
          <div class="meta-card">
            <div class="label">审批编号</div>
            <div class="value">{instance_no}</div>
          </div>
          <div class="meta-card">
            <div class="label">业务编号</div>
            <div class="value">{biz_code}</div>
          </div>
          <div class="meta-card">
            <div class="label">提交人</div>
            <div class="value">{applicant_name}</div>
          </div>
          <div class="meta-card">
            <div class="label">当前节点</div>
            <div class="value">{current_node_name}</div>
          </div>
          <div class="meta-card">
            <div class="label">提交时间</div>
            <div class="value">{escape(_format_detail_time(instance.get('submittedAt')))}</div>
          </div>
          <div class="meta-card">
            <div class="label">最近更新时间</div>
            <div class="value">{escape(_format_detail_time(instance.get('updatedAt')))}</div>
          </div>
        </div>
      </section>

      <section class="section">
        <h2 class="section-title">审批数据</h2>
        <div class="field-list">{fields_html}</div>
      </section>

      {approval_action_html}

      <section class="section">
        <h2 class="section-title">审批节点</h2>
        <div class="timeline">{task_html}</div>
      </section>

      <section class="section">
        <h2 class="section-title">审批轨迹</h2>
        <div class="timeline">{log_html}</div>
      </section>
    </main>
    <script>
      const actionConfig = {{"token": {repr(str(current_action.get("actionToken"))) if current_action else "null"}}};
      async function submitApprovalAction(action) {{
        if (!actionConfig.token) {{
          return;
        }}
        const feedback = document.getElementById("action-feedback");
        const commentInput = document.getElementById("approval-comment");
        const buttons = document.querySelectorAll(".action-btn");
        const comment = commentInput ? commentInput.value.trim() : "";
        buttons.forEach((button) => button.disabled = true);
        if (feedback) {{
          feedback.className = "action-feedback";
          feedback.textContent = action === "APPROVE" ? "正在提交同意..." : "正在提交驳回...";
        }}
        try {{
          const response = await fetch("/api/public/approval/feishu/action", {{
            method: "POST",
            headers: {{"Content-Type": "application/json"}},
            body: JSON.stringify({{
              token: actionConfig.token,
              action,
              comment,
            }}),
          }});
          const payload = await response.json();
          if (!response.ok || payload.code !== "SUCCESS") {{
            throw new Error(payload.message || "审批操作失败");
          }}
          if (feedback) {{
            feedback.className = "action-feedback success";
            feedback.textContent = action === "APPROVE" ? "已审批通过，页面即将刷新..." : "已驳回，页面即将刷新...";
          }}
          window.setTimeout(() => window.location.reload(), 900);
        }} catch (error) {{
          if (feedback) {{
            feedback.className = "action-feedback error";
            feedback.textContent = error instanceof Error ? error.message : "审批操作失败";
          }}
          buttons.forEach((button) => button.disabled = false);
        }}
      }}
    </script>
  </body>
</html>
"""
