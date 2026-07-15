import { Link, useLocation } from "react-router-dom";
import { navigationSections, type NavigationItem } from "../adminNavigation";
import { canAccessPath, hasAnyPermission, hasPermission } from "../../auth/permission";
import useAuth from "../../auth/useAuth";
import "./index.css";

type AdminSidebarProps = {
  expandedMenus: Record<string, boolean>;
  isSidebarCollapsed: boolean;
  isMobileSidebarOpen: boolean;
  todoBadgeCount?: number;
  badgeCountsByPath?: Record<string, number>;
  onToggleMenu: (sectionTitle: string, itemLabel: string) => void;
  onToggleSidebar: () => void;
  onNavigate: () => void;
};

function hasActiveChild(item: NavigationItem, pathname: string) {
  return Boolean(
    item.children?.some((child) =>
      Boolean(
        child.path &&
          (child.path === pathname || pathname.startsWith(`${child.path}/`)),
      ),
    ),
  );
}

function findChildrenTooltip(item: NavigationItem) {
  return item.children
    ?.filter((child) => child.label)
    .map((child) => child.label)
    .join(" / ");
}

function resolveItemBadge(
  item: NavigationItem,
  todoBadgeCount?: number,
  badgeCountsByPath?: Record<string, number>,
) {
  if (item.path && badgeCountsByPath?.[item.path] && badgeCountsByPath[item.path] > 0) {
    return String(badgeCountsByPath[item.path]);
  }
  const childBadgeTotal = item.children?.reduce((total, child) => {
    if (!child.path) {
      return total;
    }
    return total + (badgeCountsByPath?.[child.path] || 0);
  }, 0);
  if (childBadgeTotal && childBadgeTotal > 0) {
    return String(childBadgeTotal);
  }
  if (item.path === "/approval/todo" && todoBadgeCount && todoBadgeCount > 0) {
    return String(todoBadgeCount);
  }
  return item.badge;
}

function filterNavigationItem(
  item: NavigationItem,
  user: ReturnType<typeof useAuth>["user"],
): NavigationItem | null {
  if (item.children) {
    const visibleChildren = item.children.filter((child) => {
      if (!child.path) {
        return false;
      }

      if (child.permission) {
        return hasPermission(user, child.permission);
      }

      if (child.anyOf) {
        return hasAnyPermission(user, child.anyOf);
      }

      return canAccessPath(user, child.path);
    });

    if (visibleChildren.length === 0) {
      return null;
    }

    return {
      ...item,
      children: visibleChildren,
    };
  }

  if (!item.path) {
    return null;
  }

  if (item.permission) {
    return hasPermission(user, item.permission) ? item : null;
  }

  if (item.anyOf) {
    return hasAnyPermission(user, item.anyOf) ? item : null;
  }

  return canAccessPath(user, item.path) ? item : null;
}

const fixedApprovalMenuLabels = new Set(["审批中心", "审批定义", "我的审批"]);

function lockedMenuLabel(label: string, className: string) {
  const shouldLockLabel = fixedApprovalMenuLabels.has(label);

  return (
    <span
      className={`${className}${shouldLockLabel ? " notranslate" : ""}`}
      translate={shouldLockLabel ? "no" : undefined}
    >
      {label}
    </span>
  );
}

function AdminSidebar({
  expandedMenus,
  isSidebarCollapsed,
  isMobileSidebarOpen,
  todoBadgeCount,
  badgeCountsByPath,
  onToggleMenu,
  onToggleSidebar,
  onNavigate,
}: AdminSidebarProps) {
  const { pathname } = useLocation();
  const { user } = useAuth();
  const visibleSections = navigationSections
    .map((section) => ({
      ...section,
      items: section.items
        .map((item) => filterNavigationItem(item, user))
        .filter((item): item is NavigationItem => item !== null),
    }))
    .filter((section) => section.items.length > 0);

  return (
    <aside
      className={`prototype-sidebar ${isMobileSidebarOpen ? "mobile-open" : ""}`}
    >
      <div className="prototype-sidebar-header">
        <div>
          <h4>
            <i className="bi bi-mortarboard-fill" /> 锦辉教育平台
          </h4>
          <p>锦辉教育平台 v2.0</p>
        </div>
        <button
          type="button"
          className="prototype-sidebar-toggle"
          onClick={onToggleSidebar}
          aria-label={isSidebarCollapsed ? "展开侧边栏" : "收起侧边栏"}
        >
          <i
            className={`bi ${isSidebarCollapsed ? "bi-layout-sidebar-inset" : "bi-layout-sidebar"}`}
          />
        </button>
      </div>

      <div className="prototype-sidebar-scroll">
        {visibleSections.map((section) => (
          <nav key={section.title} className="prototype-nav-section">
            <div className="prototype-nav-section-title">
              {fixedApprovalMenuLabels.has(section.title) ? lockedMenuLabel(section.title, "") : section.title}
            </div>
            {section.items.map((item) => {
              const menuKey = `${section.title}-${item.label}`;
              const isExpanded = expandedMenus[menuKey];
              const isActive =
                item.path === pathname || hasActiveChild(item, pathname);
              const itemBadge = resolveItemBadge(item, todoBadgeCount, badgeCountsByPath);
              const tooltip = isSidebarCollapsed ? item.label : undefined;
              const childrenTooltip = isSidebarCollapsed
                ? findChildrenTooltip(item)
                : undefined;

              if (item.children) {
                return (
                  <div
                    key={menuKey}
                    className="prototype-nav-group"
                    data-tooltip={tooltip}
                    data-children-tooltip={childrenTooltip}
                  >
                    <button
                      type="button"
                      className={`prototype-nav-item has-submenu ${isExpanded ? "expanded" : ""} ${isActive ? "active" : ""}`}
                      onClick={() => onToggleMenu(section.title, item.label)}
                      aria-expanded={isExpanded}
                      title={tooltip}
                    >
                      <span className="prototype-nav-item-main">
                        {item.icon ? <i className={`bi ${item.icon}`} /> : null}
                        {lockedMenuLabel(item.label, "prototype-nav-item-label")}
                      </span>
                      {itemBadge ? (
                        <span className="prototype-badge">{itemBadge}</span>
                      ) : null}
                    </button>
                    <div
                      className={`prototype-submenu ${isExpanded ? "open" : ""}`}
                    >
                      {item.children.map((child) => {
                        const childActive = child.path === pathname;
                        const childClassName = `prototype-nav-item prototype-submenu-item ${childActive ? "active" : ""} ${child.disabled ? "disabled" : ""}`;
                        const childBadge = resolveItemBadge(child, todoBadgeCount, badgeCountsByPath);

                        if (child.disabled || !child.path) {
                          return (
                            <button
                              key={`${menuKey}-${child.label}`}
                              type="button"
                              className={childClassName}
                            >
                              <span className="prototype-nav-item-main">
                                <span className="prototype-submenu-dot" />
                                {lockedMenuLabel(child.label, "prototype-nav-item-label")}
                              </span>
                              {childBadge ? (
                                <span className="prototype-badge">{childBadge}</span>
                              ) : null}
                            </button>
                          );
                        }

                        return (
                          <Link
                            key={`${menuKey}-${child.label}`}
                            to={child.path}
                            className={childClassName}
                            onClick={onNavigate}
                          >
                            <span className="prototype-nav-item-main">
                              <span className="prototype-submenu-dot" />
                              {lockedMenuLabel(child.label, "prototype-nav-item-label")}
                            </span>
                            {childBadge ? (
                              <span className="prototype-badge">{childBadge}</span>
                            ) : null}
                          </Link>
                        );
                      })}
                    </div>
                  </div>
                );
              }

              const itemClassName = `prototype-nav-item ${isActive ? "active" : ""} ${item.disabled ? "disabled" : ""}`;

              if (item.disabled || !item.path) {
                return (
                  <div
                    key={menuKey}
                    className="prototype-nav-group"
                    data-tooltip={tooltip}
                  >
                    <button
                      type="button"
                      className={itemClassName}
                      title={tooltip}
                    >
                      <span className="prototype-nav-item-main">
                        {item.icon ? <i className={`bi ${item.icon}`} /> : null}
                        {lockedMenuLabel(item.label, "prototype-nav-item-label")}
                      </span>
                      {itemBadge ? (
                        <span className="prototype-badge">{itemBadge}</span>
                      ) : null}
                    </button>
                  </div>
                );
              }

              return (
                <div
                  key={menuKey}
                  className="prototype-nav-group"
                  data-tooltip={tooltip}
                >
                  <Link
                    to={item.path}
                    className={itemClassName}
                    onClick={onNavigate}
                    title={tooltip}
                  >
                    <span className="prototype-nav-item-main">
                      {item.icon ? <i className={`bi ${item.icon}`} /> : null}
                      {lockedMenuLabel(item.label, "prototype-nav-item-label")}
                    </span>
                    {itemBadge ? (
                      <span className="prototype-badge">{itemBadge}</span>
                    ) : null}
                  </Link>
                </div>
              );
            })}
          </nav>
        ))}
      </div>
    </aside>
  );
}

export default AdminSidebar;
