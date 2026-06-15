import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Dropdown, type MenuProps } from "antd";
import { logout } from "../../../api/auth";
import { clearAuthSession } from "../../auth/authStorage";
import useAuth from "../../auth/useAuth";
import NotificationBell from "../../NotificationBell";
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

  const userMenuItems: MenuProps["items"] = [
    {
      key: "profile",
      icon: <i className="bi bi-person-circle" />,
      label: "个人中心",
    },
    {
      type: "divider",
    },
    {
      key: "logout",
      icon: <i className="bi bi-box-arrow-right" />,
      label: isLoggingOut ? "退出中..." : "退出登录",
      disabled: isLoggingOut,
      danger: true,
    },
  ];

  const handleUserMenuClick: MenuProps["onClick"] = ({ key }) => {
    if (key === "profile") {
      navigate("/profile");
      return;
    }
    if (key === "logout") {
      void handleLogout();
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
        <NotificationBell />
        <Dropdown
          menu={{ items: userMenuItems, onClick: handleUserMenuClick }}
          placement="bottomRight"
          trigger={["hover", "click"]}
        >
          <button type="button" className="prototype-user-summary">
            <div className="prototype-user-avatar">
              {user?.avatar ? (
                <img src={user.avatar} alt={user.realName ?? user.username ?? "用户头像"} />
              ) : (
                avatarText
              )}
            </div>
            <div className="prototype-user-summary-text">
              <div className="prototype-user-name">
                {user?.realName ?? user?.username ?? "未登录"}
              </div>
              <div className="prototype-user-role">{roleLabel}</div>
            </div>
            <i className="bi bi-chevron-down prototype-user-menu-arrow" />
          </button>
        </Dropdown>
      </div>
    </header>
  );
}

export default AdminHeader;
