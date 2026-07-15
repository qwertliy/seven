import type {
  ApprovalCcItem,
  ApprovalInstanceItem,
  ApprovalTaskItem,
  ApprovalTimelineItem,
} from "@/api/approval";
import type {
  COrderItem,
  COrderStudentReplacementApplicationDetail,
} from "@/api/crm";
import { buildApprovalSnapshotDisplayItems } from "@/components/approval/approvalSnapshot";
import { getApprovalBizTypeLabel } from "@/components/approval/approvalBizTypes";
import { getApprovalPrintExpenseTable } from "@/components/approval/approvalPrintExpenseRows";
import { formatCurrency } from "@/components/crm/crmShared";
import { formatDateTime, formatPrintDate } from "@/utils/date";

export type ApprovalPrintDetailData = {
  instance: ApprovalInstanceItem;
  tasks: ApprovalTaskItem[];
  logs: ApprovalTimelineItem[];
  ccRecords: ApprovalCcItem[];
  printUserName?: string;
  studentReplacementDetail?: COrderStudentReplacementApplicationDetail | null;
};


const AMOUNT_KEYS = [
  "totalAmount",
  "total_amount",
  "expenseAmount",
  "expense_amount",
  "reimbursementAmount",
  "reimbursement_amount",
  "applyAmount",
  "apply_amount",
  "amount",
  "requestedAmount",
  "requested_amount",
  "actualPayableAmount",
  "actual_payable_amount",
  "feeAmount",
  "fee_amount",
  "refundAmount",
  "refund_amount",
  "rebateAmount",
  "rebate_amount",
  "groupTotal",
  "group_total",
];

const STATUS_LABELS: Record<string, string> = {
  APPROVED: "\u5df2\u901a\u8fc7",
  REJECTED: "\u5df2\u9a73\u56de",
  RUNNING: "\u5ba1\u6279\u4e2d",
  PENDING: "\u5f85\u5ba1\u6279",
  CANCELED: "\u5df2\u64a4\u56de",
  TRANSFERRED: "\u5df2\u8f6c\u4ea4",
  SKIPPED: "\u5df2\u8df3\u8fc7",
};

const ACTION_LABELS: Record<string, string> = {
  SUBMIT: "\u53d1\u8d77",
  APPROVE: "\u5ba1\u6279",
  REJECT: "\u5ba1\u6279",
  CANCEL: "\u64a4\u56de",
  TRANSFER: "\u8f6c\u4ea4",
  CC_READ: "\u6284\u9001\u5df2\u8bfb",
};


function approvalBizTypeLabel(instance: ApprovalInstanceItem) {
  return instance.bizTypeLabel || getApprovalBizTypeLabel(instance.bizType) || instance.title || "审批单";
}

function approvalDetailTitle(printTitle: string) {
  return `${printTitle.replace(/审批$/, "")}明细`;
}

const APPROVAL_DETAIL_SNAPSHOT_KEYS = new Set([
  "expenseItems",
  "expense_items",
  "reimbursementItems",
  "reimbursement_items",
  "detailItems",
  "detail_items",
  "costItems",
  "cost_items",
  "items",
  "invoiceItems",
  "invoice_items",
  "rebateItems",
  "rebate_items",
  "appraisalFeeItems",
  "appraisal_fee_items",
  "supplierExpenseItems",
  "supplier_expense_items",
  "feeDiffItems",
  "fee_diff_items",
  "productPrices",
  "product_prices",
  "beforeSnapshot",
  "before_snapshot",
  "afterSnapshot",
  "after_snapshot",
]);

function isApprovalDetailSnapshotItem(item: { key: string }) {
  return APPROVAL_DETAIL_SNAPSHOT_KEYS.has(item.key);
}


function escapeHtml(value: unknown) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function firstText(source: Record<string, unknown>, keys: string[], fallback = "") {
  for (const key of keys) {
    const value = source[key];
    if (value !== undefined && value !== null && value !== "") {
      return String(value);
    }
  }
  return fallback;
}

function firstNumber(source: Record<string, unknown>, keys: string[]) {
  for (const key of keys) {
    const value = source[key];
    const numberValue = typeof value === "number" ? value : Number(value);
    if (Number.isFinite(numberValue)) {
      return numberValue;
    }
  }
  return 0;
}

function objectValue(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function orderStatusLabel(status?: string) {
  const map: Record<string, string> = {
    DRAFT: "草稿",
    PENDING_PAY: "待支付",
    PARTIAL_PAID: "部分支付",
    PAID: "已支付",
    FREE_SERVICE: "免费服务",
    EFFECTIVE_PENDING_PAYMENT: "先服务后收费",
    PENDING_EXTRA_PAYMENT: "产品变更待补款",
    REJECTED: "已驳回",
    CANCELED: "已取消",
    REFUNDING: "退款中",
    REFUNDED: "已退费",
  };
  return (status && map[status]) || status || "-";
}

function orderEffectStatusLabel(status?: string) {
  const map: Record<string, string> = {
    VALID: "有效",
    INVALID: "已关闭",
  };
  return (status && map[status]) || status || "-";
}

function orderStatusHtml(status?: string, effectStatus?: string) {
  const paymentLabel = orderStatusLabel(status);
  const effectLabel = orderEffectStatusLabel(effectStatus);
  return `${escapeHtml(paymentLabel)}${paymentLabel && effectLabel ? "，" : ""}${escapeHtml(effectLabel)}`;
}

function replacementOrderValue(
  order: COrderItem | null | undefined,
  snapshot: Record<string, unknown>,
  orderKeys: Array<keyof COrderItem>,
  snapshotKeys: string[],
  fallback = "-",
) {
  for (const key of orderKeys) {
    const value = order?.[key];
    if (value !== undefined && value !== null && value !== "") {
      return String(value);
    }
  }
  return firstText(snapshot, snapshotKeys, fallback);
}

function normalizeStatusText(value: unknown, fallback = "-") {
  if (value === null || value === undefined || value === "") return fallback;
  return String(value);
}

function buildStudentReplacementPrintSection(detail: ApprovalPrintDetailData) {
  const { instance, studentReplacementDetail } = detail;
  if (instance.bizType !== "crm_c_order_student_replacement") {
    return "";
  }

  const snapshot = instance.snapshotJson || {};
  const application = studentReplacementDetail?.application;
  const sourceOrder = studentReplacementDetail?.sourceOrder || null;
  const targetOrder = studentReplacementDetail?.targetOrder || null;
  const beforeSnapshot = objectValue(application?.beforeSnapshot || snapshot.beforeSnapshot || snapshot.before_snapshot);
  const afterSnapshot = objectValue(application?.afterSnapshot || snapshot.afterSnapshot || snapshot.after_snapshot);
  const sourceSnapshot = objectValue(beforeSnapshot.order);
  const sourceStudentSnapshot = objectValue(beforeSnapshot.student);
  const targetSnapshot = objectValue(afterSnapshot.targetStudent || afterSnapshot.target_student);
  const applicationNo = application?.applicationNo || firstText(snapshot, ["applicationNo", "application_no"], instance.bizCode || "-");
  const sourceOrderNo =
    sourceOrder?.orderNo ||
    firstText(sourceSnapshot, ["orderNo", "order_no"]) ||
    application?.sourceOrderNo ||
    firstText(snapshot, ["orderNo", "order_no"], "-");
  const targetOrderNo = targetOrder?.orderNo || "待生成";
  const sourceStatus =
    sourceOrder?.status ||
    firstText(sourceSnapshot, ["status"], "") ||
    firstText(beforeSnapshot, ["status", "paymentStatus", "payment_status"], "") ||
    sourceOrder?.paymentStatus ||
    firstText(sourceSnapshot, ["paymentStatus", "payment_status"], "");
  const sourceEffectStatus = sourceOrder?.orderEffectStatus || firstText(sourceSnapshot, ["orderEffectStatus", "order_effect_status"], "");
  const sourceAmount = Number(sourceOrder?.amount ?? sourceSnapshot.amount ?? snapshot.amount ?? 0);
  const targetAmount = Number(targetOrder?.amount ?? sourceSnapshot.amount ?? snapshot.amount ?? 0);
  const reason = application?.replacementReason || firstText(snapshot, ["replacementReason", "replacement_reason"], "-");
  const sourceProject = firstText(sourceSnapshot, ["productName", "product_name"], firstText(snapshot, ["productName", "product_name"], "-"));
  const sourceChannel = firstText(sourceSnapshot, ["channelName", "channel_name"], firstText(snapshot, ["channelName", "channel_name"], "-"));

  const rows = [
    ["订单编号", escapeHtml(sourceOrderNo), escapeHtml(targetOrderNo)],
    [
      "学员",
      escapeHtml(replacementOrderValue(sourceOrder, sourceSnapshot, ["studentName", "customerName"], ["studentName", "student_name", "customerName", "customer_name"], firstText(snapshot, ["sourceStudentName", "source_student_name"], "-"))),
      escapeHtml(targetOrder ? replacementOrderValue(targetOrder, targetSnapshot, ["studentName", "customerName"], ["studentName", "student_name"], "-") : firstText(targetSnapshot, ["studentName", "student_name"], application?.targetStudentName || firstText(snapshot, ["targetStudentName", "target_student_name"], "-"))),
    ],
    [
      "手机号",
      escapeHtml(replacementOrderValue(sourceOrder, sourceSnapshot, ["phone"], ["phone"], firstText(snapshot, ["sourcePhone", "source_phone"], "-"))),
      escapeHtml(targetOrder ? replacementOrderValue(targetOrder, targetSnapshot, ["phone"], ["phone"], "-") : firstText(targetSnapshot, ["phone"], application?.targetPhone || firstText(snapshot, ["targetPhone", "target_phone"], "-"))),
    ],
    [
      "身份证号",
      escapeHtml(
        normalizeStatusText(
          firstText(sourceStudentSnapshot, ["idCardNo", "id_card_no"], "") ||
            replacementOrderValue(
              sourceOrder,
              sourceStudentSnapshot,
              ["idCardNo"],
              ["idCardNo", "id_card_no"],
              firstText(sourceSnapshot, ["idCardNo", "id_card_no"], "-"),
            ),
          "-",
        ),
      ),
      escapeHtml(targetOrder ? replacementOrderValue(targetOrder, targetSnapshot, ["idCardNo"], ["idCardNo", "id_card_no"], "-") : firstText(targetSnapshot, ["idCardNo", "id_card_no"], application?.targetIdCardNo || firstText(snapshot, ["targetIdCardNo", "target_id_card_no"], "-"))),
    ],
    [
      "订单状态",
      orderStatusHtml(sourceStatus, sourceEffectStatus),
      targetOrder
        ? orderStatusHtml(targetOrder.status || targetOrder.paymentStatus, targetOrder.orderEffectStatus)
        : "待审批通过后生成",
    ],
    [
      "报名项目",
      escapeHtml(replacementOrderValue(sourceOrder, sourceSnapshot, ["productName"], ["productName", "product_name"], sourceProject)),
      escapeHtml(targetOrder ? replacementOrderValue(targetOrder, sourceSnapshot, ["productName"], ["productName", "product_name"], sourceProject) : sourceProject),
    ],
    [
      "成交渠道",
      escapeHtml(replacementOrderValue(sourceOrder, sourceSnapshot, ["channelName"], ["channelName", "channel_name"], sourceChannel)),
      escapeHtml(targetOrder ? replacementOrderValue(targetOrder, sourceSnapshot, ["channelName"], ["channelName", "channel_name"], sourceChannel) : sourceChannel),
    ],
    [
      "订单金额",
      escapeHtml(formatCurrency(Number.isFinite(sourceAmount) ? sourceAmount : 0)),
      escapeHtml(formatCurrency(Number.isFinite(targetAmount) ? targetAmount : 0)),
    ],
  ];

  return `
        <tr>
          <td colspan="4" class="section-cell">换人明细相关订单</td>
        </tr>
        <tr>
          <td class="label-cell">申请单号</td>
          <td colspan="3">${escapeHtml(applicationNo)}</td>
        </tr>
        <tr>
          <td colspan="4" class="tip-cell">审批通过后，系统将关闭原订单，并为新学员生成承接订单。</td>
        </tr>
        <tr>
          <td colspan="4" class="nested-table-cell">
            <table class="replacement-table">
              <thead>
                <tr>
                  <th>项目</th>
                  <th>原订单（审批通过后关闭）</th>
                  <th>目标订单（审批通过后生成）</th>
                </tr>
              </thead>
              <tbody>
                ${rows
                  .map(
                    ([label, source, target]) => `
                <tr>
                  <td class="label-cell">${escapeHtml(label)}</td>
                  <td>${source}</td>
                  <td>${target}</td>
                </tr>`,
                  )
                  .join("")}
              </tbody>
            </table>
          </td>
        </tr>
        <tr>
          <td class="label-cell">换人原因</td>
          <td colspan="3">${escapeHtml(reason)}</td>
        </tr>`;
}



function countValues(value: unknown): number {
  if (Array.isArray(value)) {
    return value.length;
  }
  if (value && typeof value === "object") {
    return Object.keys(value as Record<string, unknown>).length;
  }
  return 0;
}

function getAttachmentCount(snapshot: Record<string, unknown>) {
  const directCount = firstNumber(snapshot, [
    "attachmentCount",
    "attachment_count",
    "invoiceCount",
    "invoice_count",
    "fileCount",
    "file_count",
  ]);
  if (directCount > 0) {
    return `${directCount}\u4e2a`;
  }
  const arrayCount = [
    "attachments",
    "attachmentFiles",
    "attachment_files",
    "invoiceFiles",
    "invoice_files",
    "unableRecoverRebateFiles",
    "unable_recover_rebate_files",
    "transferScreenshotFiles",
    "transfer_screenshot_files",
    "files",
  ].reduce((sum, key) => sum + countValues(snapshot[key]), 0);
  return arrayCount > 0 ? `${arrayCount}\u4e2a` : "-";
}

function formatPlainAmount(value: number) {
  return `${formatCurrency(value).replace(/^CN\u00a5/, "\u00a5")} CNY-\u4eba\u6c11\u5e01\u5143`;
}


function buildApprovalRecordRows(detail: ApprovalPrintDetailData) {
  const { instance, tasks, logs, ccRecords } = detail;
  const rows: Array<{ action: string; content: string }> = [];
  if (instance.submittedAt || instance.createdAt) {
    rows.push({
      action: "\u53d1\u8d77",
      content: `${instance.applicantName || "-"} / \u53d1\u8d77\u7533\u6279 / ${formatDateTime(instance.submittedAt || instance.createdAt)}`,
    });
  }
  tasks.forEach((task) => {
    const status = STATUS_LABELS[task.status] || task.status || "-";
    const actedAt = formatDateTime(task.actedAt || task.updatedAt || task.createdAt);
    rows.push({
      action: task.status === "PENDING" ? "\u5f85\u5ba1" : "\u5ba1\u6279",
      content: `${task.assigneeName || "-"} / ${status} / ${actedAt}${task.actionComment ? ` / ${task.actionComment}` : ""}`,
    });
  });
  logs
    .filter((log) => log.action && !["SUBMIT", "APPROVE", "REJECT"].includes(log.action))
    .forEach((log) => {
      rows.push({
        action: log.actionLabel || ACTION_LABELS[log.action] || log.action,
        content: `${log.operatorName || "\u7cfb\u7edf"} / ${log.comment || STATUS_LABELS[log.toStatus || ""] || "-"} / ${formatDateTime(log.createdAt)}`,
      });
    });
  if (ccRecords.length > 0) {
    rows.push({
      action: "\u6284\u9001",
      content: `${ccRecords.length} \u4eba\uff1a${ccRecords.map((item) => item.userName || "-").join("\u3001")}`,
    });
  }
  return rows;
}

function buildPrintHtml(
  detail: ApprovalPrintDetailData,
  options: { autoPrint?: boolean } = { autoPrint: true },
) {
  const { instance } = detail;
  const snapshot = instance.snapshotJson || {};
  const printTitle = approvalBizTypeLabel(instance);
  const detailTitle = approvalDetailTitle(printTitle);
  const snapshotItems = buildApprovalSnapshotDisplayItems(instance).filter((item) => !isApprovalDetailSnapshotItem(item));
  const totalAmount = firstNumber(snapshot, AMOUNT_KEYS);
  const detailTable = getApprovalPrintExpenseTable(instance.bizType, snapshot, totalAmount, detailTitle);
  const computedTotal = detailTable.totalAmount || totalAmount;
  const approvalRows = buildApprovalRecordRows(detail);
  const applicantName = instance.applicantName || firstText(snapshot, ["applicantName", "applicant_name", "applyUserName", "apply_user_name"]);
  const departmentName =
    instance.applicantDepartmentName ||
    firstText(snapshot, [
      "departmentName",
      "department_name",
      "deptName",
      "dept_name",
      "applicantDepartmentName",
      "applicant_department_name",
      "applicantDeptName",
      "applicant_dept_name",
      "applyDepartmentName",
      "apply_department_name",
      "applyDeptName",
      "apply_dept_name",
    ]);
  const attachmentCount = getAttachmentCount(snapshot);
  const printTime = formatDateTime(new Date().toISOString());
  const printUser = detail.printUserName || "-";
  const approvalNo = instance.instanceNo || firstText(snapshot, ["approvalNo", "approval_no"], instance.bizCode || "-");

  const detailHeaderCells = detailTable.columns
    .map((column) => `<th class="${column.align === "right" ? "amount-cell" : ""}">${escapeHtml(column.label)}</th>`)
    .join("");

  const expenseRows = detailTable.rows
    .map(
      (row, index) => `
        <tr>
          <td class="cell-index">${index + 1}</td>
          ${detailTable.columns
            .map((column) => `<td class="${column.align === "right" ? "amount-cell" : column.align === "center" ? "center-cell" : ""}">${escapeHtml(row.cells[column.key] || "-")}</td>`)
            .join("")}
        </tr>`,
    )
    .join("");

  const approvalRecordRows = approvalRows
    .map(
      (row) => `
        <tr>
          <td class="label-cell">${escapeHtml(row.action)}</td>
          <td colspan="3">${escapeHtml(row.content)}</td>
        </tr>`,
    )
    .join("");


  const snapshotRows: string[] = [];
  for (let index = 0; index < snapshotItems.length; index += 2) {
    const left = snapshotItems[index];
    const right = snapshotItems[index + 1];
    snapshotRows.push(
      `
        <tr>
          <td class="label-cell">${escapeHtml(left?.label || "-")}</td>
          <td class="value-cell">${escapeHtml(left?.value || "-")}</td>
          <td class="label-cell">${right ? escapeHtml(right.label) : ""}</td>
          <td class="value-cell">${right ? escapeHtml(right.value) : ""}</td>
        </tr>`,
    );
  }
  const approvalDataRows = snapshotRows.join("");
  const studentReplacementRows = buildStudentReplacementPrintSection(detail);
  const shouldRenderDetailTable = instance.bizType !== "crm_c_order_student_replacement";
  const detailTableSection = shouldRenderDetailTable
    ? `
        <tr>
          <td colspan="4" class="subsection-cell">${escapeHtml(detailTitle)}</td>
        </tr>
      </tbody>
    </table>
    <table class="detail-table">
      <thead>
        <tr>
          <th class="cell-index">#</th>
          ${detailHeaderCells}
        </tr>
      </thead>
      <tbody>
        ${expenseRows}
      </tbody>
    </table>
    <table>
      <tbody>
        <tr>
          <td class="total-label">${escapeHtml(detailTitle)} 汇总</td>
          <td colspan="3">\u91d1\u989d\uff1a ${escapeHtml(formatPlainAmount(computedTotal))}</td>
        </tr>`
    : `
      </tbody>
    </table>
    <table>
      <tbody>`;

  const autoPrintScript = options.autoPrint
    ? `
  <script>
    window.addEventListener("load", function () {
      window.focus();
      setTimeout(function () { window.print(); }, 250);
    });
  </script>`
    : "";

  return `<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>${escapeHtml(printTitle)}</title>
  <style>
    @page { size: A4; margin: 12mm; }
    * { box-sizing: border-box; }
    body { margin: 0; background: #f5f5f5; color: #111827; font-family: "Microsoft YaHei", SimSun, Arial, sans-serif; }
    .toolbar { position: sticky; top: 0; z-index: 2; display: flex; justify-content: center; gap: 10px; padding: 10px; background: rgba(245,245,245,.96); border-bottom: 1px solid #d1d5db; }
    .toolbar button { height: 32px; padding: 0 16px; border: 1px solid #9ca3af; border-radius: 3px; background: #fff; cursor: pointer; }
    .toolbar .primary { color: #fff; border-color: #1677ff; background: #1677ff; }
    .page { width: 190mm; min-height: 267mm; margin: 16px auto; padding: 10mm 9mm; background: #fff; box-shadow: 0 6px 22px rgba(15,23,42,.12); }
    .title { margin: 4px 0 18px; text-align: center; font-size: 20px; line-height: 1.2; font-weight: 700; }
    .topline { display: grid; grid-template-columns: 1fr auto; align-items: end; gap: 16px; margin-bottom: 12px; font-size: 12px; color: #374151; }
    .print-meta { text-align: right; line-height: 1.7; }
    table { width: 100%; border-collapse: collapse; table-layout: fixed; }
    td, th { border: 1px solid #111827; padding: 6px 9px; font-size: 12px; line-height: 1.45; vertical-align: top; word-break: break-word; }
    th { background: #f1f3f5; font-weight: 500; text-align: left; }
    .label-cell { width: 19%; background: #f1f3f5; font-weight: 500; }
    .value-cell { width: 31%; }
    .section-cell { padding: 5px 8px; text-align: center; font-weight: 700; background: #fff; }
    .subsection-cell { padding: 5px 8px; background: #fff; font-weight: 500; }
    .detail-table th { background: #f1f3f5; font-weight: 500; }
    .detail-table td, .detail-table th { padding: 5px 6px; font-size: 11px; }
    .detail-table .cell-index { width: 5%; text-align: center; }
    .detail-table .amount-cell { text-align: right; white-space: nowrap; }
    .detail-table .center-cell { text-align: center; }
    .nested-table-cell { padding: 0; }
    .replacement-table td, .replacement-table th { border-color: #111827; }
    .replacement-table th { text-align: center; }
    .replacement-table td:first-child { width: 18%; }
    .tip-cell { color: #1d4ed8; background: #eff6ff; }
    .total-label { background: #fff; font-weight: 500; }
    .approval-title { text-align: center; font-weight: 700; background: #fff; }
    .muted { color: #6b7280; }
    @media print {
      body { background: #fff; }
      .toolbar { display: none; }
      .page { width: auto; min-height: auto; margin: 0; padding: 0; box-shadow: none; }
    }
  </style>
</head>
<body>
  <div class="toolbar">
    <button type="button" onclick="window.close()">\u5173\u95ed</button>
    <button type="button" class="primary" onclick="window.print()">\u6253\u5370</button>
  </div>
  <main class="page">
    <h1 class="title">${escapeHtml(printTitle)}</h1>
    <div class="topline">
      <div>审批编号：${escapeHtml(approvalNo)}</div>
      <div class="print-meta">
        <div>\u6253\u5370\u4eba\uff1a${escapeHtml(printUser)}</div>
        <div>\u6253\u5370\u65f6\u95f4\uff1a${escapeHtml(printTime)}</div>
      </div>
    </div>
    <table>
      <tbody>
        <tr>
          <td class="label-cell">\u7533\u8bf7\u4eba</td>
          <td class="value-cell">${escapeHtml(applicantName || "-")}</td>
          <td class="label-cell">\u7533\u8bf7\u65f6\u95f4</td>
          <td class="value-cell">${escapeHtml(formatPrintDate(instance.submittedAt || instance.createdAt) || "-")}</td>
        </tr>
        <tr>
          <td class="label-cell">\u6240\u5c5e\u90e8\u95e8</td>
          <td>${escapeHtml(departmentName || "-")}</td>
          <td class="label-cell">\u5ba1\u6279\u72b6\u6001</td>
          <td>${escapeHtml(STATUS_LABELS[instance.status] || instance.status || "-")}</td>
        </tr>
        <tr>
          <td colspan="4" class="section-cell">审批数据</td>
        </tr>
        ${approvalDataRows || '<tr><td colspan="4" class="muted">暂无审批数据</td></tr>'}
        ${studentReplacementRows}
        ${detailTableSection}
        <tr>
          <td class="label-cell">\u9644\u4ef6</td>
          <td colspan="3">${escapeHtml(attachmentCount)}</td>
        </tr>
        <tr>
          <td colspan="4" class="approval-title">\u5ba1\u6279\u8bb0\u5f55</td>
        </tr>
        ${approvalRecordRows || '<tr><td class="label-cell">-</td><td colspan="3" class="muted">\u6682\u65e0\u5ba1\u6279\u8bb0\u5f55</td></tr>'}
      </tbody>
    </table>
  </main>
  ${autoPrintScript}
</body>
</html>`;
}

function buildPrintLoadingHtml() {
  return `<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>\u6b63\u5728\u751f\u6210\u6253\u5370\u9884\u89c8</title>
  <style>
    * { box-sizing: border-box; }
    body { margin: 0; min-height: 100vh; display: grid; place-items: center; color: #334155; font-family: "Microsoft YaHei", Arial, sans-serif; background: linear-gradient(180deg, #f8fafc 0%, #eef2f7 100%); }
    .panel { width: min(420px, calc(100vw - 32px)); padding: 28px 30px 30px; border: 1px solid #e2e8f0; border-radius: 8px; background: rgba(255,255,255,.96); box-shadow: 0 18px 48px rgba(15,23,42,.12); }
    .loader { width: 52px; height: 52px; margin: 0 auto 18px; border-radius: 50%; border: 4px solid #dbeafe; border-top-color: #1677ff; animation: spin .85s linear infinite; }
    .title { display: flex; align-items: center; justify-content: center; gap: 4px; margin-bottom: 18px; font-size: 16px; font-weight: 600; color: #0f172a; }
    .dot { width: 5px; height: 5px; border-radius: 50%; background: #1677ff; animation: pulse 1.2s ease-in-out infinite; }
    .dot:nth-child(2) { animation-delay: .16s; }
    .dot:nth-child(3) { animation-delay: .32s; }
    .preview { display: grid; gap: 8px; padding: 14px; border: 1px solid #e5e7eb; border-radius: 6px; background: #f8fafc; overflow: hidden; }
    .line { height: 10px; border-radius: 999px; background: linear-gradient(90deg, #e2e8f0 0%, #f8fafc 45%, #e2e8f0 90%); background-size: 220% 100%; animation: shimmer 1.25s ease-in-out infinite; }
    .line.title-line { width: 48%; height: 14px; margin: 0 auto 4px; }
    .line.short { width: 42%; }
    .line.mid { width: 68%; }
    .line.long { width: 92%; }
    .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 4px; }
    .cell { height: 24px; border-radius: 4px; background: #eef2f7; position: relative; overflow: hidden; }
    .cell::after { content: ""; position: absolute; inset: 0; background: linear-gradient(90deg, transparent, rgba(255,255,255,.78), transparent); transform: translateX(-100%); animation: sweep 1.35s ease-in-out infinite; }
    @keyframes spin { to { transform: rotate(360deg); } }
    @keyframes pulse { 0%, 80%, 100% { opacity: .28; transform: translateY(0); } 40% { opacity: 1; transform: translateY(-3px); } }
    @keyframes shimmer { 0% { background-position: 120% 0; } 100% { background-position: -120% 0; } }
    @keyframes sweep { 100% { transform: translateX(100%); } }
  </style>
</head>
<body>
  <div class="panel">
    <div class="loader" aria-hidden="true"></div>
    <div class="title">
      <span>\u6b63\u5728\u751f\u6210\u6253\u5370\u9884\u89c8</span>
      <span class="dot"></span><span class="dot"></span><span class="dot"></span>
    </div>
    <div class="preview" aria-hidden="true">
      <div class="line title-line"></div>
      <div class="line long"></div>
      <div class="line mid"></div>
      <div class="grid">
        <div class="cell"></div><div class="cell"></div>
        <div class="cell"></div><div class="cell"></div>
        <div class="cell"></div><div class="cell"></div>
      </div>
      <div class="line short"></div>
    </div>
  </div>
</body>
</html>`;
}

/**
 * Open one print preview window synchronously during a user click.
 */
export function openApprovalPrintWindow() {
  const printWindow = window.open("", "_blank", "width=1024,height=768");
  if (!printWindow) {
    throw new Error("\u6d4f\u89c8\u5668\u5df2\u963b\u6b62\u6253\u5370\u9884\u89c8\u7a97\u53e3\uff0c\u8bf7\u5141\u8bb8\u5f39\u7a97\u540e\u91cd\u8bd5");
  }
  printWindow.document.open();
  printWindow.document.write(buildPrintLoadingHtml());
  printWindow.document.close();
  return printWindow;
}

/**
 * Render approval data into an already opened print preview window.
 */
export function renderApprovalPrintWindow(
  detail: ApprovalPrintDetailData,
  printWindow: Window,
) {
  printWindow.document.open();
  printWindow.document.write(buildPrintHtml(detail, { autoPrint: true }));
  printWindow.document.close();
}

/**
 * Open one browser print preview window for an approval instance detail.
 */
export function printApprovalInstance(detail: ApprovalPrintDetailData) {
  renderApprovalPrintWindow(detail, openApprovalPrintWindow());
}

function sanitizeApprovalDownloadName(value: string) {
  return value.replace(/[\\/:*?"<>|]/g, "_").replace(/\s+/g, "_").slice(0, 80);
}

/**
 * Download one approval instance detail as a PDF file.
 */
export async function downloadApprovalInstance(detail: ApprovalPrintDetailData) {
  const { instance } = detail;
  const title = approvalBizTypeLabel(instance);
  const approvalNo = instance.instanceNo || instance.bizCode || String(instance.id);
  const filename = sanitizeApprovalDownloadName(
    `${title}-${approvalNo || "审批详情"}.pdf`,
  );
  const html = buildPrintHtml(detail, { autoPrint: false });
  const container = document.createElement("div");
  container.style.position = "fixed";
  container.style.left = "-10000px";
  container.style.top = "0";
  container.style.width = "190mm";
  container.style.background = "#ffffff";
  container.innerHTML = html;
  document.body.appendChild(container);
  const page = container.querySelector<HTMLElement>(".page");
  const source = page || container;
  source.style.width = "190mm";
  source.style.minHeight = "auto";
  source.style.margin = "0";
  source.style.boxShadow = "none";
  try {
    const { default: html2pdf } = await import("html2pdf.js");
    await html2pdf()
      .set({
        margin: [12, 10, 12, 10],
        filename,
        image: { type: "jpeg", quality: 0.98 },
        html2canvas: { scale: 2, useCORS: true, backgroundColor: "#ffffff" },
        jsPDF: { unit: "mm", format: "a4", orientation: "portrait" },
        pagebreak: { mode: ["css", "legacy"] },
      })
      .from(source)
      .save();
  } finally {
    document.body.removeChild(container);
  }
}
