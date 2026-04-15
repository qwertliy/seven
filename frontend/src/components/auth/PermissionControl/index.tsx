import { type ReactNode } from "react";
import useAuth from "../useAuth";
import { hasAnyPermission } from "../permission";

type PermissionControlProps = {
  permission?: string;
  anyOf?: string[];
  fallback?: ReactNode;
  children: ReactNode;
};

function PermissionControl({
  permission,
  anyOf = [],
  fallback = null,
  children,
}: PermissionControlProps) {
  const { user } = useAuth();
  const matched = permission
    ? hasAnyPermission(user, [permission])
    : hasAnyPermission(user, anyOf);

  if (!matched) {
    return <>{fallback}</>;
  }

  return <>{children}</>;
}

export default PermissionControl;
