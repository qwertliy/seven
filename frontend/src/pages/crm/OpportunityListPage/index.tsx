import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import { Button, Input, message, type TableColumnsType } from "antd";
import { Link, useSearchParams } from "react-router-dom";
import {
  createOpportunity,
  fetchCrmMetaOptions,
  fetchEnterpriseOptions,
  fetchOpportunities,
  updateOpportunity,
  type OpportunityFormPayload,
  type OpportunityItem,
  type OptionItem,
} from "@/api/crm";
import PermissionControl from "@/components/auth/PermissionControl";
import MetricCard from "@/components/crm/MetricCard";
import StageTag from "@/components/crm/StageTag";
import {
  DEFAULT_OPPORTUNITY_STAGE_SUMMARY,
  formatCurrency,
  formatDateTime,
  getOpportunityStageTone,
} from "@/components/crm/crmShared";
import PageHeader from "@/components/PageHeader";
import UserProfilePopover from "@/components/UserProfilePopover";
import "@/styles/common.css";
import { submitOnEnter } from "@/utils/form";
import OpportunityFormModal from "./OpportunityFormModal";
import Select from "@/components/Select";

const stageDotClassMap: Record<string, string> = {
  all: "bg-slate-500",
  initial_contact: "bg-slate-500",
  requirement_analysis: "bg-blue-500",
  proposal_quote: "bg-amber-500",
  bidding: "bg-amber-500",
  commercial_negotiation: "bg-violet-500",
  won: "bg-emerald-500",
  lost: "bg-rose-500",
};

const amountRangeOptions = [
  { label: "全部金额", value: "all" },
  { label: "10万以下", value: "lt100k" },
  { label: "10-50万", value: "100k-500k" },
  { label: "50万以上", value: "gt500k" },
];

function matchAmountRange(
  value: number | undefined,
  range: string | undefined
) {
  if (!range || range === "all") {
    return true;
  }
  if (value === undefined || value === null) {
    return false;
  }
  if (range === "lt100k") {
    return value < 100000;
  }
  if (range === "100k-500k") {
    return value >= 100000 && value <= 500000;
  }
  if (range === "gt500k") {
    return value > 500000;
  }
  return true;
}

function buildOpportunityContractPath(record: OpportunityItem) {
  const params = new URLSearchParams({
    opportunityId: String(record.id),
    enterpriseId: String(record.enterpriseId),
    ownerId: String(record.ownerId),
    name: record.opportunityName,
  });
  const amount = record.quoteAmount || record.estimatedAmount;
  if (amount !== undefined && amount !== null) {
    params.set("amount", String(amount));
  }
  return `/crm/contracts?${params.toString()}`;
}

function OpportunityListPage() {
  const [searchParams] = useSearchParams();
  const enterpriseIdFromUrl = searchParams.get("enterpriseId");
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [items, setItems] = useState<OpportunityItem[]>([]);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [enterprises, setEnterprises] = useState<OptionItem[]>([]);
  const [stats, setStats] = useState({
    total: 0,
    pipelineAmount: 0,
    openCount: 0,
    wonRate: 0,
  });
  const [stageSummary, setStageSummary] = useState<
    Array<{ stageCode: string; label: string; count: number }>
  >(DEFAULT_OPPORTUNITY_STAGE_SUMMARY);
  const [opportunityTypeOptions, setOpportunityTypeOptions] = useState<
    string[]
  >([]);
  const [activeStage, setActiveStage] = useState("all");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [keyword, setKeyword] = useState("");
  const [ownerId, setOwnerId] = useState<number>();
  const [enterpriseId, setEnterpriseId] = useState<number | undefined>(
    enterpriseIdFromUrl ? Number(enterpriseIdFromUrl) : undefined
  );
  const [needBidding, setNeedBidding] = useState<boolean>();
  const [opportunityType, setOpportunityType] = useState<string>();
  const [amountRange, setAmountRange] = useState<string>("all");
  const [queryKey, setQueryKey] = useState(0);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<OpportunityItem | null>(null);

  const loadData = async () => {
    setLoading(true);
    try {
      const [meta, enterpriseOptions, response] = await Promise.all([
        fetchCrmMetaOptions(),
        fetchEnterpriseOptions(),
        fetchOpportunities({
          keyword: keyword || undefined,
          ownerId,
          enterpriseId,
          opportunityType,
          needBidding,
          stage: activeStage === "all" ? undefined : activeStage,
          page,
          pageSize,
        }),
      ]);
      const filteredItems = response.items.filter((item) =>
        matchAmountRange(item.estimatedAmount, amountRange)
      );
      setUsers(meta.users);
      setEnterprises(enterpriseOptions);
      setItems(filteredItems);
      setStats(response.stats);
      setStageSummary(response.stageSummary);
      setTotal(amountRange === "all" ? response.total : filteredItems.length);
      setOpportunityTypeOptions((previous) => {
        const merged = new Set([
          ...previous,
          ...response.items.map((item) => item.opportunityType).filter(Boolean),
        ]);
        return Array.from(merged);
      });
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载商机列表失败"
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, activeStage, queryKey]);

  const columns: TableColumnsType<OpportunityItem> = [
    {
      title: "商机名称",
      dataIndex: "opportunityName",
      width: 220,
      fixed: "left",
      render: (_, record) => (
        <Link
          className="prototype-link font-medium"
          to={`/crm/opportunities/${record.id}`}
        >
          {record.opportunityName}
        </Link>
      ),
    },
    {
      title: "关联企业",
      dataIndex: "enterpriseName",
      width: 180,
      render: (value?: string) => value || "-",
    },
    {
      title: "商机类型",
      dataIndex: "opportunityType",
      width: 120,
      render: (value?: string) => value || "-",
    },
    {
      title: "预计金额",
      dataIndex: "estimatedAmount",
      width: 140,
      render: (value?: number) => (
        <span className="font-semibold text-emerald-600">
          {formatCurrency(value)}
        </span>
      ),
    },
    {
      title: "当前阶段",
      dataIndex: "stageLabel",
      width: 140,
      render: (_, record) => (
        <span className="inline-flex items-center gap-1.5">
          <span
            className={`h-2 w-2 rounded-full ${
              stageDotClassMap[record.stage] || "bg-blue-500"
            }`}
          />
          <StageTag
            label={record.stageLabel || record.stage}
            tone={getOpportunityStageTone(record.stage)}
          />
        </span>
      ),
    },
    {
      title: "预计成交日期",
      dataIndex: "expectedCloseDate",
      width: 140,
      render: (value?: string) => value || "-",
    },
    {
      title: "负责人",
      dataIndex: "ownerName",
      width: 150,
      render: (_, record) => (
        <UserProfilePopover userId={record.ownerId} name={record.ownerName} />
      ),
    },
    {
      title: "最近跟进",
      dataIndex: "lastFollowTime",
      width: 140,
      render: (value?: string) => {
        const formatted = formatDateTime(value);
        return formatted === "-" ? "-" : formatted.slice(0, 10);
      },
    },
    {
      title: "操作",
      key: "actions",
      width: 250,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <Link to={`/crm/opportunities/${record.id}`}>
            <Button size="small" color="default" variant="filled">
              详情
            </Button>
          </Link>
          {record.stage === "won" ? (
            record.contractId ? (
              <Link to={`/crm/contracts/${record.contractId}`}>
                <Button size="small" color="default" variant="filled">
                  查看合同
                </Button>
              </Link>
            ) : (
              <PermissionControl permission="crm:contract:create">
                <Link to={buildOpportunityContractPath(record)}>
                  <Button size="small" color="default" variant="filled">
                    签合同
                  </Button>
                </Link>
              </PermissionControl>
            )
          ) : null}
          <PermissionControl permission="crm:opportunity:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => {
                setEditingItem(record);
                setModalOpen(true);
              }}
            >
              编辑
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  const submitForm = async (payload: OpportunityFormPayload) => {
    setSubmitting(true);
    try {
      if (editingItem) {
        await updateOpportunity(editingItem.id, payload);
        messageApi.success("商机已更新");
      } else {
        await createOpportunity(payload);
        messageApi.success("商机已创建");
      }
      setModalOpen(false);
      setEditingItem(null);
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "商机保存失败");
    } finally {
      setSubmitting(false);
    }
  };

  const ownerOptions = useMemo(
    () => users.map((item) => ({ label: item.name, value: item.id })),
    [users]
  );
  const enterpriseOptions = useMemo(
    () => enterprises.map((item) => ({ label: item.name, value: item.id })),
    [enterprises]
  );
  const opportunityTypeSelectOptions = useMemo(
    () => opportunityTypeOptions.map((item) => ({ label: item, value: item })),
    [opportunityTypeOptions]
  );
  const averageCycleDays = useMemo(() => {
    const wonItems = items.filter(
      (item) => item.stage === "won" && item.createdAt && item.winAt
    );
    if (!wonItems.length) {
      return "-";
    }
    const validDays = wonItems.reduce<number[]>((acc, item) => {
      const start = new Date(item.createdAt as string).getTime();
      const end = new Date(item.winAt as string).getTime();
      if (Number.isNaN(start) || Number.isNaN(end) || end < start) {
        return acc;
      }
      acc.push(Math.round((end - start) / (1000 * 60 * 60 * 24)));
      return acc;
    }, []);
    if (!validDays.length) {
      return "-";
    }
    const totalDays = validDays.reduce((sum, value) => sum + value, 0);
    return `${Math.round(totalDays / validDays.length)}天`;
  }, [items]);

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="商机管理"
        actions={
          <PermissionControl permission="crm:opportunity:create">
            <Button
              type="primary"
              icon={<i className="bi bi-plus-lg" />}
              onClick={() => {
                setEditingItem(null);
                setModalOpen(true);
              }}
            >
              新增商机
            </Button>
          </PermissionControl>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          value={`${stats.total}`}
          label="商机总数"
          valueClassName="text-[18px] font-bold"
          labelClassName="mt-1 text-[13px] text-slate-500"
        />
        <MetricCard
          value={formatCurrency(stats.pipelineAmount)}
          label="预计成交金额"
          valueClassName="text-[18px] font-bold"
          labelClassName="mt-1 text-[13px] text-slate-500"
        />
        <MetricCard
          value={`${stats.wonRate}%`}
          label="商机转化率"
          valueClassName="text-[18px] font-bold"
          labelClassName="mt-1 text-[13px] text-slate-500"
        />
        <MetricCard
          value={averageCycleDays}
          label="平均成交周期"
          valueClassName="text-[18px] font-bold"
          labelClassName="mt-1 text-[13px] text-slate-500"
        />
      </div>

      <div className="crm-project-stage-tabs">
        {stageSummary.map((item) => (
          <button
            key={item.stageCode}
            type="button"
            className={`crm-project-stage-tab ${
              activeStage === item.stageCode ? "active" : ""
            }`}
            onClick={() => {
              setActiveStage(item.stageCode);
              setPage(1);
            }}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                stageDotClassMap[item.stageCode] || "bg-blue-500"
              }`}
            />
            <span>{item.label}</span>
            <span className="crm-project-stage-count">{item.count}</span>
          </button>
        ))}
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
              placeholder="商机名称/企业名称"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
          </div>
          <div>
            <label className="prototype-filter-label">商机类型</label>
            <Select
              allowClear
              options={opportunityTypeSelectOptions}
              placeholder="全部类型"
              value={opportunityType}
              onChange={setOpportunityType}
            />
          </div>
          <div>
            <label className="prototype-filter-label">预计金额</label>
            <Select
              searchMode="off"
              options={amountRangeOptions}
              placeholder="全部金额"
              value={amountRange}
              onChange={setAmountRange}
            />
          </div>
          <div>
            <label className="prototype-filter-label">归属销售</label>
            <Select
              allowClear
              options={ownerOptions}
              placeholder="全部销售"
              value={ownerId}
              onChange={setOwnerId}
            />
          </div>
          <div>
            <label className="prototype-filter-label">招投标</label>
            <Select
              searchMode="off"
              allowClear
              options={[
                { label: "需要", value: true },
                { label: "不需要", value: false },
              ]}
              placeholder="全部"
              value={needBidding}
              onChange={setNeedBidding}
            />
          </div>
        </div>
        <div className="mt-4 flex flex-wrap gap-3">
          <div className="min-w-[220px] flex-1 md:max-w-[280px]">
            <label className="prototype-filter-label">关联企业</label>
            <Select
              allowClear
              options={enterpriseOptions}
              placeholder="全部企业"
              value={enterpriseId}
              onChange={setEnterpriseId}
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
                setEnterpriseId(undefined);
                setOwnerId(undefined);
                setNeedBidding(undefined);
                setOpportunityType(undefined);
                setAmountRange("all");
                setActiveStage("all");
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
        <DataTable<OpportunityItem>
          rowKey="id"
          className="prototype-ant-table crm-project-table"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1460 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>

      <OpportunityFormModal
        open={modalOpen}
        initialValues={editingItem}
        enterprises={enterprises}
        users={users}
        loading={submitting}
        onCancel={() => {
          setModalOpen(false);
          setEditingItem(null);
        }}
        onSubmit={submitForm}
      />
    </div>
  );
}

export default OpportunityListPage;
