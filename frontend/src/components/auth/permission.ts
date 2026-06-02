import { type AuthUser } from "./authStorage";

export function hasPermission(user: AuthUser | null, permissionCode: string) {
  if (!permissionCode) {
    return true;
  }

  return user?.permissionCodes.includes(permissionCode) ?? false;
}

export function hasAnyPermission(
  user: AuthUser | null,
  permissionCodes: string[]
) {
  if (permissionCodes.length === 0) {
    return true;
  }

  return permissionCodes.some((code) => hasPermission(user, code));
}

export function canAccessPath(user: AuthUser | null, pathname: string) {
  const normalizedPath = pathname.split("?")[0];

  if (!user) {
    return false;
  }

  if (normalizedPath === "/403") {
    return true;
  }

  if (normalizedPath === "/dashboard") {
    return hasPermission(user, "dashboard:view");
  }

  if (normalizedPath.startsWith("/crm/leads")) {
    return hasPermission(user, "crm:c-lead:list");
  }

  if (normalizedPath.startsWith("/crm/lead-pool")) {
    return hasPermission(user, "crm:c-lead:pool");
  }

  if (normalizedPath.startsWith("/crm/lead-assignments")) {
    return hasPermission(user, "crm:c-lead:assign-manage");
  }

  if (normalizedPath.startsWith("/crm/customers")) {
    return hasPermission(user, "crm:c-customer:list");
  }

  if (normalizedPath.startsWith("/crm/follow-records")) {
    return hasPermission(user, "crm:c-customer:follow-record");
  }

  if (normalizedPath.startsWith("/crm/follow-reminders")) {
    return hasPermission(user, "crm:c-customer:follow-remind");
  }

  if (normalizedPath.startsWith("/crm/deals")) {
    return hasPermission(user, "crm:c-deal:list");
  }

  if (normalizedPath.startsWith("/crm/c-contracts")) {
    return hasPermission(user, "crm:c-contract:list");
  }

  if (normalizedPath.startsWith("/crm/c-payments")) {
    return hasPermission(user, "crm:c-payment:list");
  }

  if (normalizedPath.startsWith("/crm/enterprises")) {
    return hasPermission(user, "crm:enterprise");
  }

  if (normalizedPath.startsWith("/crm/opportunities")) {
    return hasPermission(user, "crm:opportunity");
  }

  if (normalizedPath.startsWith("/crm/projects")) {
    return hasPermission(user, "crm:project");
  }

  if (normalizedPath.startsWith("/crm/biddings")) {
    return hasPermission(user, "crm:bidding");
  }

  if (normalizedPath.startsWith("/crm/bidding-library")) {
    return hasPermission(user, "crm:bidding-library");
  }

  if (normalizedPath.startsWith("/crm/contracts")) {
    return hasPermission(user, "crm:contract");
  }

  if (normalizedPath.startsWith("/auth/departments")) {
    return hasPermission(user, "auth:department");
  }

  if (normalizedPath.startsWith("/auth/posts")) {
    return hasPermission(user, "auth:post");
  }

  if (normalizedPath.startsWith("/auth/users")) {
    return hasPermission(user, "auth:user");
  }

  if (normalizedPath.startsWith("/auth/permissions")) {
    return hasPermission(user, "auth:permission");
  }

  if (normalizedPath.startsWith("/ai-phone/employees")) {
    return hasPermission(user, "ai-phone:employee:list");
  }

  if (normalizedPath.startsWith("/ai-phone/devices")) {
    return hasPermission(user, "ai-phone:device:list");
  }

  if (normalizedPath.startsWith("/system/operation-logs")) {
    return hasPermission(user, "system:operation-log");
  }

  if (normalizedPath.startsWith("/system/order-channels")) {
    return hasPermission(user, "system:order-channel:menu");
  }

  if (normalizedPath.startsWith("/system/suppliers")) {
    return hasPermission(user, "system:supplier:menu");
  }

  if (normalizedPath.startsWith("/finance/payables/supplier-expenses")) {
    return hasPermission(user, "finance:supplier-expense:menu");
  }

  if (
    normalizedPath === "/settings" ||
    normalizedPath.startsWith("/settings/")
  ) {
    return hasAnyPermission(user, [
      "settings:crm-lead-rule",
      "settings:field",
      "education:student-material:menu",
      "education:exam-rule:menu",
    ]);
  }

  if (
    normalizedPath.startsWith("/finance/payables/refund-applications") ||
    normalizedPath.startsWith("/finance/special/refund-applications")
  ) {
    return hasPermission(user, "finance:refund-application:menu");
  }

  if (normalizedPath.startsWith("/finance/payables/rebate-applications")) {
    return hasPermission(user, "finance:rebate-application:menu");
  }

  if (normalizedPath.startsWith("/finance/funds/ledgers")) {
    return hasPermission(user, "finance:fund-ledger:menu");
  }

  if (normalizedPath.startsWith("/finance/funds/receivables")) {
    return hasPermission(user, "finance:receivable:menu");
  }

  if (normalizedPath.startsWith("/notifications")) {
    return hasPermission(user, "notification:view");
  }

  if (normalizedPath.startsWith("/approval/definitions")) {
    return hasPermission(user, "approval:definition");
  }

  if (normalizedPath.startsWith("/approval/instances")) {
    return hasPermission(user, "approval:instance");
  }

  if (normalizedPath.startsWith("/approval/todo")) {
    return hasPermission(user, "approval:todo");
  }

  if (normalizedPath.startsWith("/approval/done")) {
    return hasPermission(user, "approval:done");
  }

  if (normalizedPath.startsWith("/approval/cc")) {
    return hasPermission(user, "approval:cc");
  }

  if (normalizedPath.startsWith("/education/certificates")) {
    return hasPermission(user, "certificate:menu");
  }

  if (normalizedPath.startsWith("/education/certificate-basic-config")) {
    return hasPermission(user, "certificate-basic-config:menu");
  }

  if (normalizedPath.startsWith("/education/product-skus")) {
    return hasPermission(user, "product:sku:menu");
  }

  if (normalizedPath.startsWith("/education/course-products")) {
    return hasPermission(user, "product:package:menu");
  }

  if (normalizedPath.startsWith("/education/teachers")) {
    return hasPermission(user, "education:teacher:menu");
  }

  if (normalizedPath.startsWith("/education/teaching-plans")) {
    return hasPermission(user, "education:teaching-plan:menu");
  }

  if (normalizedPath.startsWith("/education/checkins")) {
    return hasPermission(user, "education:checkin:menu");
  }

  if (normalizedPath.startsWith("/education/schedules")) {
    return hasPermission(user, "education:schedule:menu");
  }

  if (normalizedPath.startsWith("/education/auto-schedules")) {
    return hasPermission(user, "education:auto-schedule:menu");
  }

  if (normalizedPath.startsWith("/education/classes")) {
    return hasPermission(user, "education:class:menu");
  }

  if (normalizedPath.startsWith("/education/class-rules")) {
    return hasPermission(user, "education:class-rule:menu");
  }

  if (normalizedPath.startsWith("/education/class-assignments")) {
    return hasPermission(user, "education:class-assignment:menu");
  }

  if (normalizedPath.startsWith("/education/students")) {
    return hasPermission(user, "education:student:menu");
  }

  if (normalizedPath.startsWith("/education/lifecycle")) {
    return hasPermission(user, "education:lifecycle:menu");
  }

  return true;
}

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
