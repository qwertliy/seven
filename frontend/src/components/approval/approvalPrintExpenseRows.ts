import { formatCurrency } from "@/components/crm/crmShared";

export type PrintExpenseRow = {
  name: string;
  summary: string;
  amount: number;
};

type Snapshot = Record<string, unknown>;

type ExpensePrintAdapter = {
  detailKeys?: string[];
  buildRows?: (snapshot: Snapshot, totalAmount: number) => PrintExpenseRow[];
  fallback?: (snapshot: Snapshot, totalAmount: number) => PrintExpenseRow;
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

const REFUND_METHOD_LABELS: Record<string, string> = {
  FULL: "\u5168\u989d\u9000\u8d39",
  BY_SKU: "\u6309SKU\u9000\u8d39",
  PARTIAL: "\u90e8\u5206\u9000\u8d39",
  LEGACY_MANUAL: "\u8d22\u52a1\u624b\u52a8\u9000\u8d39",
  MANUAL: "\u624b\u52a8\u9000\u8d39",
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

function formatRefundMethod(value: string) {
  return REFUND_METHOD_LABELS[value] || value;
}

function formatMaybeCurrency(value: unknown) {
  const amount = typeof value === "number" ? value : Number(value);
  return Number.isFinite(amount) ? formatCurrency(amount) : String(value || "-");
}

function formatAppraisalFeeSource(value: string) {
  if (value === "ADVANCE_PAYMENT") return "代缴单据";
  if (value === "ORDER_FEE_ITEM") return "订单费用";
  return value || "-";
}

function buildDefaultRows(snapshot: Snapshot, totalAmount: number, detailKeys = DEFAULT_DETAIL_KEYS, fallbackName = "业务明细") {
  const rows = firstObjectArray(snapshot, detailKeys);
  if (rows.length > 0) {
    return rows.map((row) => ({
      name: firstText(
        row,
        [
          "expenseName",
          "expense_name",
          "feeName",
          "fee_name",
          "itemName",
          "item_name",
          "productName",
          "product_name",
          "orderNo",
          "order_no",
          "ledgerNo",
          "ledger_no",
          "category",
          "type",
        ],
        fallbackName,
      ),
      summary: firstText(
        row,
        [
          "summary",
          "description",
          "reason",
          "remark",
          "studentName",
          "student_name",
          "supplierName",
          "supplier_name",
          "payeeAccountText",
          "payee_account_text",
        ],
        "-",
      ),
      amount: firstNumber(row, AMOUNT_KEYS),
    }));
  }
  return [
    {
      name: firstText(
        snapshot,
        ["expenseName", "expense_name", "expenseTypeLabel", "expense_type_label", "categoryLabel", "category_label"],
        fallbackName,
      ),
      summary: firstText(
        snapshot,
        ["expenseReason", "expense_reason", "reimbursementReason", "reimbursement_reason", "applicationReason", "application_reason", "reason", "remark"],
        "-",
      ),
      amount: totalAmount,
    },
  ];
}

function buildRowsFromDetailKeys(
  snapshot: Snapshot,
  totalAmount: number,
  adapter: ExpensePrintAdapter,
  mapper: (row: Snapshot) => PrintExpenseRow,
  fallbackName = "业务明细",
) {
  const rows = firstObjectArray(snapshot, adapter.detailKeys || []);
  if (rows.length > 0) {
    return rows.map(mapper);
  }
  return adapter.fallback ? [adapter.fallback(snapshot, totalAmount)] : buildDefaultRows(snapshot, totalAmount, undefined, fallbackName);
}

const EXPENSE_PRINT_ADAPTERS: Record<string, ExpensePrintAdapter> = {
  finance_refund: {
    fallback: (snapshot, totalAmount) => {
      const refundMethod = firstText(snapshot, ["refundMethod", "refund_method"]);
      const projectName = firstText(snapshot, [
        "productName",
        "product_name",
        "projectName",
        "project_name",
        "enrollProjectName",
        "enroll_project_name",
        "courseName",
        "course_name",
      ]);
      return {
        name: compactJoin([refundMethod ? formatRefundMethod(refundMethod) : "", projectName]) || "\u9000\u8d39",
        summary: firstText(snapshot, ["refundReason", "refund_reason", "reason", "remark"], "-"),
        amount: firstNumber(snapshot, ["refundAmount", "refund_amount", "actualRefundableAmount", "actual_refundable_amount"]) || totalAmount,
      };
    },
  },
  finance_rebate: {
    detailKeys: ["rebateItems", "rebate_items"],
    buildRows: (snapshot, totalAmount) => buildRowsFromDetailKeys(snapshot, totalAmount, EXPENSE_PRINT_ADAPTERS.finance_rebate, (row) => ({
      name: compactJoin([
        "\u8fd4\u8d39",
        firstText(row, ["productName", "product_name"]),
        firstText(row, ["studentName", "student_name", "customerName", "customer_name"]),
      ]),
      summary: compactJoin([
        firstText(row, ["orderNo", "order_no"]),
        firstText(row, ["phone"]),
        firstText(row, ["channelName", "channel_name"]),
      ], "\uff0c"),
      amount: firstNumber(row, ["rebateAmount", "rebate_amount"]) || totalAmount,
    })),
  },
  finance_appraisal_fee: {
    detailKeys: ["appraisalFeeItems", "appraisal_fee_items"],
    buildRows: (snapshot, totalAmount) => buildRowsFromDetailKeys(snapshot, totalAmount, EXPENSE_PRINT_ADAPTERS.finance_appraisal_fee, (row) => ({
      name: compactJoin([
        "\u9274\u5b9a\u8d39",
        formatAppraisalFeeSource(firstText(row, ["sourceType", "source_type"])),
      ]),
      summary: compactJoin([
        firstText(row, ["orderNo", "order_no"]),
        firstText(row, ["studentName", "student_name"]),
        firstText(row, ["phone", "studentPhone", "student_phone"]),
        firstText(row, ["productName", "product_name"]),
        firstText(row, ["appraisalOrgName", "appraisal_org_name"]),
        firstText(row, ["payoutRoundNo", "payout_round_no"]),
      ], "\uff0c"),
      amount: firstNumber(row, ["feeAmount", "fee_amount"]) || totalAmount,
    })),
  },
  finance_supplier_expense: {
    detailKeys: ["supplierExpenseItems", "supplier_expense_items"],
    buildRows: (snapshot, totalAmount) => buildRowsFromDetailKeys(snapshot, totalAmount, EXPENSE_PRINT_ADAPTERS.finance_supplier_expense, (row) => ({
      name: compactJoin([
        firstText(row, ["supplierName", "supplier_name"], firstText(snapshot, ["supplierName", "supplier_name"])),
        firstText(row, ["productName", "product_name"]),
      ]),
      summary: compactJoin([
        firstText(row, ["orderNo", "order_no"]),
        firstText(row, ["studentName", "student_name"]),
        firstText(row, ["phone"]),
        firstText(row, ["payeeAccountText", "payee_account_text"]),
      ], "\uff0c"),
      amount: firstNumber(row, ["actualPayableAmount", "actual_payable_amount", "defaultPayableAmount", "default_payable_amount"]) || totalAmount,
    })),
  },
  finance_invoice: {
    detailKeys: ["invoiceItems", "invoice_items"],
    buildRows: (snapshot, totalAmount) => buildRowsFromDetailKeys(snapshot, totalAmount, EXPENSE_PRINT_ADAPTERS.finance_invoice, (row) => {
      const itemType = firstText(row, ["itemType", "item_type"]);
      const isLedger = itemType === "CHANNEL_LEDGER" || !firstText(row, ["orderNo", "order_no"]);
      return {
        name: isLedger
          ? compactJoin(["\u6d41\u6c34\u5f00\u7968", firstText(row, ["ledgerNo", "ledger_no"]), firstText(row, ["channelName", "channel_name"])])
          : compactJoin(["\u8ba2\u5355\u5f00\u7968", firstText(row, ["orderNo", "order_no"]), firstText(row, ["productName", "product_name"])]),
        summary: isLedger
          ? compactJoin([
              firstText(row, ["counterpartyName", "counterparty_name"]),
              "\u6d41\u6c34\u91d1\u989d\uff1a" + formatMaybeCurrency(row.ledgerAmount ?? row.ledger_amount),
            ], "\uff0c")
          : compactJoin([
              firstText(row, ["studentName", "student_name", "customerName", "customer_name"]),
              firstText(row, ["phone"]),
              "\u5df2\u6536\uff1a" + formatMaybeCurrency(row.receivedAmount ?? row.received_amount),
              firstText(row, ["remark"]),
            ], "\uff0c"),
        amount: firstNumber(row, ["requestedAmount", "requested_amount"]) || totalAmount,
      };
    }),
  },
};

export function getApprovalPrintExpenseRows(
  bizType: string,
  snapshot: Snapshot,
  totalAmount: number,
  fallbackName = "业务明细",
): PrintExpenseRow[] {
  const adapter = EXPENSE_PRINT_ADAPTERS[bizType];
  if (adapter?.buildRows) {
    return adapter.buildRows(snapshot, totalAmount);
  }
  if (adapter?.fallback) {
    return [adapter.fallback(snapshot, totalAmount)];
  }
  return buildDefaultRows(snapshot, totalAmount, undefined, fallbackName);
}
