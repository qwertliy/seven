import { Navigate, useRoutes } from "react-router-dom";
import RouteGuard from "../components/auth/RouteGuard";
import AdminLayout from "../layouts/AdminLayout";
import DashboardPage from "../pages/DashboardPage";
import DepartmentPage from "../pages/DepartmentPage";
import CertificateBasicConfigPage from "../pages/CertificateBasicConfigPage";
import CertificatePage from "../pages/CertificatePage";
import ForbiddenPage from "../pages/ForbiddenPage";
import LeadListPage from "../pages/LeadListPage";
import LoginPage from "../pages/LoginPage";
import NotFoundPage from "../pages/NotFoundPage";
import PermissionPage from "../pages/PermissionPage";
import PostPage from "../pages/PostPage";
import UserPage from "../pages/UserPage";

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
              path: "education/certificates",
              element: <CertificatePage />,
            },
            {
              path: "education/certificate-basic-config",
              element: <CertificateBasicConfigPage />,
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
