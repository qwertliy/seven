import { useEffect, useState } from "react";
import DataTable from "@/components/DataTable";
import { Button, message, type TableColumnsType } from "antd";
import { fetchApprovalDoneTasks, type ApprovalTaskItem } from "@/api/approval";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import ApprovalBizTabs, {
  type ApprovalBizTabItem,
} from "@/components/approval/ApprovalBizTabs";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import {
  buildApprovalSnapshotInlineSummary,
} from "@/components/approval/approvalSnapshot";
import { buildApprovalTaskFieldColumns } from "@/components/approval/approvalTaskColumns";
import PageHeader from "@/components/PageHeader";
import { formatDateTime } from "@/utils/date";

/**
 * Render my processed approval task list.
 */
function ApprovalDonePage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [items, setItems] = useState<ApprovalTaskItem[]>([]);
  const [activeBizType, setActiveBizType] = useState("all");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [bizTypeStats, setBizTypeStats] = useState<
    Array<{ bizType: string; bizTypeLabel: string; count: number }>
  >([]);
  const [detailInstanceId, setDetailInstanceId] = useState<number>();
  const [detailOpen, setDetailOpen] = useState(false);

  async function loadData() {
    setLoading(true);
    try {
      const response = await fetchApprovalDoneTasks({
        bizType: activeBizType === "all" ? undefined : activeBizType,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
      setBizTypeStats(response.bizTypeStats);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载已办失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, [activeBizType, page, pageSize]);

  const snapshotFieldColumns = buildApprovalTaskFieldColumns(
    activeBizType === "all" ? undefined : activeBizType,
  );

  const columns: TableColumnsType<ApprovalTaskItem> =
    activeBizType === "all"
      ? [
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
            title: "审批信息",
            key: "snapshotSummary",
            width: 420,
            render: (_, record) => (
              <span className="block truncate text-slate-700" title={buildApprovalSnapshotInlineSummary(record.instance, 3)}>
                {buildApprovalSnapshotInlineSummary(record.instance, 3)}
              </span>
            ),
          },
          {
            title: "处理结果",
            dataIndex: "status",
            width: 120,
            render: (value: string) => <ApprovalStatusTag status={value} />,
          },
          {
            title: "审批意见",
            dataIndex: "actionComment",
            width: 180,
            render: (value?: string) => (
              <span className="block max-w-[180px] truncate" title={value || "-"}>
                {value || "-"}
              </span>
            ),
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
        ]
      : [
          {
            title: "审批标题",
            dataIndex: ["instance", "title"],
            width: 280,
            render: (_, record) => record.instance?.title || "-",
          },
          {
            title: "业务编号",
            dataIndex: ["instance", "bizCode"],
            width: 160,
            render: (_, record) => record.instance?.bizCode || "-",
          },
          ...snapshotFieldColumns,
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
            width: 180,
            ellipsis: true,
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

  const bizTypeTabs = [
    { key: "all", label: "全部", count: total },
    ...bizTypeStats.map((item) => ({
      key: item.bizType,
      label: item.bizTypeLabel,
      count: item.count,
    })),
  ] satisfies ApprovalBizTabItem[];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="我的已办" />
      <ApprovalBizTabs
        activeKey={activeBizType}
        items={bizTypeTabs}
        onChange={(key) => {
          setActiveBizType(key);
          setPage(1);
        }}
      />
      <div className="prototype-table-card">
        <DataTable<ApprovalTaskItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1500 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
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
