import { Outlet, useLocation } from "react-router-dom";
import { useEffect, useMemo, useState } from "react";
import AdminHeader from "../../components/admin/AdminHeader";
import AdminSidebar from "../../components/admin/AdminSidebar";
import { navigationSections } from "../../components/admin/adminNavigation";
import { adminPageMeta } from "../../components/admin/pageRegistry";
import {
  BADGE_COUNTS_REFRESH_EVENT,
  fetchBadgeCounts,
} from "../../api/badgeCounts";
import "./index.css";

function createInitialExpandedMenus(activePath: string) {
  const expandedState: Record<string, boolean> = {};

  navigationSections.forEach((section) => {
    section.items.forEach((item) => {
      if (!item.children) {
        return;
      }
      const key = `${section.title}-${item.label}`;
      expandedState[key] = item.children.some(
        (child) =>
          Boolean(
            child.path &&
              (child.path === activePath || activePath.startsWith(`${child.path}/`)),
          ),
      );
    });
  });

  return expandedState;
}

function buildExpandedMenus(
  activePath: string,
  previous: Record<string, boolean>,
) {
  const nextState = { ...previous };

  navigationSections.forEach((section) => {
    section.items.forEach((item) => {
      if (!item.children) {
        return;
      }
      const key = `${section.title}-${item.label}`;
      if (
        item.children.some((child) =>
          Boolean(
            child.path &&
              (child.path === activePath || activePath.startsWith(`${child.path}/`)),
          ),
        )
      ) {
        nextState[key] = true;
      }
    });
  });

  return nextState;
}

function AdminLayout() {
  const { pathname } = useLocation();
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);
  const [todoBadgeCount, setTodoBadgeCount] = useState(0);
  const [financeRefundBadgeCount, setFinanceRefundBadgeCount] = useState(0);
  const [aiPhoneEmployeeUnboundCount, setAiPhoneEmployeeUnboundCount] = useState(0);
  const [financeRebateBadgeCount, setFinanceRebateBadgeCount] = useState(0);
  const [financeAppraisalFeeBadgeCount, setFinanceAppraisalFeeBadgeCount] = useState(0);
  const [financeInvoiceBadgeCount, setFinanceInvoiceBadgeCount] = useState(0);
  const [supplierRefundReceivableBadgeCount, setSupplierRefundReceivableBadgeCount] = useState(0);
  const [aiAssistantRequestQueueBadgeCount, setAiAssistantRequestQueueBadgeCount] = useState(0);
  const [expandedMenus, setExpandedMenus] = useState<Record<string, boolean>>(
    createInitialExpandedMenus(pathname),
  );

  useEffect(() => {
    let active = true;

    const syncBadgeCounts = (forceRefresh = false) => {
      void fetchBadgeCounts({ forceRefresh })
        .then((response) => {
          if (active) {
            setTodoBadgeCount(response.approvalTodoCount || 0);
            setFinanceRefundBadgeCount(response.financeRefundPendingCount || 0);
            setAiPhoneEmployeeUnboundCount(response.aiPhoneEmployeeUnboundCount || 0);
            setFinanceRebateBadgeCount(response.financeRebatePendingCount || 0);
            setFinanceAppraisalFeeBadgeCount(response.financeAppraisalFeePendingCount || 0);
            setFinanceInvoiceBadgeCount(response.financeInvoicePendingCount || 0);
            setSupplierRefundReceivableBadgeCount(response.supplierRefundReceivablePendingCount || 0);
            setAiAssistantRequestQueueBadgeCount(response.aiAssistantRequestQueuePendingCount || 0);
          }
        })
        .catch(() => {
          if (active) {
            setFinanceRefundBadgeCount(0);
            setFinanceRebateBadgeCount(0);
            setFinanceAppraisalFeeBadgeCount(0);
            setFinanceInvoiceBadgeCount(0);
            setSupplierRefundReceivableBadgeCount(0);
            setTodoBadgeCount(0);
            setAiPhoneEmployeeUnboundCount(0);
            setAiAssistantRequestQueueBadgeCount(0);
          }
        });
    };

    const handleVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        syncBadgeCounts(true);
      }
    };
    const handleWindowFocus = () => {
      syncBadgeCounts(true);
    };
    const handleBadgeCountsRefresh = () => {
      syncBadgeCounts(true);
    };

    syncBadgeCounts();
    window.addEventListener("focus", handleWindowFocus);
    document.addEventListener("visibilitychange", handleVisibilityChange);
    window.addEventListener(BADGE_COUNTS_REFRESH_EVENT, handleBadgeCountsRefresh);

    return () => {
      active = false;
      window.removeEventListener("focus", handleWindowFocus);
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      window.removeEventListener(BADGE_COUNTS_REFRESH_EVENT, handleBadgeCountsRefresh);
    };
  }, [pathname]);

  useEffect(() => {
    setExpandedMenus((previous) => buildExpandedMenus(pathname, previous));
  }, [pathname]);

  const currentTitle = useMemo(() => {
    if (pathname.startsWith("/education/mock-exams/teacher-pad/students/")) {
      return "学员模拟考试详情";
    }
    if (pathname.startsWith("/education/mock-exams/tasks/") && pathname !== "/education/mock-exams/tasks") {
      return "模考详情";
    }
    if (adminPageMeta[pathname]?.title) {
      return adminPageMeta[pathname].title;
    }

    const matchedEntry = Object.entries(adminPageMeta).find(([path]) => {
      return pathname.startsWith(`${path}/`);
    });
    return matchedEntry?.[1].title ?? "后台管理";
  }, [pathname]);

  const toggleMenu = (sectionTitle: string, itemLabel: string) => {
    const key = `${sectionTitle}-${itemLabel}`;
    setExpandedMenus((previous) => ({
      ...previous,
      [key]: !previous[key],
    }));
  };

  const toggleSidebar = () => {
    if (window.matchMedia("(max-width: 992px)").matches) {
      setIsMobileSidebarOpen((previous) => !previous);
      return;
    }

    setIsSidebarCollapsed((previous) => !previous);
  };

  const closeMobileSidebar = () => {
    setIsMobileSidebarOpen(false);
  };

  return (
    <div
      className={`prototype-admin-shell ${isSidebarCollapsed ? "sidebar-collapsed" : ""} ${isMobileSidebarOpen ? "mobile-sidebar-open" : ""}`}
    >
      <div
        className="prototype-sidebar-backdrop"
        onClick={closeMobileSidebar}
      />
      <AdminSidebar
        expandedMenus={expandedMenus}
        isSidebarCollapsed={isSidebarCollapsed}
        isMobileSidebarOpen={isMobileSidebarOpen}
        todoBadgeCount={todoBadgeCount}
        badgeCountsByPath={{
          "/finance/funds/receivables": supplierRefundReceivableBadgeCount,
          "/finance/invoice-applications": financeInvoiceBadgeCount,
          "/finance/payables/refund-applications": financeRefundBadgeCount,
          "/finance/payables/rebate-applications": financeRebateBadgeCount,
          "/finance/payables/appraisal-fee-applications": financeAppraisalFeeBadgeCount,
          "/finance/special/refund-applications": financeRefundBadgeCount,
          "/ai-phone/employees": aiPhoneEmployeeUnboundCount,
          "/ai-assistant/request-queue": aiAssistantRequestQueueBadgeCount,
        }}
        onToggleMenu={toggleMenu}
        onToggleSidebar={toggleSidebar}
        onNavigate={closeMobileSidebar}
      />
      <main className="prototype-main-content">
        <AdminHeader title={currentTitle} onToggleSidebar={toggleSidebar} />
        <section className="prototype-content-area">
          <Outlet />
        </section>
      </main>
    </div>
  );
}

export default AdminLayout;
