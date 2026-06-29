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
  completion?: {
    requiredTotal: number;
    requiredFilled: number;
    missingFieldCodes: string[];
  };
};

export type MaterialValue = string | number | boolean | string[] | FileAsset[] | Record<string, unknown> | null;

export type MaterialValues = Record<string, MaterialValue>;
