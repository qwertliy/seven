export type ActivityType =
  | "LIMITED_DISCOUNT"
  | "REFERRAL"
  | "FULL_REDUCTION"
  | "GROUP_BUY";

export type ActivityStatus = "NOT_STARTED" | "IN_PROGRESS" | "ENDED" | "DISABLED";

export type ActivityItem = {
  id: string;
  activityCode: string;
  activityName: string;
  activityType: ActivityType;
  enabled: boolean;
  participantCount: number;
  conversionAmount: number;
  startAt: string;
  endAt: string;
  createdAt: string;
  updatedAt?: string;
  ruleConfig?: string;
  description?: string;
};

export type ActivityFormValues = {
  activityName: string;
  activityType: ActivityType;
  activityTime: [unknown, unknown];
  enabled: boolean;
  participantCount?: number;
  conversionAmount?: number;
  ruleConfig?: string;
  description?: string;
};

export const activityTypeOptions: Array<{ label: string; value: ActivityType }> = [
  { label: "限时折扣", value: "LIMITED_DISCOUNT" },
  { label: "转介绍", value: "REFERRAL" },
  { label: "满减活动", value: "FULL_REDUCTION" },
  { label: "拼团活动", value: "GROUP_BUY" },
];

export const activityTypeText: Record<ActivityType, string> = {
  LIMITED_DISCOUNT: "限时折扣",
  REFERRAL: "转介绍",
  FULL_REDUCTION: "满减活动",
  GROUP_BUY: "拼团活动",
};

export const activityStatusOptions: Array<{ label: string; value: ActivityStatus }> = [
  { label: "未开始", value: "NOT_STARTED" },
  { label: "进行中", value: "IN_PROGRESS" },
  { label: "已结束", value: "ENDED" },
  { label: "已停用", value: "DISABLED" },
];

export const activityStatusText: Record<ActivityStatus, string> = {
  NOT_STARTED: "未开始",
  IN_PROGRESS: "进行中",
  ENDED: "已结束",
  DISABLED: "已停用",
};

export const activityStatusColor: Record<ActivityStatus, string> = {
  NOT_STARTED: "blue",
  IN_PROGRESS: "green",
  ENDED: "default",
  DISABLED: "red",
};
