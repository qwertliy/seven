import { type AuthUser } from "./authStorage";

export function hasPermission(user: AuthUser | null, permissionCode: string) {
  if (!permissionCode) {
    return true;
  }

  return user?.permissionCodes.includes(permissionCode) ?? false;
}

export function hasAnyPermission(
  user: AuthUser | null,
  permissionCodes: string[],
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
    return hasPermission(user, "crm:lead");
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

  if (normalizedPath.startsWith("/education/certificates")) {
    return hasPermission(user, "certificate:menu");
  }

  if (normalizedPath.startsWith("/education/certificate-basic-config")) {
    return hasPermission(user, "certificate-basic-config:menu");
  }

  return true;
}

export function canAccessUserRow(
  user: AuthUser | null,
  row: { id: number; roleCodes?: string[]; status?: string },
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
  row: { id: number; roleCodes?: string[] },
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
