import { type ReactNode, useEffect } from "react";
import { fetchCurrentUser } from "../../../api/auth";
import {
  clearAuthSession,
  readAccessToken,
  setAuthBootstrapping,
  updateStoredUser,
} from "../authStorage";

type AuthBootstrapProps = {
  children: ReactNode;
};

function AuthBootstrap({ children }: AuthBootstrapProps) {
  useEffect(() => {
    const accessToken = readAccessToken();

    if (!accessToken) {
      setAuthBootstrapping(false);
      return;
    }

    let disposed = false;

    async function syncCurrentUser() {
      setAuthBootstrapping(true);

      try {
        const user = await fetchCurrentUser();
        if (!disposed) {
          updateStoredUser(user);
        }
      } catch {
        if (!disposed) {
          clearAuthSession();
        }
      } finally {
        if (!disposed) {
          setAuthBootstrapping(false);
        }
      }
    }

    syncCurrentUser();

    return () => {
      disposed = true;
    };
  }, []);

  return <>{children}</>;
}

export default AuthBootstrap;
