export const messageTypeOptions = [
  { label: "考试通知", value: "EXAM" },
  { label: "课程提醒", value: "COURSE" },
  { label: "系统通知", value: "SYSTEM" },
  { label: "营销活动", value: "MARKETING" },
  { label: "日常提醒", value: "REMINDER" },
];

export const statusOptions = [
  { label: "草稿", value: "DRAFT" },
  { label: "已发送", value: "SENT" },
];

export const targetTypeOptions = [
  { label: "全部后台用户", value: "ALL_USERS" },
  { label: "指定后台用户", value: "SPECIFIED_USERS" },
];

export const messageTypeLabelMap: Record<string, string> = Object.fromEntries(
  messageTypeOptions.map((item) => [item.value, item.label]),
);

export const statusLabelMap: Record<string, string> = Object.fromEntries(
  statusOptions.map((item) => [item.value, item.label]),
);

export const messageTypeColorMap: Record<string, string> = {
  EXAM: "blue",
  COURSE: "gold",
  SYSTEM: "default",
  MARKETING: "green",
  REMINDER: "purple",
};
