export const STUDENT_GENDER_LABELS: Record<string, string> = {
  "0": "未知",
  "1": "男",
  "2": "女",
};

export const STUDENT_GENDER_OPTIONS = [
  { label: "未知", value: "0" },
  { label: "男", value: "1" },
  { label: "女", value: "2" },
];

export const STUDENT_EDUCATION_OPTIONS = [
  { label: "小学", value: "小学" },
  { label: "初中", value: "初中" },
  { label: "中专/职高", value: "中专/职高" },
  { label: "高中", value: "高中" },
  { label: "大专", value: "大专" },
  { label: "本科", value: "本科" },
  { label: "硕士", value: "硕士" },
  { label: "博士", value: "博士" },
  { label: "其他", value: "其他" },
];

export const STUDENT_STATUS_LABELS: Record<string, string> = {
  ACTIVE: "在学",
  PENDING: "待确认",
  COMPLETED: "已完成",
  REFUNDED: "已退费",
};

export const STUDENT_CHANGE_APPLICATION_TYPE_LABELS: Record<string, string> = {
  BASIC_INFO_CHANGE: "学员基础信息变更",
  STUDENT_REPLACEMENT: "学员换人",
};

export function normalizeStudentGenderValue(value?: string | null) {
  if (!value) return "0";
  if (value === "MALE" || value === "1") return "1";
  if (value === "FEMALE" || value === "2") return "2";
  if (value === "UNKNOWN" || value === "0") return "0";
  return value;
}
