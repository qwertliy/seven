import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  DatePicker,
  Input,
  Tooltip,
  message,
  type TableColumnsType,
} from "antd";
import dayjs, { type Dayjs } from "dayjs";
import { Link, useSearchParams } from "react-router-dom";
import { submitBizApproval } from "@/api/approval";
import {
  createContract,
  fetchContracts,
  fetchCrmMetaOptions,
  fetchEnterpriseOptions,
  fetchProjects,
  updateContract,
  type ContractFormPayload,
  type ContractItem,
  type OptionItem,
  type ProjectItem,
} from "@/api/crm";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import PermissionControl from "@/components/auth/PermissionControl";
import MetricCard from "@/components/crm/MetricCard";
import StageTag from "@/components/crm/StageTag";
import { formatCurrency, formatDateTime } from "@/components/crm/crmShared";
import PageHeader from "@/components/PageHeader";
import UserProfilePopover from "@/components/UserProfilePopover";
import "@/styles/common.css";
import { submitOnEnter } from "@/utils/form";
import ContractFormModal from "./ContractFormModal";
import Select from "@/components/Select";

function getContractTone(status: string) {
  if (["ACTIVE", "COMPLETED", "ARCHIVED"].includes(status)) {
    return "success" as const;
  }
  if (["VOID", "TERMINATED"].includes(status)) {
    return "danger" as const;
  }
  if (["DRAFT", "PENDING_REVIEW", "APPROVED"].includes(status)) {
    return "warning" as const;
  }
  return "info" as const;
}

function buildContractPeriod(item: ContractItem) {
  if (item.startDate && item.endDate) {
    return `${item.startDate} ~ ${item.endDate}`;
  }
  return item.startDate || item.endDate || "-";
}

function ContractListPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [items, setItems] = useState<ContractItem[]>([]);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [enterprises, setEnterprises] = useState<OptionItem[]>([]);
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [stats, setStats] = useState({
    total: 0,
    signedCount: 0,
    pendingCount: 0,
    expiringCount: 0,
  });
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string>();
  const [contractType, setContractType] = useState<string>();
  const [signDate, setSignDate] = useState<string>();
  const [ownerId, setOwnerId] = useState<number>();
  const [enterpriseId, setEnterpriseId] = useState<number>();
  const [queryKey, setQueryKey] = useState(0);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<ContractItem | null>(null);
  const [prefillPayload, setPrefillPayload] =
    useState<Partial<ContractFormPayload>>();
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailInstanceId, setDetailInstanceId] = useState<number>();

  const loadData = async () => {
    setLoading(true);
    try {
      const [meta, enterpriseOptions, projectResponse, response] =
        await Promise.all([
          fetchCrmMetaOptions(),
          fetchEnterpriseOptions(),
          fetchProjects({ page: 1, pageSize: 100 }),
          fetchContracts({
            keyword: keyword || undefined,
            status,
            contractType,
            signDate,
            ownerId,
            enterpriseId,
            page,
            pageSize,
          }),
        ]);
      setUsers(meta.users);
      setEnterprises(enterpriseOptions);
      setProjects(projectResponse.items);
      setItems(response.items);
      setStats(response.stats);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载合同列表失败"
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  useEffect(() => {
    const enterpriseParam = searchParams.get("enterpriseId");
    const opportunityParam = searchParams.get("opportunityId");
    const amountParam = searchParams.get("amount");
    const nameParam = searchParams.get("name");
    if (!enterpriseParam && !opportunityParam && !nameParam) {
      return;
    }
    const now = new Date();
    const contractNo = `HT${now.getFullYear()}${String(
      now.getMonth() + 1
    ).padStart(2, "0")}${String(now.getDate()).padStart(2, "0")}${String(
      now.getHours()
    ).padStart(2, "0")}${String(now.getMinutes()).padStart(2, "0")}`;
    setPrefillPayload({
      contractNo,
      contractName: nameParam ? `${nameParam}合同` : "",
      contractType: "培训合同",
      enterpriseId: enterpriseParam ? Number(enterpriseParam) : undefined,
      opportunityId: opportunityParam ? Number(opportunityParam) : undefined,
      opportunityName: nameParam || undefined,
      amount: amountParam ? Number(amountParam) : undefined,
      paidAmount: 0,
      currency: "CNY",
      status: "DRAFT",
      ownerId: searchParams.get("ownerId")
        ? Number(searchParams.get("ownerId"))
        : undefined,
      autoRenew: false,
      attachments: [],
    });
    setEditingItem(null);
    setModalOpen(true);
    setSearchParams({}, { replace: true });
  }, [searchParams, setSearchParams]);

  const columns: TableColumnsType<ContractItem> = [
    {
      title: "合同编号",
      dataIndex: "contractNo",
      width: 190,
      fixed: "left",
      render: (value: string, record) => (
        <Link
          className="prototype-link font-medium"
          to={`/crm/contracts/${record.id}`}
        >
          {value}
        </Link>
      ),
    },
    {
      title: "合同名称",
      dataIndex: "contractName",
      width: 260,
      ellipsis: { showTitle: false },
      render: (value?: string) => (
        <Tooltip placement="topLeft" title={value || "-"}>
          <span>{value || "-"}</span>
        </Tooltip>
      ),
    },
    {
      title: "客户/企业",
      dataIndex: "enterpriseName",
      width: 220,
      ellipsis: { showTitle: false },
      render: (value?: string) => (
        <Tooltip placement="topLeft" title={value || "-"}>
          <span>{value || "-"}</span>
        </Tooltip>
      ),
    },
    {
      title: "合同类型",
      dataIndex: "contractType",
      width: 120,
      render: (value?: string) => value || "-",
    },
    {
      title: "合同金额",
      dataIndex: "amount",
      width: 130,
      render: (value?: number) => (
        <span className="font-semibold text-emerald-600">
          {formatCurrency(value)}
        </span>
      ),
    },
    {
      title: "合同状态",
      dataIndex: "statusLabel",
      width: 120,
      render: (_, record) => (
        <StageTag
          label={record.statusLabel || record.status}
          tone={getContractTone(record.status)}
        />
      ),
    },
    {
      title: "审批状态",
      key: "approvalStatus",
      width: 160,
      render: (_, record) =>
        record.approvalSummary?.instance ? (
          <ApprovalStatusTag status={record.approvalSummary.instance.status} />
        ) : (
          <span className="text-slate-400">未提交</span>
        ),
    },
    {
      title: "当前审批",
      key: "currentApprovalNode",
      width: 180,
      ellipsis: { showTitle: false },
      render: (_, record) => {
        const nodeName =
          record.approvalSummary?.instance?.currentNodeName || "-";
        return (
          <Tooltip placement="topLeft" title={nodeName}>
            <span>{nodeName}</span>
          </Tooltip>
        );
      },
    },
    {
      title: "有效期",
      dataIndex: "endDate",
      width: 200,
      render: (_, record) => buildContractPeriod(record),
    },
    {
      title: "销售人员",
      dataIndex: "ownerName",
      width: 150,
      render: (_, record) => (
        <UserProfilePopover userId={record.ownerId} name={record.ownerName} />
      ),
    },
    {
      title: "签署时间",
      dataIndex: "signDate",
      width: 140,
      render: (value?: string) => {
        const formatted = formatDateTime(value);
        return formatted === "-" ? "-" : formatted.slice(0, 16);
      },
    },
    {
      title: "操作",
      key: "actions",
      width: 320,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <Link to={`/crm/contracts/${record.id}`}>
            <Button size="small" color="default" variant="filled">
              查看
            </Button>
          </Link>
          <Button
            size="small"
            color="default"
            variant="filled"
            disabled={!record.approvalSummary?.instance?.id}
            onClick={() => {
              if (!record.approvalSummary?.instance?.id) {
                return;
              }
              setDetailInstanceId(record.approvalSummary.instance.id);
              setDetailOpen(true);
            }}
          >
            审批详情
          </Button>
          <PermissionControl permission="crm:contract:submit-approval">
            <Tooltip
              title={
                record.approvalSummary?.canSubmit === false
                  ? record.approvalSummary?.instance?.status === "APPROVED"
                    ? "审批已通过，不允许再次发起"
                    : "当前合同不可重复发起审批"
                  : undefined
              }
            >
              <Button
                size="small"
                type="primary"
                disabled={record.approvalSummary?.canSubmit === false}
                onClick={async () => {
                  try {
                    await submitBizApproval("crm_contract", record.id, {
                      comment: "合同手动提交审批",
                    });
                    messageApi.success("合同已提交审批");
                    void loadData();
                  } catch (error) {
                    messageApi.error(
                      error instanceof Error ? error.message : "提交审批失败"
                    );
                  }
                }}
              >
                {record.approvalSummary?.hasApproval ? "重新提交" : "提交审批"}
              </Button>
            </Tooltip>
          </PermissionControl>
          <PermissionControl permission="crm:contract:update">
            <Tooltip
              title={
                record.approvalSummary?.canEdit === false
                  ? "审批中不可编辑合同"
                  : undefined
              }
            >
              <Button
                size="small"
                color="default"
                variant="filled"
                disabled={record.approvalSummary?.canEdit === false}
                onClick={() => {
                  setEditingItem(record);
                  setModalOpen(true);
                }}
              >
                编辑
              </Button>
            </Tooltip>
          </PermissionControl>
        </div>
      ),
    },
  ];

  const ownerOptions = useMemo(
    () => users.map((item) => ({ label: item.name, value: item.id })),
    [users]
  );
  const enterpriseOptions = useMemo(
    () => enterprises.map((item) => ({ label: item.name, value: item.id })),
    [enterprises]
  );

  const submitForm = async (payload: ContractFormPayload) => {
    setSubmitting(true);
    try {
      const { opportunityName: _opportunityName, ...submitPayload } = payload;
      if (editingItem) {
        await updateContract(editingItem.id, submitPayload);
        messageApi.success("合同已更新");
      } else {
        await createContract(submitPayload);
        messageApi.success("合同已创建");
      }
      setModalOpen(false);
      setEditingItem(null);
      setPrefillPayload(undefined);
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "合同保存失败");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="合同管理"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button icon={<i className="bi bi-download" />}>导出</Button>
            <PermissionControl permission="crm:contract:create">
              <Button
                type="primary"
                icon={<i className="bi bi-plus-lg" />}
                onClick={() => {
                  setEditingItem(null);
                  setPrefillPayload(undefined);
                  setModalOpen(true);
                }}
              >
                新增合同
              </Button>
            </PermissionControl>
          </div>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          value={`${stats.total}`}
          label="合同总数"
          valueClassName="text-[18px] font-bold"
        />
        <MetricCard
          value={`${stats.signedCount}`}
          label="已签署"
          valueClassName="text-[18px] font-bold text-emerald-600"
        />
        <MetricCard
          value={`${stats.pendingCount}`}
          label="待签署"
          valueClassName="text-[18px] font-bold text-amber-600"
        />
        <MetricCard
          value={`${stats.expiringCount}`}
          label="即将到期"
          valueClassName="text-[18px] font-bold text-rose-600"
        />
      </div>

      <div
        className="prototype-filter-card"
        onKeyDown={submitOnEnter(() => {
          setPage(1);
          setQueryKey((previous) => previous + 1);
        })}
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="合同号/企业名称"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
          </div>
          <div>
            <label className="prototype-filter-label">合同状态</label>
            <Select
              searchMode="off"
              allowClear
              placeholder="全部状态"
              value={status}
              onChange={setStatus}
              options={[
                { label: "草稿", value: "DRAFT" },
                { label: "待审批", value: "PENDING_REVIEW" },
                { label: "已审批", value: "APPROVED" },
                { label: "生效中", value: "ACTIVE" },
                { label: "已完成", value: "COMPLETED" },
                { label: "已归档", value: "ARCHIVED" },
                { label: "已终止", value: "TERMINATED" },
                { label: "已作废", value: "VOID" },
              ]}
            />
          </div>
          <div>
            <label className="prototype-filter-label">合同类型</label>
            <Select
              searchMode="off"
              allowClear
              placeholder="全部类型"
              value={contractType}
              onChange={setContractType}
              options={[
                { label: "培训合同", value: "培训合同" },
                { label: "服务合同", value: "服务合同" },
                { label: "企业合同", value: "企业合同" },
                { label: "补充协议", value: "补充协议" },
              ]}
            />
          </div>
          <div>
            <label className="prototype-filter-label">签署时间</label>
            <DatePicker
              className="w-full"
              placeholder="年 / 月 / 日"
              value={signDate ? dayjs(signDate) : null}
              onChange={(value: Dayjs | null) =>
                setSignDate(value?.format("YYYY-MM-DD"))
              }
            />
          </div>
          <div>
            <label className="prototype-filter-label">销售人员</label>
            <Select
              allowClear
              placeholder="全部销售"
              value={ownerId}
              onChange={setOwnerId}
              options={ownerOptions}
            />
          </div>
        </div>
        <div className="mt-4 flex flex-wrap gap-3">
          <div className="min-w-[220px] flex-1 md:max-w-[280px]">
            <label className="prototype-filter-label">关联企业</label>
            <Select
              allowClear
              placeholder="全部企业"
              value={enterpriseId}
              onChange={setEnterpriseId}
              options={enterpriseOptions}
            />
          </div>
          <div className="flex items-end gap-3">
            <Button
              type="primary"
              icon={<i className="bi bi-search" />}
              onClick={() => {
                setPage(1);
                setQueryKey((previous) => previous + 1);
              }}
            >
              查询
            </Button>
            <Button
              onClick={() => {
                setKeyword("");
                setStatus(undefined);
                setContractType(undefined);
                setSignDate(undefined);
                setOwnerId(undefined);
                setEnterpriseId(undefined);
                setPage(1);
                setQueryKey((previous) => previous + 1);
              }}
            >
              重置
            </Button>
          </div>
        </div>
      </div>

      <div className="prototype-table-card">
        <DataTable<ContractItem>
          rowKey="id"
          className="prototype-ant-table crm-project-table"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1950 }}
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

      <ContractFormModal
        open={modalOpen}
        initialValues={editingItem}
        enterprises={enterprises}
        projects={projects}
        users={users}
        loading={submitting}
        onCancel={() => {
          setModalOpen(false);
          setEditingItem(null);
          setPrefillPayload(undefined);
        }}
        onSubmit={submitForm}
        initialPayload={prefillPayload}
      />
    </div>
  );
}

export default ContractListPage;
