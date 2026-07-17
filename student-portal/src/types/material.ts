export type FileAsset = {
  name: string;
  key: string;
  url?: string;
  size?: number;
  type?: string;
  hash?: string;
  provider?: string;
  visibility?: "PUBLIC" | "PRIVATE";
  uploadedAt?: string;
};

export type MaterialField = {
  id: number;
  fieldId: number;
  fieldCode: string;
  fieldName: string;
  originalFieldName?: string;
  fieldType: string;
  options: Array<Record<string, unknown>>;
  groupName?: string | null;
  sort: number;
  isRequired: boolean;
  allowStudentFill: boolean;
  allowAdminFill: boolean;
  needReview: boolean;
  includeInOfficialSubmit: boolean;
  customLabel?: string | null;
  customPlaceholder?: string | null;
  customHelpText?: string | null;
};

export type WorkMaterialTemplate = {
  id: number;
  workTypeId: number;
  workTypeName?: string;
  templateName: string;
  status: "ACTIVE" | "DISABLED";
  description?: string;
  fields: MaterialField[];
};

export type MaterialSubmissionItem = {
  id?: number;
  fieldId: number;
  fieldCode?: string;
  fieldName?: string;
  valueText?: string | null;
  valueJson?: unknown;
  fileItems?: FileAsset[];
  reviewStatus?: "PENDING" | "APPROVED" | "REJECTED" | string | null;
  issueReason?: string | null;
};

export type MaterialFlowRecord = {
  id: number;
  orderId: number;
  studentId: number;
  fieldId?: number | null;
  fieldCode?: string | null;
  fieldName?: string | null;
  actionType: "SUBMITTED" | "APPROVED" | "REJECTED" | string;
  actionText?: string;
  fromStatus?: string | null;
  toStatus: "PENDING" | "APPROVED" | "REJECTED" | string;
  statusText?: string;
  issueReason?: string | null;
  operatorType?: string | null;
  operatorId?: number | null;
  operatorName?: string | null;
  createdAt?: string | null;
  remark?: string | null;
};

export type MaterialContext = {
  lifecycleId: number;
  studentId: number;
  orderId: number;
  materialStatus: string;
  currentNode: string;
  student?: {
    id: number;
    studentNo?: string;
    studentName: string;
    phone: string;
  };
  order?: {
    id: number;
    orderNo: string;
    productName: string;
    certificateName?: string | null;
    headTeacher?: {
      id: number;
      name?: string | null;
      phone?: string | null;
      wechat?: string | null;
      wechatQrCodeUrl?: string | null;
    } | null;
  };
  template: WorkMaterialTemplate | null;
  items: MaterialSubmissionItem[];
  flowRecords?: MaterialFlowRecord[];
  completion?: {
    requiredTotal: number;
    requiredFilled: number;
    missingFieldCodes: string[];
  };
  migratedReview?: Record<string, {
    reviewStatus?: "PENDING" | "APPROVED" | "REJECTED" | string | null;
    issueReasons?: Array<{
      fieldName?: string | null;
      issueReason?: string | null;
    }>;
  }>;
};

export type StudentLoginArchive = {
  id: number;
  orderNo: string;
  productId?: number | null;
  productName: string;
  certificateId?: number | null;
  certificateName?: string | null;
  amount?: number;
  paidAmount?: number;
  paymentStatus?: string | null;
  status?: string | null;
  orderEffectStatus?: string | null;
  orderEffectReason?: string | null;
  enrollmentStatus?: string | null;
  examStatus?: string | null;
  examNextAction?: string | null;
  refundStatus?: string | null;
  teacherId?: number | null;
  teacherName?: string | null;
  expireAt?: string | null;
  createdAt?: string | null;
  isCurrent?: boolean;
  selectionTitle?: string;
  selectionSubtitle?: string;
};

export type StudentLoginChoice = {
  code: "MATCHED_ARCHIVE" | "UNMATCHED_ARCHIVE" | string;
  title: string;
  description: string;
  count: number;
  available: boolean;
};

export type StudentLoginChoices = {
  choices: StudentLoginChoice[];
  orders: StudentLoginArchive[];
  matchedCount: number;
};

export type MaterialValue = string | number | boolean | string[] | FileAsset[] | Record<string, unknown> | null;

export type MaterialValues = Record<string, MaterialValue>;
