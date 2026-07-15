import type { ApprovalInstanceItem } from "@/api/approval";
import { formatCurrency } from "@/components/crm/crmShared";
import { formatDateTime } from "@/utils/date";

type ApprovalSnapshotDisplayItem = {
  key: string;
  label: string;
  value: string;
};

const QUICK_VIEW_FIELD_KEYS_BY_BIZ_TYPE: Record<string, string[]> = {
  crm_contract: [
    "contractNo",
    "contractName",
    "enterpriseName",
    "amount",
    "signDate",
    "applicantName",
  ],
  crm_c_contract: [
    "contractNo",
    "contractName",
    "orderNo",
    "customerName",
    "productName",
    "amount",
  ],
  system_order_channel: [
    "requestNo",
    "requestTypeLabel",
    "channelCode",
    "channelName",
    "channelTypeLabel",
    "priceCount",
    "productPrices",
  ],
  finance_refund: [
    "applicationNo",
    "orderNo",
    "refundSubjectName",
    "studentName",
    "refundMethod",
    "refundAmount",
    "originalInvoiceNo",
    "attachmentFiles",
    "rebateApplicationNo",
    "rebateAmount",
    "rebateApprovalStatus",
    "rebatePaymentStatus",
    "rebatePayeeName",
    "unableRecoverRebate",
    "unableRecoverRebateFiles",
    "rebateRecoveryReceivableNo",
    "rebateRecoveryReceivableAmount",
    "rebateRecoveryReceivableStatus",
    "supplierName",
    "supplierReceivableAmount",
    "supplierReceivableStatus",
    "refundSourceType",
    "convertToRefundStudent",
  ],
  finance_rebate: [
    "applicationNo",
    "sourceNo",
    "payeeName",
    "rebateType",
    "rebateReason",
    "rebateAmount",
    "baseAmount",
    "rebateRate",
    "orderCount",
    "periodMonth",
    "financeProcessedAt",
    "financeProcessorName",
    "financeRemark",
    "rebateItems",
  ],
  finance_supplier_expense: [
    "applicationNo",
    "supplierName",
    "supplierGroups",
    "orderCount",
    "totalAmount",
    "supplierExpenseItems",
  ],
  finance_appraisal_fee: [
    "applicationNo",
    "businessSubjectName",
    "appraisalOrgName",
    "totalAmount",
    "itemCount",
    "siteSummaries",
    "applyReason",
    "appraisalFeeItems",
  ],
  finance_invoice: [
    "requestNo",
    "sourceNo",
    "sourceType",
    "applicationMode",
    "batchInvoiceMode",
    "invoiceSubjectName",
    "invoiceTitle",
    "titleType",
    "taxNo",
    "personIdNo",
    "invoiceTypeLabel",
    "receivedAmount",
    "issuedAmount",
    "approvingAmount",
    "availableAmount",
    "requestedAmount",
    "advanceInvoice",
    "advanceAmount",
    "advanceReason",
    "remark",
    "invoiceItems",
  ],
  crm_c_free_service: [
    "sourceTypeLabel",
    "approvalTypeLabel",
    "orderCount",
    "totalAmount",
    "orderNo",
    "studentName",
    "phone",
    "idCardNo",
    "productName",
    "dealPayMethod",
    "applicationReason",
  ],
  crm_c_order_low_price: [
    "sourceTypeLabel",
    "approvalTypeLabel",
    "orderCount",
    "totalAmount",
    "orderNo",
    "studentName",
    "phone",
    "idCardNo",
    "productName",
    "amount",
    "approvalBasePrice",
    "productBasePrice",
    "productSalePrice",
    "channelBasePrice",
    "dealPayMethod",
    "channelName",
    "channelCode",
    "channelTypeLabel",
    "applicantName",
  ],
  crm_c_service_first: [
    "sourceTypeLabel",
    "approvalTypeLabel",
    "orderCount",
    "totalAmount",
    "orderNo",
    "studentName",
    "phone",
    "idCardNo",
    "productName",
    "amount",
    "dealPayMethod",
    "channelName",
    "serviceFirstReason",
    "serviceFirstAttachmentFiles",
  ],
  crm_c_order_fund_ledger: [
    "orderNo",
    "studentName",
    "phone",
    "idCardNo",
    "productName",
    "amount",
    "dealPayMethod",
    "channelName",
    "channelCode",
    "channelTypeLabel",
    "ledgerNo",
    "ledgerAmount",
    "ledgerUnsettledAmount",
    "ledgerCounterpartyName",
    "ledgerAccountName",
    "ledgerAccountNoMasked",
    "ledgerTransactionNo",
    "receiptAccountName",
    "applicantName",
  ],
  crm_c_order_product_change: [
    "applicationNo",
    "orderNo",
    "studentName",
    "phone",
    "idCardNo",
    "sourceProductName",
    "targetProductName",
    "sourceTotalAmount",
    "targetTotalAmount",
    "totalDiffAmount",
    "extraPaymentBeforeDiscount",
    "discountAmount",
    "discountReason",
    "extraPaymentAmount",
    "refundAmount",
    "actualRefundableAmount",
    "blockedRefundAmount",
    "revenueDiffAmount",
    "commissionDiffAmount",
    "performanceBaseAmount",
    "specialApprovalRequired",
    "riskMessages",
    "internalReferrerName",
    "sourceOwnerName",
    "targetOwnerName",
    "appliedModeLabel",
    "changeReason",
  ],
  crm_c_order_student_replacement: [
    "applicationNo",
    "orderNo",
    "sourceStudentName",
    "sourcePhone",
    "targetStudentName",
    "targetPhone",
    "targetIdCardNo",
    "productName",
    "channelName",
    "replacementReason",
    "applicantName",
  ],
  education_student_basic_change: [
    "applicationNo",
    "applicationTypeLabel",
    "studentName",
    "phone",
    "idCardNo",
    "changeReason",
    "applicantName",
  ],
  education_student_replacement: [
    "applicationNo",
    "applicationTypeLabel",
    "studentName",
    "phone",
    "idCardNo",
    "changeReason",
    "applicantName",
  ],
};

const COMMON_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  applicationNo: "申请单号",
  application_no: "申请单号",
  requestNo: "申请单号",
  request_no: "申请单号",
  orderNo: "订单编号",
  order_no: "订单编号",
  contractNo: "合同编号",
  contract_no: "合同编号",
  studentName: "学员姓名",
  student_name: "学员姓名",
  studentNo: "学员编号",
  student_no: "学员编号",
  studentId: "学员ID",
  student_id: "学员ID",
  applicationType: "申请类型编码",
  applicationTypeLabel: "申请类型",
  changeSummary: "变更摘要",
  diffItems: "变更明细",
  beforeSnapshot: "变更前信息",
  afterSnapshot: "变更后信息",
  fieldName: "字段",
  oldValue: "变更前",
  newValue: "变更后",
  customerName: "客户姓名",
  customer_name: "客户姓名",
  phone: "手机号",
  idCardNo: "身份证号",
  id_card_no: "身份证号",
  productName: "产品名称",
  product_name: "产品名称",
  amount: "金额",
  dealPayMethod: "支付方式",
  deal_pay_method: "支付方式",
  channelName: "渠道名称",
  channel_name: "渠道名称",
  channelCode: "渠道编码",
  channel_code: "渠道编码",
  channelType: "渠道类型编码",
  channel_type: "渠道类型编码",
  channelTypeLabel: "渠道类型",
  channel_type_label: "渠道类型",
  applicantName: "提交人",
  applicant_name: "提交人",
  ownerName: "负责人",
  owner_name: "负责人",
  remark: "备注",
  applicationReason: "申请原因",
  application_reason: "申请原因",
  sourceProductName: "原产品",
  targetProductName: "目标产品",
  sourceTotalAmount: "原费用合计",
  targetTotalAmount: "目标费用合计",
  dealPrice: "成交价格",
  totalDiffAmount: "总差价",
  extraPaymentBeforeDiscount: "优惠前需补款金额",
  discountAmount: "优惠抵扣金额",
  discountReason: "优惠抵扣原因",
  extraPaymentAmount: "补款金额",
  actualRefundableAmount: "实际可退金额",
  blockedRefundAmount: "不可退金额",
  revenueDiffAmount: "计收入差额",
  commissionDiffAmount: "计业绩差额",
  performanceBaseAmount: "业绩基数",
  specialApprovalRequired: "是否特殊审批",
  riskMessages: "风险提示",
  riskSnapshot: "风险快照",
  internalReferrerName: "内部推荐员工",
  changeReason: "变更原因",
  feeDiffItems: "费用差额明细",
  serviceFirstReason: "申请原因",
  service_first_reason: "申请原因",
  serviceFirstAttachmentFiles: "申请附件",
  service_first_attachment_files: "申请附件",
  ledgerNo: "流水号",
  ledger_no: "流水号",
  ledgerAmount: "流水金额",
  ledger_amount: "流水金额",
  ledgerUnsettledAmount: "流水剩余金额",
  ledger_unsettled_amount: "流水剩余金额",
  ledgerCounterpartyName: "流水交易对方",
  ledger_counterparty_name: "流水交易对方",
  ledgerAccountName: "流水到账账户",
  ledger_account_name: "流水到账账户",
  ledgerAccountNoMasked: "流水到账账号",
  ledger_account_no_masked: "流水到账账号",
  ledgerTransactionNo: "银行交易流水号",
  ledger_transaction_no: "银行交易流水号",
  receiptAccountName: "订单到账账户",
  receipt_account_name: "订单到账账户",
  supplierName: "供应商",
  supplier_name: "供应商",
  payeeAccount: "收款账户",
  payee_account: "收款账户",
  supplierGroups: "供应商收款账户",
  supplier_groups: "供应商收款账户",
  autoSubmit: "提交方式",
  auto_submit: "提交方式",
  submitSource: "提交来源",
  submit_source: "提交来源",
  latestAction: "最近动作",
  latest_action: "最近动作",
  totalAmount: "总金额",
  total_amount: "总金额",
  supplierExpenseItems: "供应商支出明细",
  supplier_expense_items: "供应商支出明细",
};

const CONTRACT_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  contractNo: "合同编号",
  contract_no: "合同编号",
  contractName: "合同名称",
  contract_name: "合同名称",
  contractType: "合同类型",
  contract_type: "合同类型",
  subjectType: "签约对象类型",
  subject_type: "签约对象类型",
  entityType: "签约实体类型",
  entity_type: "签约实体类型",
  entityName: "签约实体",
  entity_name: "签约实体",
  enterpriseName: "客户企业",
  enterprise_name: "客户企业",
  projectName: "关联合同项目",
  project_name: "关联合同项目",
  amount: "合同金额",
  currency: "币种",
  signMethod: "签约方式",
  sign_method: "签约方式",
  signDate: "签订日期",
  sign_date: "签订日期",
  startDate: "开始日期",
  start_date: "开始日期",
  endDate: "结束日期",
  end_date: "结束日期",
  validityYears: "合同有效时间（年）",
  validity_years: "合同有效时间（年）",
  ownerName: "负责人",
  owner_name: "负责人",
  attachmentCount: "附件数量",
  attachment_count: "附件数量",
  attachments: "合同文件",
  products: "签约产品",
};

const C_CONTRACT_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  contractNo: "合同编号",
  contract_no: "合同编号",
  contractName: "合同名称",
  contract_name: "合同名称",
  orderNo: "订单编号",
  order_no: "订单编号",
  customerName: "客户姓名",
  customer_name: "客户姓名",
  phone: "手机号",
  productName: "产品名称",
  product_name: "产品名称",
  amount: "合同金额",
  standardAmount: "标准金额",
  standard_amount: "标准金额",
  hasSpecialTerms: "是否有特殊条款",
  has_special_terms: "是否有特殊条款",
  specialTerms: "特殊条款",
  special_terms: "特殊条款",
  signMethod: "签约方式",
  sign_method: "签约方式",
};

const C_FREE_SERVICE_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  sourceType: "来源类型",
  sourceTypeLabel: "来源类型",
  source_type_label: "来源类型",
  approvalType: "审批类型编码",
  approvalTypeLabel: "审批类型",
  approval_type_label: "审批类型",
  orderCount: "订单数量",
  order_count: "订单数量",
  orderIds: "订单ID",
  order_ids: "订单ID",
  orderNos: "订单编号",
  order_nos: "订单编号",
  totalAmount: "合计金额",
  total_amount: "合计金额",
  trainingFeeAmount: "培训费",
  training_fee_amount: "培训费",
  appraisalFeeAmount: "鉴定费",
  appraisal_fee_amount: "鉴定费",
  orderItems: "订单列表",
  order_items: "订单列表",
  orderId: "订单ID",
  order_id: "订单ID",
  orderNo: "订单编号",
  order_no: "订单编号",
  studentName: "学员姓名",
  student_name: "学员姓名",
  phone: "手机号",
  idCardNo: "身份证号",
  id_card_no: "身份证号",
  sex: "性别",
  studentRegionType: "所在地区",
  student_region_type: "所在地区",
  isEmployed: "是否在职",
  is_employed: "是否在职",
  productName: "报名项目",
  product_name: "报名项目",
  amount: "成交金额",
  dealPayMethod: "支付方式",
  deal_pay_method: "支付方式",
  channelName: "成交渠道",
  channel_name: "成交渠道",
  applicationReason: "申请原因",
  application_reason: "申请原因",
  ownerName: "负责人",
  owner_name: "负责人",
  applicantName: "提交人",
  applicant_name: "提交人",
};

const C_ORDER_LOW_PRICE_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  ...C_FREE_SERVICE_SNAPSHOT_FIELD_LABELS,
  amount: "成交金额",
  approvalBasePrice: "审批底价",
  approval_base_price: "审批底价",
  productBasePrice: "产品底价",
  product_base_price: "产品底价",
  productSalePrice: "产品原价",
  product_sale_price: "产品原价",
  channelBasePrice: "渠道底价",
  channel_base_price: "渠道底价",
  channelCode: "渠道编码",
  channel_code: "渠道编码",
  channelTypeLabel: "渠道类型",
  channel_type_label: "渠道类型",
};

const C_SERVICE_FIRST_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  ...C_FREE_SERVICE_SNAPSHOT_FIELD_LABELS,
  amount: "成交金额",
  serviceFirstReason: "申请原因",
  service_first_reason: "申请原因",
  serviceFirstAttachmentFiles: "申请附件",
  service_first_attachment_files: "申请附件",
};

const C_ORDER_FUND_LEDGER_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  ...C_SERVICE_FIRST_SNAPSHOT_FIELD_LABELS,
  amount: "成交金额",
  channelCode: "渠道编码",
  channel_code: "渠道编码",
  channelTypeLabel: "渠道类型",
  channel_type_label: "渠道类型",
  ledgerNo: "流水号",
  ledger_no: "流水号",
  ledgerAmount: "流水金额",
  ledger_amount: "流水金额",
  ledgerUnsettledAmount: "流水剩余金额",
  ledger_unsettled_amount: "流水剩余金额",
  ledgerCounterpartyName: "流水交易对方",
  ledger_counterparty_name: "流水交易对方",
  ledgerAccountName: "流水到账账户",
  ledger_account_name: "流水到账账户",
  ledgerAccountNoMasked: "流水到账账号",
  ledger_account_no_masked: "流水到账账号",
  ledgerTransactionNo: "银行交易流水号",
  ledger_transaction_no: "银行交易流水号",
  receiptAccountName: "订单到账账户",
  receipt_account_name: "订单到账账户",
};

const C_ORDER_PRODUCT_CHANGE_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  applicationNo: "申请单号",
  orderNo: "订单编号",
  studentId: "学员ID",
  studentNo: "学员编号",
  studentName: "学员姓名",
  phone: "手机号",
  idCardNo: "身份证号",
  sourceProductName: "原产品",
  targetProductName: "目标产品",
  sourceTotalAmount: "原费用合计",
  targetTotalAmount: "目标费用合计",
  dealPrice: "成交价格",
  totalDiffAmount: "总差价",
  extraPaymentBeforeDiscount: "优惠前需补款金额",
  discountAmount: "优惠抵扣金额",
  discountReason: "优惠抵扣原因",
  extraPaymentAmount: "补款金额",
  refundAmount: "需退款金额",
  actualRefundableAmount: "实际可退金额",
  blockedRefundAmount: "不可退金额",
  revenueDiffAmount: "计收入差额",
  commissionDiffAmount: "计业绩差额",
  performanceBaseAmount: "业绩基数",
  specialApprovalRequired: "是否特殊审批",
  riskMessages: "风险提示",
  riskSnapshot: "风险快照",
  internalReferrerName: "内部推荐员工",
  sourceOwnerName: "原订单所属人",
  targetOwnerName: "新订单所属人",
  appliedModeLabel: "生效方式",
  changeReason: "变更原因",
  feeDiffItems: "费用差额明细",
  applicantName: "提交人",
};

const C_ORDER_STUDENT_REPLACEMENT_SNAPSHOT_FIELD_LABELS: Record<
  string,
  string
> = {
  applicationNo: "申请单号",
  orderNo: "原订单编号",
  sourceStudentName: "原学员姓名",
  sourcePhone: "原学员手机号",
  targetStudentName: "新学员姓名",
  targetPhone: "新学员手机号",
  targetIdCardNo: "新学员身份证号",
  productName: "产品名称",
  channelName: "渠道名称",
  replacementReason: "换人原因",
  applicantName: "提交人",
};

const STUDENT_CHANGE_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  applicationNo: "申请单号",
  applicationType: "申请类型编码",
  applicationTypeLabel: "申请类型",
  studentId: "学员ID",
  studentNo: "学员编号",
  studentName: "学员姓名",
  phone: "联系电话",
  idCardNo: "身份证号",
  changeReason: "申请原因",
  changeSummary: "变更摘要",
  diffItems: "变更明细",
  beforeSnapshot: "变更前信息",
  afterSnapshot: "变更后信息",
  applicantName: "提交人",
};

const FINANCE_REFUND_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  applicationNo: "退费申请单号",
  application_no: "退费申请单号",
  orderNo: "订单编号",
  order_no: "订单编号",
  refundSubjectName: "退费主体",
  refund_subject_name: "退费主体",
  studentName: "学员姓名",
  student_name: "学员姓名",
  customerName: "客户姓名",
  customer_name: "客户姓名",
  phone: "手机号",
  productName: "报名项目",
  product_name: "报名项目",
  paidAmount: "已收金额",
  paid_amount: "已收金额",
  refundableAmount: "可退金额",
  refundable_amount: "可退金额",
  refundAmount: "退费金额",
  refund_amount: "退费金额",
  refundMethod: "退费方式",
  refund_method: "退费方式",
  refundSkuItems: "退费SKU",
  refund_sku_items: "退费SKU",
  refundReason: "退费原因",
  refund_reason: "退费原因",
  originalInvoiceNo: "原始发票号码",
  original_invoice_no: "原始发票号码",
  attachmentFiles: "退款附件",
  attachment_files: "退款附件",
  unableRecoverRebate: "是否无法追回返费",
  unable_recover_rebate: "是否无法追回返费",
  unableRecoverRebateFiles: "特殊说明文件",
  unable_recover_rebate_files: "特殊说明文件",
  refundRebateApplicationNo: "返费申请单号",
  refund_rebate_application_no: "返费申请单号",
  rebateApprovalStatus: "返费审批状态",
  rebate_approval_status: "返费审批状态",
  rebatePaymentStatus: "返费付款状态",
  rebate_payment_status: "返费付款状态",
  rebatePayeeName: "返费收款对象",
  rebate_payee_name: "返费收款对象",
  rebateRecoveryReceivableNo: "追回应收单号",
  rebate_recovery_receivable_no: "追回应收单号",
  rebateRecoveryReceivableAmount: "追回应收金额",
  rebate_recovery_receivable_amount: "追回应收金额",
  rebateRecoveryReceivableStatus: "追回应收状态",
  rebate_recovery_receivable_status: "追回应收状态",
  rebateApplicationNo: "返费申请单号",
  rebate_application_no: "返费申请单号",
  rebateReason: "返费原因",
  rebate_reason: "返费原因",
  payeeName: "收款对象",
  payee_name: "收款对象",
  payeeType: "收款对象类型",
  payee_type: "收款对象类型",
  rebateType: "返费类型",
  rebate_type: "返费类型",
  rebateAmount: "返费金额",
  rebate_amount: "返费金额",
  baseAmount: "返费基数",
  base_amount: "返费基数",
  rebateRate: "返费比例",
  rebate_rate: "返费比例",
  orderCount: "订单数量",
  order_count: "订单数量",
  periodMonth: "申请月份",
  period_month: "申请月份",
  rebateItems: "返费明细",
  rebate_items: "返费明细",
  invoiceFiles: "发票凭证",
  invoice_files: "发票凭证",
  invoiceCount: "发票数量",
  invoice_count: "发票数量",
  transferScreenshotFiles: "转账截图",
  transfer_screenshot_files: "转账截图",
  financeProcessedAt: "财务处理时间",
  finance_processed_at: "财务处理时间",
  financeProcessorName: "财务处理人",
  finance_processor_name: "财务处理人",
  financeRemark: "财务处理备注",
  finance_remark: "财务处理备注",
  convertToRefundStudent: "转为退费学员",
  convert_to_refund_student: "转为退费学员",
  refundSourceType: "退费处理方式",
  refund_source_type: "退费处理方式",
  refundBizType: "退费类型",
  refund_biz_type: "退费类型",
  supplierName: "供应商",
  supplier_name: "供应商",
  supplierProductName: "供应产品",
  supplier_product_name: "供应产品",
  supplierReceivableType: "供应商应收类型",
  supplier_receivable_type: "供应商应收类型",
  supplierReceivableAmount: "供应商应收金额",
  supplier_receivable_amount: "供应商应收金额",
  supplierReceivableStatus: "供应商应收状态",
  supplier_receivable_status: "供应商应收状态",
  applicantName: "提交人",
  applicant_name: "提交人",
};

const FINANCE_SUPPLIER_EXPENSE_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  applicationNo: "申请单号",
  application_no: "申请单号",
  supplierName: "供应商",
  supplier_name: "供应商",
  payeeAccount: "收款账户",
  payee_account: "收款账户",
  supplierGroups: "供应商收款账户",
  supplier_groups: "供应商收款账户",
  orderCount: "订单数量",
  order_count: "订单数量",
  totalAmount: "申请总金额",
  total_amount: "申请总金额",
  supplierExpenseItems: "供应商支出明细",
  supplier_expense_items: "供应商支出明细",
  defaultPayableAmount: "供应价格",
  default_payable_amount: "供应价格",
  actualPayableAmount: "申请金额",
  actual_payable_amount: "申请金额",
};

const SYSTEM_ORDER_CHANNEL_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  requestNo: "申请单号",
  request_no: "申请单号",
  requestType: "申请类型编码",
  request_type: "申请类型编码",
  requestTypeLabel: "申请类型",
  request_type_label: "申请类型",
  channelCode: "渠道编码",
  channel_code: "渠道编码",
  channelName: "渠道名称",
  channel_name: "渠道名称",
  channelType: "渠道类型编码",
  channel_type: "渠道类型编码",
  channelTypeLabel: "渠道类型",
  channel_type_label: "渠道类型",
  channelStatus: "渠道状态编码",
  channel_status: "渠道状态编码",
  channelStatusLabel: "渠道状态",
  channel_status_label: "渠道状态",
  priceCount: "底价数量",
  price_count: "底价数量",
  productPrices: "底价明细",
  product_prices: "底价明细",
  productId: "产品ID",
  productCode: "产品编码",
  productName: "产品名称",
  productNameSnapshot: "产品名称",
  productPrice: "产品价格",
  basePrice: "底价",
  rebateAmount: "返费金额",
  sort: "序号",
};

const FINANCE_APPRAISAL_FEE_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  applicationNo: "申请单号",
  application_no: "申请单号",
  appraisalOrgName: "鉴定站名称",
  appraisal_org_name: "鉴定站名称",
  businessSubjectName: "支出主体",
  business_subject_name: "支出主体",
  totalAmount: "鉴定费总额",
  total_amount: "鉴定费总额",
  itemCount: "学员人数",
  item_count: "学员人数",
  applyReason: "申请原因",
  apply_reason: "申请原因",
  appraisalFeeItems: "鉴定费明细",
  appraisal_fee_items: "鉴定费明细",
  siteSummaries: "考试站点汇总",
  site_summaries: "考试站点汇总",
  examSite: "考试站点",
  exam_site: "考试站点",
  orderNo: "订单编号",
  order_no: "订单编号",
  studentName: "学员姓名",
  student_name: "学员姓名",
  phone: "手机号",
  certificateName: "报考证书",
  certificate_name: "报考证书",
  feeAmount: "鉴定费金额",
  fee_amount: "鉴定费金额",
  payoutRoundNo: "支出次数",
  payout_round_no: "支出次数",
};

const FINANCE_INVOICE_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  requestNo: "开票审批单号",
  request_no: "开票审批单号",
  sourceNo: "来源对象",
  source_no: "来源对象",
  sourceType: "来源类型",
  source_type: "来源类型",
  applicationMode: "申请模式",
  application_mode: "申请模式",
  batchInvoiceMode: "批量开票模式",
  batch_invoice_mode: "批量开票模式",
  invoiceSubjectName: "开票主体",
  invoice_subject_name: "开票主体",
  invoiceTitle: "发票抬头",
  invoice_title: "发票抬头",
  titleType: "抬头类型",
  title_type: "抬头类型",
  taxNo: "税号",
  tax_no: "税号",
  personIdNo: "身份证号",
  person_id_no: "身份证号",
  invoiceType: "发票类型编码",
  invoice_type: "发票类型编码",
  invoiceTypeLabel: "发票类型",
  invoice_type_label: "发票类型",
  receivedAmount: "已收金额",
  received_amount: "已收金额",
  issuedAmount: "已开票金额",
  issued_amount: "已开票金额",
  approvingAmount: "审批中金额",
  approving_amount: "审批中金额",
  availableAmount: "可开票金额",
  available_amount: "可开票金额",
  requestedAmount: "本次开票金额",
  requested_amount: "本次开票金额",
  advanceInvoice: "是否提前开票",
  advance_invoice: "是否提前开票",
  advanceAmount: "提前开票金额",
  advance_amount: "提前开票金额",
  advanceReason: "提前开票原因",
  advance_reason: "提前开票原因",
  remark: "发票备注",
  invoiceItems: "开票明细",
  invoice_items: "开票明细",
};

const SNAPSHOT_LABEL_MAP_BY_BIZ_TYPE: Record<string, Record<string, string>> = {
  crm_contract: CONTRACT_SNAPSHOT_FIELD_LABELS,
  crm_c_contract: C_CONTRACT_SNAPSHOT_FIELD_LABELS,
  crm_c_order_low_price: C_ORDER_LOW_PRICE_SNAPSHOT_FIELD_LABELS,
  crm_c_free_service: C_FREE_SERVICE_SNAPSHOT_FIELD_LABELS,
  crm_c_service_first: C_SERVICE_FIRST_SNAPSHOT_FIELD_LABELS,
  crm_c_order_fund_ledger: C_ORDER_FUND_LEDGER_SNAPSHOT_FIELD_LABELS,
  crm_c_order_product_change: C_ORDER_PRODUCT_CHANGE_SNAPSHOT_FIELD_LABELS,
  crm_c_order_student_replacement:
    C_ORDER_STUDENT_REPLACEMENT_SNAPSHOT_FIELD_LABELS,
  education_student_basic_change: STUDENT_CHANGE_SNAPSHOT_FIELD_LABELS,
  education_student_replacement: STUDENT_CHANGE_SNAPSHOT_FIELD_LABELS,
  finance_refund: FINANCE_REFUND_SNAPSHOT_FIELD_LABELS,
  finance_rebate: FINANCE_REFUND_SNAPSHOT_FIELD_LABELS,
  finance_supplier_expense: FINANCE_SUPPLIER_EXPENSE_SNAPSHOT_FIELD_LABELS,
  finance_appraisal_fee: FINANCE_APPRAISAL_FEE_SNAPSHOT_FIELD_LABELS,
  finance_invoice: FINANCE_INVOICE_SNAPSHOT_FIELD_LABELS,
  system_order_channel: SYSTEM_ORDER_CHANNEL_SNAPSHOT_FIELD_LABELS,
};

const DATE_FIELD_KEYS = new Set([
  "signDate",
  "sign_date",
  "startDate",
  "start_date",
  "endDate",
  "end_date",
  "submittedAt",
  "submitted_at",
  "finishedAt",
  "finished_at",
]);
const CURRENCY_FIELD_KEYS = new Set([
  "amount",
  "standardAmount",
  "standard_amount",
  "paidAmount",
  "paid_amount",
  "refundableAmount",
  "refundable_amount",
  "refundAmount",
  "refund_amount",
  "totalDiffAmount",
  "extraPaymentBeforeDiscount",
  "discountAmount",
  "extraPaymentAmount",
  "actualRefundableAmount",
  "blockedRefundAmount",
  "revenueDiffAmount",
  "commissionDiffAmount",
  "performanceBaseAmount",
  "supplierReceivableAmount",
  "supplier_receivable_amount",
  "productPrice",
  "product_price",
  "contractPrice",
  "contract_price",
  "channelBasePrice",
  "channel_base_price",
  "basePrice",
  "base_price",
  "rebateAmount",
  "rebate_amount",
  "totalAmount",
  "total_amount",
  "defaultPayableAmount",
  "default_payable_amount",
  "actualPayableAmount",
  "actual_payable_amount",
  "ledgerAmount",
  "ledger_amount",
  "ledgerUnsettledAmount",
  "ledger_unsettled_amount",
  "receivedAmount",
  "received_amount",
  "issuedAmount",
  "issued_amount",
  "approvingAmount",
  "approving_amount",
  "availableAmount",
  "available_amount",
  "requestedAmount",
  "requested_amount",
  "advanceAmount",
  "advance_amount",
]);
const COUNT_FIELD_KEYS = new Set(["attachmentCount", "attachment_count"]);
const FIELD_VALUE_LABELS: Record<string, Record<string, string>> = {
  signMethod: {
    E_SIGN: "电子签",
    PAPER: "纸质签署",
    OFFLINE: "线下签署",
    ONLINE: "线上签署",
  },
  sign_method: {
    E_SIGN: "电子签",
    PAPER: "纸质签署",
    OFFLINE: "线下签署",
    ONLINE: "线上签署",
  },
  refundMethod: {
    FULL: "全额退费",
    BY_SKU: "按SKU退费",
    PARTIAL: "部分退费",
    LEGACY_MANUAL: "财务手动退费",
    MANUAL: "手动退费",
  },
  refund_method: {
    FULL: "全额退费",
    BY_SKU: "按SKU退费",
    PARTIAL: "部分退费",
    LEGACY_MANUAL: "财务手动退费",
    MANUAL: "手动退费",
  },
  rebateRate: {
    "0.1": "10%",
  },
  rebate_rate: {
    "0.1": "10%",
  },
  autoSubmit: {
    AUTO_SUBMIT: "自动提交审批",
    auto_submit: "自动提交审批",
    AUTO: "自动提交",
    MANUAL: "手动提交",
  },
  auto_submit: {
    AUTO_SUBMIT: "自动提交审批",
    auto_submit: "自动提交审批",
    AUTO: "自动提交",
    MANUAL: "手动提交",
  },
  submitSource: {
    AUTO: "自动提交",
    MANUAL: "手动提交",
    AUTO_SUBMIT: "自动提交审批",
    auto_submit: "自动提交审批",
  },
  submit_source: {
    AUTO: "自动提交",
    MANUAL: "手动提交",
    AUTO_SUBMIT: "自动提交审批",
    auto_submit: "自动提交审批",
  },
  latestAction: {
    AUTO_SUBMIT: "自动提交审批",
    auto_submit: "自动提交审批",
    SUBMIT: "提交审批",
  },
  latest_action: {
    AUTO_SUBMIT: "自动提交审批",
    auto_submit: "自动提交审批",
    SUBMIT: "提交审批",
  },
  refundSourceType: {
    NEW_SYSTEM_PAYMENT: "系统原路退费",
    LEGACY_SYNC: "财务手动退费",
  },
  refund_source_type: {
    NEW_SYSTEM_PAYMENT: "系统原路退费",
    LEGACY_SYNC: "财务手动退费",
  },
  refundBizType: {
    NORMAL: "订单退费",
    C_ORDER: "订单退费",
    B_CONTRACT: "B端合同退费",
    PRODUCT_CHANGE: "变更产品退差额",
    LOW_PRICE_REJECTED: "低价审批驳回退款",
    SUPPLIER_REBATE: "供应商退款",
    OTHER: "其他退费",
  },
  refund_biz_type: {
    NORMAL: "订单退费",
    C_ORDER: "订单退费",
    B_CONTRACT: "B端合同退费",
    PRODUCT_CHANGE: "变更产品退差额",
    LOW_PRICE_REJECTED: "低价审批驳回退款",
    SUPPLIER_REBATE: "供应商退款",
    OTHER: "其他退费",
  },
  requestType: {
    CREATE_CHANNEL: "新增渠道",
    ADD_PRICES: "新增底价",
    UPDATE_PRICES: "底价变更",
  },
  request_type: {
    CREATE_CHANNEL: "新增渠道",
    ADD_PRICES: "新增底价",
    UPDATE_PRICES: "底价变更",
  },
  channelType: {
    PRIVATE_ENTERPRISE: "私企",
    STATE_OWNED_ENTERPRISE: "国企",
    SOCIAL_ORGANIZATION: "社会组织",
    INDIVIDUAL: "个人",
    B_CONTRACT: "B端合同",
    SPECIAL: "特殊渠道",
  },
  channel_type: {
    PRIVATE_ENTERPRISE: "私企",
    STATE_OWNED_ENTERPRISE: "国企",
    SOCIAL_ORGANIZATION: "社会组织",
    INDIVIDUAL: "个人",
    B_CONTRACT: "B端合同",
    SPECIAL: "特殊渠道",
  },
  channelStatus: {
    ACTIVE: "启用",
    DISABLED: "停用",
  },
  channel_status: {
    ACTIVE: "启用",
    DISABLED: "停用",
  },
  dealPayMethod: {
    ONLINE: "在线支付",
    SCAN_PAY: "扫码支付",
    BANK_TRANSFER: "对公转账",
    FREE_SERVICE: "免费服务",
  },
  deal_pay_method: {
    ONLINE: "在线支付",
    SCAN_PAY: "扫码支付",
    BANK_TRANSFER: "对公转账",
    FREE_SERVICE: "免费服务",
  },
  payeeType: {
    CHANNEL: "渠道",
    PERSONAL: "个人",
    COMPANY: "企业",
  },
  payee_type: {
    CHANNEL: "渠道",
    PERSONAL: "个人",
    COMPANY: "企业",
  },
  applicationMode: {
    SINGLE: "单订单开票",
    BATCH: "批量开票",
    UNIFIED: "统一开票",
  },
  application_mode: {
    SINGLE: "单订单开票",
    BATCH: "批量开票",
    UNIFIED: "统一开票",
  },
  batchInvoiceMode: {
    INDEPENDENT: "独立开票",
    UNIFIED: "统一开票",
  },
  batch_invoice_mode: {
    INDEPENDENT: "独立开票",
    UNIFIED: "统一开票",
  },
  sourceType: {
    C_ORDER: "成交订单",
    C_ORDER_BATCH: "成交订单批量",
    IMPORT_BATCH: "导入批量审批",
    CONTRACT_UNIFIED: "合同统一开票",
    CHANNEL_UNIFIED: "渠道统一开票",
  },
  source_type: {
    C_ORDER: "成交订单",
    C_ORDER_BATCH: "成交订单批量",
    IMPORT_BATCH: "导入批量审批",
    CONTRACT_UNIFIED: "合同统一开票",
    CHANNEL_UNIFIED: "渠道统一开票",
  },
  titleType: {
    PERSONAL: "个人",
    ENTERPRISE: "企业",
  },
  title_type: {
    PERSONAL: "个人",
    ENTERPRISE: "企业",
  },
  subjectType: {
    ENTERPRISE: "企业",
    SOCIAL_ORGANIZATION: "社会组织",
    INDIVIDUAL: "个人",
  },
  subject_type: {
    ENTERPRISE: "企业",
    SOCIAL_ORGANIZATION: "社会组织",
    INDIVIDUAL: "个人",
  },
  entityType: {
    ENTERPRISE: "企业",
    SOCIAL_ORGANIZATION: "社会组织",
    INDIVIDUAL: "个人",
  },
  entity_type: {
    ENTERPRISE: "企业",
    SOCIAL_ORGANIZATION: "社会组织",
    INDIVIDUAL: "个人",
  },
  invoiceType: {
    NORMAL: "普票",
    SPECIAL: "专票",
  },
  invoice_type: {
    NORMAL: "普票",
    SPECIAL: "专票",
  },
  applicationType: {
    BASIC_INFO_CHANGE: "学员基础信息变更",
    STUDENT_REPLACEMENT: "学员换人",
  },
  application_type: {
    BASIC_INFO_CHANGE: "学员基础信息变更",
    STUDENT_REPLACEMENT: "学员换人",
  },
};

function formatRefundSkuItem(value: Record<string, unknown>) {
  const name = value.displayName || value.skuName || value.skuCode || "SKU";
  const amount =
    typeof value.amount === "number"
      ? formatCurrency(value.amount)
      : value.amount;
  return amount ? `${name}（${amount}）` : String(name);
}

function formatProductPriceItem(value: Record<string, unknown>, index: number) {
  const productName =
    value.productName || value.productNameSnapshot || "未命名产品";
  const productCode = value.productCode ? `（${value.productCode}）` : "";
  const productPrice =
    typeof value.productPrice === "number"
      ? formatCurrency(value.productPrice)
      : value.productPrice || "-";
  const basePrice =
    typeof value.basePrice === "number"
      ? formatCurrency(value.basePrice)
      : value.basePrice || "-";
  const rebateAmount =
    typeof value.rebateAmount === "number"
      ? formatCurrency(value.rebateAmount)
      : value.rebateAmount || "-";
  return `${index + 1}. ${productName}${productCode}，产品价格：${productPrice}，底价：${basePrice}，返费金额：${rebateAmount}`;
}

function formatContractProductItem(
  value: Record<string, unknown>,
  index: number,
) {
  const productName =
    value.productNameSnapshot || value.productName || "未命名产品";
  const productPrice =
    typeof value.productPrice === "number"
      ? formatCurrency(value.productPrice)
      : value.productPrice || "-";
  const contractPrice =
    typeof value.contractPrice === "number"
      ? formatCurrency(value.contractPrice)
      : value.contractPrice || "-";
  const channelBasePrice =
    typeof value.channelBasePrice === "number"
      ? formatCurrency(value.channelBasePrice)
      : value.channelBasePrice || "-";
  return `${index + 1}. ${productName}，产品价格：${productPrice}，合同价：${contractPrice}，渠道底价：${channelBasePrice}`;
}

function formatFileAssetItem(value: Record<string, unknown>, index: number) {
  const name = value.name || value.key || `合同文件${index + 1}`;
  const visibility =
    value.visibility === "PRIVATE"
      ? "私有"
      : value.visibility === "PUBLIC"
        ? "公开"
        : "";
  return visibility
    ? `${index + 1}. ${name}（${visibility}）`
    : `${index + 1}. ${name}`;
}

function formatRebateItem(value: Record<string, unknown>, index: number) {
  const orderNo = value.orderNo || value.order_no || "订单";
  const studentName =
    value.studentName ||
    value.student_name ||
    value.customerName ||
    value.customer_name ||
    "-";
  const phone = value.phone || "-";
  const productName = value.productName || value.product_name || "-";
  const channelName = value.channelName || value.channel_name || "-";
  const orderAmount =
    typeof value.orderAmount === "number"
      ? formatCurrency(value.orderAmount)
      : value.orderAmount || "-";
  const baseAmount =
    typeof value.baseAmount === "number"
      ? formatCurrency(value.baseAmount)
      : value.baseAmount || "-";
  const rebateAmount =
    typeof value.rebateAmount === "number"
      ? formatCurrency(value.rebateAmount)
      : value.rebateAmount || "-";
  const transferFiles = Array.isArray(
    value.transferScreenshotFiles || value.transfer_screenshot_files,
  )
    ? ((value.transferScreenshotFiles ||
        value.transfer_screenshot_files) as unknown[])
    : [];
  return `${index + 1}. ${orderNo}，${studentName} / ${phone}，${productName}，渠道：${channelName}，订单金额：${orderAmount}，基数：${baseAmount}，返费金额：${rebateAmount}，转账截图${transferFiles.length}项`;
}

function formatSupplierExpenseItem(
  value: Record<string, unknown>,
  index: number,
) {
  const orderNo = value.orderNo || value.order_no || "订单";
  const studentName = value.studentName || value.student_name || "-";
  const gender = value.gender || "-";
  const idCardNo = value.idCardNo || value.id_card_no || "-";
  const phone = value.phone || "-";
  const productName = value.productName || value.product_name || "-";
  const supplierName = value.supplierName || value.supplier_name || "-";
  const payeeAccountText =
    value.payeeAccountText || value.payee_account_text || "-";
  const defaultAmount =
    typeof value.defaultPayableAmount === "number"
      ? formatCurrency(value.defaultPayableAmount)
      : value.defaultPayableAmount || "-";
  const actualAmount =
    typeof value.actualPayableAmount === "number"
      ? formatCurrency(value.actualPayableAmount)
      : value.actualPayableAmount || "-";
  return `${index + 1}. ${orderNo}，${studentName} / ${gender} / ${idCardNo} / ${phone}，${productName}，合作价格：${defaultAmount}，供应商：${supplierName}，到账账户：${payeeAccountText}，申请金额：${actualAmount}`;
}

function formatPayeeAccount(value: Record<string, unknown>) {
  const accountName = value.accountName || value.account_name || "-";
  const taxpayerNo = value.taxpayerNo || value.taxpayer_no || "-";
  const accountNo = value.accountNo || value.account_no || "-";
  const bankName = value.bankName || value.bank_name || "-";
  return `户名：${accountName}，纳税人识别号：${taxpayerNo}，账户：${accountNo}，开户行：${bankName}`;
}

function formatSupplierAccountGroup(
  value: Record<string, unknown>,
  index: number,
) {
  const supplierName = value.supplierName || value.supplier_name || "-";
  const orderCount = value.orderCount || value.order_count || 0;
  const totalAmount =
    typeof value.totalAmount === "number"
      ? formatCurrency(value.totalAmount)
      : value.totalAmount || "-";
  const account = value.payeeAccount || value.payee_account;
  const accountText =
    typeof value.payeeAccountText === "string"
      ? value.payeeAccountText
      : account && typeof account === "object"
        ? formatPayeeAccount(account as Record<string, unknown>)
        : "-";
  return `${index + 1}. ${supplierName}，${orderCount} 单，合计：${totalAmount}，${accountText}`;
}

function formatInvoiceItem(value: Record<string, unknown>, index: number) {
  const itemType = value.itemType || value.item_type;
  const orderNo = value.orderNo || value.order_no || "-";
  const ledgerNo = value.ledgerNo || value.ledger_no || "-";
  const channelName = value.channelName || value.channel_name || "-";
  const counterpartyName =
    value.counterpartyName || value.counterparty_name || "-";
  const ledgerAmount =
    typeof value.ledgerAmount === "number"
      ? formatCurrency(value.ledgerAmount)
      : value.ledgerAmount || "-";
  const studentName =
    value.studentName ||
    value.student_name ||
    value.customerName ||
    value.customer_name ||
    "-";
  const phone = value.phone || "-";
  const productName = value.productName || value.product_name || "-";
  const receivedAmount =
    typeof value.receivedAmount === "number"
      ? formatCurrency(value.receivedAmount)
      : value.receivedAmount || "-";
  const issuedAmount =
    typeof value.issuedAmount === "number"
      ? formatCurrency(value.issuedAmount)
      : value.issuedAmount || "-";
  const approvingAmount =
    typeof value.approvingAmount === "number"
      ? formatCurrency(value.approvingAmount)
      : value.approvingAmount || "-";
  const requestedAmount =
    typeof value.requestedAmount === "number"
      ? formatCurrency(value.requestedAmount)
      : value.requestedAmount || "-";
  const remark = value.remark || "-";
  if (itemType === "CHANNEL_LEDGER" || orderNo === "-") {
    return `${index + 1}. 流水：${ledgerNo}，渠道：${channelName}，交易对方：${counterpartyName}，流水金额：${ledgerAmount}，已开：${issuedAmount}，审批中：${approvingAmount}，本次开票：${requestedAmount}`;
  }
  return `${index + 1}. 订单：${orderNo}，流水：${ledgerNo}，学员：${studentName} / ${phone}，产品：${productName}，已收：${receivedAmount}，已开：${issuedAmount}，审批中：${approvingAmount}，本次开票：${requestedAmount}，发票备注：${remark}`;
}

function formatAppraisalSiteSummary(value: Record<string, unknown>) {
  const examSite = value.examSite || value.exam_site || "未填写考试站点";
  const amount =
    typeof value.totalAmount === "number"
      ? formatCurrency(value.totalAmount)
      : typeof value.total_amount === "number"
        ? formatCurrency(value.total_amount)
        : value.totalAmount || value.total_amount || "-";
  const itemCount = value.itemCount || value.item_count || 0;
  return `${examSite}：${amount} / ${itemCount}人`;
}

function formatAppraisalFeeItem(value: Record<string, unknown>, index: number) {
  const orderNo = value.orderNo || value.order_no || "-";
  const studentName = value.studentName || value.student_name || "-";
  const idCardNo = value.idCardNo || value.id_card_no || "-";
  const phone = value.phone || "-";
  const certificateName =
    value.certificateName || value.certificate_name || "-";
  const feeAmount =
    typeof value.feeAmount === "number"
      ? formatCurrency(value.feeAmount)
      : typeof value.fee_amount === "number"
        ? formatCurrency(value.fee_amount)
        : value.feeAmount || value.fee_amount || "-";
  const payoutRoundNo = value.payoutRoundNo || value.payout_round_no;
  const examSite = value.examSite || value.exam_site || "-";
  return `${index + 1}. ${orderNo}，学员：${studentName} / ${idCardNo} / ${phone}，报考证书：${certificateName}，鉴定费：${feeAmount}，支出次数：${payoutRoundNo ? `第${payoutRoundNo}次` : "-"}，鉴定站：${examSite}`;
}

function formatStudentChangeDiffItem(
  value: Record<string, unknown>,
  index: number,
) {
  const fieldName = value.fieldName || value.field_name || "字段";
  const oldValue = value.oldValue ?? value.old_value ?? "空";
  const newValue = value.newValue ?? value.new_value ?? "空";
  return `${index + 1}. ${fieldName}：${oldValue} -> ${newValue}`;
}

export function getApprovalSnapshotFieldLabel(
  bizType: string | undefined,
  fieldKey: string,
) {
  return (
    SNAPSHOT_LABEL_MAP_BY_BIZ_TYPE[bizType || ""]?.[fieldKey] ||
    COMMON_SNAPSHOT_FIELD_LABELS[fieldKey] ||
    "未配置字段"
  );
}

function formatSnapshotPrimitive(
  fieldKey: string,
  value: string | number | boolean,
) {
  if (typeof value === "boolean") {
    return value ? "是" : "否";
  }
  if (typeof value === "number") {
    if (CURRENCY_FIELD_KEYS.has(fieldKey)) {
      return formatCurrency(value);
    }
    if (COUNT_FIELD_KEYS.has(fieldKey)) {
      return `${value}`;
    }
    return `${value}`;
  }
  if (DATE_FIELD_KEYS.has(fieldKey)) {
    return formatDateTime(value).replace(" 00:00", "");
  }
  if (typeof value === "string") {
    return FIELD_VALUE_LABELS[fieldKey]?.[value] || value || "-";
  }
  return value || "-";
}

export function formatApprovalSnapshotValue(
  fieldKey: string,
  value: unknown,
): string {
  if (value === null || value === undefined || value === "") {
    return "-";
  }
  if (Array.isArray(value)) {
    const items = value
      .map((item, index) => {
        if (item === null || item === undefined || item === "") {
          return "";
        }
        if (
          typeof item === "string" ||
          typeof item === "number" ||
          typeof item === "boolean"
        ) {
          return formatSnapshotPrimitive(fieldKey, item);
        }
        if (fieldKey === "refundSkuItems" || fieldKey === "refund_sku_items") {
          return formatRefundSkuItem(item as Record<string, unknown>);
        }
        if (fieldKey === "productPrices" || fieldKey === "product_prices") {
          return formatProductPriceItem(item as Record<string, unknown>, index);
        }
        if (fieldKey === "products") {
          return formatContractProductItem(
            item as Record<string, unknown>,
            index,
          );
        }
        if (
          fieldKey === "attachments" ||
          fieldKey === "attachmentFiles" ||
          fieldKey === "attachment_files" ||
          fieldKey === "serviceFirstAttachmentFiles" ||
          fieldKey === "service_first_attachment_files" ||
          fieldKey === "invoiceFiles" ||
          fieldKey === "invoice_files" ||
          fieldKey === "unableRecoverRebateFiles" ||
          fieldKey === "unable_recover_rebate_files"
        ) {
          return formatFileAssetItem(item as Record<string, unknown>, index);
        }
        if (fieldKey === "rebateItems" || fieldKey === "rebate_items") {
          return formatRebateItem(item as Record<string, unknown>, index);
        }
        if (
          fieldKey === "supplierExpenseItems" ||
          fieldKey === "supplier_expense_items"
        ) {
          return formatSupplierExpenseItem(
            item as Record<string, unknown>,
            index,
          );
        }
        if (fieldKey === "supplierGroups" || fieldKey === "supplier_groups") {
          return formatSupplierAccountGroup(
            item as Record<string, unknown>,
            index,
          );
        }
        if (fieldKey === "invoiceItems" || fieldKey === "invoice_items") {
          return formatInvoiceItem(item as Record<string, unknown>, index);
        }
        if (fieldKey === "siteSummaries" || fieldKey === "site_summaries") {
          return formatAppraisalSiteSummary(item as Record<string, unknown>);
        }
        if (
          fieldKey === "appraisalFeeItems" ||
          fieldKey === "appraisal_fee_items"
        ) {
          return formatAppraisalFeeItem(item as Record<string, unknown>, index);
        }
        if (fieldKey === "riskMessages") {
          return JSON.stringify(item);
        }
        if (fieldKey === "diffItems" || fieldKey === "diff_items") {
          return formatStudentChangeDiffItem(
            item as Record<string, unknown>,
            index,
          );
        }
        return JSON.stringify(item);
      })
      .filter(Boolean);
    return items.length > 0 ? items.join("、") : "-";
  }
  if (
    typeof value === "string" ||
    typeof value === "number" ||
    typeof value === "boolean"
  ) {
    return formatSnapshotPrimitive(fieldKey, value);
  }
  if (typeof value === "object") {
    if (fieldKey === "payeeAccount" || fieldKey === "payee_account") {
      return formatPayeeAccount(value as Record<string, unknown>);
    }
    return JSON.stringify(value);
  }
  return String(value);
}

/**
 * Build one localized snapshot display list for approval detail views.
 */
export function buildApprovalSnapshotDisplayItems(
  instance?: Pick<ApprovalInstanceItem, "bizType" | "snapshotJson"> | null,
): ApprovalSnapshotDisplayItem[] {
  const snapshot = instance?.snapshotJson || {};
  const isProductChange = instance?.bizType === "crm_c_order_product_change";
  const productChangeExtraPaymentPaid = Boolean(
    snapshot.extraPaymentPaid ||
    snapshot.extra_payment_paid ||
    snapshot.extraFundLedgerId ||
    snapshot.extra_fund_ledger_id,
  );
  const preferredFieldKeys =
    QUICK_VIEW_FIELD_KEYS_BY_BIZ_TYPE[instance?.bizType || ""] || [];
  const hiddenKeys = new Set(
    isProductChange
      ? [
          "riskSnapshot",
          "feeDiffItems",
          "extraPaymentPaid",
          "extra_payment_paid",
          "extraFundLedgerId",
          "extra_fund_ledger_id",
          "extraPaymentOrderId",
          "extra_payment_order_id",
        ]
      : instance?.bizType === "education_student_basic_change" ||
          instance?.bizType === "education_student_replacement"
        ? ["changeSummary", "diffItems", "beforeSnapshot", "afterSnapshot"]
        : [],
  );
  const orderedEntries = preferredFieldKeys
    .map((key) => [key, snapshot[key]] as const)
    .filter(([key, value]) => value !== undefined && !hiddenKeys.has(key));
  const remainingEntries = Object.entries(snapshot).filter(
    ([key]) => !preferredFieldKeys.includes(key) && !hiddenKeys.has(key),
  );
  return [...orderedEntries, ...remainingEntries]
    .map(([key, value]) => ({
      key,
      label:
        isProductChange &&
        productChangeExtraPaymentPaid &&
        (key === "extraPaymentAmount" || key === "extra_payment_amount")
          ? "已补款金额"
          : getApprovalSnapshotFieldLabel(instance?.bizType, key),
      value: formatApprovalSnapshotValue(key, value),
    }))
    .filter((item) => item.value !== "-");
}

/**
 * Build one compact single-line snapshot summary string for list views.
 */
export function buildApprovalSnapshotInlineSummary(
  instance?: Pick<ApprovalInstanceItem, "bizType" | "snapshotJson"> | null,
  maxItems = 3,
) {
  const items = buildApprovalSnapshotDisplayItems(instance).slice(0, maxItems);
  if (!items.length) {
    return "-";
  }
  return items.map((item) => `${item.label}：${item.value}`).join("；");
}

/**
 * Return the preferred quick-view fields for one approval business type.
 */
export function getApprovalSnapshotQuickViewFieldKeys(bizType?: string) {
  return QUICK_VIEW_FIELD_KEYS_BY_BIZ_TYPE[bizType || ""] || [];
}

/**
 * Read one displayable snapshot field value from the approval payload.
 */
export function getApprovalSnapshotFieldValue(
  instance: Pick<ApprovalInstanceItem, "snapshotJson"> | null | undefined,
  fieldKey: string,
) {
  return formatApprovalSnapshotValue(
    fieldKey,
    instance?.snapshotJson?.[fieldKey],
  );
}
