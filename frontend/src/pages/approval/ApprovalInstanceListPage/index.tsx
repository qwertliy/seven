import { useEffect, useState } from "react";
import DataTable from "@/components/DataTable";
import { Button, Input, Modal, message, type TableColumnsType } from "antd";
import { Printer } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import {
  cancelApprovalInstance,
  fetchApprovalInstances,
  fetchApprovalInstanceDetail,
  fetchApprovalInstanceStats,
  type ApprovalInstanceItem,
} from "@/api/approval";
import {
  fetchCOrderStudentReplacementApplicationDetail,
  type COrderStudentReplacementApplicationDetail,
} from "@/api/crm";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import { APPROVAL_BIZ_TYPE_OPTIONS } from "@/components/approval/approvalBizTypes";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import useAuth from "@/components/auth/useAuth";
import { openApprovalPrintWindow, renderApprovalPrintWindow } from "@/components/approval/approvalPrint";
import MetricCard from "@/components/crm/MetricCard";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import UserProfilePopover from "@/components/UserProfilePopover";
import { formatDateTime } from "@/utils/date";

const DEFAULT_PAGE_SIZE = 10;

type ApprovalInstanceQuery = {
  keyword: string;
  bizType?: string;
  status?: string;
  page: number;
  pageSize: number;
};

/**
 * Render approval instance list page.
 */
function ApprovalInstanceListPage() {
  const { user, permissionCodes } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [items, setItems] = useState<ApprovalInstanceItem[]>([]);
  const [stats, setStats] = useState({
    total: 0,
    runningCount: 0,
    approvedCount: 0,
    rejectedCount: 0,
    canceledCount: 0,
  });
  const [keyword, setKeyword] = useState("");
  const [bizType, setBizType] = useState<string>();
  const [status, setStatus] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const [total, setTotal] = useState(0);
  const [detailInstanceId, setDetailInstanceId] = useState<number>();
  const [detailOpen, setDetailOpen] = useState(false);
  const [printingId, setPrintingId] = useState<number>();
  const [cancelingId, setCancelingId] = useState<number>();

  const canCancelApproval = (record: ApprovalInstanceItem) =>
    record.status === "RUNNING" &&
    record.applicantId === user?.id &&
    permissionCodes.includes("approval:instance:cancel");

  async function loadData(query: ApprovalInstanceQuery) {
    setLoading(true);
    try {
      const [response, statsResponse] = await Promise.all([
        fetchApprovalInstances({
          keyword: query.keyword || undefined,
          bizType: query.bizType,
          status: query.status,
          page: query.page,
          pageSize: query.pageSize,
        }),
        fetchApprovalInstanceStats(),
      ]);
      setItems(response.items);
      setPage(response.page);
      setPageSize(response.pageSize);
      setTotal(response.total);
      setStats(statsResponse);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载我的审批失败"
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadData({
      keyword: "",
      bizType: undefined,
      status: undefined,
      page: 1,
      pageSize: DEFAULT_PAGE_SIZE,
    });
  }, []);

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

  function handleSearch() {
    const query = { keyword: keyword.trim(), bizType, status, page: 1, pageSize };
    setPage(1);
    void loadData(query);
  }

  function handleReset() {
    const query = {
      keyword: "",
      bizType: undefined,
      status: undefined,
      page: 1,
      pageSize,
    };
    setKeyword("");
    setBizType(undefined);
    setStatus(undefined);
    setPage(1);
    void loadData(query);
  }

  async function handlePrint(record: ApprovalInstanceItem) {
    const printUserName = user?.realName || user?.username || "-";
    let printWindow: Window;
    try {
      printWindow = openApprovalPrintWindow();
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "打开打印预览失败",
      );
      return;
    }

    setPrintingId(record.id);
    try {
      const response = await fetchApprovalInstanceDetail(record.id);
      let studentReplacementDetail: COrderStudentReplacementApplicationDetail | null | undefined;
      if (record.bizType === "crm_c_order_student_replacement" && record.bizId) {
        try {
          studentReplacementDetail = await fetchCOrderStudentReplacementApplicationDetail(record.bizId);
        } catch {
          studentReplacementDetail = null;
        }
      }
      if (record.bizType === "crm_c_order_student_replacement" && !studentReplacementDetail) {
        messageApi.warning("换人审批打印数据加载不完整，已按当前可用数据继续打印");
      }
      renderApprovalPrintWindow(
        {
          ...response,
          printUserName,
          studentReplacementDetail,
        },
        printWindow,
      );
    } catch (error) {
      if (!printWindow.closed) {
        printWindow.close();
      }
      messageApi.error(
        error instanceof Error ? error.message : "打开打印预览失败",
      );
    } finally {
      setPrintingId(undefined);
    }
  }

  function refreshCurrentPage() {
    void loadData({
      keyword: keyword.trim(),
      bizType,
      status,
      page,
      pageSize,
    });
  }

  function handleCancelApproval(record: ApprovalInstanceItem) {
    let reason = "";
    Modal.confirm({
      title: "撤回审批",
      content: (
        <Input.TextArea
          rows={4}
          maxLength={500}
          showCount
          placeholder="请输入撤回原因"
          onChange={(event) => {
            reason = event.target.value;
          }}
        />
      ),
      okText: "撤回",
      cancelText: "取消",
      okButtonProps: { danger: true },
      onOk: async () => {
        const normalizedReason = reason.trim();
        if (!normalizedReason) {
          messageApi.warning("请填写撤回原因");
          throw new Error("请填写撤回原因");
        }
        setCancelingId(record.id);
        try {
          await cancelApprovalInstance(record.id, normalizedReason);
          messageApi.success("审批已撤回");
          setDetailOpen(false);
          setDetailInstanceId(undefined);
          refreshCurrentPage();
        } catch (error) {
          messageApi.error(
            error instanceof Error ? error.message : "审批撤回失败",
          );
          throw error;
        } finally {
          setCancelingId(undefined);
        }
      },
    });
  }

  const columns: TableColumnsType<ApprovalInstanceItem> = [
    { title: "审批标题", dataIndex: "title", width: 280 },
    {
      title: "业务类型",
      dataIndex: "bizTypeLabel",
      width: 140,
      render: (_, record) => record.bizTypeLabel || record.bizType || "-",
    },
    {
      title: "业务编号",
      dataIndex: "bizCode",
      width: 160,
      render: (value?: string) => value || "-",
    },
    {
      title: "发起人",
      dataIndex: "applicantName",
      width: 150,
      render: (_, record) => (
        <UserProfilePopover
          userId={record.applicantId}
          name={record.applicantName}
        />
      ),
    },
    {
      title: "当前节点",
      dataIndex: "currentNodeName",
      width: 160,
      render: (value?: string) => value || "-",
    },
    {
      title: "待办数",
      dataIndex: "todoCount",
      width: 100,
      render: (value?: number) => value || 0,
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 120,
      render: (value: string) => <ApprovalStatusTag status={value} />,
    },
    {
      title: "提交时间",
      dataIndex: "submittedAt",
      width: 220,
      render: (value?: string) => formatDateTime(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 210,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <Button
            size="small"
            color="default"
            variant="filled"
            onClick={() => {
              setDetailInstanceId(record.id);
              setDetailOpen(true);
            }}
          >
            详情
          </Button>
          {canCancelApproval(record) ? (
            <Button
              size="small"
              color="danger"
              variant="filled"
              loading={cancelingId === record.id}
              onClick={() => handleCancelApproval(record)}
            >
              撤回
            </Button>
          ) : null}
          <Button
            size="small"
            color="default"
            variant="filled"
            icon={<Printer className="h-4 w-4" />}
            loading={printingId === record.id}
            onClick={() => void handlePrint(record)}
          >
            打印
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="我的审批" />

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
        <MetricCard
          value={`${stats.total}`}
          label="审批总数"
          valueClassName="text-[18px] font-bold"
        />
        <MetricCard
          value={`${stats.runningCount}`}
          label="审批中"
          valueClassName="text-[18px] font-bold text-amber-600"
        />
        <MetricCard
          value={`${stats.approvedCount}`}
          label="已通过"
          valueClassName="text-[18px] font-bold text-emerald-600"
        />
        <MetricCard
          value={`${stats.rejectedCount}`}
          label="已驳回"
          valueClassName="text-[18px] font-bold text-rose-600"
        />
        <MetricCard
          value={`${stats.canceledCount}`}
          label="已撤回"
          valueClassName="text-[18px] font-bold text-slate-600"
        />
      </div>

      <div className="prototype-filter-card">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="审批编号 / 审批标题 / 业务编号"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              onPressEnter={handleSearch}
            />
          </div>
          <div>
            <label className="prototype-filter-label">业务类型</label>
            <Select
              allowClear
              value={bizType}
              onChange={setBizType}
              options={APPROVAL_BIZ_TYPE_OPTIONS}
            />
          </div>
          <div>
            <label className="prototype-filter-label">审批状态</label>
            <Select
              allowClear
              searchMode="off"
              value={status}
              onChange={setStatus}
              options={[
                { label: "审批中", value: "RUNNING" },
                { label: "已通过", value: "APPROVED" },
                { label: "已驳回", value: "REJECTED" },
                { label: "已撤回", value: "CANCELED" },
              ]}
            />
          </div>
          <div className="flex items-end gap-3">
            <Button type="primary" onClick={handleSearch}>
              查询
            </Button>
            <Button onClick={handleReset}>重置</Button>
          </div>
        </div>
      </div>

      <div className="prototype-table-card">
        <DataTable<ApprovalInstanceItem>
          rowKey="id"
          className="prototype-ant-table"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1360 }}
          onChange={(pagination) => {
            const nextPage = pagination.current || 1;
            const nextPageSize = pagination.pageSize || DEFAULT_PAGE_SIZE;
            setPage(nextPage);
            setPageSize(nextPageSize);
            void loadData({
              keyword,
              bizType,
              status,
              page: nextPage,
              pageSize: nextPageSize,
            });
          }}
        />
      </div>
      <ApprovalDetailDrawer
        open={detailOpen}
        instanceId={detailInstanceId}
        onClose={closeDetailDrawer}
        onCancelInstance={(instance) => {
          if (canCancelApproval(instance)) {
            handleCancelApproval(instance);
          }
        }}
        canCancelInstance={canCancelApproval}
      />
    </div>
  );
}

export default ApprovalInstanceListPage;
