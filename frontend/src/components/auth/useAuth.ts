import { useSyncExternalStore } from "react";
import { getAuthSnapshot, subscribeAuthChange } from "./authStorage";

function useAuth() {
  const snapshot = useSyncExternalStore(
    subscribeAuthChange,
    getAuthSnapshot,
    getAuthSnapshot,
  );
  const user = snapshot.user;

  return {
    ...snapshot,
    user,
    isAuthenticated: Boolean(snapshot.accessToken && user),
    permissionCodes: user?.permissionCodes ?? [],
    roleCodes: user?.roleCodes ?? [],
  };
}

export default useAuth;
