import { useEffect, useState } from "react";
import {
  Badge,
  Button,
  Empty,
  List,
  Popover,
  Spin,
  Typography,
  message,
} from "antd";
import { useNavigate } from "react-router-dom";
import {
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  type NotificationItem,
} from "@/api/notifications";
import { BADGE_COUNTS_REFRESH_EVENT, fetchBadgeCounts } from "@/api/badgeCounts";
import { formatDateTime } from "@/utils/date";
import "./index.css";

const messageTypeLabelMap: Record<string, string> = {
  REMINDER: "提醒",
  ASSIGNMENT: "分配",
  APPROVAL: "审批",
  SYSTEM: "系统",
};

export const notificationRefreshEventName = "jh-edu-notification-refresh";

function normalizeNotificationLink(linkUrl?: string) {
  if (!linkUrl) {
    return undefined;
  }
  if (linkUrl.startsWith("/approval/instances?")) {
    const params = new URLSearchParams(linkUrl.split("?")[1] || "");
    const instanceId = params.get("instanceId");
    if (instanceId) {
      return `/approval/todo?instanceId=${encodeURIComponent(instanceId)}`;
    }
  }
  return linkUrl;
}

/**
 * Render the global notification bell with unread count and recent messages.
 */
function NotificationBell() {
  const navigate = useNavigate();
  const [messageApi, contextHolder] = message.useMessage();
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const [items, setItems] = useState<NotificationItem[]>([]);

  const loadCount = async () => {
    try {
      const response = await fetchBadgeCounts();
      setUnreadCount(response.unreadNotificationCount);
    } catch {
      setUnreadCount(0);
    }
  };

  const loadItems = async () => {
    setLoading(true);
    try {
      const response = await fetchNotifications({ page: 1, pageSize: 5 });
      setItems(response.items);
      await loadCount();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载通知失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadCount();
    const timer = window.setInterval(() => void loadCount(), 30000);
    const refresh = () => void loadCount();
    window.addEventListener("focus", refresh);
    window.addEventListener(BADGE_COUNTS_REFRESH_EVENT, refresh);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", refresh);
      window.removeEventListener(BADGE_COUNTS_REFRESH_EVENT, refresh);
    };
  }, []);

  const readOne = async (item: NotificationItem) => {
    if (item.status === "UNREAD") {
      await markNotificationRead(item.id);
    }
    setOpen(false);
    await loadItems();
    const linkUrl = normalizeNotificationLink(item.linkUrl);
    if (linkUrl) {
      navigate(linkUrl);
    }
  };

  const readAll = async () => {
    await markAllNotificationsRead();
    await loadItems();
  };

  const openAllMessages = () => {
    setOpen(false);
    navigate("/notifications");
  };

  const content = (
    <div className="notification-bell-panel">
      <div className="notification-bell-header">
        <Typography.Text strong>通知中心</Typography.Text>
        <Button
          type="link"
          size="small"
          onClick={readAll}
          disabled={!unreadCount}
        >
          全部已读
        </Button>
      </div>
      <Spin spinning={loading}>
        {items.length ? (
          <List
            dataSource={items}
            renderItem={(item) => (
              <List.Item
                className="notification-bell-item"
                onClick={() => void readOne(item)}
              >
                <div className="notification-bell-item-main">
                  <div className="notification-bell-title-row">
                    <div className="notification-bell-title">
                      {item.status === "UNREAD" ? (
                        <span className="notification-bell-dot" />
                      ) : null}
                      <Typography.Text
                        strong={item.status === "UNREAD"}
                        ellipsis
                      >
                        {item.title}
                      </Typography.Text>
                    </div>
                    <span className="notification-bell-type">
                      {messageTypeLabelMap[item.messageType] ||
                        item.messageType}
                    </span>
                  </div>
                  <Typography.Paragraph
                    className="notification-bell-content"
                    ellipsis={{ rows: 2 }}
                  >
                    {item.content}
                  </Typography.Paragraph>
                  <div className="notification-bell-time">
                    {formatDateTime(item.createdAt)}
                  </div>
                </div>
              </List.Item>
            )}
          />
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无消息" />
        )}
      </Spin>
      <div className="notification-bell-footer">
        <Button
          type="link"
          size="small"
          block
          className="notification-bell-all-link"
          onClick={openAllMessages}
        >
          查看全部消息
        </Button>
      </div>
    </div>
  );

  return (
    <>
      {contextHolder}
      <Popover
        trigger="click"
        placement="bottomRight"
        open={open}
        onOpenChange={(visible) => {
          setOpen(visible);
          if (visible) void loadItems();
        }}
        content={content}
        overlayClassName="notification-bell-popover"
      >
        <Button
          type="text"
          className="notification-bell-button"
          aria-label="通知中心"
        >
          <Badge count={unreadCount} size="small">
            <i className="bi bi-bell" />
          </Badge>
        </Button>
      </Popover>
    </>
  );
}

export default NotificationBell;
