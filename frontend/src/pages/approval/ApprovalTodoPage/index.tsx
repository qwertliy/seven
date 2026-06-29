import { useEffect, useState } from "react";
import DataTable from "@/components/DataTable";
import { Button, Input, Modal, message, type TableColumnsType } from "antd";
import { useSearchParams } from "react-router-dom";
import {
  batchApproveApprovalTasks,
  batchRejectApprovalTasks,
  notifyApprovalTodoBadgeRefresh,
  approveApprovalTask,
  fetchApprovalTodoTasks,
  rejectApprovalTask,
  type ApprovalTaskBizTypeStat,
  type ApprovalTaskItem,
} from "@/api/approval";
import { notifyBadgeCountsRefresh } from "@/api/badgeCounts";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import ApprovalBizTabs, {
  type ApprovalBizTabItem,
} from "@/components/approval/ApprovalBizTabs";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import {
  buildApprovalSnapshotInlineSummary,
} from "@/components/approval/approvalSnapshot";
import { buildApprovalTaskFieldColumns } from "@/components/approval/approvalTaskColumns";
import { formatDateTime } from "@/utils/date";

function resolveNextActiveBizType(
  currentBizType: string,
  previousStats: ApprovalTaskBizTypeStat[],
  nextStats: ApprovalTaskBizTypeStat[],
) {
  if (currentBizType === "all" || nextStats.some((item) => item.bizType === currentBizType)) {
    return currentBizType;
  }
  if (nextStats.length === 0) {
    return "all";
  }

  const nextBizTypes = new Set(nextStats.map((item) => item.bizType));
  const currentIndex = previousStats.findIndex((item) => item.bizType === currentBizType);
  if (currentIndex >= 0) {
    const nextAvailable = previousStats
      .slice(currentIndex + 1)
      .find((item) => nextBizTypes.has(item.bizType));
    if (nextAvailable) {
      return nextAvailable.bizType;
    }
  }
  return nextStats[0].bizType;
}

/**
 * Render my approval todo page.
 */
function ApprovalTodoPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [items, setItems] = useState<ApprovalTaskItem[]>([]);
  const [activeBizType, setActiveBizType] = useState("all");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [bizTypeStats, setBizTypeStats] = useState<ApprovalTaskBizTypeStat[]>([]);
  const [detailInstanceId, setDetailInstanceId] = useState<number>();
  const [detailOpen, setDetailOpen] = useState(false);
  const [selectedTaskIds, setSelectedTaskIds] = useState<number[]>([]);
  const [submitting, setSubmitting] = useState(false);

  async function loadData() {
    setLoading(true);
    try {
      const response = await fetchApprovalTodoTasks({
        bizType: activeBizType === "all" ? undefined : activeBizType,
        page,
        pageSize,
      });
      const nextActiveBizType = resolveNextActiveBizType(
        activeBizType,
        bizTypeStats,
        response.bizTypeStats,
      );
      if (nextActiveBizType !== activeBizType) {
        setItems([]);
        setTotal(0);
        setBizTypeStats(response.bizTypeStats);
        setSelectedTaskIds([]);
        setPage(1);
        setActiveBizType(nextActiveBizType);
        return;
      }
      setItems(response.items);
      setTotal(response.total);
      setBizTypeStats(response.bizTypeStats);
      setSelectedTaskIds((previous) =>
        previous.filter((id) => response.items.some((item) => item.id === id)),
      );
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载待办失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, [activeBizType, page, pageSize]);

  useEffect(() => {
    const instanceId = Number(searchParams.get("instanceId"));
    if (!Number.isInteger(instanceId) || instanceId <= 0) {
      return;
    }
    setDetailInstanceId(instanceId);
    setDetailOpen(true);
  }, [searchParams]);

  function closeDetailDrawer() {
    setDetailOpen(false);
    setDetailInstanceId(undefined);
    if (searchParams.has("instanceId")) {
      const nextParams = new URLSearchParams(searchParams);
      nextParams.delete("instanceId");
      setSearchParams(nextParams, { replace: true });
    }
  }

  async function handleDetailActionSuccess() {
    notifyApprovalTodoBadgeRefresh();
    notifyBadgeCountsRefresh();
    await loadData();
  }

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
        notifyBadgeCountsRefresh();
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
        notifyBadgeCountsRefresh();
        await loadData();
      },
    });
  }

  function handleBatchApprove() {
    if (!selectedTaskIds.length) {
      messageApi.warning("请先选择要审批的待办");
      return;
    }
    let comment = "";
    Modal.confirm({
      title: `批量审批 ${selectedTaskIds.length} 条待办`,
      content: (
        <Input.TextArea
          rows={4}
          placeholder="可填写批量审批意见（选填）"
          onChange={(event) => {
            comment = event.target.value;
          }}
        />
      ),
      okText: "批量通过",
      cancelText: "取消",
      onOk: async () => {
        setSubmitting(true);
        try {
          const result = await batchApproveApprovalTasks({
            taskIds: selectedTaskIds,
            comment,
          });
          messageApi.success(`已批量通过 ${result.successCount} 条待办`);
          if (result.failedCount > 0) {
            messageApi.warning(`另有 ${result.failedCount} 条未成功处理`);
          }
          setSelectedTaskIds([]);
          notifyApprovalTodoBadgeRefresh();
          notifyBadgeCountsRefresh();
          await loadData();
        } finally {
          setSubmitting(false);
        }
      },
    });
  }

  function handleBatchReject() {
    if (!selectedTaskIds.length) {
      messageApi.warning("请先选择要驳回的待办");
      return;
    }
    let comment = "";
    Modal.confirm({
      title: `批量驳回 ${selectedTaskIds.length} 条待办`,
      content: (
        <Input.TextArea
          rows={4}
          placeholder="请输入批量驳回原因"
          onChange={(event) => {
            comment = event.target.value;
          }}
        />
      ),
      okText: "批量驳回",
      cancelText: "取消",
      okButtonProps: { danger: true },
      onOk: async () => {
        setSubmitting(true);
        try {
          const result = await batchRejectApprovalTasks({
            taskIds: selectedTaskIds,
            comment,
          });
          messageApi.success(`已批量驳回 ${result.successCount} 条待办`);
          if (result.failedCount > 0) {
            messageApi.warning(`另有 ${result.failedCount} 条未成功处理`);
          }
          setSelectedTaskIds([]);
          notifyApprovalTodoBadgeRefresh();
          notifyBadgeCountsRefresh();
          await loadData();
        } finally {
          setSubmitting(false);
        }
      },
    });
  }

  const allTodoCount = bizTypeStats.reduce((sum, item) => sum + item.count, 0);
  const visibleBizTypeStats = [
    { bizType: "all", bizTypeLabel: "全部", count: allTodoCount },
    ...bizTypeStats,
  ];

  const snapshotFieldColumns = buildApprovalTaskFieldColumns(
    activeBizType === "all" ? undefined : activeBizType,
  );

  const columns: TableColumnsType<ApprovalTaskItem> =
    activeBizType === "all"
      ? [
          {
            title: "审批标题",
            dataIndex: ["instance", "title"],
            width: 260,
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
                <PermissionControl permission="approval:task:approve">
                  <Button
                    size="small"
                    type="primary"
                    onClick={() => handleApprove(record)}
                  >
                    通过
                  </Button>
                </PermissionControl>
                <PermissionControl permission="approval:task:reject">
                  <Button size="small" danger onClick={() => handleReject(record)}>
                    驳回
                  </Button>
                </PermissionControl>
              </div>
            ),
          },
        ]
      : [
          {
            title: "审批标题",
            dataIndex: ["instance", "title"],
            width: 260,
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
                <PermissionControl permission="approval:task:approve">
                  <Button
                    size="small"
                    type="primary"
                    onClick={() => handleApprove(record)}
                  >
                    通过
                  </Button>
                </PermissionControl>
                <PermissionControl permission="approval:task:reject">
                  <Button size="small" danger onClick={() => handleReject(record)}>
                    驳回
                  </Button>
                </PermissionControl>
              </div>
            ),
          },
        ];

  const bizTypeTabs = visibleBizTypeStats.map((item) => ({
    key: item.bizType,
    label: item.bizTypeLabel,
    count: item.count,
  })) satisfies ApprovalBizTabItem[];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="我的待办" />
      <ApprovalBizTabs
        activeKey={activeBizType}
        items={bizTypeTabs}
        onChange={(key) => {
          setActiveBizType(key);
          setPage(1);
          setSelectedTaskIds([]);
        }}
      />
      <div className="mb-3 flex items-center justify-between gap-3">
        <div className="text-sm text-slate-500">
          已选 {selectedTaskIds.length} 条
        </div>
        <div className="flex items-center gap-2">
          <PermissionControl permission="approval:task:approve">
            <Button
              type="primary"
              disabled={!selectedTaskIds.length}
              loading={submitting}
              onClick={handleBatchApprove}
            >
              批量通过
            </Button>
          </PermissionControl>
          <PermissionControl permission="approval:task:reject">
            <Button
              danger
              disabled={!selectedTaskIds.length}
              loading={submitting}
              onClick={handleBatchReject}
            >
              批量驳回
            </Button>
          </PermissionControl>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<ApprovalTaskItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1500 }}
          rowSelection={{
            selectedRowKeys: selectedTaskIds,
            onChange: (keys) =>
              setSelectedTaskIds(keys.map((key) => Number(key))),
          }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <ApprovalDetailDrawer
        open={detailOpen}
        instanceId={detailInstanceId}
        onClose={closeDetailDrawer}
        onActionSuccess={handleDetailActionSuccess}
      />
    </div>
  );
}

export default ApprovalTodoPage;
