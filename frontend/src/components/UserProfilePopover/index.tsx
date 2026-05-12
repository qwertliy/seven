import { useCallback, useEffect, useMemo, useState } from "react";
import { Avatar, Button, Popover, Tooltip } from "antd";
import { MessageCircle } from "lucide-react";
import { fetchUsers, type UserListItem } from "@/api/auth";
import "./index.css";

export type UserProfileValue = {
  id?: number;
  name?: string;
  username?: string;
  avatar?: string;
  phone?: string;
  email?: string;
  companyName?: string;
  departmentName?: string;
  postName?: string;
  feishuOpenId?: string;
  feishuUserId?: string;
  feishuBindingStatus?: string;
};

type UserProfilePopoverProps = {
  user?: UserProfileValue | null;
  userId?: number;
  name?: string;
  avatar?: string;
  compact?: boolean;
  showSubtitle?: boolean;
  fallback?: string;
};

let usersRequest: Promise<UserListItem[]> | null = null;
let usersCache: UserListItem[] | null = null;
let usersLoadFailed = false;

function textOrDash(value?: string | null) {
  return value?.trim() || "-";
}

function firstChar(value?: string) {
  return value?.trim().slice(0, 1) || "用";
}

function getDisplayName(user?: UserProfileValue | null, fallback?: string) {
  return user?.name || user?.username || fallback || "";
}

function toProfileValue(user: UserListItem): UserProfileValue {
  return {
    id: user.id,
    name: user.realName,
    username: user.username,
    avatar: user.avatar,
    phone: user.phone,
    email: user.email,
    companyName: user.companyName,
    departmentName: user.departmentName,
    postName: user.postName,
    feishuOpenId: user.feishuOpenId,
    feishuUserId: user.feishuUserId,
    feishuBindingStatus: user.feishuBindingStatus,
  };
}

async function loadUserDirectory() {
  if (usersCache) {
    return usersCache;
  }
  if (usersLoadFailed) {
    return [];
  }
  if (!usersRequest) {
    usersRequest = fetchUsers()
      .then((response) => {
        usersCache = response.items;
        return response.items;
      })
      .catch(() => {
        usersLoadFailed = true;
        return [];
      })
      .finally(() => {
        usersRequest = null;
      });
  }
  return usersRequest;
}

function mergeProfile(
  base: UserProfileValue | null,
  directoryUser?: UserListItem,
) {
  if (!directoryUser) {
    return base;
  }
  const resolved = toProfileValue(directoryUser);
  return {
    ...resolved,
    ...base,
    id: base?.id ?? resolved.id,
    name: base?.name || resolved.name,
    username: base?.username || resolved.username,
    avatar: base?.avatar || resolved.avatar,
    phone: base?.phone || resolved.phone,
    email: base?.email || resolved.email,
    companyName: base?.companyName || resolved.companyName,
    departmentName: base?.departmentName || resolved.departmentName,
    postName: base?.postName || resolved.postName,
    feishuOpenId: base?.feishuOpenId || resolved.feishuOpenId,
    feishuUserId: base?.feishuUserId || resolved.feishuUserId,
    feishuBindingStatus:
      base?.feishuBindingStatus || resolved.feishuBindingStatus,
  };
}

function useResolvedUserProfile(
  profile: UserProfileValue | null,
  shouldLoad: boolean,
) {
  const [directoryUsers, setDirectoryUsers] = useState<UserListItem[] | null>(
    usersCache,
  );

  useEffect(() => {
    if (!shouldLoad || usersCache || usersLoadFailed) return;
    let active = true;
    void loadUserDirectory().then((users) => {
      if (active) {
        setDirectoryUsers(users);
      }
    });
    return () => {
      active = false;
    };
  }, [shouldLoad]);

  return useMemo(() => {
    if (!profile) {
      return null;
    }
    const directoryUser = directoryUsers?.find((item) => {
      if (profile.id && item.id === profile.id) return true;
      if (profile.username && item.username === profile.username) return true;
      return Boolean(profile.name && item.realName === profile.name);
    });
    return mergeProfile(profile, directoryUser);
  }, [directoryUsers, profile]);
}

function buildFeishuChatUrl(user: UserProfileValue) {
  const identity = user.feishuOpenId || user.feishuUserId;
  if (!identity) return "";
  return `https://applink.feishu.cn/client/chat/open?openId=${encodeURIComponent(
    identity,
  )}`;
}

function buildProfile(props: UserProfilePopoverProps): UserProfileValue | null {
  const raw = props.user ?? null;
  const id = props.userId ?? raw?.id;
  const name = props.name || raw?.name || raw?.username;
  if (!id && !name) {
    return null;
  }
  return {
    ...raw,
    id,
    name,
    avatar: props.avatar || raw?.avatar,
  };
}

/**
 * Display a backend user as avatar plus name with a hover profile card and Feishu message entry.
 */
function UserProfilePopover({
  user,
  userId,
  name,
  avatar,
  compact = false,
  showSubtitle = false,
  fallback = "-",
}: UserProfilePopoverProps) {
  const baseProfile = useMemo(
    () => buildProfile({ user, userId, name, avatar }),
    [avatar, name, user, userId],
  );
  const resolvedUser = useResolvedUserProfile(baseProfile, Boolean(baseProfile));
  const displayName = getDisplayName(resolvedUser, name);
  const feishuUrl = resolvedUser ? buildFeishuChatUrl(resolvedUser) : "";

  const handleOpenFeishu = useCallback(() => {
    if (!feishuUrl) return;
    window.open(feishuUrl, "_blank", "noopener,noreferrer");
  }, [feishuUrl]);

  if (!baseProfile || !displayName) {
    return <span className="text-slate-400">{fallback}</span>;
  }

  const bound = Boolean(resolvedUser?.feishuOpenId || resolvedUser?.feishuUserId);
  const trigger = (
    <button
      type="button"
      className={`user-profile-trigger ${compact ? "is-compact" : ""}`}
    >
      <Avatar
        size={compact ? 22 : 28}
        src={resolvedUser?.avatar || avatar}
        className="user-profile-avatar"
      >
        {firstChar(displayName)}
      </Avatar>
      <span className="min-w-0">
        <span className="user-profile-name">{displayName}</span>
        {showSubtitle ? (
          <span className="user-profile-subtitle">
            {textOrDash(resolvedUser?.postName || resolvedUser?.username)}
          </span>
        ) : null}
      </span>
    </button>
  );

  const content = (
    <div className="user-profile-card">
      <div className="user-profile-card-header">
        <Avatar size={48} src={resolvedUser?.avatar} className="user-profile-avatar">
          {firstChar(displayName)}
        </Avatar>
        <div className="min-w-0 flex-1">
          <div className="user-profile-card-name">{displayName}</div>
          <div className="user-profile-card-meta">
            {textOrDash(resolvedUser?.postName || resolvedUser?.username)}
          </div>
          <span
            className={`user-profile-feishu-badge ${
              bound ? "" : "is-unbound"
            }`}
          >
            <i className="bi bi-chat-square-text" />
            {bound ? "已绑定飞书" : "未绑定飞书"}
          </span>
        </div>
      </div>

      <div className="user-profile-detail-list">
        <div className="user-profile-detail-row">
          <span className="user-profile-detail-label">手机号</span>
          <span className="user-profile-detail-value">
            {textOrDash(resolvedUser?.phone)}
          </span>
        </div>
        <div className="user-profile-detail-row">
          <span className="user-profile-detail-label">邮箱</span>
          <span className="user-profile-detail-value">
            {textOrDash(resolvedUser?.email)}
          </span>
        </div>
        <div className="user-profile-detail-row">
          <span className="user-profile-detail-label">公司</span>
          <span className="user-profile-detail-value">
            {textOrDash(resolvedUser?.companyName)}
          </span>
        </div>
        <div className="user-profile-detail-row">
          <span className="user-profile-detail-label">部门</span>
          <span className="user-profile-detail-value">
            {textOrDash(resolvedUser?.departmentName)}
          </span>
        </div>
        <div className="user-profile-detail-row">
          <span className="user-profile-detail-label">岗位</span>
          <span className="user-profile-detail-value">
            {textOrDash(resolvedUser?.postName)}
          </span>
        </div>
      </div>

      <div className="user-profile-actions">
        <Tooltip title={bound ? "打开飞书会话" : "该用户尚未绑定飞书"}>
          <Button
            size="small"
            type="primary"
            icon={<MessageCircle size={14} />}
            disabled={!bound}
            onClick={handleOpenFeishu}
          >
            发消息
          </Button>
        </Tooltip>
      </div>
    </div>
  );

  return (
    <Popover
      overlayClassName="user-profile-popover"
      placement="rightTop"
      content={content}
      trigger="hover"
    >
      {trigger}
    </Popover>
  );
}

export default UserProfilePopover;
