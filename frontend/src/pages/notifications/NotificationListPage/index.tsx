import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import { Button, Tag, message, type TableColumnsType } from "antd";
import { useNavigate } from "react-router-dom";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import {
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  type NotificationItem,
} from "@/api/notifications";
import { notifyBadgeCountsRefresh } from "@/api/badgeCounts";
import { formatDateTime } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";

const messageTypeOptions = [
  { label: "提醒", value: "REMINDER" },
  { label: "分配", value: "ASSIGNMENT" },
  { label: "审批", value: "APPROVAL" },
  { label: "系统", value: "SYSTEM" },
  { label: "合同", value: "CONTRACT" },
  { label: "支付", value: "PAYMENT" },
];

const statusOptions = [
  { label: "未读", value: "UNREAD" },
  { label: "已读", value: "READ" },
];

const messageTypeLabelMap: Record<string, string> = Object.fromEntries(
  messageTypeOptions.map((item) => [item.value, item.label])
);

const statusLabelMap: Record<string, string> = { UNREAD: "未读", READ: "已读" };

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
 * Render the full site notification list page.
 */
function NotificationListPage() {
  const navigate = useNavigate();
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState<string>();
  const [messageType, setMessageType] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);

  const emitRefresh = () => {
    notifyBadgeCountsRefresh();
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchNotifications({
        status,
        messageType,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
      emitRefresh();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载消息失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const search = () => {
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const resetSearch = () => {
    setStatus(undefined);
    setMessageType(undefined);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const openNotification = async (record: NotificationItem) => {
    try {
      if (record.status === "UNREAD") {
        await markNotificationRead(record.id);
        emitRefresh();
      }
      const linkUrl = normalizeNotificationLink(record.linkUrl);
      if (linkUrl) {
        navigate(linkUrl);
        return;
      }
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "操作失败");
    }
  };

  const markAllRead = async () => {
    try {
      const result = await markAllNotificationsRead();
      messageApi.success(
        result.updated > 0
          ? `已标记 ${result.updated} 条消息`
          : "当前没有未读消息"
      );
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "操作失败");
    }
  };

  const columns: TableColumnsType<NotificationItem> = useMemo(
    () => [
      {
        title: "消息",
        dataIndex: "title",
        width: 360,
        render: (value: string, record) => (
          <PermissionControl permission="notification:read">
            <button
              type="button"
              className="block min-w-0 cursor-pointer border-0 bg-transparent p-0 text-left"
              onClick={() => void openNotification(record)}
            >
              <div className="flex min-w-0 items-center gap-2">
                {record.status === "UNREAD" ? (
                  <span className="h-2 w-2 shrink-0 rounded-full bg-rose-500" />
                ) : null}
                <span
                  className={
                    record.status === "UNREAD"
                      ? "truncate font-medium text-slate-900 hover:text-blue-600"
                      : "truncate text-slate-700 hover:text-blue-600"
                  }
                >
                  {value || "-"}
                </span>
              </div>
              <div className="mt-1 line-clamp-2 text-xs leading-5 text-slate-500">
                {record.content}
              </div>
            </button>
          </PermissionControl>
        ),
      },
      {
        title: "类型",
        dataIndex: "messageType",
        width: 120,
        render: (value: string) => (
          <Tag color="blue">{messageTypeLabelMap[value] || value || "-"}</Tag>
        ),
      },
      {
        title: "状态",
        dataIndex: "status",
        width: 110,
        render: (value: string) => (
          <Tag color={value === "UNREAD" ? "red" : "default"}>
            {statusLabelMap[value] || value || "-"}
          </Tag>
        ),
      },
      {
        title: "时间",
        dataIndex: "createdAt",
        width: 180,
        render: (value?: string) => formatDateTime(value),
      },
      {
        title: "操作",
        key: "actions",
        width: 90,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <PermissionControl permission="notification:read">
              <Button
                size="small"
                type="link"
                className="px-0"
                onClick={() => void openNotification(record)}
              >
                查看
              </Button>
            </PermissionControl>
          </div>
        ),
      },
    ],
    []
  );

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="通知中心"
        actions={
          <PermissionControl permission="notification:read">
            <Button onClick={() => void markAllRead()}>全部已读</Button>
          </PermissionControl>
        }
      />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
          <div>
            <label className="prototype-filter-label">阅读状态</label>
            <Select
              allowClear
              searchMode="off"
              value={status}
              onChange={setStatus}
              options={statusOptions}
              placeholder="全部状态"
            />
          </div>
          <div>
            <label className="prototype-filter-label">消息类型</label>
            <Select
              allowClear
              searchMode="off"
              value={messageType}
              onChange={setMessageType}
              options={messageTypeOptions}
              placeholder="全部类型"
            />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button
            type="primary"
            icon={<i className="bi bi-search" />}
            onClick={search}
          >
            查询
          </Button>
          <Button onClick={resetSearch}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<NotificationItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 960 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
    </div>
  );
}

export default NotificationListPage;
