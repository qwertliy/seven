import { useEffect, useState } from "react";
import DataTable from "@/components/DataTable";
import { Button, Input, Modal, message, type TableColumnsType } from "antd";
import {
  notifyApprovalTodoBadgeRefresh,
  approveApprovalTask,
  fetchApprovalTodoTasks,
  rejectApprovalTask,
  type ApprovalTaskItem,
} from "@/api/approval";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import PageHeader from "@/components/PageHeader";
import { formatDateTime } from "@/utils/date";

/**
 * Render my approval todo page.
 */
function ApprovalTodoPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [items, setItems] = useState<ApprovalTaskItem[]>([]);
  const [detailInstanceId, setDetailInstanceId] = useState<number>();
  const [detailOpen, setDetailOpen] = useState(false);

  async function loadData() {
    setLoading(true);
    try {
      setItems(await fetchApprovalTodoTasks());
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载待办失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  function handleApprove(record: ApprovalTaskItem) {
    let comment = "";
    Modal.confirm({
      title: "通过审批",
      content: (
        <Input.TextArea
          rows={4}
          placeholder="可填写通过理由（选填）"
          onChange={(event) => {
            comment = event.target.value;
          }}
        />
      ),
      okText: "通过",
      cancelText: "取消",
      onOk: async () => {
        await approveApprovalTask(record.id, comment);
        messageApi.success("审批已通过");
        notifyApprovalTodoBadgeRefresh();
        await loadData();
      },
    });
  }

  function handleReject(record: ApprovalTaskItem) {
    let comment = "";
    Modal.confirm({
      title: "驳回审批",
      content: (
        <Input.TextArea
          rows={4}
          placeholder="请输入驳回原因"
          onChange={(event) => {
            comment = event.target.value;
          }}
        />
      ),
      okText: "驳回",
      cancelText: "取消",
      okButtonProps: { danger: true },
      onOk: async () => {
        await rejectApprovalTask(record.id, comment);
        messageApi.success("审批已驳回");
        notifyApprovalTodoBadgeRefresh();
        await loadData();
      },
    });
  }

  const columns: TableColumnsType<ApprovalTaskItem> = [
    {
      title: "审批标题",
      dataIndex: ["instance", "title"],
      width: 260,
      render: (_, record) => record.instance?.title || "-",
    },
    { title: "节点", dataIndex: "nodeName", width: 180 },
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
      title: "状态",
      dataIndex: "status",
      width: 120,
      render: (value: string) => <ApprovalStatusTag status={value} />,
    },
    {
      title: "创建时间",
      dataIndex: "createdAt",
      width: 220,
      render: (value?: string) => formatDateTime(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 300,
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
          <Button
            size="small"
            type="primary"
            onClick={() => handleApprove(record)}
          >
            通过
          </Button>
          <Button
            size="small"
            danger
            onClick={() => handleReject(record)}
          >
            驳回
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="我的待办" />
      <div className="prototype-table-card">
        <DataTable<ApprovalTaskItem>
          rowKey="id"
          className="prototype-ant-table"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={false}
          scroll={{ x: 1160 }}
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

export default ApprovalTodoPage;
