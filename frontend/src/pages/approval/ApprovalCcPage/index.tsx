import { useEffect, useState } from "react";
import DataTable from "@/components/DataTable";
import { Button, message, type TableColumnsType } from "antd";
import {
  type ApprovalCcItem,
  fetchApprovalCcTasks,
  markAllApprovalCcTasksRead,
  markApprovalCcTaskRead,
} from "@/api/approval";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import { formatDateTime } from "@/utils/date";

/**
 * Render approval cc inbox page.
 */
function ApprovalCcPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [items, setItems] = useState<ApprovalCcItem[]>([]);
  const [detailInstanceId, setDetailInstanceId] = useState<number>();
  const [detailOpen, setDetailOpen] = useState(false);

  async function loadData() {
    setLoading(true);
    try {
      setItems((await fetchApprovalCcTasks()) as ApprovalCcItem[]);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载抄送失败");
    } finally {
      setLoading(false);
    }
  }

  async function handleMarkRead(id: number) {
    try {
      await markApprovalCcTaskRead(id);
      messageApi.success("已设为已读");
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "设为已读失败");
    }
  }

  async function handleMarkAllRead() {
    try {
      const result = await markAllApprovalCcTasksRead();
      messageApi.success(
        result.updatedCount > 0
          ? `已批量设为已读 ${result.updatedCount} 条`
          : "当前没有未读抄送"
      );
      await loadData();
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "批量设为已读失败"
      );
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  const columns: TableColumnsType<ApprovalCcItem> = [
    {
      title: "审批标题",
      dataIndex: ["instance", "title"],
      width: 280,
      render: (_, record) => record.instance?.title || "-",
    },
    {
      title: "业务类型",
      dataIndex: ["instance", "bizTypeLabel"],
      width: 140,
      render: (_, record) =>
        record.instance?.bizTypeLabel || record.instance?.bizType || "-",
    },
    {
      title: "业务编号",
      dataIndex: ["instance", "bizCode"],
      width: 160,
      render: (_, record) => record.instance?.bizCode || "-",
    },
    {
      title: "当前节点",
      dataIndex: ["instance", "currentNodeName"],
      width: 160,
      render: (_, record) => record.instance?.currentNodeName || "-",
    },
    {
      title: "阅读状态",
      dataIndex: "status",
      width: 120,
      render: (value: string) => <ApprovalStatusTag status={value} />,
    },
    {
      title: "阅读时间",
      dataIndex: "readAt",
      width: 220,
      render: (value?: string) => formatDateTime(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 200,
      render: (_, record) => (
        <div className="flex flex-wrap gap-2">
          <Button
            size="small"
            onClick={() => {
              if (!record.instance?.id) {
                return;
              }
              setDetailInstanceId(record.instance.id);
              setDetailOpen(true);
            }}
          >
            详情
          </Button>
          {record.status === "READ" ? (
            <span className="text-sm leading-8 text-slate-400">已读</span>
          ) : (
            <PermissionControl permission="approval:cc:read">
              <Button size="small" onClick={() => void handleMarkRead(record.id)}>
                设为已读
              </Button>
            </PermissionControl>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="抄送我的"
        actions={
          <PermissionControl permission="approval:cc:read">
            <Button onClick={() => void handleMarkAllRead()}>全部设为已读</Button>
          </PermissionControl>
        }
      />
      <div className="prototype-table-card">
        <DataTable<ApprovalCcItem>
          rowKey="id"
          className="prototype-ant-table"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={false}
          scroll={{ x: 1200 }}
        />
      </div>
      <ApprovalDetailDrawer
        open={detailOpen}
        instanceId={detailInstanceId}
        onClose={() => {
          setDetailOpen(false);
          setDetailInstanceId(undefined);
        }}
      />
    </div>
  );
}

export default ApprovalCcPage;
