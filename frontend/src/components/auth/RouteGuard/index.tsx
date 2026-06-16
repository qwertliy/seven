import { Navigate, Outlet, useLocation } from "react-router-dom";
import useAuth from "../useAuth";
import { canAccessPath } from "../permission";
import { findFirstAccessiblePath } from "../defaultRoute";

type RouteGuardProps = {
  requireAuth?: boolean;
};

function RouteGuard({ requireAuth = true }: RouteGuardProps) {
  const location = useLocation();
  const { accessToken, isBootstrapping, user } = useAuth();

  if (requireAuth && isBootstrapping) {
    return (
      <div className="prototype-page-shell">
        <div className="prototype-table-card text-center py-5 text-muted">
          权限同步中...
        </div>
      </div>
    );
  }

  if (requireAuth && !accessToken) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }

  if (requireAuth && !canAccessPath(user, location.pathname)) {
    return <Navigate to="/403" replace />;
  }

  if (!requireAuth && accessToken) {
    return <Navigate to={findFirstAccessiblePath(user)} replace />;
  }

  return <Outlet />;
}

export default RouteGuard;
