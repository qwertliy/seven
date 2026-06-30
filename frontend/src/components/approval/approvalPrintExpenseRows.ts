import { formatCurrency } from "@/components/crm/crmShared";

export type PrintDetailColumn = {
  key: string;
  label: string;
  align?: "left" | "right" | "center";
};

export type PrintDetailRow = {
  cells: Record<string, string>;
  amount?: number;
};

export type PrintDetailTable = {
  columns: PrintDetailColumn[];
  rows: PrintDetailRow[];
  totalAmount: number;
};

type Snapshot = Record<string, unknown>;

type ExpensePrintAdapter = {
  detailKeys?: string[];
  buildTable?: (snapshot: Snapshot, totalAmount: number, fallbackName: string) => PrintDetailTable;
  fallback?: (snapshot: Snapshot, totalAmount: number, fallbackName: string) => PrintDetailRow;
};

const DEFAULT_DETAIL_KEYS = [
  "expenseItems",
  "expense_items",
  "reimbursementItems",
  "reimbursement_items",
  "detailItems",
  "detail_items",
  "costItems",
  "cost_items",
  "items",
];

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

const DEFAULT_COLUMNS: PrintDetailColumn[] = [
  { key: "name", label: "明细名称" },
  { key: "summary", label: "说明" },
  { key: "amount", label: "金额", align: "right" },
];

const REFUND_METHOD_LABELS: Record<string, string> = {
  FULL: "全额退费",
  BY_SKU: "按SKU退费",
  PARTIAL: "部分退费",
  LEGACY_MANUAL: "财务手动退费",
  MANUAL: "手动退费",
};

function firstText(source: Snapshot, keys: string[], fallback = "") {
  for (const key of keys) {
    const value = source[key];
    if (value !== undefined && value !== null && value !== "") {
      return String(value);
    }
  }
  return fallback;
}

function firstNumber(source: Snapshot, keys: string[]) {
  for (const key of keys) {
    const value = source[key];
    const numberValue = typeof value === "number" ? value : Number(value);
    if (Number.isFinite(numberValue)) {
      return numberValue;
    }
  }
  return 0;
}

function firstObjectArray(source: Snapshot, keys: string[]) {
  for (const key of keys) {
    const value = source[key];
    if (Array.isArray(value) && value.length > 0) {
      return value
        .map((item) => (item && typeof item === "object" ? (item as Snapshot) : null))
        .filter((item): item is Snapshot => Boolean(item));
    }
  }
  return [];
}

function compactJoin(values: Array<string | undefined>, separator = " / ") {
  return values.filter((value) => value && value !== "-").join(separator);
}

function moneyCell(value: number) {
  return value > 0 ? formatCurrency(value) : "-";
}

function formatRefundMethod(value: string) {
  return REFUND_METHOD_LABELS[value] || value || "-";
}

function formatAppraisalFeeSource(value: string) {
  if (value === "ADVANCE_PAYMENT") return "代缴单据";
  if (value === "ORDER_FEE_ITEM") return "订单费用";
  return value || "-";
}


function buildTable(columns: PrintDetailColumn[], rows: PrintDetailRow[], fallbackAmount: number): PrintDetailTable {
  const totalAmount = rows.reduce((sum, row) => sum + (row.amount || 0), 0) || fallbackAmount;
  return { columns, rows, totalAmount };
}

function buildRowsFromDetailKeys(
  snapshot: Snapshot,
  totalAmount: number,
  adapter: ExpensePrintAdapter,
  mapper: (row: Snapshot) => PrintDetailRow,
  columns: PrintDetailColumn[],
  fallbackName: string,
) {
  const rows = firstObjectArray(snapshot, adapter.detailKeys || []);
  if (rows.length > 0) {
    return buildTable(columns, rows.map(mapper), totalAmount);
  }
  const row = adapter.fallback
    ? adapter.fallback(snapshot, totalAmount, fallbackName)
    : buildDefaultRow(snapshot, totalAmount, fallbackName);
  return buildTable(DEFAULT_COLUMNS, [row], totalAmount);
}

function buildDefaultRow(snapshot: Snapshot, totalAmount: number, fallbackName: string): PrintDetailRow {
  const name = firstText(
    snapshot,
    ["expenseName", "expense_name", "expenseTypeLabel", "expense_type_label", "categoryLabel", "category_label"],
    fallbackName,
  );
  const summary = firstText(
    snapshot,
    ["expenseReason", "expense_reason", "reimbursementReason", "reimbursement_reason", "applicationReason", "application_reason", "reason", "remark"],
    "-",
  );
  return {
    cells: { name, summary, amount: moneyCell(totalAmount) },
    amount: totalAmount,
  };
}

function buildDefaultTable(snapshot: Snapshot, totalAmount: number, fallbackName: string) {
  const rows = firstObjectArray(snapshot, DEFAULT_DETAIL_KEYS);
  if (rows.length === 0) {
    return buildTable(DEFAULT_COLUMNS, [buildDefaultRow(snapshot, totalAmount, fallbackName)], totalAmount);
  }
  return buildTable(
    DEFAULT_COLUMNS,
    rows.map((row) => {
      const amount = firstNumber(row, AMOUNT_KEYS);
      return {
        cells: {
          name: firstText(
            row,
            ["expenseName", "expense_name", "feeName", "fee_name", "itemName", "item_name", "productName", "product_name", "orderNo", "order_no", "ledgerNo", "ledger_no", "category", "type"],
            fallbackName,
          ),
          summary: firstText(
            row,
            ["summary", "description", "reason", "remark", "studentName", "student_name", "supplierName", "supplier_name", "payeeAccountText", "payee_account_text"],
            "-",
          ),
          amount: moneyCell(amount),
        },
        amount,
      };
    }),
    totalAmount,
  );
}

const EXPENSE_PRINT_ADAPTERS: Record<string, ExpensePrintAdapter> = {
  finance_refund: {
    fallback: (snapshot, totalAmount) => {
      const amount = firstNumber(snapshot, ["refundAmount", "refund_amount", "actualRefundableAmount", "actual_refundable_amount"]) || totalAmount;
      return {
        cells: {
          refundMethod: formatRefundMethod(firstText(snapshot, ["refundMethod", "refund_method"])),
          projectName: firstText(snapshot, ["productName", "product_name", "projectName", "project_name", "enrollProjectName", "enroll_project_name", "courseName", "course_name"], "-"),
          orderNo: firstText(snapshot, ["orderNo", "order_no"], "-"),
          reason: firstText(snapshot, ["refundReason", "refund_reason", "reason", "remark"], "-"),
          amount: moneyCell(amount),
        },
        amount,
      };
    },
    buildTable: (snapshot, totalAmount, fallbackName) => {
      const columns: PrintDetailColumn[] = [
        { key: "refundMethod", label: "退费方式" },
        { key: "projectName", label: "报名项目" },
        { key: "orderNo", label: "订单编号" },
        { key: "reason", label: "退费原因" },
        { key: "amount", label: "退费金额", align: "right" },
      ];
      const row = EXPENSE_PRINT_ADAPTERS.finance_refund.fallback!(snapshot, totalAmount, fallbackName);
      return buildTable(columns, [row], totalAmount);
    },
  },
  finance_rebate: {
    detailKeys: ["rebateItems", "rebate_items"],
    buildTable: (snapshot, totalAmount, fallbackName) => buildRowsFromDetailKeys(
      snapshot,
      totalAmount,
      EXPENSE_PRINT_ADAPTERS.finance_rebate,
      (row) => {
        const amount = firstNumber(row, ["rebateAmount", "rebate_amount"]);
        return {
          cells: {
            orderNo: firstText(row, ["orderNo", "order_no"], "-"),
            studentName: firstText(row, ["studentName", "student_name", "customerName", "customer_name"], "-"),
            phone: firstText(row, ["phone"], "-"),
            productName: firstText(row, ["productName", "product_name"], "-"),
            channelName: firstText(row, ["channelName", "channel_name"], "-"),
            amount: moneyCell(amount),
          },
          amount,
        };
      },
      [
        { key: "orderNo", label: "订单编号" },
        { key: "studentName", label: "学员/客户" },
        { key: "phone", label: "手机号" },
        { key: "productName", label: "报名项目" },
        { key: "channelName", label: "渠道" },
        { key: "amount", label: "返费金额", align: "right" },
      ],
      fallbackName,
    ),
  },
  finance_appraisal_fee: {
    detailKeys: ["appraisalFeeItems", "appraisal_fee_items"],
    buildTable: (snapshot, totalAmount, fallbackName) => buildRowsFromDetailKeys(
      snapshot,
      totalAmount,
      EXPENSE_PRINT_ADAPTERS.finance_appraisal_fee,
      (row) => {
        const amount = firstNumber(row, ["feeAmount", "fee_amount"]);
        return {
          cells: {
            sourceType: formatAppraisalFeeSource(firstText(row, ["sourceType", "source_type"])),
            orderNo: firstText(row, ["orderNo", "order_no"], "-"),
            studentName: firstText(row, ["studentName", "student_name"], "-"),
            phone: firstText(row, ["phone", "studentPhone", "student_phone"], "-"),
            productName: firstText(row, ["productName", "product_name"], "-"),
            appraisalOrgName: firstText(row, ["appraisalOrgName", "appraisal_org_name"], "-"),
            payoutRoundNo: firstText(row, ["payoutRoundNo", "payout_round_no"], "-"),
            amount: moneyCell(amount),
          },
          amount,
        };
      },
      [
        { key: "sourceType", label: "来源" },
        { key: "orderNo", label: "订单编号" },
        { key: "studentName", label: "学员" },
        { key: "phone", label: "手机号" },
        { key: "productName", label: "报名项目" },
        { key: "appraisalOrgName", label: "鉴定站" },
        { key: "payoutRoundNo", label: "支出次数", align: "center" },
        { key: "amount", label: "鉴定费", align: "right" },
      ],
      fallbackName,
    ),
  },
  finance_supplier_expense: {
    detailKeys: ["supplierExpenseItems", "supplier_expense_items"],
    buildTable: (snapshot, totalAmount, fallbackName) => buildRowsFromDetailKeys(
      snapshot,
      totalAmount,
      EXPENSE_PRINT_ADAPTERS.finance_supplier_expense,
      (row) => {
        const amount = firstNumber(row, ["actualPayableAmount", "actual_payable_amount", "defaultPayableAmount", "default_payable_amount"]);
        return {
          cells: {
            supplierName: firstText(row, ["supplierName", "supplier_name"], firstText(snapshot, ["supplierName", "supplier_name"], "-")),
            orderNo: firstText(row, ["orderNo", "order_no"], "-"),
            studentName: firstText(row, ["studentName", "student_name"], "-"),
            phone: firstText(row, ["phone"], "-"),
            productName: firstText(row, ["productName", "product_name"], "-"),
            payeeAccountText: firstText(row, ["payeeAccountText", "payee_account_text"], "-"),
            amount: moneyCell(amount),
          },
          amount,
        };
      },
      [
        { key: "supplierName", label: "供应商" },
        { key: "orderNo", label: "订单编号" },
        { key: "studentName", label: "学员" },
        { key: "phone", label: "手机号" },
        { key: "productName", label: "报名项目" },
        { key: "payeeAccountText", label: "收款账户" },
        { key: "amount", label: "应付金额", align: "right" },
      ],
      fallbackName,
    ),
  },
  finance_invoice: {
    detailKeys: ["invoiceItems", "invoice_items"],
    buildTable: (snapshot, totalAmount, fallbackName) => buildRowsFromDetailKeys(
      snapshot,
      totalAmount,
      EXPENSE_PRINT_ADAPTERS.finance_invoice,
      (row) => {
        const requestedAmount = firstNumber(row, ["requestedAmount", "requested_amount"]);
        return {
          cells: {
            orderNo: firstText(row, ["orderNo", "order_no"], firstText(row, ["ledgerNo", "ledger_no"], "-")),
            studentInfo: compactJoin([
              firstText(row, ["studentName", "student_name", "customerName", "customer_name"]),
              firstText(row, ["phone"]),
            ], "，"),
            productName: firstText(row, ["productName", "product_name", "channelName", "channel_name"], "-"),
            receivedAmount: moneyCell(firstNumber(row, ["receivedAmount", "received_amount", "ledgerAmount", "ledger_amount"])),
            availableAmount: moneyCell(firstNumber(row, ["availableAmount", "available_amount"])),
            requestedAmount: moneyCell(requestedAmount),
            remark: firstText(row, ["remark"], "-"),
          },
          amount: requestedAmount,
        };
      },
      [
        { key: "orderNo", label: "订单编号" },
        { key: "studentInfo", label: "学员" },
        { key: "productName", label: "报名项目" },
        { key: "receivedAmount", label: "已收/流水金额", align: "right" },
        { key: "availableAmount", label: "可开金额", align: "right" },
        { key: "requestedAmount", label: "申请开票", align: "right" },
        { key: "remark", label: "备注" },
      ],
      fallbackName,
    ),
  },
};

export function getApprovalPrintExpenseTable(
  bizType: string,
  snapshot: Snapshot,
  totalAmount: number,
  fallbackName = "业务明细",
): PrintDetailTable {
  const adapter = EXPENSE_PRINT_ADAPTERS[bizType];
  if (adapter?.buildTable) {
    return adapter.buildTable(snapshot, totalAmount, fallbackName);
  }
  return buildDefaultTable(snapshot, totalAmount, fallbackName);
}
