import type { ActivityItem, ActivityStatus } from "./constants";

const storageKey = "jh-edu-operation-activities-v2";

const demoActivities: ActivityItem[] = [
  {
    id: "1",
    activityCode: "YYHD000001",
    activityName: "暑期课程限时折扣",
    activityType: "LIMITED_DISCOUNT",
    enabled: true,
    participantCount: 520,
    conversionAmount: 38600,
    startAt: "2026-07-01T09:00:00",
    endAt: "2026-07-31T23:59:00",
    createdAt: "2026-06-20T10:30:00",
    ruleConfig: "{\"discount\":\"8.5折\",\"scope\":\"暑期班\"}",
    description: "暑期课程报名限时优惠。",
  },
  {
    id: "2",
    activityCode: "YYHD000002",
    activityName: "老带新转介绍奖励",
    activityType: "REFERRAL",
    enabled: true,
    participantCount: 348,
    conversionAmount: 42800,
    startAt: "2026-07-05T08:00:00",
    endAt: "2026-08-20T23:59:00",
    createdAt: "2026-06-26T14:12:00",
    ruleConfig: "{\"reward\":\"课程抵扣券300元\"}",
    description: "老学员推荐新学员报名后发放奖励。",
  },
  {
    id: "3",
    activityCode: "YYHD000003",
    activityName: "企业团报满减",
    activityType: "FULL_REDUCTION",
    enabled: true,
    participantCount: 186,
    conversionAmount: 44200,
    startAt: "2026-07-10T09:00:00",
    endAt: "2026-07-28T18:00:00",
    createdAt: "2026-07-01T11:08:00",
    ruleConfig: "{\"threshold\":5000,\"reduction\":500}",
    description: "企业客户团体报名满额立减。",
  },
  {
    id: "4",
    activityCode: "YYHD000004",
    activityName: "证书班拼团活动",
    activityType: "GROUP_BUY",
    enabled: true,
    participantCount: 430,
    conversionAmount: 0,
    startAt: "2026-07-16T09:00:00",
    endAt: "2026-08-10T23:59:00",
    createdAt: "2026-07-08T09:40:00",
    description: "三人成团享受拼团价格。",
  },
  {
    id: "5",
    activityCode: "YYHD000005",
    activityName: "六月结课回访福利",
    activityType: "LIMITED_DISCOUNT",
    enabled: true,
    participantCount: 612,
    conversionAmount: 0,
    startAt: "2026-06-01T09:00:00",
    endAt: "2026-06-30T23:59:00",
    createdAt: "2026-05-26T16:20:00",
  },
  {
    id: "6",
    activityCode: "YYHD000006",
    activityName: "停用测试活动",
    activityType: "FULL_REDUCTION",
    enabled: false,
    participantCount: 92,
    conversionAmount: 0,
    startAt: "2026-07-01T09:00:00",
    endAt: "2026-09-30T23:59:00",
    createdAt: "2026-06-28T10:00:00",
  },
  {
    id: "7",
    activityCode: "YYHD000007",
    activityName: "秋季预报名折扣",
    activityType: "LIMITED_DISCOUNT",
    enabled: true,
    participantCount: 76,
    conversionAmount: 0,
    startAt: "2026-08-01T09:00:00",
    endAt: "2026-09-15T23:59:00",
    createdAt: "2026-07-12T13:50:00",
  },
  {
    id: "8",
    activityCode: "YYHD000008",
    activityName: "渠道客户拼团",
    activityType: "GROUP_BUY",
    enabled: true,
    participantCount: 304,
    conversionAmount: 0,
    startAt: "2026-07-12T09:00:00",
    endAt: "2026-07-25T23:59:00",
    createdAt: "2026-07-06T12:30:00",
  },
  {
    id: "9",
    activityCode: "YYHD000009",
    activityName: "老学员复购满减",
    activityType: "FULL_REDUCTION",
    enabled: true,
    participantCount: 0,
    conversionAmount: 0,
    startAt: "2026-08-10T09:00:00",
    endAt: "2026-09-10T23:59:00",
    createdAt: "2026-07-13T09:12:00",
  },
  {
    id: "10",
    activityCode: "YYHD000010",
    activityName: "校区邀约转介绍",
    activityType: "REFERRAL",
    enabled: true,
    participantCount: 0,
    conversionAmount: 0,
    startAt: "2026-08-15T09:00:00",
    endAt: "2026-09-30T23:59:00",
    createdAt: "2026-07-13T14:30:00",
  },
];

/** Read local activity records and seed demo data when empty. */
export function readActivities() {
  try {
    const raw = window.localStorage.getItem(storageKey);
    if (!raw) {
      return demoActivities;
    }
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as ActivityItem[]) : demoActivities;
  } catch {
    return demoActivities;
  }
}

/** Persist local activity records for the demo activity module. */
export function saveActivities(items: ActivityItem[]) {
  window.localStorage.setItem(storageKey, JSON.stringify(items));
}

/** Build a readable YYHD activity code from the current largest local sequence. */
export function nextActivityCode(items: ActivityItem[]) {
  const maxSequence = items.reduce((max, item) => {
    const matched = item.activityCode.match(/YYHD(\d{6})$/);
    return matched ? Math.max(max, Number(matched[1])) : max;
  }, 0);
  return `YYHD${String(maxSequence + 1).padStart(6, "0")}`;
}

/** Derive display status from enabled and activity time range. */
export function getActivityStatus(item: ActivityItem, now = new Date()): ActivityStatus {
  if (!item.enabled) {
    return "DISABLED";
  }
  const startTime = new Date(item.startAt).getTime();
  const endTime = new Date(item.endAt).getTime();
  const nowTime = now.getTime();
  if (nowTime < startTime) {
    return "NOT_STARTED";
  }
  if (nowTime > endTime) {
    return "ENDED";
  }
  return "IN_PROGRESS";
}
