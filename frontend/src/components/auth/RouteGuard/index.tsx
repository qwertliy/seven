import { Navigate, Outlet, useLocation } from "react-router-dom";
import { canAccessPath } from "../permission";
import { readAccessToken, readStoredUser } from "../authStorage";

type RouteGuardProps = {
  requireAuth?: boolean;
};

function RouteGuard({ requireAuth = true }: RouteGuardProps) {
  const location = useLocation();
  const token = readAccessToken();
  const user = readStoredUser();

  if (requireAuth && !token) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }

  if (requireAuth && !canAccessPath(user, location.pathname)) {
    return <Navigate to="/403" replace />;
  }

  if (!requireAuth && token) {
    return <Navigate to="/dashboard" replace />;
  }

  return <Outlet />;
}

export default RouteGuard;
