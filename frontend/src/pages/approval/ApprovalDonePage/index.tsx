import { useEffect, useState } from "react";
import DataTable from "@/components/DataTable";
import { Button, message, type TableColumnsType } from "antd";
import { fetchApprovalDoneTasks, type ApprovalTaskItem } from "@/api/approval";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import PageHeader from "@/components/PageHeader";
import { formatDateTime } from "@/utils/date";

/**
 * Render my processed approval task list.
 */
function ApprovalDonePage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [items, setItems] = useState<ApprovalTaskItem[]>([]);
  const [detailInstanceId, setDetailInstanceId] = useState<number>();
  const [detailOpen, setDetailOpen] = useState(false);

  async function loadData() {
    setLoading(true);
    try {
      setItems(await fetchApprovalDoneTasks());
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载已办失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  const columns: TableColumnsType<ApprovalTaskItem> = [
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
    { title: "节点", dataIndex: "nodeName", width: 180 },
    {
      title: "处理结果",
      dataIndex: "status",
      width: 120,
      render: (value: string) => <ApprovalStatusTag status={value} />,
    },
    {
      title: "审批意见",
      dataIndex: "actionComment",
      render: (value?: string) => value || "-",
    },
    {
      title: "处理时间",
      dataIndex: "actedAt",
      width: 220,
      render: (value?: string) => formatDateTime(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 100,
      render: (_, record) => (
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
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="我的已办" />
      <div className="prototype-table-card">
        <DataTable<ApprovalTaskItem>
          rowKey="id"
          className="prototype-ant-table"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={false}
          scroll={{ x: 1320 }}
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

export default ApprovalDonePage;
