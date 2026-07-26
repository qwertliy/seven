import { apiClient } from "./client";
import type { AiPhoneEmployeeItem } from "./aiPhone";
import type { FileAsset, UploadCredential } from "./storage";
import type { CourseProductFeeComponent } from "./courseProduct";
import { notifyBadgeCountsRefresh } from "./badgeCounts";

export const FINANCE_REFUND_BADGE_REFRESH_EVENT = "finance-refund-badge-refresh";

function filenameFromContentDisposition(value?: string) {
  const disposition = value || "";
  const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  if (utf8Match?.[1]) {
    return decodeURIComponent(utf8Match[1].replace(/"/g, ""));
  }
  const plainMatch = /filename="?([^";]+)"?/i.exec(disposition);
  return plainMatch?.[1] ? decodeURIComponent(plainMatch[1]) : "电子合同.pdf";
}

function resolveApiDownloadUrl(path: string) {
  const base = String(apiClient.defaults.baseURL || "").replace(/\/$/, "");
  if (!base) return path;
  if (/^https?:\/\//i.test(base)) return new URL(path, base).toString();
  return `${base}${path}`;
}


type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type OptionItem = {
  id: number;
  name: string;
};

export type StageOption = {
  code: string;
  label: string;
};

export type CrmMetaOptions = {
  users: OptionItem[];
  opportunityStages: StageOption[];
  projectStages: StageOption[];
};

export type BusinessReportTeacherItem = {
  key: string;
  id: number;
  department: string;
  departmentId?: number;
  groupName: string;
  groupId?: number;
  teacherId?: number;
  teacherName: string;
  intermediateCount: number;
  seniorCount: number;
  registeredCount: number;
  electricianCount: number;
  venueCount: number;
  venueAmount: number;
  studentCount: number;
  orderCount: number;
  performanceAmount: number;
  refundAmount: number;
  afterRefundAmount: number;
  targetAmount: number;
  completionRate: number;
  workTypeCounts: Array<{ name: string; total: number }>;
  syncedAt?: string;
};

export type BusinessReportGroupItem = {
  key: string;
  department: string;
  groupName: string;
  teacherCount: number;
  intermediateCount: number;
  seniorCount: number;
  registeredCount: number;
  electricianCount: number;
  venueCount: number;
  venueAmount: number;
  studentCount: number;
  orderCount: number;
  performanceAmount: number;
  refundAmount: number;
  afterRefundAmount: number;
  targetAmount: number;
  completionRate: number;
  differenceAmount: number;
  workTypeCounts: Array<{ name: string; total: number }>;
  teachers: BusinessReportTeacherItem[];
};

export type BusinessReportProductSummary = {
  key: string;
  label: string;
  color: string;
  total: number;
};

export type BusinessReportWorkTypeSetting = {
  key: string;
  label: string;
  color: string;
  keywords: string;
};

export type BusinessReportWorkTypeItem = {
  id: number;
  name: string;
  code?: string;
  sort: number;
  selected: boolean;
};

export type BusinessReportWorkTypeSettingsResponse = {
  items: BusinessReportWorkTypeItem[];
  selectedNames: string[];
  defaultSelectedNames: string[];
};

export type BusinessReportSummary = {
  studentCount: number;
  teacherCount: number;
  performanceAmount: number;
  refundAmount: number;
  afterRefundAmount: number;
  targetAmount: number;
  completionRate: number;
};

export type BusinessReportResponse = {
  month: string;
  summary: BusinessReportSummary;
  productSummaries: BusinessReportProductSummary[];
  groups: BusinessReportGroupItem[];
  filterOptions: {
    departments: string[];
    groups: string[];
  };
  lastSyncedAt?: string;
};

export async function exportBusinessEnrollmentReport(params: {
  year: number;
  month: number;
  department?: string;
  groupName?: string;
  keyword?: string;
  selectedNames?: string[];
}) {
  const response = await apiClient.get<Blob>("/api/admin/crm/business-reports/enrollment/export", {
    params,
    responseType: "blob",
  });
  return response.data;
}

export type RecruitmentTargetItem = {
  id?: number;
  userId: number;
  userName: string;
  departmentId?: number;
  departmentName?: string;
  groupId?: number;
  groupName?: string;
  targetAmount: number;
  remark?: string;
  updatedAt?: string;
};

export type RecruitmentTargetDepartmentSummary = {
  departmentId?: number;
  departmentName: string;
  targetAmount: number;
  userCount: number;
  configuredUserCount: number;
};

export type RecruitmentTargetResponse = {
  month: string;
  marketTargetAmount: number;
  userTargetAmount: number;
  differenceAmount: number;
  departmentSummaries: RecruitmentTargetDepartmentSummary[];
  items: RecruitmentTargetItem[];
  updatedAt?: string;
};

export type CCrmMetaOptions = {
  currentUser: OptionItem;
  leadOwnerScopeType: string;
  customerOwnerScopeType: string;
  leadUsers: OptionItem[];
  customerUsers: OptionItem[];
};

export type AiPhoneOwnerOptionsResponse = {
  items: AiPhoneEmployeeItem[];
  page: number;
  pageSize: number;
  total: number;
};

export async function fetchBusinessEnrollmentReport(params: {
  year: number;
  month: number;
  department?: string;
  groupName?: string;
  keyword?: string;
  selectedNames?: string[];
}) {
  const response = await apiClient.get<ApiResponse<BusinessReportResponse>>(
    "/api/admin/crm/business-reports/enrollment",
    { params },
  );
  return response.data.data;
}

export async function syncBusinessEnrollmentReport(payload: {
  year: number;
  month: number;
  selectedNames?: string[];
}) {
  const response = await apiClient.post<ApiResponse<BusinessReportResponse>>(
    "/api/admin/crm/business-reports/enrollment/sync",
    payload,
  );
  return response.data.data;
}


export async function fetchBusinessReportWorkTypeSettings() {
  const response = await apiClient.get<ApiResponse<BusinessReportWorkTypeSettingsResponse>>(
    "/api/admin/crm/business-reports/work-type-settings",
  );
  return response.data.data;
}

export async function updateBusinessReportWorkTypeSettings(payload: { selectedNames: string[] }) {
  const response = await apiClient.put<ApiResponse<BusinessReportWorkTypeSettingsResponse>>(
    "/api/admin/crm/business-reports/work-type-settings",
    payload,
  );
  return response.data.data;
}

export async function fetchRecruitmentTargets(params: { year: number; month: number }) {
  const response = await apiClient.get<ApiResponse<RecruitmentTargetResponse>>(
    "/api/admin/crm/recruitment-targets",
    { params },
  );
  return response.data.data;
}

export async function saveRecruitmentTargets(payload: {
  year: number;
  month: number;
  items: Array<{ userId: number; targetAmount: number; remark?: string }>;
}) {
  const response = await apiClient.put<ApiResponse<RecruitmentTargetResponse>>(
    "/api/admin/crm/recruitment-targets",
    payload,
  );
  return response.data.data;
}

export type FieldOption = {
  value: string;
  label: string;
  color?: string;
  status?: string;
};

export type FieldOptionGroups = Record<string, FieldOption[]>;

export type RegionCodePath = string[];

export type CrmTagSnapshot = {
  tagId: number;
  tagName: string;
  color: string;
  groupId: number;
};

export type CLeadItem = {
  id: number;
  legacyId?: number;
  leadName: string;
  phone?: string;
  sex?: string;
  age?: number;
  education?: string;
  wechat?: string;
  customerType?: string;
  city?: RegionCodePath;
  phoneLocation?: string;
  address?: string;
  qq?: string;
  email?: string;
  companyName?: string;
  sourceCode?: string;
  channel?: string;
  channelDetail?: string;
  stage?: string;
  ownerId?: number;
  ownerName?: string;
  assignStatus?: string;
  assignCount?: number;
  assignTime?: string;
  intentionLevel?: number;
  inPublicPool: boolean;
  poolMethod?: string;
  lastPoolTime?: string;
  returnReason?: string;
  receiveCount?: number;
  recycleCount?: number;
  conversionStatus?: string;
  status: string;
  dealStatus?: string;
  dealStatusLabel?: string;
  followStatus?: string;
  followCount?: number;
  certificateId?: number;
  certificateName?: string;
  certificateIds?: number[];
  certificateNames?: string[];
  profession?: string;
  clueLevel?: string;
  mediaSource?: string;
  tags: CrmTagSnapshot[];
  adInfo: Record<string, unknown>;
  lastFollowTime?: string;
  latestFollowRecord?: FollowRecordItem;
  nextFollowTime?: string;
  reminderContent?: string;
  convertedCustomerId?: number;
  convertedAt?: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type CCustomerItem = {
  id: number;
  legacyId?: number;
  customerName: string;
  customerType?: string;
  ownerId?: number;
  ownerName?: string;
  phone?: string;
  idCardNo?: string;
  sex?: string;
  age?: number;
  wechat?: string;
  city?: RegionCodePath;
  address?: string;
  email?: string;
  companyName?: string;
  education?: string;
  lifecycleStage?: string;
  tags: CrmTagSnapshot[];
  lastFollowTime?: string;
  nextFollowTime?: string;
  status: string;
  sourceCode?: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type CRelatedStudentItem = {
  id: number;
  studentNo: string;
  studentName: string;
  phone?: string;
  idCardNo?: string;
  gender?: string;
  region?: string;
  isEmployed?: boolean;
  studentStatus?: string;
  latestOrderId?: number;
  ownerId?: number;
  ownerName?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type ApprovalSummary = {
  hasApproval: boolean;
  instance?: {
    id: number;
    instanceNo: string;
    status: string;
    currentNodeName?: string;
  } | null;
  canSubmit?: boolean;
  canEdit?: boolean;
};

export type COrderApprovalItem = {
  id: number;
  instanceNo: string;
  bizType: string;
  bizTypeLabel?: string;
  bizId: number;
  bizCode?: string;
  title: string;
  status: string;
  currentNodeName?: string;
  submittedAt?: string;
  finishedAt?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type COrderItem = {
  id: number;
  orderNo: string;
  customerId: number;
  leadId?: number;
  ownerId?: number;
  ownerName?: string;
  companyId?: number;
  companyName?: string;
  siteId?: number;
  siteName?: string;
  customerName: string;
  studentName?: string;
  phone?: string;
  idCardNo?: string;
  productId?: number;
  productName: string;
  channelId?: number;
  supplierId?: number;
  supplierProductPriceId?: number;
  supplierNameSnapshot?: string;
  supplierProductNameSnapshot?: string;
  supplierPriceSnapshot?: number;
  supplierPriceUnitSnapshot?: string;
  supplierBoundAt?: string;
  supplierBoundBy?: number;
  channelName?: string;
  channelType?: string;
  channelAssignedAt?: string;
  channelAssignedBy?: number;
  dealPayMethod?: string;
  paymentBusinessSubjectId?: number;
  paymentBusinessSubjectName?: string;
  receiptAccountId?: number;
  receiptAccountSnapshot?: ReceiptAccountSnapshot;
  fundLedgerId?: number;
  fundLedgerApprovalStatus?: string;
  fundLedgerApprovalInstanceId?: number;
  fundLedgerSnapshot?: Record<string, unknown>;
  freeServiceApprovalStatus?: string;
  freeServiceApprovalInstanceId?: number;
  serviceFirst?: boolean;
  serviceFirstApprovalStatus?: string;
  serviceFirstApprovalInstanceId?: number;
  serviceFirstApprovedAt?: string;
  serviceFirstReason?: string;
  courseName?: string;
  certificateType?: string;
  certificateId?: number;
  certificateName?: string;
  productDetail?: CDealProductDetail;
  feeItems?: COrderFeeItem[];
  skuItems?: COrderSkuItem[];
  questionEntitlementSnapshots?: COrderQuestionEntitlementSnapshot[];
  relatedSkuPurchaseItems?: COrderSkuItem[];
  amount: number;
  paidAmount: number;
  depositEnabled?: boolean;
  depositAmount?: number;
  unpaidAmount?: number;
  availableInvoiceAmount?: number;
  revenueAmount?: number;
  commissionBaseAmount?: number;
  refundedAmount?: number;
  paymentStatus: string;
  status: string;
  refundStatus?: string;
  invoiceStatus?: string;
  issuedInvoiceAmount?: number;
  approvingInvoiceAmount?: number;
  hasActiveProductChange?: boolean;
  latestProductChangeStatus?: string;
  latestProductChangeApprovalStatus?: string;
  latestProductChangeApplicationNo?: string;
  operationScopes?: Record<string, boolean>;
  canApplyProductChangeByScope?: boolean;
  orderEffectStatus?: string;
  orderEffectReason?: string;
  canceledAt?: string;
  cancelReason?: string;
  sourceType?: string;
  sourceId?: number;
  studentMaterialSnapshot?: Record<string, unknown>;
  legacyPayload?: Record<string, unknown>;
  contractId?: number;
  contractNo?: string;
  contractStatus?: string;
  signStatus?: string;
  remark?: string;
  paidAt?: string;
  createdAt?: string;
  updatedAt?: string;
  studentId?: number;
  headTeacher?: {
    id: number;
    name?: string | null;
    phone?: string | null;
    wechat?: string | null;
    wechatQrCodeUrl?: string | null;
  } | null;
  latestApproval?: COrderApprovalItem | null;
};

export type COrderSkuItem = {
  id: number;
  orderId: number;
  skuId: number;
  skuCode?: string;
  skuName?: string;
  category?: string;
  certificateId?: number;
  certificateName?: string;
  deliveryTemplate?: string;
  activationRuleType?: string;
  activationRule?: Record<string, unknown>;
  resourceRefs?: Array<Record<string, unknown>>;
  quantity: number;
  unitPrice: number;
  amount: number;
  paidAmount: number;
  refundedAmount: number;
  entitlementStatus?: string;
  activatedAt?: string;
  status?: string;
  snapshot?: Record<string, unknown>;
  purchaseOrderId?: number;
  purchaseOrderNo?: string;
  purchaseOrderStatus?: string;
  purchasePaymentStatus?: string;
  purchaseCreatedAt?: string;
};

export type COrderQuestionEntitlementSnapshot = {
  id: number;
  orderId: number;
  productId: number;
  productSkuId: number;
  skuId: number;
  skuCode?: string;
  skuName?: string;
  questionScopeType?: "NORMAL" | "SPRINT" | "BOTH";
  certificateId?: number;
  certificateName?: string;
  questionBankId?: number;
  questionBankCode?: string;
  questionBankName?: string;
  subjectScopeType?: "ALL" | "SELECTED";
  subjectIds: number[];
  chapterScopeType?: "ALL" | "SELECTED";
  chapterIds: number[];
  validFrom?: string | null;
  validTo?: string | null;
  entitlementStatus?: string;
  snapshot?: Record<string, unknown>;
};

export type CDealProductSkuItem = {
  id: number;
  skuId: number;
  skuCode?: string;
  skuName?: string;
  category?: string;
  deliveryTemplate?: string;
  sort?: number;
  quantity?: number;
  limitCount?: number;
  skuItemType?: string;
  displayName?: string;
  displayDescription?: string;
  isRequired?: boolean;
  status?: string;
};

export type CDealProductDetail = {
  id: number;
  productCode: string;
  productName: string;
  certificateId?: number;
  certificateName?: string;
  productType?: string;
  classTag?: string;
  salesChannel?: string;
  salePrice?: string;
  originalPrice?: string;
  isAgreementPrice?: boolean;
  validityType?: string;
  validityDays?: number;
  deliverySummary?: string;
  status?: string;
  skuItems: CDealProductSkuItem[];
};

export type COrderFeeItem = {
  id: number;
  orderId: number;
  productId?: number;
  sourceComponentId?: number;
  componentCode: string;
  componentName: string;
  componentType: string;
  amount: number;
  paidAmount: number;
  refundedAmount: number;
  revenueIncluded: boolean;
  commissionIncluded: boolean;
  refundable: boolean;
  payableRequired: boolean;
  payableType: string;
  payableStatus?: string;
  payableBizType?: string;
  payableBizId?: number;
  payeeType?: string;
  payeeId?: number;
  payeeName?: string;
  payeeSnapshot?: Record<string, unknown>;
  snapshotJson?: Record<string, unknown>;
  ownerId?: number;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type CContractItem = {
  id: number;
  contractNo: string;
  contractName: string;
  orderId: number;
  orderNo?: string;
  customerId: number;
  studentId?: number;
  customerName?: string;
  phone?: string;
  leadId?: number;
  templateId?: number;
  ownerId?: number;
  ownerName?: string;
  productId?: number;
  amount: number;
  standardAmount?: number;
  hasSpecialTerms: boolean;
  specialTerms?: string;
  content: string;
  contentHash?: string;
  signMethod: string;
  signStatus: string;
  signUrlExpiresAt?: string;
  signInitiatedAt?: string;
  status: string;
  approvedAt?: string;
  signedAt?: string;
  approvalSummary?: ApprovalSummary;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type CPaymentRecordItem = {
  id: number;
  paymentNo: string;
  orderId: number;
  orderNo?: string;
  customerId: number;
  customerName?: string;
  contractId?: number;
  paymentOrderId?: number;
  ownerId?: number;
  ownerName?: string;
  hanlianAcademySyncStatus?: string;
  hanlianAcademySyncScene?: string;
  hanlianAcademySyncLastError?: string;
  hanlianAcademySyncLastSyncedAt?: string;
  hanlianAcademySyncAttemptCount?: number;
  hanlianAcademyStudentSyncSuccess?: boolean;
  hanlianAcademyProductSyncSuccess?: boolean;
  amount: number;
  payMethod?: string;
  transactionNo?: string;
  paidAt?: string;
  status: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type CPaymentHanlianSyncRecord = {
  id: number;
  orderId: number;
  orderNo: string;
  studentId?: number;
  studentName?: string;
  phone?: string;
  syncScene: string;
  status: string;
  attemptCount: number;
  endpointUrl?: string;
  requestPayload?: unknown;
  responsePayload?: unknown;
  responseCode?: string;
  responseMessage?: string;
  lastError?: string;
  lastSyncedAt?: string;
  studentSyncSuccess?: boolean;
  productSyncSuccess?: boolean;
  createdAt?: string;
  updatedAt?: string;
  remark?: string;
};

export type CPaymentHanlianSyncLog = {
  success?: boolean;
  syncRecordExisted?: boolean;
  previousSyncStatus?: string;
  order?: COrderItem;
  paymentRecord?: CPaymentRecordItem | null;
  syncRecord?: CPaymentHanlianSyncRecord | null;
  syncRecords?: CPaymentHanlianSyncRecord[];
  items?: CPaymentHanlianSyncRecord[];
  page?: number;
  pageSize?: number;
  total?: number;
};

export type ChinaumsPaymentOrderStatus = {
  paymentOrderId: number;
  paymentNo: string;
  billNo: string;
  billDate: string;
  billQRCode?: string;
  expireAt?: string;
  status: string;
  billStatus?: string;
  billPayment?: Record<string, unknown>;
  amountCent?: number;
  order: COrderItem;
  customer?: {
    id: number;
    customerName: string;
  } | null;
};

export type AppraisalFeeAdvancePaymentItem = {
  id: number;
  advancePaymentId: number;
  advanceNo: string;
  sourceOrderId: number;
  sourceOrderNo: string;
  studentId?: number;
  customerId?: number;
  studentName?: string;
  studentPhone?: string;
  certificateId?: number;
  certificateName?: string;
  examArrangementId?: number;
  amount: number;
  paidAmount: number;
  paymentStatus: string;
  payoutStatus: string;
  payoutCount?: number;
  payoutLimit?: number;
  paymentOrderId?: number;
  paymentRecordId?: number;
  fundLedgerId?: number;
  lastAppraisalApplicationId?: number;
  paidAt?: string;
  lastPaidAt?: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type AppraisalFeeAdvancePaymentOrderStatus = Omit<ChinaumsPaymentOrderStatus, "order" | "customer"> & {
  advancePayment: AppraisalFeeAdvancePaymentItem;
};

export type ProductChangePaymentOrderStatus = Omit<ChinaumsPaymentOrderStatus, "order" | "customer"> & {
  productChangeApplication: COrderProductChangeApplication;
};

export type ChinaumsPaymentQrCodePayload = {
  businessSubjectId?: number;
  amountCent?: number;
  expireMinutes?: number;
  remark?: string;
};

export type ChinaumsRefundPayload = {
  refundAmountCent: number;
  refundReason?: string;
  remark?: string;
};

export type ChinaumsRefundResult = {
  refundId: number;
  refundNo: string;
  refundAmountCent: number;
  refundStatus: string;
  response?: Record<string, unknown>;
};

export type COrderRefundSkuItem = {
  id: number;
  skuId: number;
  skuCode?: string;
  skuName?: string;
  basePrice: number;
  quantity: number;
  amount: number;
};

export type COrderRefundable = {
  orderId: number;
  orderNo: string;
  paidAmount: number;
  refundedAmount: number;
  refundableAmount: number;
  refundSourceType: string;
  needsOriginalInvoiceNo?: boolean;
  needsOriginalInvoiceFile?: boolean;
  originalInvoiceNo?: string;
  skuItems: COrderRefundSkuItem[];
  hasRebate?: boolean;
  rebateSummary?: COrderRebateSummary | null;
};

export type COrderRebateSummary = {
  applicationId?: number;
  applicationNo?: string;
  rebateAmount?: number;
  approvalStatus?: string;
  paymentStatus?: string;
  payeeId?: number;
  payeeName?: string;
  recoveryReceivableId?: number;
  recoveryReceivableNo?: string;
  recoveryReceivableAmount?: number;
  recoveryReceivableStatus?: string;
};

export type FinanceRefundPaymentLog = {
  id: number;
  refundNo: string;
  refundStatus: string;
  refundAmountCent: number;
  failureReason?: string;
  errorCode?: string;
  errorMessage?: string;
  requestTimestamp?: string;
  responseTimestamp?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type COrderRefundApplicationPayload = {
  refundMethod: string;
  refundAmount?: number;
  refundSkuItemIds?: number[];
  refundReason: string;
  originalInvoiceNo?: string;
  attachmentFiles?: FileAsset[];
  convertToRefundStudent: boolean;
  unableRecoverRebate?: boolean;
  unableRecoverRebateFiles?: FileAsset[];
  remark?: string;
};

export type FinanceRefundApplicationItem = {
  id: number;
  applicationNo: string;
  orderId: number;
  orderNo: string;
  studentId?: number;
  customerId?: number;
  customerName?: string;
  phone?: string;
  productName?: string;
  refundSourceType: string;
  refundMethod: string;
  refundBizType?: string;
  refundAmount: number;
  refundableAmount: number;
  paidAmount: number;
  refundSkuItems: COrderRefundSkuItem[];
  refundReason: string;
  originalInvoiceNo?: string;
  attachmentFiles?: FileAsset[];
  convertToRefundStudent: boolean;
  unableRecoverRebate?: boolean;
  unableRecoverRebateFiles?: FileAsset[];
  rebateSummary?: COrderRebateSummary | null;
  approvalStatus: string;
  refundStatus: string;
  approvalInstanceId?: number;
  paymentRefundStatus?: string;
  paymentRefundLogs?: FinanceRefundPaymentLog[];
  financeProcessedAt?: string;
  financeProcessorId?: number;
  financeProcessorName?: string;
  financeRemark?: string;
  financeProcessMode?: string;
  failureReason?: string;
  supplierId?: number;
  supplierNameSnapshot?: string;
  supplierExpenseId?: number;
  supplierRefundReceivableId?: number;
  supplierPriceSnapshot?: number;
  supplierRefundDefaultAmount?: number;
  supplierRefundActualAmount?: number;
  supplierRefundConfirmedAt?: string;
  supplierRefundProcessorId?: number;
  rebateRecoveryReceivableId?: number;
  applicantName?: string;
  createdBy?: number;
  createdAt?: string;
  updatedAt?: string;
};

export type FinanceFundLedgerItem = {
  id: number;
  ledgerNo: string;
  direction: string;
  directionLabel?: string;
  amount: number;
  occurredAt?: string;
  bizType?: string;
  bizTypeLabel?: string;
  paymentPhase?: string | null;
  paymentPhaseLabel?: string | null;
  sourceTable?: string;
  sourceId?: number;
  sourceNo?: string;
  sourceOrderId?: number;
  sourceOrderNo?: string;
  counterpartyType?: string;
  counterpartyName?: string;
  matchStatus?: string;
  matchStatusLabel?: string;
  confirmStatus?: string;
  confirmStatusLabel?: string;
  settledAmount?: number;
  unsettledAmount?: number;
  payMethod?: string;
  payChannel?: string;
  accountName?: string;
  accountNoMasked?: string;
  transactionNo?: string;
  ownerId?: number;
  ownerName?: string;
  channelId?: number;
  channelName?: string;
  createdAt?: string;
  rawPayload?: Record<string, unknown>;
};

export type FinanceFundLedgerStats = {
  totalAmount: number;
  totalIncome: number;
  totalExpense: number;
  confirmedIncome: number;
};

export type FinanceFundLedgerAllocationItem = {
  id: number;
  fundLedgerId: number;
  ledgerNo?: string;
  targetType: string;
  targetId: number;
  targetNo?: string;
  allocatedAmount: number;
  allocatedAt?: string;
  allocatedBy?: number;
  allocatedByName?: string;
  allocationSourceType?: string;
  allocationSourceId?: number;
  ledgerAmountSnapshot?: number;
  ledgerUnsettledBefore?: number;
  ledgerUnsettledAfter?: number;
  targetOutstandingBefore?: number;
  targetOutstandingAfter?: number;
  ledgerAmount?: number;
  ledgerUnsettledAmount?: number;
  accountName?: string;
  accountNoMasked?: string;
  counterpartyName?: string;
  payMethod?: string;
  payMethodLabel?: string;
  transactionNo?: string;
  occurredAt?: string;
  sourceSnapshot?: Record<string, unknown>;
  ownerId?: number;
  remark?: string;
  createdAt?: string;
};

export type FinanceFundLedgerIncomePayload = {
  receiptAccountId: number;
  channelId?: number;
  amount: number;
  occurredAt: string;
  counterpartyName?: string;
  transactionNo?: string;
  sourceNo?: string;
  remark?: string;
};

export type FinanceFundLedgerAllocationPayload = {
  targetType: "C_ORDER" | "FINANCE_RECEIVABLE" | "CHANNEL";
  targetId: number;
  allocatedAmount?: number;
  remark?: string;
};

export type FinanceReceivableItem = {
  id: number;
  receivableNo: string;
  receivableType: string;
  receivableTypeLabel?: string;
  sourceTable?: string;
  sourceId?: number;
  sourceNo?: string;
  payerType?: string;
  payerName?: string;
  totalAmount: number;
  receivedAmount: number;
  outstandingAmount: number;
  dueDate?: string;
  status?: string;
  statusLabel?: string;
  lastReceivedAt?: string;
  ownerId?: number;
  ownerName?: string;
  createdAt?: string;
  sourceSnapshot?: Record<string, unknown>;
  paymentMethod?: string;
  paymentMethodLabel?: string;
  approvalInstanceId?: number;
  fundLedgerId?: number;
  ledgerNo?: string;
  orderId?: number;
  supplierId?: number;
  supplierNameSnapshot?: string;
  supplierExpenseId?: number;
  supplierRefundReceivableId?: number;
  supplierPriceSnapshot?: number;
  supplierRefundDefaultAmount?: number;
  supplierRefundActualAmount?: number;
  supplierRefundConfirmedAt?: string;
  supplierRefundProcessorId?: number;
};

export type FinanceRebateApplicationItem = {
  id: number;
  applicationNo: string;
  rebateType?: string;
  sourceBizType?: string;
  sourceTable?: string;
  sourceId?: number;
  sourceNo?: string;
  studentId?: number;
  customerId?: number;
  enterpriseId?: number;
  orderId?: number;
  contractId?: number;
  payeeType?: string;
  payeeId?: number;
  payeeName?: string;
  rebateAmount: number;
  baseAmount?: number;
  rebateRate?: number;
  rebateReason?: string;
  approvalStatus: string;
  paymentStatus: string;
  approvalInstanceId?: number;
  fundLedgerId?: number;
  paidAmount?: number;
  paidAt?: string;
  processorId?: number;
  failureReason?: string;
  financeProcessedAt?: string;
  financeProcessorId?: number;
  financeProcessorName?: string;
  financeRemark?: string;
  ownerId?: number;
  ownerName?: string;
  sourceSnapshot?: Record<string, unknown>;
  createdAt?: string;
  updatedAt?: string;
};

export type FinanceAppraisalFeeApplicationItem = {
  id: number;
  applicationNo: string;
  sourceType?: string;
  sourceBatchId?: number;
  feeType?: string;
  studentId?: number;
  studentName?: string;
  studentPhone?: string;
  orderId?: number;
  orderNo?: string;
  certificateId?: number;
  certificateName?: string;
  appraisalOrgId?: number;
  appraisalOrgName?: string;
  businessSubjectId?: number;
  businessSubjectName?: string;
  payeeType?: string;
  payeeId?: number;
  payeeName?: string;
  feeAmount: number;
  totalAmount?: number;
  itemCount?: number;
  studentCount?: number;
  orderCount?: number;
  studentPreviewItems?: Array<{
    studentId?: number;
    studentName?: string;
    studentPhone?: string;
  }>;
  orderPreviewItems?: Array<{
    orderId?: number;
    orderNo?: string;
  }>;
  siteSummaries?: AppraisalFeeSiteSummary[];
  applyReason?: string;
  approvalStatus: string;
  paymentStatus: string;
  approvalInstanceId?: number;
  fundLedgerId?: number;
  paidAmount?: number;
  paidAt?: string;
  processorId?: number;
  failureReason?: string;
  ownerId?: number;
  ownerName?: string;
  processorName?: string;
  sourceSnapshot?: Record<string, unknown>;
  items?: FinanceAppraisalFeeApplicationDetailItem[];
  createdAt?: string;
  updatedAt?: string;
};

export type FinanceAppraisalFeeApplicationDetailItem = {
  id: number;
  applicationId: number;
  orderId: number;
  orderNo: string;
  studentId?: number;
  studentName?: string;
  idCardNo?: string;
  studentPhone?: string;
  productId?: number;
  productName?: string;
  sourceType?: string;
  orderFeeItemId?: number;
  advancePaymentId?: number;
  feeComponentCode?: string;
  feeAmount: number;
  payoutRoundNo: number;
  appraisalOrgName?: string;
  examSite?: string;
  examArrangementId?: number;
  validationStatus: string;
  validationMessage?: string;
  paymentStatus: string;
  paidAt?: string;
  sourceSnapshot?: Record<string, unknown>;
};

export type FinanceAppraisalFeeApplicationDetailExportItem = {
  studentName?: string;
  idCardNo?: string;
  studentPhone?: string;
  productName?: string;
  feeAmount?: number;
};

export type AppraisalFeePreviewItem = {
  sourceType?: string;
  advancePaymentId?: number;
  advanceNo?: string;
  orderId?: number;
  orderNo?: string;
  studentId?: number;
  studentName?: string;
  idCardNo?: string;
  studentPhone?: string;
  productId?: number;
  productName?: string;
  orderFeeItemId?: number;
  feeComponentCode?: string;
  feeAmount: number;
  payoutLimit?: number;
  payoutCount?: number;
  payoutRoundNo?: number;
  payoutStatus?: string;
  payableStatus?: string;
  appraisalOrgName?: string;
  examSite?: string;
  examArrangementId?: number;
  businessSubjectId?: number;
  businessSubjectName?: string;
  eligible: boolean;
  reason?: string;
};

export type AppraisalFeeSiteSummary = {
  examSite: string;
  totalAmount: number;
  itemCount: number;
};

export type AppraisalFeeBusinessSubjectGroup = {
  businessSubjectId?: number;
  businessSubjectName: string;
  eligibleItems: AppraisalFeePreviewItem[];
  ineligibleItems: AppraisalFeePreviewItem[];
  eligibleCount: number;
  ineligibleCount: number;
  totalAmount: number;
  siteSummaries: AppraisalFeeSiteSummary[];
};

export type AppraisalFeePreviewResponse = {
  eligibleItems: AppraisalFeePreviewItem[];
  ineligibleItems: AppraisalFeePreviewItem[];
  eligibleCount: number;
  ineligibleCount: number;
  totalAmount: number;
  siteSummaries?: AppraisalFeeSiteSummary[];
  businessSubjectGroups?: AppraisalFeeBusinessSubjectGroup[];
};

export type AppraisalFeeCreateResponse = {
  applications: FinanceAppraisalFeeApplicationItem[];
  applicationCount: number;
  totalAmount: number;
};

export type COrderRefundHistoryItem = {
  id: number;
  applicationNo?: string;
  refundNo?: string;
  sourceType: string;
  refundBizType?: string;
  applicantName?: string;
  refundMethod?: string;
  refundAmount: number;
  approvalStatus?: string;
  refundStatus?: string;
  paymentRefundStatus?: string;
  paymentOrderStatus?: string;
  refundReason?: string;
  attachmentFiles?: FileAsset[];
  financeProcessedAt?: string;
  convertToRefundStudent?: boolean;
  approvalInstanceId?: number;
  createdAt?: string;
  updatedAt?: string;
};

export type COrderRefundHistory = {
  orderId: number;
  orderNo: string;
  items: COrderRefundHistoryItem[];
};

export type COrderApprovalHistory = {
  orderId: number;
  orderNo: string;
  latestApproval?: COrderApprovalItem | null;
  items: COrderApprovalItem[];
};

export type COrderLedgerRecordItem = {
  id: string;
  recordType: string;
  recordTypeLabel: string;
  paymentPhase?: string | null;
  paymentPhaseLabel?: string | null;
  recordNo?: string;
  direction?: "INCOME" | "EXPENSE" | string;
  amount: number;
  status?: string;
  counterpartyName?: string;
  occurredAt?: string;
  sourceNo?: string;
  remark?: string;
};

export type COrderLedgerRecords = {
  orderId: number;
  orderNo: string;
  items: COrderLedgerRecordItem[];
};

export type COrderProductChangeFeeItem = {
  componentCode: string;
  componentName?: string;
  componentType?: string;
  amount?: number;
  sourceAmount?: number;
  targetAmount?: number;
  diffAmount?: number;
  revenueIncluded?: boolean;
  commissionIncluded?: boolean;
  refundable?: boolean;
  payableRequired?: boolean;
  payableType?: string;
};

export type COrderProductChangePreview = {
  orderId: number;
  orderNo: string;
  sourceProductId?: number;
  sourceProductName?: string;
  targetProductId: number;
  targetProductName: string;
  sourceFeeItems: COrderProductChangeFeeItem[];
  targetFeeItems: COrderProductChangeFeeItem[];
  feeDiffItems: COrderProductChangeFeeItem[];
  sourceTotalAmount: number;
  targetTotalAmount: number;
  dealPrice?: number;
  totalDiffAmount: number;
  extraPaymentBeforeDiscount: number;
  discountAmount?: number;
  discountReason?: string;
  extraPaymentAmount: number;
  refundAmount: number;
  actualRefundableAmount: number;
  blockedRefundAmount: number;
  performanceBaseAmount: number;
  specialApprovalRequired: boolean;
  riskFlags?: string[];
  riskSnapshot?: {
    messages?: string[];
    [key: string]: unknown;
  };
};

export type COrderProductChangeApplication = COrderProductChangePreview & {
  id: number;
  applicationNo: string;
  internalReferrerId?: number;
  internalReferrerName?: string;
  approvalStatus: string;
  changeStatus: string;
  approvalInstanceId?: number;
  extraPaymentOrderId?: number;
  extraFundLedgerId?: number;
  extraPaymentPaid?: boolean;
  dealPayMethod?: "ONLINE" | "SCAN_PAY" | "BANK_TRANSFER";
  paymentBusinessSubjectId?: number;
  paymentBusinessSubjectName?: string;
  receiptAccountId?: number;
  receiptAccountSnapshot?: Record<string, unknown>;
  refundApplicationId?: number;
  targetOrderId?: number;
  targetOrderNo?: string;
  appliedMode?: string;
  changeReason: string;
  failureReason?: string;
  appliedAt?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type COrderProductChangeCandidate = Pick<
  COrderItem,
  | "id"
  | "orderNo"
  | "customerName"
  | "phone"
  | "idCardNo"
  | "productName"
  | "amount"
  | "paidAmount"
  | "ownerId"
  | "ownerName"
  | "paymentStatus"
  | "status"
  | "orderEffectStatus"
  | "orderEffectReason"
  | "dealPayMethod"
  | "paymentBusinessSubjectId"
  | "paymentBusinessSubjectName"
  | "receiptAccountId"
  | "receiptAccountSnapshot"
> & {
  replaceable?: boolean;
  blockReason?: string;
};

export type COrderProductChangeCandidateResponse = {
  keyword?: string;
  items: COrderProductChangeCandidate[];
  total: number;
  page: number;
  pageSize: number;
};

export type COrderStudentReplacementApplication = {
  id: number;
  applicationNo: string;
  sourceOrderId: number;
  sourceOrderNo: string;
  sourceStudentId?: number;
  sourceStudentName?: string;
  sourcePhone?: string;
  targetOrderId?: number;
  targetStudentId?: number;
  targetStudentName: string;
  targetPhone: string;
  targetIdCardNo: string;
  targetGender: string;
  applicationStatus: string;
  approvalInstanceId?: number;
  replacementReason: string;
  conflictReason?: string;
  beforeSnapshot?: Record<string, unknown>;
  afterSnapshot?: Record<string, unknown>;
  appliedAt?: string;
  approvedAt?: string;
  rejectedAt?: string;
  canceledAt?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type COrderStudentReplacementApplicationDetail = {
  application: COrderStudentReplacementApplication;
  sourceOrder?: COrderItem | null;
  targetOrder?: COrderItem | null;
};

export type COrderStudentReplacementSummary = {
  applicationId: number;
  applicationNo: string;
  applicationStatus: string;
  approvalInstanceId?: number;
  replacementReason?: string;
  sourceStudentName?: string;
  sourcePhone?: string;
  targetStudentName?: string;
  targetPhone?: string;
  targetOrder?: COrderItem | null;
  approvedAt?: string;
  appliedAt?: string;
};

export type COrderProductChangeRelationSummary = {
  relationType?: "SOURCE" | "TARGET";
  applicationId: number;
  applicationNo: string;
  approvalInstanceId?: number;
  changeStatus: string;
  sourceProductName?: string;
  targetProductName?: string;
  extraPaymentAmount?: number;
  refundAmount?: number;
  internalReferrerId?: number;
  internalReferrerName?: string;
  appliedAt?: string;
  sourceOrderAccessible?: boolean;
  targetOrderAccessible?: boolean;
  sourceOrder?: COrderItem | null;
  targetOrder?: COrderItem | null;
};

export type COrderStudentReplacementCandidateResponse = {
  sourceOrderId: number;
  sourceOrderNo: string;
  student?: {
    studentId: number;
    studentNo?: string;
    studentName?: string;
    phone?: string;
  };
  items: Array<COrderItem & {
    replaceable?: boolean;
    replacementBlockReason?: string;
  }>;
};

export type COrderStudentReplacementPayload = {
  sourceOrderId: number;
  targetStudentName: string;
  targetPhone: string;
  targetIdCardNo: string;
  targetGender: string;
  targetAge?: number;
  targetWechat?: string;
  targetEducationLevel?: string;
  targetRegion?: string;
  targetIsEmployed?: boolean;
  targetCompanyName?: string;
  targetCompanyPost?: string;
  targetContactAddress?: string;
  replacementReason: string;
  remark?: string;
};

export type CConfirmDealPayload = {
  sourceType: "lead" | "customer" | "manual";
  sourceId?: number;
  studentDealMode?: "NEW" | "EXISTING";
  studentId?: number;
  customerName?: string;
  phone?: string;
  idCardNo?: string;
  sex?: string;
  studentRegionType?: "MAIN_CITY" | "DISTRICT_COUNTY" | "OUT_OF_PROVINCE";
  isEmployed?: boolean;
  wechat?: string;
  education?: string;
  city?: RegionCodePath;
  address?: string;
  siteId?: number;
  productId: number;
  channelId?: number;
  supplierProductPriceId?: number;
  dealPayMethod?: "ONLINE" | "SCAN_PAY" | "BANK_TRANSFER" | "FREE_SERVICE";
  depositEnabled?: boolean;
  depositAmount?: number;
  businessSubjectId?: number;
  receiptAccountId?: number;
  fundLedgerId?: number;
  skipFundLedgerLink?: boolean;
  fundLedgerAllocatedAmount?: number;
  serviceFirst?: boolean;
  serviceFirstReason?: string;
  serviceFirstAttachmentFiles?: FileAsset[];
  selectedFeeComponentIds?: number[];
  trainingFeeAmount?: number;
  contractTemplateId?: number;
  amount: number;
  specialTerms?: string;
  remark: string;
};

export type COrderSkuPurchasePayload = {
  sourceType?: string;
  sourceId?: number;
  sourceOrderId?: number;
  studentId?: number;
  customerId?: number;
  customerName?: string;
  phone?: string;
  idCardNo?: string;
  sex?: string;
  wechat?: string;
  education?: string;
  city?: RegionCodePath;
  address?: string;
  siteId?: number;
  certificateId?: number;
  skuId: number;
  quantity?: number;
  amount?: number;
  dealPayMethod?: "ONLINE" | "SCAN_PAY" | "BANK_TRANSFER";
  businessSubjectId?: number;
  receiptAccountId?: number;
  remark?: string;
};

export type CDealStudentMatchItem = {
  id: number;
  studentNo?: string;
  studentName: string;
  phone?: string;
  idCardNo?: string;
  gender?: string;
  region?: string;
  isEmployed?: boolean;
  ownerId?: number;
};

export type CDealStudentMatchResult = {
  matched: boolean;
  conflict: boolean;
  message?: string;
  student?: CDealStudentMatchItem | null;
  phoneStudent?: CDealStudentMatchItem;
  idCardStudent?: CDealStudentMatchItem;
  matchType?: string;
};

export type CDealProductOption = {
  id: number;
  productCode: string;
  productName: string;
  certificateId: number;
  certificateName?: string;
  productType?: string;
  salePrice?: number;
  basePrice?: number;
  isAgreementPrice: boolean;
  status: string;
  feeComponents?: CourseProductFeeComponent[];
};

export type ReceiptAccountSnapshot = {
  id?: number;
  accountName?: string;
  bankName?: string;
  accountNoMasked?: string;
  accountType?: string;
  businessSubjectId?: number;
  businessSubjectName?: string;
  businessSubjectSnapshot?: Record<string, unknown>;
};

export type LeadAssignmentRecordItem = {
  id: number;
  legacyId?: number;
  leadId: number;
  leadName?: string;
  actionType: string;
  fromOwnerId?: number;
  toOwnerId?: number;
  reason?: string;
  content?: string;
  operatorId?: number;
  operatorName?: string;
  createdAt?: string;
};

export type EnterpriseItem = {
  id: number;
  enterpriseName: string;
  unifiedSocialCreditCode?: string;
  industry?: string;
  companySize?: string;
  city?: RegionCodePath;
  address?: string;
  customerLevel?: string;
  contactName?: string;
  contactPhone?: string;
  ownerId?: number;
  ownerName?: string;
  primaryContactId?: number;
  status: string;
  remark?: string;
  updatedAt?: string;
  opportunityCount?: number;
  projectCount?: number;
  metrics?: {
    activeContractCount: number;
    totalContractValue: number;
    activeProjectCount: number;
    totalTraineeCount: number;
  };
};

export type EnterpriseContactItem = {
  id: number;
  enterpriseId: number;
  name: string;
  position?: string;
  department?: string;
  phone?: string;
  email?: string;
  wechat?: string;
  communicationPreference?: string;
  isPrimary: boolean;
  contactFrequency: number;
  remark?: string;
  updatedAt?: string;
};

export type OpportunityItem = {
  id: number;
  opportunityName: string;
  enterpriseId: number;
  enterpriseName?: string;
  ownerId: number;
  ownerName?: string;
  source?: string;
  opportunityType?: string;
  certificateType?: string;
  estimatedAmount?: number;
  quoteAmount?: number;
  estimatedPeople?: number;
  probability?: number;
  stage: string;
  stageLabel?: string;
  stageStatus: string;
  currentStageEnteredAt?: string;
  expectedCloseDate?: string;
  needBidding: boolean;
  biddingStatus?: string;
  status: string;
  winAt?: string;
  lostAt?: string;
  lostReason?: string;
  competitorName?: string;
  reactivatable: boolean;
  contractId?: number;
  contractNo?: string;
  lastFollowTime?: string;
  nextFollowTime?: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type ProjectItem = {
  id: number;
  projectName: string;
  projectCode?: string;
  enterpriseId: number;
  enterpriseName?: string;
  ownerId: number;
  ownerName?: string;
  projectType: string;
  projectStage: string;
  projectStageLabel?: string;
  stageStatus: string;
  currentStageEnteredAt?: string;
  status: string;
  estimatedAmount?: number;
  actualAmount?: number;
  serviceTypes: string[];
  estimatedPeople?: number;
  actualPeople?: number;
  estimatedPeriod?: string;
  startDate?: string;
  plannedEndDate?: string;
  actualEndDate?: string;
  progressPercentage: number;
  budget?: number;
  actualCost?: number;
  profit?: number;
  profitRate?: number;
  teamMembers: number[];
  milestones: Array<Record<string, unknown>>;
  deliverables: Array<Record<string, unknown>>;
  closureSummary?: string;
  description?: string;
  lastFollowTime?: string;
  nextFollowTime?: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type FollowRecordItem = {
  id: number;
  bizType: string;
  bizId: number;
  bizName?: string;
  phone?: string;
  ownerId?: number;
  customerStatus?: string;
  stageCode?: string;
  recordType: string;
  followWay?: string;
  content: string;
  nextAction?: string;
  nextFollowTime?: string;
  attachments: FileAsset[];
  externalSource?: string;
  externalId?: string;
  externalPayload?: Record<string, unknown>;
  fromStage?: string;
  toStage?: string;
  createdBy: number;
  creatorName?: string;
  creatorAvatar?: string;
  createdAt?: string;
};

export type OpportunityContactItem = {
  id: number;
  opportunityId: number;
  contactId: number;
  contactName: string;
  position?: string;
  department?: string;
  phone?: string;
  email?: string;
  roleType?: string;
  influenceLevel?: string;
  attitude?: string;
  relationshipLevel?: string;
  isKeyPerson: boolean;
  isInsideSource: boolean;
  updatedAt?: string;
};

export type OpportunityIntelligenceRecordItem = {
  id: number;
  opportunityContactId: number;
  opportunityId: number;
  contactId: number;
  contactName: string;
  position?: string;
  department?: string;
  phone?: string;
  email?: string;
  opportunityName?: string;
  intelligenceTime?: string;
  intelligenceNote: string;
  sourceType?: string;
  creatorName?: string;
  creatorAvatar?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type OpportunityBiddingItem = {
  id: number;
  opportunityId: number;
  biddingName: string;
  tenderNo?: string;
  tenderCompany?: string;
  biddingType?: string;
  budgetAmount?: number;
  bidDeadline?: string;
  bidAmount?: number;
  status: string;
  statusLabel?: string;
  result?: string;
  tenderRequirements?: string;
  biddingDocuments: FileAsset[];
  competitors: Array<Record<string, unknown>>;
  lostReview?: Record<string, unknown>;
  isPeriodic: boolean;
  nextExpectedBiddingDate?: string;
  syncedLibraryId?: number;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type BiddingListItem = OpportunityBiddingItem & {
  enterpriseId?: number;
  opportunityName?: string;
  enterpriseName?: string;
  ownerId?: number;
  ownerName?: string;
  projectId?: number;
  projectName?: string;
  projectCode?: string;
  contractId?: number;
  contractNo?: string;
};

export type BiddingLibraryItem = {
  id: number;
  enterpriseId: number;
  enterpriseName?: string;
  projectType: string;
  biddingCycle?: string;
  biddingCycleLabel?: string;
  historicalBiddingMonths: number[];
  historicalBiddingMonthsLabel?: string;
  lastBiddingDate?: string;
  lastWinner?: string;
  estimatedAmountRange?: string;
  reminderDaysAdvance: number;
  reminderRecipients: number[];
  reminderRecipientNames: string[];
  relatedBids: number[];
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type ContractItem = {
  id: number;
  contractNo: string;
  contractName?: string;
  contractType?: string;
  subjectType?: string;
  entityId?: number;
  entityName?: string;
  entity?: ContractEntityItem | null;
  enterpriseId?: number;
  enterpriseName?: string;
  opportunityId?: number;
  opportunityName?: string;
  projectId?: number;
  projectName?: string;
  amount?: number;
  paidAmount?: number;
  currency?: string;
  signMethod?: string;
  status: string;
  statusLabel?: string;
  signDate?: string;
  startDate?: string;
  endDate?: string;
  validityYears?: number;
  autoRenew: boolean;
  ownerId?: number;
  ownerName?: string;
  attachments: FileAsset[];
  products?: Array<{
    productId: number;
    productNameSnapshot?: string;
    productPrice?: number;
    contractPrice?: number;
    channelBasePrice?: number;
    remark?: string;
  }>;
  approvalSummary?: {
    hasApproval: boolean;
    instance?: {
      id: number;
      instanceNo: string;
      status: string;
      currentNodeName?: string;
    } | null;
    canSubmit?: boolean;
    canEdit?: boolean;
    historyCount?: number;
    latestTask?: {
      id: number;
      status: string;
      assigneeName?: string;
      nodeName?: string;
    } | null;
  };
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type ContractEntityPayload = {
  entityType: string;
  entityName?: string;
  personName?: string;
  personPhone?: string;
  personIdType?: string;
  personIdNo?: string;
  organizationName?: string;
  organizationCreditCode?: string;
  contactName?: string;
  contactPhone?: string;
  remark?: string;
};

export type ContractEntityCreatePayload = ContractEntityPayload & {
  channelIds?: number[];
};

export type ContractEntityItem = {
  id: number;
  entityCode: string;
  entityType: string;
  entityName: string;
  channelId?: number;
  channelProductIds?: number[];
  enterpriseId?: number;
  personName?: string;
  personPhone?: string;
  organizationName?: string;
  organizationCreditCode?: string;
  contactName?: string;
  contactPhone?: string;
  status: string;
};

export type FollowSummaryItem = {
  stageCode: string;
  label: string;
  count: number;
};

export type EnterpriseListResponse = {
  items: EnterpriseItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    activeCount: number;
    highValueCount: number;
    totalContractValue: number;
  };
};

export type OpportunityListResponse = {
  items: OpportunityItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    pipelineAmount: number;
    openCount: number;
    wonRate: number;
  };
  stageSummary: FollowSummaryItem[];
};

export type ProjectListResponse = {
  items: ProjectItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    deliveryCount: number;
    closureCount: number;
    estimatedAmount: number;
  };
  stageSummary: FollowSummaryItem[];
};

export type BiddingListResponse = {
  items: BiddingListItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    inProgressCount: number;
    wonCount: number;
    wonRate: number;
    lostCount: number;
  };
};

export type BiddingLibraryListResponse = {
  items: BiddingLibraryItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    yearlyCount: number;
    biYearlyCount: number;
    focusThisMonthCount: number;
  };
  reminders: BiddingLibraryItem[];
};

export type ContractListResponse = {
  items: ContractItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    signedCount: number;
    pendingCount: number;
    expiringCount: number;
  };
};

export type CLeadListResponse = {
  items: CLeadItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    todayNew: number;
    pendingFollow: number;
    poolCount: number;
    channelSummary?: Array<{
      channel: string;
      count: number;
    }>;
    channelStats?: {
      todayNew: number;
      weekNew: number;
      pending: number;
      assigned: number;
      conversionRate: number;
    } | null;
  };
};

export type CCustomerListResponse = {
  items: CCustomerItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    activeCount: number;
    pendingFollow: number;
  };
};

export type COrderListResponse = {
  items: COrderItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    paidCount: number;
    unpaidCount: number;
    totalAmount: number;
    paidAmount: number;
    statusCounts?: Record<string, number>;
  };
};

export type CContractListResponse = {
  items: CContractItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    pendingReview: number;
    approved: number;
    signed: number;
  };
};

export type CPaymentListResponse = {
  items: CPaymentRecordItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    totalAmount: number;
  };
};

export type CContractTemplateItem = {
  id: number;
  templateCode: string;
  templateName: string;
  content: string;
  variablesSchema?: Array<{ code: string; name: string; required?: boolean }>;
  versionNo?: string;
  publishedAt?: string;
  isDefault: boolean;
  status: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type CContractTemplateListResponse = {
  items: CContractTemplateItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type CContractTemplateVersionItem = {
  id: number;
  templateId: number;
  versionNo: string;
  templateName: string;
  content: string;
  variablesSchema?: Array<{ code: string; name: string; required?: boolean }>;
  status: string;
  publishedAt?: string;
  publishedBy?: number;
  remark?: string;
  createdAt?: string;
};

export type CContractTemplateVariable = {
  code: string;
  name: string;
  required?: boolean;
  source?: string;
  group?: string;
};

export type CContractTemplateVariableFieldGroup = {
  group: string;
  fields: CContractTemplateVariable[];
};

export type CLeadDetailResponse = {
  lead: CLeadItem;
  followRecords: FollowRecordItem[];
  assignmentRecords: LeadAssignmentRecordItem[];
  relatedCustomer?: CCustomerItem | null;
  relatedStudents: CRelatedStudentItem[];
  dealOrders: COrderItem[];
  contracts: CContractItem[];
  confirmDealEnabled: boolean;
};

export type CCustomerDetailResponse = {
  customer: CCustomerItem;
  followRecords: FollowRecordItem[];
  relatedLeads: CLeadItem[];
  dealOrders: COrderItem[];
  contracts: CContractItem[];
  confirmDealEnabled: boolean;
};

export type FollowReminderItem = {
  id: number;
  bizType: string;
  bizId: number;
  bizName: string;
  title?: string;
  phone?: string;
  ownerId?: number;
  ownerName?: string;
  nextFollowTime?: string;
  reminderType: string;
  reminderContent?: string;
  customerStatus?: string;
  isThisWeek?: boolean;
};

export type CFollowReminderResponse = {
  items: FollowReminderItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    overdue: number;
    today: number;
    tomorrow: number;
    future: number;
    week: number;
  };
};

export type LeadAssignmentListResponse = {
  items: LeadAssignmentRecordItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type CFollowRecordListResponse = {
  items: Array<FollowRecordItem & { bizName?: string }>;
  page: number;
  pageSize: number;
  total: number;
  stats: {
    monthCount: number;
    todayCount: number;
    avgCustomerFollowCount: number;
    phoneRate: number;
  };
};

export type CrmLeadRule = {
  id: number;
  autoAssignEnabled: boolean;
  autoAssignStrategy: string;
  recycleEnabled: boolean;
  noFollowRecycleDays: number;
  noFollowRecycleReason?: string;
  maxClaimPerDay: number;
  maxOwnedLeads: number;
  claimCooldownMinutes: number;
  notifyEnabled: boolean;
  notifyBeforeMinutes: number;
  settings?: Record<string, unknown>;
  remark?: string;
  updatedAt?: string;
};

export type ReceiptAccountItem = {
  id: number;
  businessSubjectId?: number;
  businessSubjectName?: string;
  businessSubjectSnapshot?: Record<string, unknown>;
  accountName: string;
  bankName?: string;
  accountNoMasked?: string;
  accountType: string;
  isDefault: boolean;
  status: string;
  remark?: string;
  createdBy?: number;
  updatedBy?: number;
  createdAt?: string;
  updatedAt?: string;
};

export type ReceiptAccountPayload = {
  businessSubjectId: number;
  accountName: string;
  bankName?: string;
  accountNo: string;
  accountType: string;
  isDefault: boolean;
  status: string;
  remark?: string;
};

export type ReceiptAccountUpdatePayload = Omit<ReceiptAccountPayload, "accountNo"> & {
  accountNo?: string;
};

export type ReceiptAccountListResponse = {
  items: ReceiptAccountItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type InvoiceSubjectItem = {
  id?: number;
  subjectCode?: string;
  subjectName: string;
  shortName?: string;
  legalPerson?: string;
  businessLicenseNo?: string;
  registeredAddress?: string;
  registeredPhone?: string;
  bankName?: string;
  bankAccount?: string;
  bankAccountName?: string;
  sellerTaxNo: string;
  taxUserName?: string;
  orgCode?: string;
  businessCode?: string;
  normalInvoiceTypeCode: string;
  specialInvoiceTypeCode: string;
  defaultTaxRate: number;
  goodsCode: string;
  invoiceTerminalCode?: string;
  taxDiskNo?: string;
  drawer?: string;
  checker?: string;
  payee?: string;
  sellerAddress?: string;
  sellerPhone?: string;
  sellerBankName?: string;
  sellerBankAccount?: string;
  paperInvoiceFlag: string;
  autoSendPdfToStudent: boolean;
  isDefault: boolean;
  sortOrder: number;
  status: string;
  remark?: string;
};

export type InvoiceSubjectSettings = {
  subjects: string[];
  items: InvoiceSubjectItem[];
};

export type BusinessSubjectItem = InvoiceSubjectItem;

export type BusinessSubjectListResponse = {
  items: BusinessSubjectItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type PaymentChannelConfigItem = {
  id?: number;
  businessSubjectId: number;
  businessSubjectName?: string;
  receiptAccountId?: number;
  receiptAccountName?: string;
  receiptAccountSnapshot?: Record<string, unknown>;
  configCode?: string;
  configName: string;
  channelType: string;
  merchantNo?: string;
  terminalNo?: string;
  msgSrcId?: string;
  notifyUrl?: string;
  returnUrl?: string;
  settings?: Record<string, unknown>;
  isDefault: boolean;
  status: string;
  sortOrder: number;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type PaymentChannelConfigListResponse = {
  items: PaymentChannelConfigItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type SystemTagGroup = {
  id: number;
  legacyId?: number;
  groupName: string;
  module: string;
  modules?: string[];
  moduleLabel?: string;
  sort: number;
  status: string;
  tagCount: number;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type SystemTag = {
  id: number;
  groupId: number;
  legacyId?: number;
  tagName: string;
  color: string;
  sort: number;
  status: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type SystemTagOptionGroup = SystemTagGroup & {
  tags: SystemTag[];
};

export type SystemTagGroupPayload = {
  groupName: string;
  module: string[];
  sort: number;
  status: string;
  remark?: string;
};

export type SystemTagPayload = {
  tagName: string;
  color: string;
  sort: number;
  status: string;
  remark?: string;
};

export type FieldManagementOption = {
  id: number;
  fieldDefinitionId: number;
  legacyId?: number;
  optionValue: string;
  optionLabel: string;
  color?: string;
  extra?: Record<string, unknown>;
  sort: number;
  status: string;
  remark?: string;
  updatedAt?: string;
};

export type FieldDefinitionItem = {
  id: number;
  fieldCode: string;
  fieldName: string;
  bizType: string;
  sourceType: string;
  isSystem: boolean;
  sort: number;
  status: string;
  remark?: string;
  updatedAt?: string;
  options: FieldManagementOption[];
};

export type FieldDefinitionListResponse = {
  items: FieldDefinitionItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type EnterpriseDetailResponse = {
  enterprise: EnterpriseItem;
  contacts: EnterpriseContactItem[];
  opportunityContacts: OpportunityContactItem[];
  opportunityIntelligenceRecords?: OpportunityIntelligenceRecordItem[];
  opportunities: OpportunityItem[];
  projects: ProjectItem[];
  recentFollowRecords: FollowRecordItem[];
  summary: {
    opportunityCount: number;
    projectCount: number;
    wonOpportunityCount: number;
    activeProjectCount: number;
    activeContractCount: number;
    totalContractValue: number;
    totalTraineeCount: number;
  };
};

export type OpportunityDetailResponse = {
  opportunity: OpportunityItem;
  enterprise: EnterpriseItem;
  opportunityContract?: ContractItem | null;
  contacts: OpportunityContactItem[];
  opportunityIntelligenceRecords?: OpportunityIntelligenceRecordItem[];
  biddings: OpportunityBiddingItem[];
  relatedProjects: ProjectItem[];
  followRecords: FollowRecordItem[];
  followSummary: FollowSummaryItem[];
};

export type ProjectDetailResponse = {
  project: ProjectItem;
  enterprise: EnterpriseItem;
  relatedOpportunities: OpportunityItem[];
  followRecords: FollowRecordItem[];
  followSummary: FollowSummaryItem[];
};

export type ContractApprovalRecordItem = {
  id: number;
  instanceNo: string;
  title: string;
  status: string;
  currentNodeName?: string;
  submittedAt?: string;
  finishedAt?: string;
  latestAction?: string;
  latestActionLabel?: string;
  latestActionAt?: string;
  createdAt?: string;
};

export type ContractProductItem = {
  id: number;
  contractId: number;
  productId: number;
  productNameSnapshot: string;
  productPrice?: number;
  contractPrice?: number;
  channelBasePrice: number;
  sort: number;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type ContractChannelItem = {
  id: number;
  channelCode: string;
  channelName: string;
  channelType: string;
  sourceType: string;
  sourceId?: number;
  approvalStatus: string;
  status: string;
  productPrices: Array<{
    id: number;
    productId: number;
    productNameSnapshot: string;
    basePrice: number;
    sourceType: string;
    sourceId?: number;
    status: string;
  }>;
};

export type ContractDetailResponse = {
  contract: ContractItem;
  enterprise?: EnterpriseItem | null;
  opportunity?: OpportunityItem | null;
  primaryContact?: EnterpriseContactItem | null;
  project?: ProjectItem | null;
  products: ContractProductItem[];
  channel?: ContractChannelItem | null;
  relatedOrders?: COrderItem[];
  relatedOrderTotal?: number;
  approvalRecords: ContractApprovalRecordItem[];
};

export type ContractRelatedOrderListResponse = {
  items: COrderItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type EnterpriseFormPayload = {
  enterpriseName: string;
  unifiedSocialCreditCode?: string;
  industry?: string;
  companySize?: string;
  city?: RegionCodePath;
  address?: string;
  customerLevel?: string;
  contactName?: string;
  contactPhone?: string;
  ownerId?: number;
  status: string;
  remark?: string;
};

export type EnterpriseContactFormPayload = {
  enterpriseId: number;
  name: string;
  position?: string;
  department?: string;
  phone?: string;
  email?: string;
  wechat?: string;
  communicationPreference?: string;
  isPrimary: boolean;
  contactFrequency: number;
  remark?: string;
};

export type OpportunityFormPayload = {
  opportunityName: string;
  enterpriseId: number;
  ownerId: number;
  source?: string;
  opportunityType?: string;
  certificateType?: string;
  estimatedAmount?: number;
  quoteAmount?: number;
  estimatedPeople?: number;
  probability?: number;
  expectedCloseDate?: string;
  needBidding: boolean;
  biddingStatus?: string;
  remark?: string;
};

export type StageChangePayload = {
  toStage: string;
  changeReason?: string;
  lostReason?: string;
  competitorName?: string;
  reactivatable?: boolean;
};

export type FollowRecordPayload = {
  followWay?: string;
  content: string;
  nextAction?: string;
  nextFollowTime?: string;
  attachments?: FileAsset[];
};

export type OpportunityContactFormPayload = {
  contactId: number;
  roleType?: string;
  influenceLevel?: string;
  attitude?: string;
  relationshipLevel?: string;
  isKeyPerson: boolean;
  isInsideSource: boolean;
};

export type OpportunityIntelligenceRecordFormPayload = {
  opportunityContactId: number;
  intelligenceTime?: string;
  intelligenceNote: string;
};

export type OpportunityBiddingFormPayload = {
  biddingName: string;
  tenderNo?: string;
  tenderCompany?: string;
  biddingType?: string;
  budgetAmount?: number;
  bidDeadline?: string;
  bidAmount?: number;
  status: string;
  result?: string;
  tenderRequirements?: string;
  biddingDocuments: FileAsset[];
  competitors: Array<Record<string, unknown>>;
  lostReview?: Record<string, unknown>;
  isPeriodic: boolean;
  nextExpectedBiddingDate?: string;
  remark?: string;
};

export type ContractFormPayload = {
  contractNo?: string;
  contractName: string;
  contractType: string;
  subjectType?: string;
  entityId?: number;
  entityPayload?: ContractEntityPayload;
  enterpriseId?: number;
  opportunityId?: number;
  opportunityName?: string;
  projectId?: number;
  amount?: number;
  paidAmount?: number;
  currency?: string;
  status?: string;
  signDate?: string;
  startDate?: string;
  endDate?: string;
  validityYears?: number;
  autoRenew: boolean;
  ownerId?: number;
  attachments?: FileAsset[];
  products?: Array<{
    productId: number;
    productPrice?: number;
    contractPrice: number;
    channelBasePrice?: number;
    remark?: string;
  }>;
  remark?: string;
};

export type BiddingLibraryFormPayload = {
  enterpriseId: number;
  projectType: string;
  biddingCycle?: string;
  historicalBiddingMonths: number[];
  lastBiddingDate?: string;
  lastWinner?: string;
  estimatedAmountRange?: string;
  reminderDaysAdvance: number;
  reminderRecipients: number[];
  relatedBids: number[];
  remark?: string;
};

export type BiddingLibraryFromBiddingPayload = {
  biddingCycle?: string;
  historicalBiddingMonths: number[];
  lastWinner?: string;
  estimatedAmountRange?: string;
  reminderDaysAdvance: number;
  reminderRecipients: number[];
  remark?: string;
};

export type BiddingDetailResponse = {
  bidding: BiddingListItem;
  opportunity: OpportunityItem;
  enterprise: EnterpriseItem;
  relatedProjects: ProjectItem[];
  relatedContracts: ContractItem[];
  libraryItem?: BiddingLibraryItem | null;
};

export type ProjectFormPayload = {
  projectName: string;
  projectCode?: string;
  enterpriseId: number;
  ownerId: number;
  projectType: string;
  estimatedAmount?: number;
  actualAmount?: number;
  serviceTypes: string[];
  estimatedPeople?: number;
  actualPeople?: number;
  estimatedPeriod?: string;
  startDate?: string;
  plannedEndDate?: string;
  actualEndDate?: string;
  progressPercentage: number;
  budget?: number;
  actualCost?: number;
  profit?: number;
  profitRate?: number;
  teamMembers: number[];
  milestones?: Array<Record<string, unknown>>;
  deliverables?: Array<Record<string, unknown>>;
  closureSummary?: string;
  description?: string;
  opportunityIds: number[];
  remark?: string;
};

export type CLeadFormPayload = {
  leadName: string;
  phone?: string;
  sex?: string;
  age?: number;
  education?: string;
  wechat?: string;
  customerType?: string;
  city?: RegionCodePath;
  address?: string;
  sourceCode?: string;
  channel?: string;
  channelDetail?: string;
  stage?: string;
  ownerId?: number;
  clueLevel?: string;
  mediaSource?: string;
  certificateId?: number;
  certificateIds?: number[];
  profession?: string;
  tags?: CrmTagSnapshot[];
  remark?: string;
};

export type CCustomerFormPayload = {
  customerName: string;
  phone?: string;
  idCardNo?: string;
  customerType?: string;
  ownerId?: number;
  sex?: string;
  age?: number;
  wechat?: string;
  city?: RegionCodePath;
  address?: string;
  email?: string;
  companyName?: string;
  education?: string;
  lifecycleStage?: string;
  sourceCode?: string;
  status: string;
  tags?: CrmTagSnapshot[];
  remark?: string;
};

export type LeadRulePayload = Omit<CrmLeadRule, "id" | "updatedAt">;

export type FieldDefinitionPayload = {
  fieldCode?: string;
  fieldName: string;
  bizType: string;
  sourceType?: string;
  isSystem: boolean;
  sort: number;
  status: string;
  remark?: string;
};

export type FieldOptionPayload = {
  optionValue: string;
  optionLabel: string;
  color?: string;
  extra?: Record<string, unknown>;
  sort: number;
  status: string;
  remark?: string;
};

export type FieldOptionSortPayload = {
  optionIds: number[];
};

export type CPaymentRecordPayload = {
  orderId: number;
  amount: number;
  payMethod?: string;
  transactionNo?: string;
  paidAt?: string;
  remark?: string;
};

export type CContractTemplatePayload = {
  templateName: string;
  templateCode?: string;
  content: string;
  variablesSchema?: CContractTemplateVariable[];
  isDefault?: boolean;
  status: string;
  remark?: string;
};

export type CContractSignInitiation = {
  contract: CContractItem;
  signUrl: string;
  expiresAt?: string;
};

export type PublicCContractSigning = {
  id: number;
  contractNo: string;
  contractName: string;
  orderNo?: string;
  customerName?: string;
  phone?: string;
  amount?: number;
  unpaidAmount?: number;
  payable?: boolean;
  content: string;
  contentHash: string;
  status: string;
  signStatus: string;
  signedAt?: string;
  signUrlExpiresAt?: string;
};

export type PublicContractPayment = {
  paymentOrderId: number;
  paymentNo: string;
  billNo: string;
  billDate: string;
  billQRCode?: string;
  paymentUrl?: string;
  expireAt?: string;
  status: string;
  orderId: number;
  orderNo: string;
};

export async function fetchCrmMetaOptions() {
  const response =
    await apiClient.get<ApiResponse<CrmMetaOptions>>("/api/admin/crm/meta-options");
  return response.data.data;
}

export async function fetchCCrmMetaOptions() {
  const response =
    await apiClient.get<ApiResponse<CCrmMetaOptions>>("/api/admin/crm/c-meta-options");
  return response.data.data;
}

/** 获取 AI 手机客户线索负责人选项。 */
export async function fetchAiPhoneCustomerLeadOwnerOptions(params?: {
  keyword?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<AiPhoneOwnerOptionsResponse>>(
    "/api/admin/ai-phone/customer-leads/owner-options",
    { params },
  );
  return response.data.data;
}

export async function fetchCFieldOptions() {
  const response = await apiClient.get<ApiResponse<FieldOptionGroups>>(
    "/api/admin/crm/c-leads/options",
  );
  return response.data.data;
}

export type CLeadQueryParams = {
  keyword?: string;
  channel?: string;
  stage?: string;
  dealStatus?: string;
  followStatus?: string;
  assignStatus?: string;
  ownerId?: number;
  city?: string;
  workTypeId?: number;
  workLevelId?: number;
  workDirectionId?: number;
  createdFrom?: string;
  createdTo?: string;
  tagIds?: string;
  page?: number;
  pageSize?: number;
};

export async function fetchCLeads(params?: CLeadQueryParams) {
  const response = await apiClient.get<ApiResponse<CLeadListResponse>>(
    "/api/admin/crm/c-leads",
    { params },
  );
  return response.data.data;
}

export async function exportCLeads(params?: Omit<CLeadQueryParams, "page" | "pageSize">) {
  const response = await apiClient.get<Blob>("/api/admin/crm/c-leads/export", {
    params,
    responseType: "blob",
  });
  return response.data;
}

export async function fetchCLeadPool(params?: {
  keyword?: string;
  channel?: string;
  stage?: string;
  dealStatus?: string;
  followStatus?: string;
  city?: string;
  workTypeId?: number;
  workLevelId?: number;
  workDirectionId?: number;
  createdFrom?: string;
  createdTo?: string;
  tagIds?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<CLeadListResponse>>(
    "/api/admin/crm/c-leads/pool",
    { params },
  );
  return response.data.data;
}

export async function createCLead(payload: CLeadFormPayload) {
  const response = await apiClient.post<ApiResponse<CLeadItem>>(
    "/api/admin/crm/c-leads",
    payload,
  );
  return response.data.data;
}

export async function updateCLead(id: number, payload: CLeadFormPayload) {
  const response = await apiClient.put<ApiResponse<CLeadItem>>(
    `/api/admin/crm/c-leads/${id}`,
    payload,
  );
  return response.data.data;
}

export async function updateCLeadStage(id: number, stage: string) {
  const response = await apiClient.put<ApiResponse<CLeadItem>>(
    `/api/admin/crm/c-leads/${id}/stage`,
    { stage },
  );
  return response.data.data;
}

export async function fetchCLeadDetail(id: number) {
  const response = await apiClient.get<ApiResponse<CLeadDetailResponse>>(
    `/api/admin/crm/c-leads/${id}`,
  );
  return response.data.data;
}

export async function assignCLead(id: number, payload: { ownerId: number; reason?: string }) {
  const response = await apiClient.post<ApiResponse<CLeadItem>>(
    `/api/admin/crm/c-leads/${id}/assign`,
    payload,
  );
  return response.data.data;
}

export async function batchAssignCLeads(payload: { leadIds: number[]; ownerId: number; reason: string }) {
  const response = await apiClient.post<ApiResponse<{ assignedCount: number }>>(
    "/api/admin/crm/c-leads/batch-assign",
    payload,
  );
  return response.data.data;
}

export async function batchReleaseCLeads(payload: { leadIds: number[]; reason: string; poolMethod?: string }) {
  const response = await apiClient.post<ApiResponse<{ releasedCount: number }>>(
    "/api/admin/crm/c-leads/batch-release",
    payload,
  );
  return response.data.data;
}

export type AiPhoneSyncResult = {
  requestedCount: number;
  submittedCount: number;
  skippedCount: number;
  importedCount: number;
  createdCount: number;
  updatedCount: number;
  failedCount: number;
  assignedCount: number;
  skippedItems: Array<{ id: number; name: string; reason: string }>;
};

export async function syncCLeadsToAiPhone(ids: number[]) {
  const response = await apiClient.post<ApiResponse<AiPhoneSyncResult>>(
    "/api/admin/crm/c-leads/sync/ai-phone",
    { ids },
  );
  return response.data.data;
}

export async function claimCLead(id: number) {
  const response = await apiClient.post<ApiResponse<CLeadItem>>(
    `/api/admin/crm/c-leads/${id}/claim`,
  );
  return response.data.data;
}

export type BatchClaimCLeadsResult = {
  claimedCount: number;
  failedCount: number;
  failedItems: Array<{ id: number; name: string; reason: string }>;
};

export async function batchClaimCLeads(leadIds: number[]) {
  const response = await apiClient.post<ApiResponse<BatchClaimCLeadsResult>>(
    "/api/admin/crm/c-leads/batch-claim",
    { leadIds },
  );
  return response.data.data;
}

export async function releaseCLead(id: number, payload: { reason: string; poolMethod?: string }) {
  const response = await apiClient.post<ApiResponse<CLeadItem>>(
    `/api/admin/crm/c-leads/${id}/release`,
    payload,
  );
  return response.data.data;
}

export async function updateCLeadReminder(id: number, payload: { nextFollowTime: string; reminderContent: string }) {
  const response = await apiClient.put<ApiResponse<CLeadItem>>(
    `/api/admin/crm/c-leads/${id}/reminder`,
    payload,
  );
  return response.data.data;
}

export async function createCLeadFollowRecord(id: number, payload: FollowRecordPayload) {
  const response = await apiClient.post<ApiResponse<FollowRecordItem>>(
    `/api/admin/crm/c-leads/${id}/follow-records`,
    payload,
  );
  return response.data.data;
}

export async function fetchCLeadAssignments(params?: {
  keyword?: string;
  actionType?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<LeadAssignmentListResponse>>(
    "/api/admin/crm/c-leads/assignments",
    { params },
  );
  return response.data.data;
}

export type CCustomerQueryParams = {
  keyword?: string;
  status?: string;
  ownerId?: number;
  city?: string;
  tagIds?: string;
  createdFrom?: string;
  createdTo?: string;
  page?: number;
  pageSize?: number;
};

export async function fetchCCustomers(params?: CCustomerQueryParams) {
  const response = await apiClient.get<ApiResponse<CCustomerListResponse>>(
    "/api/admin/crm/c-customers",
    { params },
  );
  return response.data.data;
}

export async function exportCCustomers(params?: Omit<CCustomerQueryParams, "page" | "pageSize">) {
  const response = await apiClient.get<Blob>("/api/admin/crm/c-customers/export", {
    params,
    responseType: "blob",
  });
  return response.data;
}

export async function createCCustomer(payload: CCustomerFormPayload) {
  const response = await apiClient.post<ApiResponse<CCustomerItem>>(
    "/api/admin/crm/c-customers",
    payload,
  );
  return response.data.data;
}

export async function updateCCustomer(id: number, payload: CCustomerFormPayload) {
  const response = await apiClient.put<ApiResponse<CCustomerItem>>(
    `/api/admin/crm/c-customers/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchCCustomerDetail(id: number) {
  const response = await apiClient.get<ApiResponse<CCustomerDetailResponse>>(
    `/api/admin/crm/c-customers/${id}`,
  );
  return response.data.data;
}

export async function createCCustomerFollowRecord(id: number, payload: FollowRecordPayload) {
  const response = await apiClient.post<ApiResponse<FollowRecordItem>>(
    `/api/admin/crm/c-customers/${id}/follow-records`,
    payload,
  );
  return response.data.data;
}

export async function syncCCustomersToAiPhone(ids: number[]) {
  const response = await apiClient.post<ApiResponse<AiPhoneSyncResult>>(
    "/api/admin/crm/c-customers/sync/ai-phone",
    { ids },
  );
  return response.data.data;
}

export async function fetchCFollowRecords(params?: {
  bizType?: string;
  keyword?: string;
  followWay?: string;
  resultStatus?: string;
  followDate?: string;
  followDateFrom?: string;
  followDateTo?: string;
  ownerId?: number;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<CFollowRecordListResponse>>(
    "/api/admin/crm/c-follow-records",
    { params },
  );
  return response.data.data;
}

export async function fetchCFollowReminders(params?: {
  reminderType?: string;
  bizType?: string;
  ownerId?: number;
  reminderDate?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<CFollowReminderResponse>>(
    "/api/admin/crm/c-follow-reminders",
    { params },
  );
  return response.data.data;
}

export async function confirmCDeal(payload: CConfirmDealPayload) {
  const response = await apiClient.post<ApiResponse<{
    order: COrderItem;
    contract?: CContractItem | null;
    requiresApproval: boolean;
  }>>("/api/admin/crm/c-deals/confirm", payload);
  return response.data.data;
}

export async function createCOrderSkuPurchase(payload: COrderSkuPurchasePayload) {
  const response = await apiClient.post<ApiResponse<{
    order: COrderItem;
    customer?: CCustomerItem;
    studentId?: number;
  }>>("/api/admin/crm/c-deals/sku-purchases", payload);
  return response.data.data;
}

export async function fetchCDealProductOptions(params?: {
  keyword?: string;
  studentId?: number;
  phone?: string;
  idCardNo?: string;
  limit?: number;
}) {
  const response = await apiClient.get<ApiResponse<CDealProductOption[]>>(
    "/api/admin/crm/c-deals/product-options",
    { params },
  );
  return response.data.data;
}

export async function fetchCDealStudentMatch(params: { phone?: string; idCardNo?: string }) {
  const response = await apiClient.get<ApiResponse<CDealStudentMatchResult>>(
    "/api/admin/crm/c-deals/student-match",
    { params },
  );
  return response.data.data;
}

export type CDealQueryParams = {
  keyword?: string;
  status?: string;
  paymentStatus?: string;
  invoiceStatus?: string;
  paymentBusinessSubjectId?: number;
  companyId?: number;
  siteId?: number;
  channelId?: number;
  productId?: number;
  certificateId?: number;
  workTypeId?: number;
  workLevelId?: number;
  workDirectionId?: number;
  ownerId?: number;
  teacherId?: number;
  hasInvoice?: boolean;
  createdAtStart?: string;
  createdAtEnd?: string;
  paidAtStart?: string;
  paidAtEnd?: string;
  sortField?: "createdAt";
  sortOrder?: "ascend" | "descend";
  page?: number;
  pageSize?: number;
};

export async function fetchCDeals(params?: CDealQueryParams) {
  const response = await apiClient.get<ApiResponse<COrderListResponse>>(
    "/api/admin/crm/c-deals",
    { params },
  );
  return response.data.data;
}

export async function exportCDeals(params?: Omit<CDealQueryParams, "page" | "pageSize">) {
  const response = await apiClient.get<Blob>("/api/admin/crm/c-deals/export", {
    params,
    responseType: "blob",
  });
  return response.data;
}

export type CDealImportRowPayload = {
  rowNo: number;
  customerName?: string;
  phone?: string;
  idCardNo?: string;
  sexLabel?: string;
  education?: string;
  studentRegionTypeLabel?: string;
  isEmployed?: boolean;
  siteName?: string;
  channelName?: string;
  trainingFeeAmount?: number;
  appraisalFeeAmount?: number;
  productName?: string;
  dealPayMethodLabel?: string;
  businessSubjectName?: string;
  serviceFirst?: boolean;
  fundLedgerNo?: string;
  remark?: string;
};

export type CDealImportResultRow = {
  rowNo: number;
  status: "PENDING" | "SUCCESS" | "FAILED";
  orderId?: number;
  orderNo?: string;
  errors: string[];
};

export type CDealImportResult = {
  total: number;
  successCount: number;
  failedCount: number;
  importedOrderIds: number[];
  approvalInstanceIds?: number[];
  rows: CDealImportResultRow[];
};

export async function downloadCDealImportTemplate() {
  const response = await apiClient.get<Blob>("/api/admin/crm/c-deals/import-template", {
    responseType: "blob",
  });
  return response.data;
}

export async function importCDeals(rows: CDealImportRowPayload[]) {
  const response = await apiClient.post<ApiResponse<CDealImportResult>>(
    "/api/admin/crm/c-deals/import",
    { rows },
  );
  return response.data.data;
}

export async function fetchCDealDetail(id: number) {
  const response = await apiClient.get<ApiResponse<{
    order: COrderItem;
    feeItems: COrderFeeItem[];
    productDetail?: CDealProductDetail;
    relatedSkuPurchaseItems?: COrderSkuItem[];
    advancePayments?: AppraisalFeeAdvancePaymentItem[];
    advancePaymentOrders?: AppraisalFeeAdvancePaymentItem[];
    studentReplacement?: COrderStudentReplacementSummary | null;
    productChangeRelation?: COrderProductChangeRelationSummary | null;
    questionEntitlementSnapshots?: COrderQuestionEntitlementSnapshot[];
  }>>(`/api/admin/crm/c-deals/${id}`);
  return response.data.data;
}

export async function refreshCDealHanlianSync(id: number) {
  const response = await apiClient.post<ApiResponse<CPaymentHanlianSyncLog>>(
    `/api/admin/crm/c-deals/${id}/hanlian-sync`,
  );
  return response.data.data;
}

export async function fetchCDealHanlianSyncLogs(id: number, params?: { page?: number; pageSize?: number }) {
  const response = await apiClient.get<ApiResponse<CPaymentHanlianSyncLog>>(
    `/api/admin/crm/c-deals/${id}/hanlian-sync`,
    { params },
  );
  return response.data.data;
}

export async function fetchCDealHanlianSyncLogDetail(id: number, syncRecordId: number) {
  const response = await apiClient.get<ApiResponse<CPaymentHanlianSyncLog>>(
    `/api/admin/crm/c-deals/${id}/hanlian-sync/${syncRecordId}`,
  );
  return response.data.data;
}

export async function simulateCDealPayment(id: number) {
  const response = await apiClient.post<ApiResponse<{
    order: COrderItem;
    studentId: number;
    paymentId: number;
  }>>(`/api/admin/crm/c-deals/${id}/simulate-payment`);
  return response.data.data;
}

export async function cancelCDealOrder(id: number, payload: { reason: string }) {
  const response = await apiClient.post<ApiResponse<{ order: COrderItem }>>(
    `/api/admin/crm/c-deals/${id}/cancel`,
    payload,
  );
  return response.data.data;
}

export async function createCDealPaymentQrCode(
  id: number,
  payload?: ChinaumsPaymentQrCodePayload,
) {
  const response = await apiClient.post<ApiResponse<ChinaumsPaymentOrderStatus>>(
    `/api/admin/crm/c-deals/${id}/payment/qrcode`,
    payload ?? {},
  );
  return response.data.data;
}

export async function checkCDealPaymentQrCode(
  id: number,
  payload?: ChinaumsPaymentQrCodePayload,
) {
  const response = await apiClient.get<ApiResponse<{
    supported: boolean;
    businessSubjectId?: number;
    businessSubjectName?: string;
    paymentConfigId?: number;
  }>>(
    `/api/admin/crm/c-deals/${id}/payment/qrcode/check`,
    { params: payload ?? {} },
  );
  return response.data.data;
}

export async function refreshCDealPaymentQrCode(
  id: number,
  payload?: ChinaumsPaymentQrCodePayload,
) {
  const response = await apiClient.post<ApiResponse<ChinaumsPaymentOrderStatus>>(
    `/api/admin/crm/c-deals/${id}/payment/qrcode/refresh`,
    payload ?? {},
  );
  return response.data.data;
}

export async function createBatchCDealPaymentQrCode(payload: {
  orderIds: number[];
  businessSubjectId?: number;
  expireMinutes?: number;
  remark?: string;
}) {
  const response = await apiClient.post<ApiResponse<{
    paymentOrderId: number;
    paymentNo: string;
    billNo: string;
    billDate: string;
    billQRCode?: string;
    expireAt?: string;
    status: string;
    amountCent?: number;
    orders: COrderItem[];
  }>>("/api/admin/crm/c-deals/payment/qrcode/batch", payload);
  return response.data.data;
}

export async function fetchCDealPaymentStatus(id: number) {
  const response = await apiClient.get<ApiResponse<ChinaumsPaymentOrderStatus>>(
    `/api/admin/crm/c-deals/${id}/payment/status`,
  );
  return response.data.data;
}

export async function fetchCOrderRefundable(id: number) {
  const response = await apiClient.get<ApiResponse<COrderRefundable>>(
    `/api/admin/crm/c-deals/${id}/refundable`,
  );
  return response.data.data;
}

export async function fetchCOrderRefundHistory(id: number) {
  const response = await apiClient.get<ApiResponse<COrderRefundHistory>>(
    `/api/admin/crm/c-deals/${id}/refund-history`,
  );
  return response.data.data;
}

export async function fetchCOrderApprovalHistory(id: number) {
  const response = await apiClient.get<ApiResponse<COrderApprovalHistory>>(
    `/api/admin/crm/c-deals/${id}/approval-history`,
  );
  return response.data.data;
}

export async function fetchCOrderLedgerRecords(id: number) {
  const response = await apiClient.get<ApiResponse<COrderLedgerRecords>>(
    `/api/admin/crm/c-deals/${id}/ledger-records`,
  );
  return response.data.data;
}

export async function previewCOrderProductChange(id: number, targetProductId: number, sourceKeyword?: string) {
  const response = await apiClient.get<ApiResponse<COrderProductChangePreview>>(
    `/api/admin/crm/c-deals/${id}/product-change/preview`,
    { params: { targetProductId, sourceKeyword } },
  );
  return response.data.data;
}

export async function createCOrderProductChangeApplication(
  id: number,
  payload: {
    targetProductId: number;
    internalReferrerId?: number;
    dealPrice?: number;
    discountAmount?: number;
    discountReason?: string;
    changeReason: string;
    dealPayMethod?: "ONLINE" | "SCAN_PAY" | "BANK_TRANSFER";
    businessSubjectId?: number;
    receiptAccountId?: number;
    fundLedgerId?: number;
    sourceKeyword?: string;
    remark?: string;
  },
) {
  const response = await apiClient.post<ApiResponse<COrderProductChangeApplication>>(
    `/api/admin/crm/c-deals/${id}/product-change-applications`,
    payload,
  );
  return response.data.data;
}

export async function fetchCOrderProductChangeCandidates(params: {
  keyword?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<COrderProductChangeCandidateResponse>>(
    "/api/admin/crm/c-deals/product-change-candidates",
    { params },
  );
  return response.data.data;
}

export async function fetchCOrderProductChangeApplications(id: number) {
  const response = await apiClient.get<ApiResponse<{ orderId: number; orderNo: string; items: COrderProductChangeApplication[] }>>(
    `/api/admin/crm/c-deals/${id}/product-change-applications`,
  );
  return response.data.data;
}

export async function fetchCOrderStudentReplacementCandidates(id: number) {
  const response = await apiClient.get<ApiResponse<COrderStudentReplacementCandidateResponse>>(
    `/api/admin/crm/c-deals/${id}/student-replacement/candidates`,
  );
  return response.data.data;
}

export async function createCOrderStudentReplacementApplication(payload: COrderStudentReplacementPayload) {
  const response = await apiClient.post<ApiResponse<COrderStudentReplacementApplication>>(
    "/api/admin/crm/c-deals/student-replacement-applications",
    payload,
  );
  return response.data.data;
}

export async function fetchCOrderStudentReplacementApplications(id: number) {
  const response = await apiClient.get<ApiResponse<{ orderId: number; orderNo: string; items: COrderStudentReplacementApplication[] }>>(
    `/api/admin/crm/c-deals/${id}/student-replacement-applications`,
  );
  return response.data.data;
}

export async function fetchCOrderStudentReplacementApplicationDetail(applicationId: number) {
  const response = await apiClient.get<ApiResponse<COrderStudentReplacementApplicationDetail>>(
    `/api/admin/crm/c-deals/student-replacement-applications/${applicationId}`,
  );
  return response.data.data;
}

export async function createProductChangePaymentQrCode(
  id: number,
  payload?: ChinaumsPaymentQrCodePayload,
) {
  const response = await apiClient.post<ApiResponse<ProductChangePaymentOrderStatus>>(
    `/api/admin/crm/c-deals/product-change-applications/${id}/extra-payment/qrcode`,
    payload ?? {},
  );
  return response.data.data;
}

export async function syncProductChangePaymentStatus(id: number, payload?: { remark?: string }) {
  const response = await apiClient.post<ApiResponse<ProductChangePaymentOrderStatus>>(
    `/api/admin/crm/c-deals/product-change-applications/${id}/extra-payment/sync`,
    payload ?? {},
  );
  return response.data.data;
}

export async function confirmProductChangeBankTransferPayment(id: number, payload: { fundLedgerId: number; remark?: string }) {
  const response = await apiClient.post<ApiResponse<COrderProductChangeApplication>>(
    `/api/admin/crm/c-deals/product-change-applications/${id}/extra-payment/fund-ledger`,
    payload,
  );
  return response.data.data;
}

export async function simulateProductChangePayment(id: number) {
  const response = await apiClient.post<ApiResponse<ProductChangePaymentOrderStatus>>(
    `/api/admin/crm/c-deals/product-change-applications/${id}/simulate-payment`,
  );
  return response.data.data;
}

export async function createCOrderRefundApplication(
  id: number,
  payload: COrderRefundApplicationPayload,
) {
  const response = await apiClient.post<ApiResponse<FinanceRefundApplicationItem>>(
    `/api/admin/crm/c-deals/${id}/refund-applications`,
    payload,
  );
  return response.data.data;
}

export async function batchCreateCOrderRefundApplications(payload: {
  items: Array<{ orderId: number; originalInvoiceNo?: string }>;
  refundReason: string;
  attachmentFiles?: FileAsset[];
  convertToRefundStudent: boolean;
  remark?: string;
}) {
  const response = await apiClient.post<ApiResponse<{
    successCount: number;
    failedCount: number;
    items: FinanceRefundApplicationItem[];
    failures: Array<{ orderId: number; code: string; message: string }>;
  }>>("/api/admin/crm/c-deals/refund-applications/batch", payload);
  return response.data.data;
}

export async function syncCDealPaymentStatus(id: number, payload?: { remark?: string }) {
  const response = await apiClient.post<ApiResponse<ChinaumsPaymentOrderStatus>>(
    `/api/admin/crm/c-deals/${id}/payment/sync`,
    payload ?? {},
  );
  return response.data.data;
}

export async function createAppraisalFeeAdvancePaymentQrCode(
  id: number,
  payload?: ChinaumsPaymentQrCodePayload,
) {
  const response = await apiClient.post<ApiResponse<AppraisalFeeAdvancePaymentOrderStatus>>(
    `/api/admin/finance/appraisal-fee-advance-payments/${id}/payment/qrcode`,
    payload ?? {},
  );
  return response.data.data;
}

export async function fetchAppraisalFeeAdvancePaymentStatus(id: number) {
  const response = await apiClient.get<ApiResponse<AppraisalFeeAdvancePaymentOrderStatus>>(
    `/api/admin/finance/appraisal-fee-advance-payments/${id}/payment/status`,
  );
  return response.data.data;
}

export async function syncAppraisalFeeAdvancePaymentStatus(id: number, payload?: { remark?: string }) {
  const response = await apiClient.post<ApiResponse<AppraisalFeeAdvancePaymentOrderStatus>>(
    `/api/admin/finance/appraisal-fee-advance-payments/${id}/payment/sync`,
    payload ?? {},
  );
  return response.data.data;
}

export async function simulateAppraisalFeeAdvancePayment(id: number) {
  const response = await apiClient.post<ApiResponse<{
    advancePayment: AppraisalFeeAdvancePaymentItem;
    paymentRecordId: number;
    fundLedgerId: number;
  }>>(`/api/admin/finance/appraisal-fee-advance-payments/${id}/simulate-payment`);
  return response.data.data;
}

export async function fetchCContracts(params?: {
  keyword?: string;
  status?: string;
  signStatus?: string;
  signStatusGroup?: "pending" | "signed";
  productId?: number;
  ownerId?: number;
  createdFrom?: string;
  createdTo?: string;
  sortField?: string;
  sortOrder?: "ascend" | "descend";
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<CContractListResponse>>(
    "/api/admin/crm/c-contracts",
    { params },
  );
  return response.data.data;
}

export async function fetchCContractDetail(id: number) {
  const response = await apiClient.get<ApiResponse<CContractItem>>(
    `/api/admin/crm/c-contracts/${id}`,
  );
  return response.data.data;
}

export async function signCContract(id: number) {
  const response = await apiClient.post<ApiResponse<CContractSignInitiation>>(
    `/api/admin/crm/c-contracts/${id}/sign`,
  );
  return response.data.data;
}

export async function downloadCContractPdf(id: number) {
  const response = await apiClient.get<Blob>(
    `/api/admin/crm/c-contracts/${id}/download`,
    { responseType: "blob" },
  );
  return {
    blob: response.data,
    filename: filenameFromContentDisposition(response.headers["content-disposition"]),
  };
}
export async function recordCContractDownload(id: number) {
  const response = await apiClient.post<ApiResponse<{ id: number; contractNo: string }>>(
    `/api/admin/crm/c-contracts/${id}/download-log`,
  );
  return response.data.data;
}

export async function fetchCContractTemplate() {
  const response = await apiClient.get<ApiResponse<CContractTemplateItem>>(
    "/api/admin/crm/c-contracts/template",
  );
  return response.data.data;
}

export async function fetchCContractTemplates(params?: {
  keyword?: string;
  status?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<CContractTemplateListResponse>>(
    "/api/admin/crm/c-contract-templates",
    { params },
  );
  return response.data.data;
}

export async function fetchCContractTemplateOptions() {
  const response = await apiClient.get<ApiResponse<Array<{ id: number; name: string; isDefault?: boolean }>>>(
    "/api/admin/crm/c-contract-templates/options",
  );
  return response.data.data;
}

export async function fetchCContractTemplateVariables() {
  const response = await apiClient.get<ApiResponse<CContractTemplateVariable[]>>(
    "/api/admin/crm/c-contract-templates/variables",
  );
  return response.data.data;
}

export async function fetchCContractTemplateVariableFields() {
  const response = await apiClient.get<ApiResponse<CContractTemplateVariableFieldGroup[]>>(
    "/api/admin/crm/c-contract-templates/variable-fields",
  );
  return response.data.data;
}

export async function createCContractTemplateVariable(payload: CContractTemplateVariable) {
  const response = await apiClient.post<ApiResponse<CContractTemplateVariable>>(
    "/api/admin/crm/c-contract-templates/variables",
    payload,
  );
  return response.data.data;
}

export async function createCContractTemplate(payload: CContractTemplatePayload) {
  const response = await apiClient.post<ApiResponse<CContractTemplateItem>>(
    "/api/admin/crm/c-contract-templates",
    payload,
  );
  return response.data.data;
}

export async function updateCContractTemplateById(id: number, payload: CContractTemplatePayload) {
  const response = await apiClient.put<ApiResponse<CContractTemplateItem>>(
    `/api/admin/crm/c-contract-templates/${id}`,
    payload,
  );
  return response.data.data;
}

export async function setDefaultCContractTemplate(id: number) {
  const response = await apiClient.post<ApiResponse<CContractTemplateItem>>(
    `/api/admin/crm/c-contract-templates/${id}/default`,
  );
  return response.data.data;
}

export async function fetchCContractTemplateVersions(id: number) {
  const response = await apiClient.get<ApiResponse<CContractTemplateVersionItem[]>>(
    `/api/admin/crm/c-contract-templates/${id}/versions`,
  );
  return response.data.data;
}

export async function updateCContractTemplate(payload: CContractTemplatePayload) {
  const response = await apiClient.put<ApiResponse<CContractTemplateItem>>(
    "/api/admin/crm/c-contracts/template",
    payload,
  );
  return response.data.data;
}

export function publicCContractPdfDownloadUrl(token: string) {
  return resolveApiDownloadUrl(
    `/api/public/contracts/signing/download?token=${encodeURIComponent(token)}`,
  );
}
export async function fetchPublicCContractSigning(token: string) {
  const response = await apiClient.get<ApiResponse<PublicCContractSigning>>(
    "/api/public/contracts/signing",
    { params: { token } },
  );
  return response.data.data;
}

export async function recordPublicCContractScroll(token: string) {
  const response = await apiClient.post<ApiResponse<{ ok: boolean }>>(
    "/api/public/contracts/signing/scroll-bottom",
    { token },
  );
  return response.data.data;
}

export async function fetchPublicCContractSignatureUploadCredential(payload: {
  token: string;
  filename: string;
}) {
  const response = await apiClient.post<ApiResponse<UploadCredential>>(
    "/api/public/contracts/signing/upload-credential",
    payload,
  );
  return response.data.data;
}

export async function submitPublicCContractSignature(payload: {
  token: string;
  signerName: string;
  signatureType: "HANDWRITING";
  signatureText?: string;
  signatureImageUrl?: string;
  readConfirmed: boolean;
}) {
  const response = await apiClient.post<ApiResponse<PublicCContractSigning>>(
    "/api/public/contracts/signing/submit",
    payload,
  );
  return response.data.data;
}

export async function createPublicCContractPaymentQrCode(token: string) {
  const response = await apiClient.post<ApiResponse<PublicContractPayment>>(
    "/api/public/contracts/signing/payment/qrcode",
    { token },
  );
  return response.data.data;
}

export async function fetchCPayments(params?: {
  keyword?: string;
  status?: string;
  paidFrom?: string;
  paidTo?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<CPaymentListResponse>>(
    "/api/admin/crm/c-payments",
    { params },
  );
  return response.data.data;
}

export async function createCPayment(payload: CPaymentRecordPayload) {
  const response = await apiClient.post<ApiResponse<CPaymentRecordItem>>(
    "/api/admin/crm/c-payments",
    payload,
  );
  return response.data.data;
}

export async function refundCPayment(id: number, payload: ChinaumsRefundPayload) {
  const response = await apiClient.post<ApiResponse<ChinaumsRefundResult>>(
    `/api/admin/crm/c-payments/${id}/refund`,
    payload,
  );
  return response.data.data;
}

export async function refreshCPaymentHanlianSync(id: number) {
  const response = await apiClient.post<ApiResponse<CPaymentHanlianSyncLog>>(
    `/api/admin/crm/c-payments/${id}/hanlian-sync`,
  );
  return response.data.data;
}

export async function fetchCPaymentHanlianSyncLog(id: number) {
  const response = await apiClient.get<ApiResponse<CPaymentHanlianSyncLog>>(
    `/api/admin/crm/c-payments/${id}/hanlian-sync`,
  );
  return response.data.data;
}

export async function fetchFinanceRefundApplications(params?: {
  keyword?: string;
  approvalStatus?: string;
  refundStatus?: string;
  onlyApproved?: boolean;
  createdAtStart?: string;
  createdAtEnd?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: FinanceRefundApplicationItem[];
    page: number;
    pageSize: number;
    total: number;
  }>>("/api/admin/finance/payables/refund-applications", { params });
  return response.data.data;
}

export async function fetchFinanceRefundPendingCount() {
  const response = await apiClient.get<ApiResponse<{
    approvalTodoCount: number;
    financeRefundPendingCount: number;
    financeRebatePendingCount: number;
    supplierRefundReceivablePendingCount: number;
    unreadNotificationCount: number;
  }>>("/api/admin/badge-counts");
  return { count: response.data.data.financeRefundPendingCount };
}

export function notifyFinanceRefundBadgeRefresh() {
  if (typeof window === "undefined") {
    return;
  }
  window.dispatchEvent(new CustomEvent(FINANCE_REFUND_BADGE_REFRESH_EVENT));
  notifyBadgeCountsRefresh();
}

export async function fetchFinanceRefundApplicationDetail(id: number) {
  const response = await apiClient.get<ApiResponse<FinanceRefundApplicationItem>>(
    `/api/admin/finance/payables/refund-applications/${id}`,
  );
  return response.data.data;
}

export async function confirmFinanceRefundApplication(id: number, payload?: { remark?: string }) {
  const response = await apiClient.post<ApiResponse<FinanceRefundApplicationItem>>(
    `/api/admin/finance/payables/refund-applications/${id}/confirm`,
    payload ?? {},
  );
  return response.data.data;
}

export async function retryFinanceRefundApplication(id: number, payload?: { remark?: string }) {
  const response = await apiClient.post<ApiResponse<FinanceRefundApplicationItem>>(
    `/api/admin/finance/payables/refund-applications/${id}/retry`,
    payload ?? {},
  );
  return response.data.data;
}

export async function failFinanceRefundApplication(id: number, payload?: { remark?: string }) {
  const response = await apiClient.post<ApiResponse<FinanceRefundApplicationItem>>(
    `/api/admin/finance/payables/refund-applications/${id}/fail`,
    payload ?? {},
  );
  return response.data.data;
}

export async function fetchFinanceFundLedgers(params?: {
  keyword?: string;
  direction?: string;
  bizType?: string;
  matchStatus?: string;
  occurredAtStart?: string;
  occurredAtEnd?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: FinanceFundLedgerItem[];
    page: number;
    pageSize: number;
    total: number;
    stats: FinanceFundLedgerStats;
  }>>("/api/admin/finance/fund-ledgers", { params });
  return response.data.data;
}

export async function createIncomeFundLedger(payload: FinanceFundLedgerIncomePayload) {
  const response = await apiClient.post<ApiResponse<FinanceFundLedgerItem>>(
    "/api/admin/finance/fund-ledgers/income",
    payload,
  );
  return response.data.data;
}

export async function fetchMatchableFundLedgers(params?: {
  receiptAccountId?: number;
  businessSubjectId?: number;
  accountType?: string;
  channelId?: number;
  keyword?: string;
  ledgerNo?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: FinanceFundLedgerItem[];
    page: number;
    pageSize: number;
    total: number;
  }>>("/api/admin/finance/fund-ledgers/matchable", { params });
  return response.data.data;
}

export async function fetchFinanceFundLedgerAllocations(id: number) {
  const response = await apiClient.get<ApiResponse<FinanceFundLedgerAllocationItem[]>>(
    `/api/admin/finance/fund-ledgers/${id}/allocations`,
  );
  return response.data.data;
}

export async function allocateFinanceFundLedger(id: number, payload: FinanceFundLedgerAllocationPayload) {
  const response = await apiClient.post<ApiResponse<{ id: number }>>(
    `/api/admin/finance/fund-ledgers/${id}/allocations`,
    payload,
  );
  return response.data.data;
}

export async function fetchContractMatchableFundLedgers(id: number, params?: {
  keyword?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: FinanceFundLedgerItem[];
    page: number;
    pageSize: number;
    total: number;
  }>>(`/api/admin/crm/contracts/${id}/matchable-fund-ledgers`, { params });
  return response.data.data;
}

export async function allocateContractFundLedger(id: number, ledgerId: number, payload: FinanceFundLedgerAllocationPayload) {
  const response = await apiClient.post<ApiResponse<{ id: number }>>(
    `/api/admin/crm/contracts/${id}/fund-ledger-allocations/${ledgerId}`,
    payload,
  );
  return response.data.data;
}

export async function fetchFinanceReceivables(params?: {
  keyword?: string;
  receivableType?: string;
  status?: string;
  orderId?: number;
  createdFrom?: string;
  createdTo?: string;
  createdAtStart?: string;
  createdAtEnd?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: FinanceReceivableItem[];
    page: number;
    pageSize: number;
    total: number;
  }>>("/api/admin/finance/receivables", { params });
  return response.data.data;
}

export async function fetchFinanceFundLedgerDetail(id: number) {
  const response = await apiClient.get<ApiResponse<FinanceFundLedgerItem>>(
    `/api/admin/finance/fund-ledgers/${id}`,
  );
  return response.data.data;
}

export async function fetchFinanceReceivableDetail(id: number) {
  const response = await apiClient.get<ApiResponse<FinanceReceivableItem>>(
    `/api/admin/finance/receivables/${id}`,
  );
  return response.data.data;
}

export async function fetchReceivableMatchLedgers(id: number, params?: {
  keyword?: string;
  ledgerNo?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: FinanceFundLedgerItem[];
    page: number;
    pageSize: number;
    total: number;
  }>>(`/api/admin/finance/receivables/${id}/match-ledgers`, { params });
  return response.data.data;
}

export async function confirmFinanceReceivableIncome(id: number, payload: {
  fundLedgerId: number;
  settledAmount: number;
  remark?: string;
}) {
  const response = await apiClient.post<ApiResponse<FinanceReceivableItem>>(
    `/api/admin/finance/receivables/${id}/confirm-income`,
    payload,
  );
  return response.data.data;
}

export async function batchConfirmOrderTailReceivables(payload: {
  orderIds: number[];
  fundLedgerId: number;
  remark?: string;
}) {
  const response = await apiClient.post<ApiResponse<{
    fundLedgerId: number;
    ledgerNo: string;
    totalAmount: number;
    items: Array<{
      orderId: number;
      orderNo: string;
      receivableId: number;
      receivableNo: string;
      allocatedAmount: number;
      allocationId: number;
    }>;
  }>>("/api/admin/finance/receivables/batch-confirm-order-tail", payload);
  return response.data.data;
}

export async function fetchContractFundLedgerAllocations(id: number) {
  const response = await apiClient.get<ApiResponse<FinanceFundLedgerAllocationItem[]>>(
    `/api/admin/crm/contracts/${id}/fund-ledger-allocations`,
  );
  return response.data.data;
}

export async function fetchFinanceRebateApplications(params?: {
  keyword?: string;
  approvalStatus?: string;
  paymentStatus?: string;
  onlyApproved?: boolean;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: FinanceRebateApplicationItem[];
    page: number;
    pageSize: number;
    total: number;
  }>>("/api/admin/finance/payables/rebate-applications", { params });
  return response.data.data;
}

export async function fetchFinanceRebateApplicationDetail(id: number) {
  const response = await apiClient.get<ApiResponse<FinanceRebateApplicationItem>>(
    `/api/admin/finance/payables/rebate-applications/${id}`,
  );
  return response.data.data;
}

export async function fetchFinanceAppraisalFeeApplications(params?: {
  keyword?: string;
  approvalStatus?: string;
  paymentStatus?: string;
  createdAtStart?: string;
  createdAtEnd?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: FinanceAppraisalFeeApplicationItem[];
    page: number;
    pageSize: number;
    total: number;
  }>>("/api/admin/finance/payables/appraisal-fee-applications", { params });
  return response.data.data;
}

export async function fetchFinanceAppraisalFeeApplicationDetail(id: number) {
  const response = await apiClient.get<ApiResponse<FinanceAppraisalFeeApplicationItem>>(
    `/api/admin/finance/payables/appraisal-fee-applications/${id}`,
  );
  return response.data.data;
}

export async function exportFinanceAppraisalFeeApplications(params?: {
  keyword?: string;
  approvalStatus?: string;
  paymentStatus?: string;
  createdAtStart?: string;
  createdAtEnd?: string;
}) {
  const response = await apiClient.get<Blob>(
    "/api/admin/finance/payables/appraisal-fee-applications/export",
    {
      params,
      responseType: "blob",
    },
  );
  return response.data;
}

export async function fetchFinanceAppraisalFeeApplicationDetailExportData(id: number) {
  const response = await apiClient.get<ApiResponse<FinanceAppraisalFeeApplicationDetailExportItem[]>>(
    `/api/admin/finance/payables/appraisal-fee-applications/${id}/items/export-data`,
  );
  return response.data.data;
}

export async function payFinanceAppraisalFeeApplication(id: number, payload?: { remark?: string }) {
  const response = await apiClient.post<ApiResponse<FinanceAppraisalFeeApplicationItem>>(
    `/api/admin/finance/payables/appraisal-fee-applications/${id}/pay`,
    payload ?? {},
  );
  return response.data.data;
}

export async function fetchCrmLeadRule() {
  const response = await apiClient.get<ApiResponse<CrmLeadRule>>(
    "/api/admin/settings/crm-lead-rules",
  );
  return response.data.data;
}

export async function updateCrmLeadRule(payload: LeadRulePayload) {
  const response = await apiClient.put<ApiResponse<CrmLeadRule>>(
    "/api/admin/settings/crm-lead-rules",
    payload,
  );
  return response.data.data;
}

export async function fetchReceiptAccounts(params?: {
  keyword?: string;
  status?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<ReceiptAccountListResponse>>(
    "/api/admin/settings/receipt-accounts",
    { params },
  );
  return response.data.data;
}

export async function fetchReceiptAccountOptions() {
  const response = await apiClient.get<ApiResponse<ReceiptAccountItem[]>>(
    "/api/admin/settings/receipt-accounts/options",
  );
  return response.data.data;
}

export async function createReceiptAccount(payload: ReceiptAccountPayload) {
  const response = await apiClient.post<ApiResponse<ReceiptAccountItem>>(
    "/api/admin/settings/receipt-accounts",
    payload,
  );
  return response.data.data;
}

export async function updateReceiptAccount(id: number, payload: ReceiptAccountUpdatePayload) {
  const response = await apiClient.put<ApiResponse<ReceiptAccountItem>>(
    `/api/admin/settings/receipt-accounts/${id}`,
    payload,
  );
  return response.data.data;
}

export async function updateReceiptAccountStatus(id: number, status: string) {
  const response = await apiClient.patch<ApiResponse<ReceiptAccountItem>>(
    `/api/admin/settings/receipt-accounts/${id}/status`,
    { status },
  );
  return response.data.data;
}

export async function fetchSystemTagGroups(params?: {
  keyword?: string;
  module?: string;
}) {
  const response = await apiClient.get<ApiResponse<SystemTagGroup[]>>(
    "/api/admin/settings/tag-groups",
    { params },
  );
  return response.data.data;
}

export async function createSystemTagGroup(payload: SystemTagGroupPayload) {
  const response = await apiClient.post<ApiResponse<SystemTagGroup>>(
    "/api/admin/settings/tag-groups",
    payload,
  );
  return response.data.data;
}

export async function updateSystemTagGroup(id: number, payload: SystemTagGroupPayload) {
  const response = await apiClient.put<ApiResponse<SystemTagGroup>>(
    `/api/admin/settings/tag-groups/${id}`,
    payload,
  );
  return response.data.data;
}

export async function updateSystemTagGroupStatus(id: number, status: string) {
  const response = await apiClient.patch<ApiResponse<SystemTagGroup>>(
    `/api/admin/settings/tag-groups/${id}/status`,
    { status },
  );
  return response.data.data;
}

export async function fetchSystemTags(groupId: number, params?: { keyword?: string }) {
  const response = await apiClient.get<ApiResponse<SystemTag[]>>(
    `/api/admin/settings/tag-groups/${groupId}/tags`,
    { params },
  );
  return response.data.data;
}

export async function createSystemTag(groupId: number, payload: SystemTagPayload) {
  const response = await apiClient.post<ApiResponse<SystemTag>>(
    `/api/admin/settings/tag-groups/${groupId}/tags`,
    payload,
  );
  return response.data.data;
}

export async function updateSystemTag(id: number, payload: SystemTagPayload) {
  const response = await apiClient.put<ApiResponse<SystemTag>>(
    `/api/admin/settings/tags/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchSystemTagOptions(module: "LEAD" | "CUSTOMER") {
  const response = await apiClient.get<ApiResponse<SystemTagOptionGroup[]>>(
    "/api/admin/settings/tags/options",
    { params: { module } },
  );
  return response.data.data;
}

export async function fetchInvoiceSubjects() {
  const response = await apiClient.get<ApiResponse<InvoiceSubjectSettings>>(
    "/api/admin/settings/invoice-subjects",
  );
  return response.data.data;
}

export async function updateInvoiceSubjects(subjects: InvoiceSubjectItem[]) {
  const response = await apiClient.put<ApiResponse<InvoiceSubjectSettings>>(
    "/api/admin/settings/invoice-subjects",
    { subjects },
  );
  return response.data.data;
}

export async function fetchBusinessSubjects(params?: {
  keyword?: string;
  status?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<BusinessSubjectListResponse>>(
    "/api/admin/settings/business-subjects",
    { params },
  );
  return response.data.data;
}

export async function fetchBusinessSubjectOptions() {
  const response = await apiClient.get<ApiResponse<BusinessSubjectItem[]>>(
    "/api/admin/settings/business-subjects/options",
  );
  return response.data.data;
}

export async function fetchPaymentBusinessSubjectOptions() {
  const response = await apiClient.get<ApiResponse<BusinessSubjectItem[]>>(
    "/api/admin/settings/business-subjects/payment-options",
  );
  return response.data.data;
}

export async function createBusinessSubject(payload: BusinessSubjectItem) {
  const response = await apiClient.post<ApiResponse<BusinessSubjectItem>>(
    "/api/admin/settings/business-subjects",
    payload,
  );
  return response.data.data;
}

export async function updateBusinessSubject(id: number, payload: BusinessSubjectItem) {
  const response = await apiClient.put<ApiResponse<BusinessSubjectItem>>(
    `/api/admin/settings/business-subjects/${id}`,
    payload,
  );
  return response.data.data;
}

export async function updateBusinessSubjectStatus(id: number, status: string) {
  const response = await apiClient.patch<ApiResponse<BusinessSubjectItem>>(
    `/api/admin/settings/business-subjects/${id}/status`,
    { status },
  );
  return response.data.data;
}

export async function setDefaultBusinessSubject(id: number) {
  const response = await apiClient.patch<ApiResponse<BusinessSubjectItem>>(
    `/api/admin/settings/business-subjects/${id}/default`,
  );
  return response.data.data;
}

export async function fetchPaymentChannelConfigs(params?: {
  keyword?: string;
  status?: string;
  businessSubjectId?: number;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<PaymentChannelConfigListResponse>>(
    "/api/admin/settings/payment-channel-configs",
    { params },
  );
  return response.data.data;
}

export async function createPaymentChannelConfig(payload: PaymentChannelConfigItem) {
  const response = await apiClient.post<ApiResponse<PaymentChannelConfigItem>>(
    "/api/admin/settings/payment-channel-configs",
    payload,
  );
  return response.data.data;
}

export async function updatePaymentChannelConfig(id: number, payload: PaymentChannelConfigItem) {
  const response = await apiClient.put<ApiResponse<PaymentChannelConfigItem>>(
    `/api/admin/settings/payment-channel-configs/${id}`,
    payload,
  );
  return response.data.data;
}

export async function updatePaymentChannelConfigStatus(id: number, status: string) {
  const response = await apiClient.patch<ApiResponse<PaymentChannelConfigItem>>(
    `/api/admin/settings/payment-channel-configs/${id}/status`,
    { status },
  );
  return response.data.data;
}

export async function setDefaultPaymentChannelConfig(id: number) {
  const response = await apiClient.patch<ApiResponse<PaymentChannelConfigItem>>(
    `/api/admin/settings/payment-channel-configs/${id}/default`,
  );
  return response.data.data;
}

export async function fetchFieldDefinitions(params?: {
  keyword?: string;
  status?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<FieldDefinitionListResponse>>(
    "/api/admin/settings/fields",
    { params },
  );
  return response.data.data;
}

export async function createFieldDefinition(payload: FieldDefinitionPayload) {
  const response = await apiClient.post<ApiResponse<FieldDefinitionItem>>(
    "/api/admin/settings/fields",
    payload,
  );
  return response.data.data;
}

export async function updateFieldDefinition(id: number, payload: FieldDefinitionPayload) {
  const response = await apiClient.put<ApiResponse<FieldDefinitionItem>>(
    `/api/admin/settings/fields/${id}`,
    payload,
  );
  return response.data.data;
}

export async function createFieldOption(fieldId: number, payload: FieldOptionPayload) {
  const response = await apiClient.post<ApiResponse<FieldManagementOption>>(
    `/api/admin/settings/fields/${fieldId}/options`,
    payload,
  );
  return response.data.data;
}

export async function updateFieldOption(
  fieldId: number,
  optionId: number,
  payload: FieldOptionPayload,
) {
  const response = await apiClient.put<ApiResponse<FieldManagementOption>>(
    `/api/admin/settings/fields/${fieldId}/options/${optionId}`,
    payload,
  );
  return response.data.data;
}

export async function deleteFieldOption(fieldId: number, optionId: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/settings/fields/${fieldId}/options/${optionId}`,
  );
  return response.data.data;
}

export async function sortFieldOptions(
  fieldId: number,
  payload: FieldOptionSortPayload,
) {
  const response = await apiClient.put<ApiResponse<FieldManagementOption[]>>(
    `/api/admin/settings/fields/${fieldId}/options/sort`,
    payload,
  );
  return response.data.data;
}

export async function fetchEnterpriseOptions() {
  const response = await apiClient.get<ApiResponse<OptionItem[]>>(
    "/api/admin/crm/enterprises/options",
  );
  return response.data.data;
}

export async function fetchContactOptions(enterpriseId: number) {
  const response = await apiClient.get<ApiResponse<EnterpriseContactItem[]>>(
    "/api/admin/crm/contacts/options",
    { params: { enterpriseId } },
  );
  return response.data.data;
}

export async function fetchEnterprises(params?: {
  keyword?: string;
  status?: string;
  ownerId?: number;
  city?: string;
  industry?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<EnterpriseListResponse>>(
    "/api/admin/crm/enterprises",
    { params },
  );
  return response.data.data;
}

export async function createEnterprise(payload: EnterpriseFormPayload) {
  const response = await apiClient.post<ApiResponse<EnterpriseItem>>(
    "/api/admin/crm/enterprises",
    payload,
  );
  return response.data.data;
}

export async function updateEnterprise(id: number, payload: EnterpriseFormPayload) {
  const response = await apiClient.put<ApiResponse<EnterpriseItem>>(
    `/api/admin/crm/enterprises/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchEnterpriseDetail(id: number) {
  const response = await apiClient.get<ApiResponse<EnterpriseDetailResponse>>(
    `/api/admin/crm/enterprises/${id}`,
  );
  return response.data.data;
}

export async function createEnterpriseContact(payload: EnterpriseContactFormPayload) {
  const response = await apiClient.post<ApiResponse<EnterpriseContactItem>>(
    "/api/admin/crm/contacts",
    payload,
  );
  return response.data.data;
}

export async function updateEnterpriseContact(
  id: number,
  payload: Omit<EnterpriseContactFormPayload, "enterpriseId">,
) {
  const response = await apiClient.put<ApiResponse<EnterpriseContactItem>>(
    `/api/admin/crm/contacts/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchOpportunities(params?: {
  keyword?: string;
  stage?: string;
  opportunityType?: string;
  ownerId?: number;
  enterpriseId?: number;
  needBidding?: boolean;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<OpportunityListResponse>>(
    "/api/admin/crm/opportunities",
    { params },
  );
  return response.data.data;
}

export async function createOpportunity(payload: OpportunityFormPayload) {
  const response = await apiClient.post<ApiResponse<OpportunityItem>>(
    "/api/admin/crm/opportunities",
    payload,
  );
  return response.data.data;
}

export async function updateOpportunity(id: number, payload: OpportunityFormPayload) {
  const response = await apiClient.put<ApiResponse<OpportunityItem>>(
    `/api/admin/crm/opportunities/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchOpportunityDetail(id: number) {
  const response = await apiClient.get<ApiResponse<OpportunityDetailResponse>>(
    `/api/admin/crm/opportunities/${id}`,
  );
  return response.data.data;
}

export async function changeOpportunityStage(id: number, payload: StageChangePayload) {
  const response = await apiClient.post<ApiResponse<OpportunityItem>>(
    `/api/admin/crm/opportunities/${id}/change-stage`,
    payload,
  );
  return response.data.data;
}

export async function createOpportunityFollowRecord(
  id: number,
  payload: FollowRecordPayload,
) {
  const response = await apiClient.post<ApiResponse<FollowRecordItem>>(
    `/api/admin/crm/opportunities/${id}/follow-records`,
    payload,
  );
  return response.data.data;
}

export async function createOpportunityContact(
  id: number,
  payload: OpportunityContactFormPayload,
) {
  const response = await apiClient.post<ApiResponse<OpportunityContactItem>>(
    `/api/admin/crm/opportunities/${id}/contacts`,
    payload,
  );
  return response.data.data;
}

export async function updateOpportunityContact(
  id: number,
  payload: OpportunityContactFormPayload,
) {
  const response = await apiClient.put<ApiResponse<OpportunityContactItem>>(
    `/api/admin/crm/opportunity-contacts/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchOpportunityIntelligenceRecords(id: number) {
  const response = await apiClient.get<ApiResponse<OpportunityIntelligenceRecordItem[]>>(
    `/api/admin/crm/opportunities/${id}/intelligence-records`,
  );
  return response.data.data;
}

export async function createOpportunityIntelligenceRecord(
  id: number,
  payload: OpportunityIntelligenceRecordFormPayload,
) {
  const response = await apiClient.post<ApiResponse<OpportunityIntelligenceRecordItem>>(
    `/api/admin/crm/opportunities/${id}/intelligence-records`,
    payload,
  );
  return response.data.data;
}

export async function updateOpportunityIntelligenceRecord(
  id: number,
  payload: { intelligenceTime?: string; intelligenceNote: string },
) {
  const response = await apiClient.put<ApiResponse<OpportunityIntelligenceRecordItem>>(
    `/api/admin/crm/opportunity-intelligence-records/${id}`,
    payload,
  );
  return response.data.data;
}

export async function createOpportunityBidding(
  id: number,
  payload: OpportunityBiddingFormPayload,
) {
  const response = await apiClient.post<ApiResponse<OpportunityBiddingItem>>(
    `/api/admin/crm/opportunities/${id}/biddings`,
    payload,
  );
  return response.data.data;
}

export async function updateOpportunityBidding(
  id: number,
  payload: OpportunityBiddingFormPayload,
) {
  const response = await apiClient.put<ApiResponse<OpportunityBiddingItem>>(
    `/api/admin/crm/biddings/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchBiddingDetail(id: number) {
  const response = await apiClient.get<ApiResponse<BiddingDetailResponse>>(
    `/api/admin/crm/biddings/${id}`,
  );
  return response.data.data;
}

export async function fetchBiddings(params?: {
  keyword?: string;
  status?: string;
  biddingType?: string;
  bidDeadline?: string;
  ownerId?: number;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<BiddingListResponse>>(
    "/api/admin/crm/biddings",
    { params },
  );
  return response.data.data;
}

export async function fetchBiddingLibrary(params?: {
  keyword?: string;
  biddingCycle?: string;
  projectType?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<BiddingLibraryListResponse>>(
    "/api/admin/crm/bidding-library",
    { params },
  );
  return response.data.data;
}

export async function createBiddingLibrary(payload: BiddingLibraryFormPayload) {
  const response = await apiClient.post<ApiResponse<BiddingLibraryItem>>(
    "/api/admin/crm/bidding-library",
    payload,
  );
  return response.data.data;
}

export async function syncBiddingToLibrary(
  id: number,
  payload: BiddingLibraryFromBiddingPayload,
) {
  const response = await apiClient.post<ApiResponse<BiddingLibraryItem>>(
    `/api/admin/crm/biddings/${id}/sync-library`,
    payload,
  );
  return response.data.data;
}

export async function updateBiddingLibrary(id: number, payload: BiddingLibraryFormPayload) {
  const response = await apiClient.put<ApiResponse<BiddingLibraryItem>>(
    `/api/admin/crm/bidding-library/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchContracts(params?: {
  keyword?: string;
  status?: string;
  contractType?: string;
  signDate?: string;
  ownerId?: number;
  enterpriseId?: number;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<ContractListResponse>>(
    "/api/admin/crm/contracts",
    { params },
  );
  return response.data.data;
}

export async function fetchContractEntities(params?: {
  keyword?: string;
  entityType?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: ContractEntityItem[];
    page: number;
    pageSize: number;
    total: number;
  }>>("/api/admin/crm/contract-entities", { params });
  return response.data.data;
}

export async function createContractEntity(payload: ContractEntityCreatePayload) {
  const response = await apiClient.post<ApiResponse<ContractEntityItem>>(
    "/api/admin/crm/contract-entities",
    payload,
  );
  return response.data.data;
}

function normalizeContractPayload(payload: ContractFormPayload): ContractFormPayload {
  return {
    ...payload,
    status: "DRAFT",
    currency: "CNY",
    startDate: undefined,
    endDate: undefined,
  };
}

export async function createContract(payload: ContractFormPayload) {
  const response = await apiClient.post<ApiResponse<ContractItem>>(
    "/api/admin/crm/contracts",
    normalizeContractPayload(payload),
  );
  return response.data.data;
}

export async function updateContract(id: number, payload: ContractFormPayload) {
  const response = await apiClient.put<ApiResponse<ContractItem>>(
    `/api/admin/crm/contracts/${id}`,
    normalizeContractPayload(payload),
  );
  return response.data.data;
}

export async function fetchContractDetail(id: number) {
  const response = await apiClient.get<ApiResponse<ContractDetailResponse>>(
    `/api/admin/crm/contracts/${id}`,
  );
  return response.data.data;
}

export async function fetchContractRelatedOrders(
  id: number,
  params?: { page?: number; pageSize?: number },
) {
  const response = await apiClient.get<ApiResponse<ContractRelatedOrderListResponse>>(
    `/api/admin/crm/contracts/${id}/related-orders`,
    { params },
  );
  return response.data.data;
}

export async function fetchProjects(params?: {
  keyword?: string;
  projectStage?: string;
  projectType?: string;
  createdDate?: string;
  ownerId?: number;
  enterpriseId?: number;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<ProjectListResponse>>(
    "/api/admin/crm/projects",
    { params },
  );
  return response.data.data;
}

export async function createProject(payload: ProjectFormPayload) {
  const response = await apiClient.post<ApiResponse<ProjectItem>>(
    "/api/admin/crm/projects",
    payload,
  );
  return response.data.data;
}

export async function updateProject(id: number, payload: ProjectFormPayload) {
  const response = await apiClient.put<ApiResponse<ProjectItem>>(
    `/api/admin/crm/projects/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchProjectDetail(id: number) {
  const response = await apiClient.get<ApiResponse<ProjectDetailResponse>>(
    `/api/admin/crm/projects/${id}`,
  );
  return response.data.data;
}

export async function changeProjectStage(id: number, payload: StageChangePayload) {
  const response = await apiClient.post<ApiResponse<ProjectItem>>(
    `/api/admin/crm/projects/${id}/change-stage`,
    payload,
  );
  return response.data.data;
}

export async function createProjectFollowRecord(id: number, payload: FollowRecordPayload) {
  const response = await apiClient.post<ApiResponse<FollowRecordItem>>(
    `/api/admin/crm/projects/${id}/follow-records`,
    payload,
  );
  return response.data.data;
}
