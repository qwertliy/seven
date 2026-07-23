import { type AuthUser } from "./authStorage";

type PathPermissionRule = {
  path: string;
  permission?: string;
  anyOf?: string[];
};

const knownAdminPathPrefixes = [
  "/ai-assistant",
  "/approval",
  "/ai",
  "/auth",
  "/ai-phone",
  "/crm",
  "/education",
  "/finance",
  "/invoices",
  "/notifications",
  "/operations",
  "/operation",
  "/settings",
  "/system",
];

const pathPermissionRules: PathPermissionRule[] = [
  { path: "/dashboard", permission: "dashboard:view" },
  { path: "/ai-assistant/config", permission: "ai-assistant:config:menu" },
  { path: "/crm/leads", permission: "crm:c-lead:list" },
  { path: "/crm/lead-pool", permission: "crm:c-lead:pool" },
  { path: "/crm/lead-assignments", permission: "crm:c-lead:assign-manage" },
  { path: "/crm/ai-phone/customer-leads", permission: "crm:ai-customer-lead:menu" },
  { path: "/crm/customers", permission: "crm:c-customer:list" },
  { path: "/crm/follow-records", permission: "crm:c-customer:follow-record" },
  { path: "/crm/follow-reminders", permission: "crm:c-customer:follow-remind" },
  { path: "/crm/deals", permission: "crm:c-deal:list" },
  { path: "/crm/c-contracts", permission: "crm:c-contract:list" },
  { path: "/crm/c-payments", permission: "crm:c-payment:list" },
  { path: "/crm/business-reports", permission: "crm:business-report:menu" },
  { path: "/crm/recruitment-targets", permission: "crm:recruitment-target:menu" },
  { path: "/crm/enterprises", permission: "crm:enterprise" },
  { path: "/crm/opportunities", permission: "crm:opportunity" },
  { path: "/crm/projects", permission: "crm:project" },
  { path: "/crm/biddings", permission: "crm:bidding" },
  { path: "/crm/bidding-library", permission: "crm:bidding-library" },
  { path: "/crm/contracts", permission: "crm:contract" },
  { path: "/auth/departments", permission: "auth:department" },
  { path: "/auth/posts", permission: "auth:post" },
  { path: "/auth/users", permission: "auth:user" },
  { path: "/auth/permissions", permission: "auth:permission" },
  { path: "/ai-phone/employees", permission: "ai-phone:employee:list" },
  { path: "/ai-phone/devices", permission: "ai-phone:device:list" },
  { path: "/ai-phone/customer-fields", permission: "ai-phone:customer-field:menu" },
  { path: "/ai-phone/customer-lifecycle", permission: "ai-phone:customer-lifecycle:menu" },
  { path: "/ai-phone/customer-groups", permission: "ai-phone:customer-group:menu" },
  { path: "/ai-phone/customer-channels", permission: "ai-phone:customer-channel:menu" },
  { path: "/ai-phone/customer-tags", permission: "ai-phone:customer-tag:menu" },
  { path: "/ai-phone/messages/calls", permission: "ai-phone:message:call:list" },
  { path: "/ai-phone/messages/sms", permission: "ai-phone:message:sms:list" },
  {
    path: "/ai-phone/messages/wechat-calls",
    permission: "ai-phone:message:wechat-call:list",
  },
  { path: "/ai-phone/messages/visits", permission: "ai-phone:message:visit:list" },
  { path: "/ai/action-pending", permission: "ai:action-pending:menu" },
  { path: "/ai-assistant/request-queue", permission: "ai-assistant:request-queue:menu" },
  { path: "/system/operation-logs", permission: "system:operation-log" },
  { path: "/system/scheduled-jobs", permission: "system:scheduled-job" },
  { path: "/system/order-channels", permission: "system:order-channel:menu" },
  { path: "/system/suppliers", permission: "system:supplier:menu" },
  { path: "/finance/payables/supplier-expenses", permission: "finance:supplier-expense:view" },
  {
    path: "/finance/payables/supplier-expense-applications",
    permission: "finance:supplier-expense-application:view",
  },
  {
    path: "/settings",
    anyOf: [
      "settings:crm-lead-rule",
      "settings:field",
      "settings:site:menu",
      "settings:receipt-account",
      "settings:business-subject",
      "education:student-material:menu",
      "education:exam-rule:menu",
    ],
  },
  { path: "/finance/payables/refund-applications", permission: "finance:refund-application:view" },
  { path: "/finance/special/refund-applications", permission: "finance:refund-application:view" },
  { path: "/finance/payables/rebate-applications", permission: "finance:rebate-application:view" },
  {
    path: "/finance/payables/appraisal-fee-applications",
    permission: "finance:appraisal-fee-application:view",
  },
  { path: "/finance/funds/ledgers", permission: "finance:fund-ledger:view" },
  { path: "/finance/funds/receivables", permission: "finance:receivable:view" },
  { path: "/finance/invoice-applications", permission: "finance:invoice-application:view" },
  { path: "/invoices/my-invoices", anyOf: [] },
  { path: "/notifications", permission: "notification:view" },
  { path: "/operations/activities", anyOf: [] },
  { path: "/operation/coupons", permission: "operation:coupon:menu" },
  {
    path: "/operation/notifications",
    permission: "operation:notification:view",
  },
  { path: "/approval/definitions", permission: "approval:definition" },
  { path: "/approval/instances", permission: "approval:instance:view" },
  { path: "/approval/todo", permission: "approval:todo" },
  { path: "/approval/done", permission: "approval:done" },
  { path: "/approval/cc", permission: "approval:cc" },
  { path: "/education/courses", permission: "education:course:menu" },
  { path: "/education/course-system", permission: "education:course-system:menu" },
  { path: "/education/course-categories", permission: "education:course-category:menu" },
  { path: "/education/certificates", permission: "certificate:menu" },
  {
    path: "/education/certificate-basic-config",
    permission: "certificate-basic-config:menu",
  },
  { path: "/education/product-skus", permission: "product:sku:menu" },
  { path: "/education/course-products", permission: "product:package:menu" },
  { path: "/education/question-banks", permission: "education:question-bank:menu" },
  {
    path: "/education/new-question-bank/banks",
    permission: "new-question-bank:bank:menu",
  },
  {
    path: "/education/new-question-bank/subjects",
    permission: "new-question-bank:subject:menu",
  },
  {
    path: "/education/new-question-bank/questions",
    permission: "new-question-bank:question:menu",
  },
  {
    path: "/education/new-question-bank/rules",
    permission: "new-question-bank:rule:menu",
  },
  {
    path: "/education/question-bank-subjects",
    permission: "education:question-bank-subject:menu",
  },
  {
    path: "/education/question-bank-chapters",
    permission: "education:question-bank-chapter:menu",
  },
  { path: "/education/exam-papers", permission: "education:exam-paper:menu" },
  {
    path: "/education/exam-paper-rules",
    permission: "education:question-bank:exam-rule:menu",
  },
  {
    path: "/education/mock-exams/tasks",
    permission: "education:mock-exam-task:menu",
  },
  { path: "/education/true-exams", permission: "education:true-exam-task:menu" },
  { path: "/education/mock-exams/scenes", permission: "education:mock-exam-scene:menu" },
  { path: "/education/mock-exams/scores", permission: "education:mock-exam-score:menu" },
  { path: "/education/mock-exams/review", permission: "education:mock-exam-review:menu" },
  {
    path: "/education/mock-exams/wrong-questions",
    permission: "education:mock-exam-wrong-question:menu",
  },
  {
    path: "/education/mock-exams/wrong-questions/:questionId/students",
    permission: "education:mock-exam-wrong-question:view",
  },
  {
    path: "/education/mock-exams/teacher-pad/students",
    permission: "education:mock-exam-pad:view",
  },
  { path: "/education/mock-exams/teacher-pad", permission: "education:mock-exam-pad:menu" },
  { path: "/education/mock-exams/student-pad", permission: "education:mock-exam-pad:student-view" },
  {
    path: "/education/mock-exams/ai-grading-rules",
    permission: "education:mock-exam:ai-grading-rule:menu",
  },
  { path: "/education/students", permission: "education:student:menu" },
  { path: "/education/student-orders", permission: "education:student-order:menu" },
  { path: "/education/student-learning-records", permission: "education:student-learning-record:menu" },
  { path: "/education/student-todos", permission: "education:student-todo:menu" },
  { path: "/education/student-material-reviews", permission: "education:student-material-review:menu" },
  { path: "/education/schedules", permission: "education:schedule:menu" },
  { path: "/education/bookings", permission: "education:booking-record:menu" },
  { path: "/education/teaching-plans", permission: "education:teaching-plan:menu" },
  { path: "/education/checkins", permission: "education:checkin:menu" },
  {
    path: "/education/teaching-service/teaching-plans",
    permission: "education:teaching-service-plan:menu",
  },
  {
    path: "/education/teaching-service/checkins",
    permission: "education:teaching-service-checkin:menu",
  },
  { path: "/education/auto-schedules", permission: "education:auto-schedule:menu" },
  { path: "/education/classes", permission: "education:class:menu" },
  { path: "/education/class-rules", permission: "education:class-rule:menu" },
  { path: "/education/class-assignments", permission: "education:class-assignment:menu" },
  { path: "/education/teachers", permission: "education:teacher:menu" },
  { path: "/education/lifecycle", permission: "education:lifecycle:menu" },
  { path: "/education/exam-scores", permission: "education:exam-score:menu" },
];

/** 鍒ゆ柇褰撳墠鐢ㄦ埛鏄惁涓鸿秴绾х鐞嗗憳瑙掕壊銆?*/
function isSuperAdmin(user: AuthUser | null) {
  return user?.roleCodes.includes("SUPER_ADMIN") ?? false;
}

function matchesPath(normalizedPath: string, rulePath: string) {
  return normalizedPath === rulePath || normalizedPath.startsWith(`${rulePath}/`);
}

function isKnownAdminPath(normalizedPath: string) {
  return knownAdminPathPrefixes.some(
    (prefix) => normalizedPath === prefix || normalizedPath.startsWith(`${prefix}/`),
  );
}

/** 鍒ゆ柇褰撳墠鐢ㄦ埛鏄惁鎷ユ湁鎸囧畾鏉冮檺鐮併€?*/
export function hasPermission(user: AuthUser | null, permissionCode: string) {
  if (!permissionCode) {
    return true;
  }

  if (isSuperAdmin(user)) {
    return true;
  }

  return user?.permissionCodes.includes(permissionCode) ?? false;
}

/** 鍒ゆ柇褰撳墠鐢ㄦ埛鏄惁鎷ユ湁浠绘剰涓€涓潈闄愮爜銆?*/
export function hasAnyPermission(
  user: AuthUser | null,
  permissionCodes: string[]
) {
  if (permissionCodes.length === 0) {
    return true;
  }

  return permissionCodes.some((code) => hasPermission(user, code));
}

/** 鏍规嵁鍓嶇璺敱璺緞鍒ゆ柇褰撳墠鐢ㄦ埛鏄惁鍙闂〉闈€?*/
export function canAccessPath(user: AuthUser | null, pathname: string) {
  const normalizedPath = pathname.split("?")[0];

  if (!user) {
    return false;
  }

  if (isSuperAdmin(user)) {
    return true;
  }

  if (normalizedPath === "/403") {
    return true;
  }

  const matchedRule = pathPermissionRules.find((rule) =>
    matchesPath(normalizedPath, rule.path),
  );

  if (matchedRule?.permission) {
    return hasPermission(user, matchedRule.permission);
  }

  if (matchedRule?.anyOf) {
    return hasAnyPermission(user, matchedRule.anyOf);
  }

  return !isKnownAdminPath(normalizedPath);
}

/** 鍒ゆ柇褰撳墠鐢ㄦ埛鏄惁鍙搷浣滄寚瀹氱敤鎴疯銆?*/
export function canAccessUserRow(
  user: AuthUser | null,
  row: { id: number; roleCodes?: string[]; status?: string }
) {
  if (!user) {
    return false;
  }

  if (hasPermission(user, "auth:user:update")) {
    return true;
  }

  return row.id === user.id;
}

/** 鍒ゆ柇褰撳墠鐢ㄦ埛鏄惁鍙噸缃寚瀹氱敤鎴峰瘑鐮併€?*/
export function canResetUserPassword(
  user: AuthUser | null,
  row: { id: number; roleCodes?: string[] }
) {
  if (!hasPermission(user, "auth:user:reset-password")) {
    return false;
  }

  if (row.id === user?.id) {
    return false;
  }

  return (
    !(row.roleCodes ?? []).includes("SUPER_ADMIN") ||
    (user?.roleCodes ?? []).includes("SUPER_ADMIN")
  );
}

/** 鍒ゆ柇褰撳墠鐢ㄦ埛鏄惁鍙搷浣滄寚瀹氳鍗曡銆?*/
export function canAccessCOrderRow(
  user: AuthUser | null,
  row: { ownerId?: number | null; teacherId?: number | null; createdBy?: number | null; recruiterId?: number | null; sourceOwnerId?: number | null }
) {
  if (!user) {
    return false;
  }

  const relatedIds = [
    row.ownerId,
    row.teacherId,
    row.createdBy,
    row.recruiterId,
    row.sourceOwnerId,
  ].filter((value): value is number => typeof value === "number" && value > 0);

  return relatedIds.includes(user.id);
}

