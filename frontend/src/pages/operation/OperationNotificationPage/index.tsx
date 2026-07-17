import { useCallback, useEffect, useState, type Key } from "react";
import { Button, DatePicker, Input, Popconfirm, Statistic, Tag, message, type TableColumnsType } from "antd";
import { BellRing, BookOpenCheck, Plus, Search, Send, UsersRound } from "lucide-react";
import type { Dayjs } from "dayjs";
import {
  fetchOperationNotification,
  fetchOperationNotifications,
  fetchOperationNotificationStatistics,
  deleteOperationNotification,
  sendOperationNotification,
  type OperationNotificationItem,
  type OperationNotificationStatistics,
} from "@/api/operationNotifications";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import { formatDateTime } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import NotificationDetailModal from "./NotificationDetailModal";
import NotificationFormModal from "./NotificationFormModal";
import {
  messageTypeColorMap,
  messageTypeLabelMap,
  messageTypeOptions,
  statusLabelMap,
  statusOptions,
} from "./constants";
import "@/styles/common.css";

const emptyStatistics: OperationNotificationStatistics = {
  total: 0,
  todaySent: 0,
  deliveryRate: 0,
  readRate: 0,
};

/** Render the operation notification management page. */
function OperationNotificationPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<OperationNotificationItem[]>([]);
  const [statistics, setStatistics] = useState(emptyStatistics);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [messageType, setMessageType] = useState<string>();
  const [status, setStatus] = useState<string>();
  const [sentDate, setSentDate] = useState<Dayjs | null>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [refreshKey, setRefreshKey] = useState(0);
  const [appliedFilters, setAppliedFilters] = useState<{
    keyword?: string;
    messageType?: string;
    status?: string;
    sentDate?: string;
  }>({});
  const [formOpen, setFormOpen] = useState(false);
  const [detailOpen, setDetailOpen] = useState(false);
  const [editingRecord, setEditingRecord] = useState<OperationNotificationItem | null>(null);
  const [detailRecord, setDetailRecord] = useState<OperationNotificationItem | null>(null);
  const [selectedRowKeys, setSelectedRowKeys] = useState<Key[]>([]);

  const loadData = useCallback(async () => {
    void refreshKey;
    setLoading(true);
    try {
      const [listResponse, statisticsResponse] = await Promise.all([
        fetchOperationNotifications({
          ...appliedFilters,
          page,
          pageSize,
        }),
        fetchOperationNotificationStatistics(),
      ]);
      setItems(listResponse.items);
      setTotal(listResponse.total);
      setStatistics(statisticsResponse);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载消息通知失败");
    } finally {
      setLoading(false);
    }
  }, [appliedFilters, messageApi, page, pageSize, refreshKey]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const search = () => {
    setPage(1);
    setAppliedFilters({
      keyword: keyword.trim() || undefined,
      messageType,
      status,
      sentDate: sentDate?.format("YYYY-MM-DD"),
    });
  };

  const reset = () => {
    setKeyword("");
    setMessageType(undefined);
    setStatus(undefined);
    setSentDate(null);
    setPage(1);
    setAppliedFilters({});
  };

  const refreshAfterChange = () => {
    setFormOpen(false);
    setEditingRecord(null);
    setRefreshKey((value) => value + 1);
  };

  const openDetail = async (record: OperationNotificationItem) => {
    try {
      setDetailRecord(await fetchOperationNotification(record.id));
      setDetailOpen(true);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载详情失败");
    }
  };

  const sendDraft = async (record: OperationNotificationItem) => {
    try {
      await sendOperationNotification(record.id);
      messageApi.success("消息发送成功");
      setRefreshKey((value) => value + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "发送失败");
    }
  };

  const deleteRecord = async (record: OperationNotificationItem) => {
    try {
      await deleteOperationNotification(record.id);
      messageApi.success("消息通知已删除");
      setSelectedRowKeys((keys) => keys.filter((key) => key !== record.id));
      if (items.length === 1 && page > 1) {
        setPage((value) => value - 1);
      } else {
        setRefreshKey((value) => value + 1);
      }
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "删除失败");
    }
  };

  const columns: TableColumnsType<OperationNotificationItem> = [
      { title: "消息ID", dataIndex: "noticeNo", width: 150 },
      {
        title: "消息标题",
        dataIndex: "title",
        width: 240,
        render: (value: string, record) => (
          <button
            type="button"
            className="cursor-pointer border-0 bg-transparent p-0 text-left text-blue-600 hover:text-blue-700"
            onClick={() => void openDetail(record)}
          >
            {value}
          </button>
        ),
      },
      {
        title: "消息类型",
        dataIndex: "messageType",
        width: 120,
        render: (value: string) => (
          <Tag color={messageTypeColorMap[value]}>{messageTypeLabelMap[value] || value}</Tag>
        ),
      },
      { title: "发送对象", dataIndex: "targetSummary", width: 190 },
      { title: "发送人数", dataIndex: "recipientCount", width: 105 },
      {
        title: "送达人数",
        dataIndex: "deliveredCount",
        width: 105,
        render: (value: number, record) => (record.status === "SENT" ? value : "-"),
      },
      {
        title: "阅读人数",
        dataIndex: "readCount",
        width: 105,
        render: (value: number, record) => (record.status === "SENT" ? value : "-"),
      },
      {
        title: "发送状态",
        dataIndex: "status",
        width: 110,
        render: (value: string) => (
          <Tag color={value === "SENT" ? "green" : "gold"}>{statusLabelMap[value] || value}</Tag>
        ),
      },
      {
        title: "发送时间",
        dataIndex: "sentAt",
        width: 180,
        render: (value?: string) => formatDateTime(value),
      },
      {
        title: "操作",
        key: "actions",
        width: 260,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record)}>
              详情
            </Button>
            {record.status === "DRAFT" ? (
              <>
                <PermissionControl permission="operation:notification:send">
                  <Popconfirm title="确认发送此消息？" onConfirm={() => void sendDraft(record)}>
                    <Button size="small" color="primary" variant="filled">发送</Button>
                  </Popconfirm>
                </PermissionControl>
                <PermissionControl permission="operation:notification:update">
                  <Button
                    size="small"
                    color="default"
                    variant="filled"
                    onClick={() => {
                      setEditingRecord(record);
                      setFormOpen(true);
                    }}
                  >
                    编辑
                  </Button>
                </PermissionControl>
              </>
            ) : null}
            <PermissionControl permission="operation:notification:delete">
              <Popconfirm
                title="确认删除此消息通知？"
                description="已发送的站内消息不会被撤回。"
                okText="删除"
                cancelText="取消"
                okButtonProps={{ danger: true }}
                onConfirm={() => void deleteRecord(record)}
              >
                <Button size="small" color="danger" variant="filled">
                  删除
                </Button>
              </Popconfirm>
            </PermissionControl>
          </div>
        ),
      },
  ];

  const stats = [
    { label: "消息总数", value: statistics.total, icon: <BellRing size={22} className="text-blue-500" /> },
    { label: "今日发送", value: statistics.todaySent, icon: <Send size={22} className="text-indigo-500" /> },
    { label: "送达率", value: statistics.deliveryRate, suffix: "%", icon: <UsersRound size={22} className="text-emerald-500" /> },
    { label: "阅读率", value: statistics.readRate, suffix: "%", icon: <BookOpenCheck size={22} className="text-amber-500" /> },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="消息通知"
        actions={
          <PermissionControl permission="operation:notification:create">
            <Button
              type="primary"
              icon={<Plus size={16} />}
              onClick={() => {
                setEditingRecord(null);
                setFormOpen(true);
              }}
            >
              发送通知
            </Button>
          </PermissionControl>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {stats.map((item) => (
          <div key={item.label} className="rounded-lg bg-white p-6 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
            <div className="mb-3 flex items-center justify-between">
              <Statistic value={item.value} precision={item.suffix ? 1 : 0} suffix={item.suffix} />
              {item.icon}
            </div>
            <div className="text-sm text-slate-500">{item.label}</div>
          </div>
        ))}
      </div>

      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="消息ID或标题" allowClear />
          </div>
          <div>
            <label className="prototype-filter-label">消息类型</label>
            <Select allowClear searchMode="off" value={messageType} onChange={setMessageType} options={messageTypeOptions} placeholder="全部类型" />
          </div>
          <div>
            <label className="prototype-filter-label">发送状态</label>
            <Select allowClear searchMode="off" value={status} onChange={setStatus} options={statusOptions} placeholder="全部状态" />
          </div>
          <div>
            <label className="prototype-filter-label">发送日期</label>
            <DatePicker value={sentDate} onChange={setSentDate} format="YYYY/MM/DD" placeholder="选择日期" />
          </div>
          <div className="flex items-end gap-2">
            <Button type="primary" icon={<Search size={15} />} onClick={search}>查询</Button>
            <Button onClick={reset}>重置</Button>
          </div>
        </div>
      </div>

      <div className="prototype-table-card">
        <DataTable<OperationNotificationItem>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          rowSelection={{
            selectedRowKeys,
            onChange: setSelectedRowKeys,
          }}
          scroll={{ x: 1620 }}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>

      <NotificationFormModal
        open={formOpen}
        record={editingRecord}
        onClose={() => {
          setFormOpen(false);
          setEditingRecord(null);
        }}
        onSuccess={refreshAfterChange}
      />
      <NotificationDetailModal
        open={detailOpen}
        record={detailRecord}
        onClose={() => {
          setDetailOpen(false);
          setDetailRecord(null);
        }}
      />
    </div>
  );
}

export default OperationNotificationPage;
