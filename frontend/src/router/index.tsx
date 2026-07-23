import { lazy, Suspense, type ReactNode } from "react";
import { Spin } from "antd";
import { Navigate, useRoutes } from "react-router-dom";
import RouteGuard from "@/components/auth/RouteGuard";
import { findFirstAccessiblePath } from "@/components/auth/defaultRoute";
import useAuth from "@/components/auth/useAuth";
import AdminLayout from "@/layouts/AdminLayout";

const LoginPage = lazy(() => import("@/pages/auth/LoginPage"));
const AiAssistantConfigPage = lazy(
  () => import("@/pages/aiAssistant/AiAssistantConfigPage")
);
const AiPhoneDevicePage = lazy(
  () => import("@/pages/aiPhone/AiPhoneDevicePage")
);
const AiPhoneEmployeePage = lazy(
  () => import("@/pages/aiPhone/AiPhoneEmployeePage")
);
const AiPhoneCustomerLeadPage = lazy(
  () => import("@/pages/aiPhone/AiPhoneCustomerLeadPage")
);
const AiPhoneCustomerFieldPage = lazy(
  () => import("@/pages/aiPhone/AiPhoneCustomerFieldPage")
);
const AiPhoneCustomerGroupPage = lazy(
  () => import("@/pages/aiPhone/AiPhoneCustomerGroupPage")
);
const AiPhoneCustomerChannelPage = lazy(
  () => import("@/pages/aiPhone/AiPhoneCustomerChannelPage")
);
const AiPhoneCustomerLifecyclePage = lazy(
  () => import("@/pages/aiPhone/AiPhoneCustomerLifecyclePage")
);
const AiPhoneCustomerTagPage = lazy(
  () => import("@/pages/aiPhone/AiPhoneCustomerTagPage")
);
const AiPhoneMessagePage = lazy(
  () => import("@/pages/aiPhone/AiMessageManagementPage")
);
const ActionPendingPage = lazy(
  () => import("@/pages/ai/ActionPendingPage")
);
const AiAssistantRequestQueuePage = lazy(
  () => import("@/pages/aiAssistant/RequestQueuePage")
);
const ForbiddenPage = lazy(() => import("@/pages/exception/ForbiddenPage"));
const NotFoundPage = lazy(() => import("@/pages/exception/NotFoundPage"));
const ContractSignPage = lazy(() => import("@/pages/public/ContractSignPage"));
const FeishuApprovalDetailPage = lazy(
  () => import("@/pages/public/FeishuApprovalDetailPage")
);
const ScheduleSignPage = lazy(() => import("@/pages/public/ScheduleSignPage"));
const DashboardPage = lazy(() => import("@/pages/dashboard/DashboardPage"));
const ProfilePage = lazy(() => import("@/pages/profile/ProfilePage"));
const DepartmentPage = lazy(() => import("@/pages/auth/DepartmentPage"));
const PermissionPage = lazy(() => import("@/pages/auth/PermissionPage"));
const PostPage = lazy(() => import("@/pages/auth/PostPage"));
const UserPage = lazy(() => import("@/pages/auth/UserPage"));
const ApprovalCcPage = lazy(() => import("@/pages/approval/ApprovalCcPage"));
const ApprovalDefinitionListPage = lazy(
  () => import("@/pages/approval/ApprovalDefinitionListPage")
);
const ApprovalDesignerPage = lazy(
  () => import("@/pages/approval/ApprovalDesignerPage")
);
const ApprovalDonePage = lazy(() => import("@/pages/approval/ApprovalDonePage"));
const ApprovalInstanceListPage = lazy(
  () => import("@/pages/approval/ApprovalInstanceListPage")
);
const ApprovalTodoPage = lazy(() => import("@/pages/approval/ApprovalTodoPage"));
const BiddingDetailPage = lazy(() => import("@/pages/crm/BiddingDetailPage"));
const BiddingLibraryPage = lazy(() => import("@/pages/crm/BiddingLibraryPage"));
const BiddingListPage = lazy(() => import("@/pages/crm/BiddingListPage"));
const BusinessReportPage = lazy(() => import("@/pages/crm/BusinessReportPage"));
const CContractListPage = lazy(() => import("@/pages/crm/CContractListPage"));
const CDealDetailPage = lazy(() => import("@/pages/crm/CDealDetailPage"));
const CDealListPage = lazy(() => import("@/pages/crm/CDealListPage"));
const CPaymentListPage = lazy(() => import("@/pages/crm/CPaymentListPage"));
const ContractDetailPage = lazy(() => import("@/pages/crm/ContractDetailPage"));
const ContractListPage = lazy(() => import("@/pages/crm/ContractListPage"));
const CustomerDetailPage = lazy(() => import("@/pages/crm/CustomerDetailPage"));
const CustomerListPage = lazy(() => import("@/pages/crm/CustomerListPage"));
const EnterpriseDetailPage = lazy(
  () => import("@/pages/crm/EnterpriseDetailPage")
);
const EnterpriseListPage = lazy(() => import("@/pages/crm/EnterpriseListPage"));
const FollowRecordListPage = lazy(
  () => import("@/pages/crm/FollowRecordListPage")
);
const FollowReminderPage = lazy(() => import("@/pages/crm/FollowReminderPage"));
const LeadAssignmentPage = lazy(() => import("@/pages/crm/LeadAssignmentPage"));
const LeadDetailPage = lazy(() => import("@/pages/crm/LeadDetailPage"));
const LeadListPage = lazy(() => import("@/pages/crm/LeadListPage"));
const LeadPoolPage = lazy(() => import("@/pages/crm/LeadPoolPage"));
const OpportunityDetailPage = lazy(
  () => import("@/pages/crm/OpportunityDetailPage")
);
const OpportunityListPage = lazy(() => import("@/pages/crm/OpportunityListPage"));
const ProjectDetailPage = lazy(() => import("@/pages/crm/ProjectDetailPage"));
const ProjectListPage = lazy(() => import("@/pages/crm/ProjectListPage"));
const RecruitmentTargetPage = lazy(() => import("@/pages/crm/RecruitmentTargetPage"));
const CertificateBasicConfigPage = lazy(
  () => import("@/pages/education/CertificateBasicConfigPage")
);
const CertificatePage = lazy(() => import("@/pages/education/CertificatePage"));
const CourseProductDetailPage = lazy(
  () => import("@/pages/education/CourseProductDetailPage")
);
const CourseProductPage = lazy(
  () => import("@/pages/education/CourseProductPage")
);
const EducationCourseListPage = lazy(
  () => import("@/pages/education/EducationCourseListPage")
);
const EducationCourseDetailPage = lazy(
  () => import("@/pages/education/EducationCourseDetailPage")
);
const CourseSystemPage = lazy(
  () => import("@/pages/education/CourseSystemPage")
);
const EducationCourseCategoryPage = lazy(
  () => import("@/pages/education/EducationCourseCategoryPage")
);
const ExamPaperPage = lazy(() => import("@/pages/education/ExamPaperPage"));
const TrueExamTaskPage = lazy(() => import("@/pages/education/TrueExamTaskPage"));
const TrueExamDetailPage = lazy(() => import("@/pages/education/TrueExamDetailPage"));
const TrueExamSubmissionDetailPage = lazy(() => import("@/pages/education/TrueExamSubmissionDetailPage"));
const ExamPaperRulePage = lazy(
  () => import("@/pages/education/ExamPaperRulePage")
);
const MockExamTeacherPadPage = lazy(
  () => import("@/pages/education/MockExamTeacherPadPage")
);
const MockExamStudentExamDetailPage = lazy(
  () => import("@/pages/education/MockExamStudentExamDetailPage")
);
const MockExamStudentPadPage = lazy(
  () => import("@/pages/education/MockExamStudentPadPage")
);
const MockExamAiGradingRulePage = lazy(
  () => import("@/pages/education/MockExamAiGradingRulePage")
);
const QuestionBankSubjectPage = lazy(
  () => import("@/pages/education/QuestionBankSubjectPage")
);
const QuestionBankChapterPage = lazy(
  () => import("@/pages/education/QuestionBankChapterPage")
);
const QuestionBankPage = lazy(() => import("@/pages/education/QuestionBankPage"));
const NewQuestionBankCenterPage = lazy(() => import("@/pages/education/NewQuestionBankCenterPage"));
const PracticeQuestionBankPage = lazy(() => import("@/pages/education/PracticeQuestionBankPage"));
const WorkLifecyclePage = lazy(() => import("@/pages/education/WorkLifecyclePage"));
const ExamScoreManagementPage = lazy(
  () => import("@/pages/education/ExamScoreManagementPage")
);
const MockExamTaskPage = lazy(
  () => import("@/pages/education/MockExamTaskPage")
);
const MockExamDetailPage = lazy(
  () => import("@/pages/education/MockExamDetailPage")
);
const MockExamScenePage = lazy(
  () => import("@/pages/education/MockExamScenePage")
);
const MockExamScorePage = lazy(
  () => import("@/pages/education/MockExamScorePage")
);
const MockExamReviewPage = lazy(
  () => import("@/pages/education/MockExamReviewPage")
);
const WrongQuestionSummaryPage = lazy(
  () => import("@/pages/education/WrongQuestionSummaryPage")
);
const WrongQuestionDetailPage = lazy(
  () => import("@/pages/education/WrongQuestionDetailPage")
);
const WrongQuestionStudentDetailPage = lazy(
  () => import("@/pages/education/WrongQuestionStudentDetailPage")
);
const ProductSkuPage = lazy(() => import("@/pages/education/ProductSkuPage"));
const AutoScheduleManagementPage = lazy(
  () => import("@/pages/education/AutoScheduleManagementPage")
);
const ScheduleManagementPage = lazy(
  () => import("@/pages/education/ScheduleManagementPage")
);
const BookingRecordPage = lazy(
  () => import("@/pages/education/BookingRecordPage")
);
const TeachingPlanPage = lazy(
  () => import("@/pages/education/TeachingPlanPage")
);
const CheckinRecordPage = lazy(
  () => import("@/pages/education/CheckinRecordPage")
);
const ClassListPage = lazy(() => import("@/pages/education/ClassListPage"));
const ClassRulePage = lazy(() => import("@/pages/education/ClassRulePage"));
const ClassAssignmentPage = lazy(() => import("@/pages/education/ClassAssignmentPage"));
const StudentDetailPage = lazy(
  () => import("@/pages/education/StudentDetailPage")
);
const StudentListPage = lazy(() => import("@/pages/education/StudentListPage"));
const StudentLearningRecordPage = lazy(
  () => import("@/pages/education/StudentLearningRecordPage")
);
const StudentMaterialReviewPage = lazy(
  () => import("@/pages/education/StudentMaterialReviewPage")
);
const StudentOrderListPage = lazy(
  () => import("@/pages/education/StudentOrderListPage")
);
const StudentTodoTaskPage = lazy(
  () => import("@/pages/education/StudentTodoTaskPage")
);
const TeacherListPage = lazy(() => import("@/pages/education/TeacherListPage"));
const RefundApplicationPage = lazy(
  () => import("@/pages/finance/RefundApplicationPage")
);
const FundLedgerPage = lazy(() => import("@/pages/finance/FundLedgerPage"));
const InvoiceApplicationPage = lazy(
  () => import("@/pages/finance/InvoiceApplicationPage")
);
const MyInvoicePage = lazy(() => import("@/pages/finance/MyInvoicePage"));
const ReceivablePage = lazy(() => import("@/pages/finance/ReceivablePage"));
const RebateApplicationPage = lazy(
  () => import("@/pages/finance/RebateApplicationPage")
);
const AppraisalFeeApplicationPage = lazy(
  () => import("@/pages/finance/AppraisalFeeApplicationPage")
);
const SupplierExpensePage = lazy(
  () => import("@/pages/finance/SupplierExpensePage")
);
const SupplierExpenseApplicationPage = lazy(
  () => import("@/pages/finance/SupplierExpenseApplicationPage")
);
const NotificationListPage = lazy(
  () => import("@/pages/notifications/NotificationListPage")
);
const ActivityManagementPage = lazy(
  () => import("@/pages/operations/ActivityManagementPage")
);
const CouponManagementPage = lazy(
  () => import("@/pages/operation/CouponManagementPage")
);
const OperationNotificationPage = lazy(
  () => import("@/pages/operation/OperationNotificationPage")
);
const OperationLogPage = lazy(
  () => import("@/pages/system/OperationLogPage")
);
const ScheduledJobPage = lazy(
  () => import("@/pages/system/ScheduledJobPage")
);
const SystemSettingsPage = lazy(
  () => import("@/pages/settings/SystemSettingsPage")
);
const SystemOrderChannelPage = lazy(
  () => import("@/pages/system/SystemOrderChannelPage")
);
const SystemOrderChannelDetailPage = lazy(
  () => import("@/pages/system/SystemOrderChannelDetailPage")
);
const SystemSupplierPage = lazy(
  () => import("@/pages/system/SystemSupplierPage")
);
const SystemSupplierDetailPage = lazy(
  () => import("@/pages/system/SystemSupplierDetailPage")
);

const pageLoadingFallback = (
  <div className="flex min-h-[240px] items-center justify-center text-slate-500">
    <Spin description="页面加载中" />
  </div>
);

const renderPage = (page: ReactNode) => (
  <Suspense fallback={pageLoadingFallback}>{page}</Suspense>
);

function DefaultHomeRedirect() {
  const { accessToken, isBootstrapping, user } = useAuth();

  if (isBootstrapping) {
    return pageLoadingFallback;
  }

  if (!accessToken) {
    return <Navigate to="/login" replace />;
  }

  return <Navigate to={findFirstAccessiblePath(user)} replace />;
}

/** 注册前端页面路由，页面组件使用懒加载降低首屏和构建压力。 */
function AppRouter() {
  return useRoutes([
    {
      path: "/",
      element: <DefaultHomeRedirect />,
    },
    {
      element: <RouteGuard requireAuth={false} />,
      children: [
        {
          path: "/login",
          element: renderPage(<LoginPage />),
        },
      ],
    },
    {
      path: "/403",
      element: renderPage(<ForbiddenPage />),
    },
    {
      path: "/public/contracts/sign",
      element: renderPage(<ContractSignPage />),
    },
    {
      path: "/public/approval/feishu/detail",
      element: renderPage(<FeishuApprovalDetailPage />),
    },
    {
      path: "/public/education/schedules/:id/sign",
      element: renderPage(<ScheduleSignPage />),
    },
    {
      element: <RouteGuard />,
      children: [
        {
          path: "/education/mock-exams/student-pad",
          element: renderPage(<MockExamStudentPadPage />),
        },
        {
          path: "/",
          element: <AdminLayout />,
          children: [
            {
              path: "dashboard",
              element: renderPage(<DashboardPage />),
            },
            {
              path: "ai-assistant/config",
              element: renderPage(<AiAssistantConfigPage />),
            },
            {
              path: "profile",
              element: renderPage(<ProfilePage />),
            },
            {
              path: "crm/leads",
              element: renderPage(<LeadListPage />),
            },
            {
              path: "crm/leads/:id",
              element: renderPage(<LeadDetailPage />),
            },
            {
              path: "crm/lead-pool",
              element: renderPage(<LeadPoolPage />),
            },
            {
              path: "crm/lead-assignments",
              element: renderPage(<LeadAssignmentPage />),
            },
            {
              path: "crm/customers",
              element: renderPage(<CustomerListPage />),
            },
            {
              path: "crm/customers/:id",
              element: renderPage(<CustomerDetailPage />),
            },
            {
              path: "crm/follow-records",
              element: renderPage(<FollowRecordListPage />),
            },
            {
              path: "crm/follow-reminders",
              element: renderPage(<FollowReminderPage />),
            },
            {
              path: "crm/deals",
              element: renderPage(<CDealListPage />),
            },
            {
              path: "crm/deals/:id",
              element: renderPage(<CDealDetailPage />),
            },
            {
              path: "crm/c-contracts",
              element: renderPage(<CContractListPage />),
            },
            {
              path: "crm/c-payments",
              element: renderPage(<CPaymentListPage />),
            },
            {
              path: "crm/business-reports",
              element: renderPage(<BusinessReportPage />),
            },
            {
              path: "crm/recruitment-targets",
              element: renderPage(<RecruitmentTargetPage />),
            },
            {
              path: "crm/enterprises",
              element: renderPage(<EnterpriseListPage />),
            },
            {
              path: "crm/enterprises/:id",
              element: renderPage(<EnterpriseDetailPage />),
            },
            {
              path: "crm/opportunities",
              element: renderPage(<OpportunityListPage />),
            },
            {
              path: "crm/opportunities/:id",
              element: renderPage(<OpportunityDetailPage />),
            },
            {
              path: "crm/projects",
              element: renderPage(<ProjectListPage />),
            },
            {
              path: "crm/projects/:id",
              element: renderPage(<ProjectDetailPage />),
            },
            {
              path: "crm/biddings",
              element: renderPage(<BiddingListPage />),
            },
            {
              path: "crm/biddings/:id",
              element: renderPage(<BiddingDetailPage />),
            },
            {
              path: "crm/bidding-library",
              element: renderPage(<BiddingLibraryPage />),
            },
            {
              path: "crm/contracts",
              element: renderPage(<ContractListPage />),
            },
            {
              path: "crm/contracts/:id",
              element: renderPage(<ContractDetailPage />),
            },
            {
              path: "finance/funds/ledgers",
              element: renderPage(<FundLedgerPage />),
            },
            {
              path: "finance/funds/receivables",
              element: renderPage(<ReceivablePage />),
            },
            {
              path: "finance/invoice-applications",
              element: renderPage(<InvoiceApplicationPage />),
            },
            {
              path: "invoices/my-invoices",
              element: renderPage(<MyInvoicePage />),
            },
            {
              path: "finance/payables/refund-applications",
              element: renderPage(<RefundApplicationPage />),
            },
            {
              path: "finance/payables/rebate-applications",
              element: renderPage(<RebateApplicationPage />),
            },
            {
              path: "finance/payables/appraisal-fee-applications",
              element: renderPage(<AppraisalFeeApplicationPage />),
            },
            {
              path: "finance/payables/supplier-expense-applications",
              element: renderPage(<SupplierExpenseApplicationPage />),
            },
            {
              path: "finance/payables/supplier-expenses",
              element: renderPage(<SupplierExpensePage />),
            },
            {
              path: "finance/special/refund-applications",
              element: renderPage(<RefundApplicationPage />),
            },
            {
              path: "auth/departments",
              element: renderPage(<DepartmentPage />),
            },
            {
              path: "auth/posts",
              element: renderPage(<PostPage />),
            },
            {
              path: "auth/users",
              element: renderPage(<UserPage />),
            },
            {
              path: "auth/permissions",
              element: renderPage(<PermissionPage />),
            },
            {
              path: "ai-phone/employees",
              element: renderPage(<AiPhoneEmployeePage />),
            },
            {
              path: "ai-phone/devices",
              element: renderPage(<AiPhoneDevicePage />),
            },
            {
              path: "crm/ai-phone/customer-leads",
              element: renderPage(<AiPhoneCustomerLeadPage />),
            },
            {
              path: "ai-phone/customer-fields",
              element: renderPage(<AiPhoneCustomerFieldPage />),
            },
            {
              path: "ai-phone/customer-lifecycle",
              element: renderPage(<AiPhoneCustomerLifecyclePage />),
            },
            {
              path: "ai-phone/customer-groups",
              element: renderPage(<AiPhoneCustomerGroupPage />),
            },
            {
              path: "ai-phone/customer-channels",
              element: renderPage(<AiPhoneCustomerChannelPage />),
            },
            {
              path: "ai-phone/customer-tags",
              element: renderPage(<AiPhoneCustomerTagPage />),
            },
            {
              path: "ai-phone/messages/calls",
              element: renderPage(<AiPhoneMessagePage mode="calls" />),
            },
            {
              path: "ai-phone/messages/sms",
              element: renderPage(<AiPhoneMessagePage mode="sms" />),
            },
            {
              path: "ai-phone/messages/wechat-calls",
              element: renderPage(<AiPhoneMessagePage mode="wechat-calls" />),
            },
            {
              path: "ai-phone/messages/visits",
              element: renderPage(<AiPhoneMessagePage mode="visits" />),
            },
            {
              path: "ai/action-pending",
              element: renderPage(<ActionPendingPage />),
            },
            {
              path: "ai-assistant/request-queue",
              element: renderPage(<AiAssistantRequestQueuePage />),
            },
            {
              path: "settings",
              element: renderPage(<SystemSettingsPage />),
            },
            {
              path: "notifications",
              element: renderPage(<NotificationListPage />),
            },
            {
              path: "operations/activities",
              element: renderPage(<ActivityManagementPage />),
            },
            {
              path: "operation/coupons",
              element: renderPage(<CouponManagementPage />),
            },
            {
              path: "operation/notifications",
              element: renderPage(<OperationNotificationPage />),
            },
            {
              path: "system/operation-logs",
              element: renderPage(<OperationLogPage />),
            },
            {
              path: "system/scheduled-jobs",
              element: renderPage(<ScheduledJobPage />),
            },
            {
              path: "system/order-channels",
              element: renderPage(<SystemOrderChannelPage />),
            },
            {
              path: "system/order-channels/:id",
              element: renderPage(<SystemOrderChannelDetailPage />),
            },
            {
              path: "system/suppliers",
              element: renderPage(<SystemSupplierPage />),
            },
            {
              path: "system/suppliers/:id",
              element: renderPage(<SystemSupplierDetailPage />),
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
              element: renderPage(<ApprovalDefinitionListPage />),
            },
            {
              path: "approval/definitions/:id/designer",
              element: renderPage(<ApprovalDesignerPage />),
            },
            {
              path: "approval/instances",
              element: renderPage(<ApprovalInstanceListPage />),
            },
            {
              path: "approval/todo",
              element: renderPage(<ApprovalTodoPage />),
            },
            {
              path: "approval/done",
              element: renderPage(<ApprovalDonePage />),
            },
            {
              path: "approval/cc",
              element: renderPage(<ApprovalCcPage />),
            },
            {
              path: "education/certificates",
              element: renderPage(<CertificatePage />),
            },
            {
              path: "education/certificate-basic-config",
              element: renderPage(<CertificateBasicConfigPage />),
            },
            {
              path: "education/product-skus",
              element: renderPage(<ProductSkuPage />),
            },
            {
              path: "education/courses",
              element: renderPage(<EducationCourseListPage />),
            },
            {
              path: "education/courses/:id",
              element: renderPage(<EducationCourseDetailPage />),
            },
            {
              path: "education/course-system",
              element: renderPage(<CourseSystemPage />),
            },
            {
              path: "education/course-categories",
              element: renderPage(<EducationCourseCategoryPage />),
            },
            {
              path: "education/course-products",
              element: renderPage(<CourseProductPage />),
            },
            {
              path: "education/course-products/:id",
              element: renderPage(<CourseProductDetailPage />),
            },
            {
              path: "education/question-banks",
              element: renderPage(<QuestionBankPage />),
            },
            {
              path: "education/new-question-bank/banks",
              element: renderPage(<NewQuestionBankCenterPage mode="banks" />),
            },
            {
              path: "education/new-question-bank/subjects",
              element: renderPage(<NewQuestionBankCenterPage mode="subjects" />),
            },
            {
              path: "education/new-question-bank/questions",
              element: renderPage(<NewQuestionBankCenterPage mode="questions" />),
            },
            {
              path: "education/new-question-bank/rules",
              element: renderPage(<NewQuestionBankCenterPage mode="rules" />),
            },
            {
              path: "education/practice-question-banks",
              element: renderPage(<PracticeQuestionBankPage />),
            },
            {
              path: "education/question-bank-subjects",
              element: renderPage(<QuestionBankSubjectPage />),
            },
            {
              path: "education/question-bank-chapters",
              element: renderPage(<QuestionBankChapterPage />),
            },
            {
              path: "education/exam-papers",
              element: renderPage(<ExamPaperPage />),
            },
            {
              path: "education/true-exams",
              element: renderPage(<TrueExamTaskPage />),
            },
            {
              path: "education/true-exams/:taskId",
              element: renderPage(<TrueExamDetailPage />),
            },
            {
              path: "education/true-exams/:taskId/submissions/:submissionId",
              element: renderPage(<TrueExamSubmissionDetailPage />),
            },
            {
              path: "education/exam-paper-rules",
              element: renderPage(<ExamPaperRulePage />),
            },
            {
              path: "education/mock-exams/tasks",
              element: renderPage(<MockExamTaskPage />),
            },
            {
              path: "education/mock-exams/tasks/:id",
              element: renderPage(<MockExamDetailPage />),
            },
            {
              path: "education/mock-exams/tasks/:id/submissions/:submissionId",
              element: renderPage(<MockExamDetailPage />),
            },
            {
              path: "education/mock-exams/scenes",
              element: renderPage(<MockExamScenePage />),
            },
            {
              path: "education/mock-exams/scores",
              element: renderPage(<MockExamScorePage />),
            },
            {
              path: "education/mock-exams/review",
              element: renderPage(<MockExamReviewPage />),
            },
            {
              path: "education/mock-exams/wrong-questions",
              element: renderPage(<WrongQuestionSummaryPage />),
            },
            {
              path: "education/mock-exams/wrong-questions/:questionId",
              element: renderPage(<WrongQuestionDetailPage />),
            },
            {
              path: "education/mock-exams/wrong-questions/:questionId/students/:studentId",
              element: renderPage(<WrongQuestionStudentDetailPage />),
            },
            {
              path: "education/mock-exams/teacher-pad",
              element: renderPage(<MockExamTeacherPadPage />),
            },
            {
              path: "education/mock-exams/teacher-pad/students/:studentId",
              element: renderPage(<MockExamStudentExamDetailPage />),
            },
            {
              path: "education/mock-exams/ai-grading-rules",
              element: renderPage(<MockExamAiGradingRulePage />),
            },
            {
              path: "education/students",
              element: renderPage(<StudentListPage />),
            },
            {
              path: "education/student-orders",
              element: renderPage(<StudentOrderListPage />),
            },
            {
              path: "education/student-learning-records",
              element: renderPage(<StudentLearningRecordPage />),
            },
            {
              path: "education/student-todos",
              element: renderPage(<StudentTodoTaskPage />),
            },
            {
              path: "education/student-material-reviews",
              element: renderPage(<StudentMaterialReviewPage />),
            },
            {
              path: "education/schedules",
              element: renderPage(<ScheduleManagementPage />),
            },
            {
              path: "education/bookings",
              element: renderPage(<BookingRecordPage />),
            },
            {
              path: "education/teaching-plans",
              element: renderPage(<TeachingPlanPage />),
            },
            {
              path: "education/teaching-service/teaching-plans",
              element: renderPage(<TeachingPlanPage />),
            },
            {
              path: "education/checkins",
              element: renderPage(<CheckinRecordPage />),
            },
            {
              path: "education/teaching-service/checkins",
              element: renderPage(<CheckinRecordPage />),
            },
            {
              path: "education/auto-schedules",
              element: renderPage(<AutoScheduleManagementPage />),
            },
            {
              path: "education/classes",
              element: renderPage(<ClassListPage />),
            },
            {
              path: "education/class-rules",
              element: renderPage(<ClassRulePage />),
            },
            {
              path: "education/class-assignments",
              element: renderPage(<ClassAssignmentPage />),
            },
            {
              path: "education/teachers",
              element: renderPage(<TeacherListPage />),
            },
            {
              path: "education/students/:id",
              element: renderPage(<StudentDetailPage />),
            },
            {
              path: "education/lifecycle",
              element: renderPage(<WorkLifecyclePage />),
            },
            {
              path: "education/exam-scores",
              element: renderPage(<ExamScoreManagementPage />),
            },
          ],
        },
      ],
    },
    {
      path: "*",
      element: renderPage(<NotFoundPage />),
    },
  ]);
}

export default AppRouter;
