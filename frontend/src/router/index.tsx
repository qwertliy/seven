import { Navigate, useRoutes } from "react-router-dom";
import RouteGuard from "@/components/auth/RouteGuard";
import AdminLayout from "@/layouts/AdminLayout";
import DepartmentPage from "@/pages/auth/DepartmentPage";
import LoginPage from "@/pages/auth/LoginPage";
import PermissionPage from "@/pages/auth/PermissionPage";
import PostPage from "@/pages/auth/PostPage";
import UserPage from "@/pages/auth/UserPage";
import ApprovalCcPage from "@/pages/approval/ApprovalCcPage";
import ApprovalDefinitionListPage from "@/pages/approval/ApprovalDefinitionListPage";
import ApprovalDesignerPage from "@/pages/approval/ApprovalDesignerPage";
import ApprovalDonePage from "@/pages/approval/ApprovalDonePage";
import ApprovalInstanceListPage from "@/pages/approval/ApprovalInstanceListPage";
import ApprovalTodoPage from "@/pages/approval/ApprovalTodoPage";
import EnterpriseDetailPage from "@/pages/crm/EnterpriseDetailPage";
import EnterpriseListPage from "@/pages/crm/EnterpriseListPage";
import BiddingDetailPage from "@/pages/crm/BiddingDetailPage";
import BiddingLibraryPage from "@/pages/crm/BiddingLibraryPage";
import BiddingListPage from "@/pages/crm/BiddingListPage";
import CContractListPage from "@/pages/crm/CContractListPage";
import CDealListPage from "@/pages/crm/CDealListPage";
import CPaymentListPage from "@/pages/crm/CPaymentListPage";
import ContractDetailPage from "@/pages/crm/ContractDetailPage";
import ContractListPage from "@/pages/crm/ContractListPage";
import CustomerDetailPage from "@/pages/crm/CustomerDetailPage";
import CustomerListPage from "@/pages/crm/CustomerListPage";
import FollowRecordListPage from "@/pages/crm/FollowRecordListPage";
import FollowReminderPage from "@/pages/crm/FollowReminderPage";
import LeadAssignmentPage from "@/pages/crm/LeadAssignmentPage";
import LeadDetailPage from "@/pages/crm/LeadDetailPage";
import LeadListPage from "@/pages/crm/LeadListPage";
import LeadPoolPage from "@/pages/crm/LeadPoolPage";
import OpportunityDetailPage from "@/pages/crm/OpportunityDetailPage";
import OpportunityListPage from "@/pages/crm/OpportunityListPage";
import ProjectDetailPage from "@/pages/crm/ProjectDetailPage";
import ProjectListPage from "@/pages/crm/ProjectListPage";
import DashboardPage from "@/pages/dashboard/DashboardPage";
import CertificateBasicConfigPage from "@/pages/education/CertificateBasicConfigPage";
import CertificatePage from "@/pages/education/CertificatePage";
import CourseProductDetailPage from "@/pages/education/CourseProductDetailPage";
import CourseProductPage from "@/pages/education/CourseProductPage";
import ProductSkuPage from "@/pages/education/ProductSkuPage";
import StudentDetailPage from "@/pages/education/StudentDetailPage";
import StudentListPage from "@/pages/education/StudentListPage";
import ForbiddenPage from "@/pages/exception/ForbiddenPage";
import NotFoundPage from "@/pages/exception/NotFoundPage";
import NotificationListPage from "@/pages/notifications/NotificationListPage";
import SystemSettingsPage from "@/pages/settings/SystemSettingsPage";

function AppRouter() {
  return useRoutes([
    {
      path: "/",
      element: <Navigate to="/dashboard" replace />,
    },
    {
      element: <RouteGuard requireAuth={false} />,
      children: [
        {
          path: "/login",
          element: <LoginPage />,
        },
      ],
    },
    {
      path: "/403",
      element: <ForbiddenPage />,
    },
    {
      element: <RouteGuard />,
      children: [
        {
          path: "/",
          element: <AdminLayout />,
          children: [
            {
              path: "dashboard",
              element: <DashboardPage />,
            },
            {
              path: "crm/leads",
              element: <LeadListPage />,
            },
            {
              path: "crm/leads/:id",
              element: <LeadDetailPage />,
            },
            {
              path: "crm/lead-pool",
              element: <LeadPoolPage />,
            },
            {
              path: "crm/lead-assignments",
              element: <LeadAssignmentPage />,
            },
            {
              path: "crm/customers",
              element: <CustomerListPage />,
            },
            {
              path: "crm/customers/:id",
              element: <CustomerDetailPage />,
            },
            {
              path: "crm/follow-records",
              element: <FollowRecordListPage />,
            },
            {
              path: "crm/follow-reminders",
              element: <FollowReminderPage />,
            },
            {
              path: "crm/deals",
              element: <CDealListPage />,
            },
            {
              path: "crm/c-contracts",
              element: <CContractListPage />,
            },
            {
              path: "crm/c-payments",
              element: <CPaymentListPage />,
            },
            {
              path: "crm/enterprises",
              element: <EnterpriseListPage />,
            },
            {
              path: "crm/enterprises/:id",
              element: <EnterpriseDetailPage />,
            },
            {
              path: "crm/opportunities",
              element: <OpportunityListPage />,
            },
            {
              path: "crm/opportunities/:id",
              element: <OpportunityDetailPage />,
            },
            {
              path: "crm/projects",
              element: <ProjectListPage />,
            },
            {
              path: "crm/projects/:id",
              element: <ProjectDetailPage />,
            },
            {
              path: "crm/biddings",
              element: <BiddingListPage />,
            },
            {
              path: "crm/biddings/:id",
              element: <BiddingDetailPage />,
            },
            {
              path: "crm/bidding-library",
              element: <BiddingLibraryPage />,
            },
            {
              path: "crm/contracts",
              element: <ContractListPage />,
            },
            {
              path: "crm/contracts/:id",
              element: <ContractDetailPage />,
            },
            {
              path: "auth/departments",
              element: <DepartmentPage />,
            },
            {
              path: "auth/posts",
              element: <PostPage />,
            },
            {
              path: "auth/users",
              element: <UserPage />,
            },
            {
              path: "auth/permissions",
              element: <PermissionPage />,
            },
            {
              path: "settings",
              element: <SystemSettingsPage />,
            },
            {
              path: "notifications",
              element: <NotificationListPage />,
            },
            {
              path: "settings/crm-lead-rules",
              element: <Navigate to="/settings?tab=lead-rule" replace />,
            },
            {
              path: "settings/fields",
              element: <Navigate to="/settings?tab=dictionary" replace />,
            },
            {
              path: "approval/definitions",
              element: <ApprovalDefinitionListPage />,
            },
            {
              path: "approval/definitions/:id/designer",
              element: <ApprovalDesignerPage />,
            },
            {
              path: "approval/instances",
              element: <ApprovalInstanceListPage />,
            },
            {
              path: "approval/todo",
              element: <ApprovalTodoPage />,
            },
            {
              path: "approval/done",
              element: <ApprovalDonePage />,
            },
            {
              path: "approval/cc",
              element: <ApprovalCcPage />,
            },
            {
              path: "education/certificates",
              element: <CertificatePage />,
            },
            {
              path: "education/certificate-basic-config",
              element: <CertificateBasicConfigPage />,
            },
            {
              path: "education/product-skus",
              element: <ProductSkuPage />,
            },
            {
              path: "education/course-products",
              element: <CourseProductPage />,
            },
            {
              path: "education/course-products/:id",
              element: <CourseProductDetailPage />,
            },
            {
              path: "education/students",
              element: <StudentListPage />,
            },
            {
              path: "education/students/:id",
              element: <StudentDetailPage />,
            },
          ],
        },
      ],
    },
    {
      path: "*",
      element: <NotFoundPage />,
    },
  ]);
}

export default AppRouter;
