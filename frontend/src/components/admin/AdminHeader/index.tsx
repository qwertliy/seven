import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { logout } from "../../../api/auth";
import { clearAuthSession } from "../../auth/authStorage";
import useAuth from "../../auth/useAuth";
import "./index.css";

type AdminHeaderProps = {
  title: string;
  onToggleSidebar: () => void;
};

function AdminHeader({ title, onToggleSidebar }: AdminHeaderProps) {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [isLoggingOut, setIsLoggingOut] = useState(false);

  const avatarText = useMemo(() => {
    return user?.realName?.slice(0, 1) ?? user?.username?.slice(0, 1) ?? "管";
  }, [user]);

  const roleLabel = useMemo(() => {
    if ((user?.roleCodes ?? []).includes("SUPER_ADMIN")) {
      return "超级管理员";
    }

    return user?.roleCodes?.[0] ?? "未分配角色";
  }, [user]);

  const handleLogout = async () => {
    setIsLoggingOut(true);

    try {
      await logout();
    } catch {
      console.error("logout request failed");
    } finally {
      clearAuthSession();
      navigate("/login", { replace: true });
      setIsLoggingOut(false);
    }
  };

  return (
    <header className="prototype-top-header">
      <div className="prototype-header-left">
        <button
          type="button"
          className="prototype-header-menu-btn"
          onClick={onToggleSidebar}
          aria-label="切换侧边栏"
        >
          <i className="bi bi-list" />
        </button>
        <div className="prototype-breadcrumb">
          <i className="bi bi-house" />
          <span>/</span>
          <span>{title}</span>
        </div>
      </div>
      <div className="prototype-user-info">
        <div className="prototype-notice-icon">
          <i className="bi bi-bell" />
          <span className="prototype-notice-badge">3</span>
        </div>
        <div className="prototype-user-summary">
          <div className="prototype-user-avatar">
            {user?.avatar ? (
              <img src={user.avatar} alt={user.realName ?? user.username ?? "用户头像"} />
            ) : (
              avatarText
            )}
          </div>
          <div>
            <div className="prototype-user-name">
              {user?.realName ?? user?.username ?? "未登录"}
            </div>
            <div className="prototype-user-role">{roleLabel}</div>
          </div>
        </div>
        <button
          type="button"
          className="btn btn-outline-secondary btn-sm prototype-header-logout"
          onClick={handleLogout}
          disabled={isLoggingOut}
        >
          <i className="bi bi-box-arrow-right" />{" "}
          {isLoggingOut ? "退出中..." : "退出登录"}
        </button>
      </div>
    </header>
  );
}

export default AdminHeader;
