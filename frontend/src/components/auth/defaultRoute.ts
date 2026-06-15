import { navigationSections, type NavigationItem } from "../admin/adminNavigation";
import { type AuthUser } from "./authStorage";
import { canAccessPath, hasAnyPermission, hasPermission } from "./permission";

const blockedRedirectPaths = new Set(["", "/", "/login", "/403"]);

function isItemAccessible(user: AuthUser | null, item: NavigationItem) {
  if (item.disabled) {
    return false;
  }

  if (item.permission) {
    return hasPermission(user, item.permission);
  }

  if (item.anyOf) {
    return hasAnyPermission(user, item.anyOf);
  }

  return item.path ? canAccessPath(user, item.path) : false;
}

function findFirstItemPath(user: AuthUser | null, items: NavigationItem[]) {
  for (const item of items) {
    if (item.disabled) {
      continue;
    }

    if (item.path && isItemAccessible(user, item)) {
      return item.path;
    }

    if (item.children) {
      const childPath = findFirstItemPath(user, item.children);
      if (childPath) {
        return childPath;
      }
    }
  }

  return null;
}

function isValidRedirectCandidate(path?: string) {
  if (!path || !path.startsWith("/") || path.startsWith("//")) {
    return false;
  }

  const pathname = path.split(/[?#]/)[0] ?? "";
  return !blockedRedirectPaths.has(pathname);
}

/** 按左侧菜单顺序查找当前用户可访问的第一个页面。 */
export function findFirstAccessiblePath(user: AuthUser | null) {
  for (const section of navigationSections) {
    const path = findFirstItemPath(user, section.items);
    if (path) {
      return path;
    }
  }

  return "/403";
}

/** 解析登录后的跳转地址，优先回到可访问来源页，否则进入首个有权限菜单页。 */
export function resolveAuthorizedRedirect(
  user: AuthUser | null,
  candidatePath?: string,
) {
  if (isValidRedirectCandidate(candidatePath) && canAccessPath(user, candidatePath!)) {
    return candidatePath!;
  }

  return findFirstAccessiblePath(user);
}
