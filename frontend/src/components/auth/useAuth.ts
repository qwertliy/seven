import { readStoredUser } from "./authStorage";

function useAuth() {
  const user = readStoredUser();

  return {
    user,
    isAuthenticated: Boolean(user),
    permissionCodes: user?.permissionCodes ?? [],
    roleCodes: user?.roleCodes ?? [],
  };
}

export default useAuth;
