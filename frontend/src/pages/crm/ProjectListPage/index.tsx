import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  DatePicker,
  Input,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import dayjs, { type Dayjs } from "dayjs";
import { Link, useSearchParams } from "react-router-dom";
import {
  createProject,
  fetchCrmMetaOptions,
  fetchEnterpriseOptions,
  fetchOpportunities,
  fetchProjects,
  updateProject,
  type OptionItem,
  type OpportunityItem,
  type ProjectFormPayload,
  type ProjectItem,
} from "@/api/crm";
import PermissionControl from "@/components/auth/PermissionControl";
import MetricCard from "@/components/crm/MetricCard";
import StageTag from "@/components/crm/StageTag";
import {
  DEFAULT_PROJECT_STAGE_SUMMARY,
  formatCurrency,
  formatDateTime,
  getProjectStageTone,
} from "@/components/crm/crmShared";
import PageHeader from "@/components/PageHeader";
import UserProfilePopover from "@/components/UserProfilePopover";
import "@/styles/common.css";
import { submitOnEnter } from "@/utils/form";
import ProjectFormModal from "./ProjectFormModal";
import Select from "@/components/Select";

function exportProjectsToCsv(items: ProjectItem[]) {
  const headers = [
    "项目编号",
    "项目名称",
    "关联企业",
    "项目类型",
    "项目阶段",
    "服务类型",
    "预计金额",
    "合同总额",
    "负责人",
    "创建时间",
  ];
  const rows = items.map((item) => [
    item.projectCode || "",
    item.projectName,
    item.enterpriseName || "",
    item.projectType || "",
    item.projectStageLabel || item.projectStage || "",
    item.serviceTypes.join(" / "),
    item.estimatedAmount ?? "",
    item.actualAmount ?? "",
    item.ownerName || "",
    formatDateTime(item.createdAt),
  ]);
  const csvContent = [headers, ...rows]
    .map((row) =>
      row
        .map((cell) => `"${String(cell ?? "").replaceAll('"', '""')}"`)
        .join(",")
    )
    .join("\n");
  const blob = new Blob([`\uFEFF${csvContent}`], {
    type: "text/csv;charset=utf-8;",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `项目管理-${new Date().toISOString().slice(0, 10)}.csv`;
  link.click();
  URL.revokeObjectURL(url);
}

function ProjectListPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const enterpriseIdFromUrl = searchParams.get("enterpriseId");
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [items, setItems] = useState<ProjectItem[]>([]);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [enterprises, setEnterprises] = useState<OptionItem[]>([]);
  const [opportunities, setOpportunities] = useState<OptionItem[]>([]);
  const [wonOpportunityItems, setWonOpportunityItems] = useState<
    OpportunityItem[]
  >([]);
  const [stats, setStats] = useState({
    total: 0,
    deliveryCount: 0,
    closureCount: 0,
    estimatedAmount: 0,
  });
  const [stageSummary, setStageSummary] = useState<
    Array<{ stageCode: string; label: string; count: number }>
  >(DEFAULT_PROJECT_STAGE_SUMMARY);
  const [projectTypeOptions, setProjectTypeOptions] = useState<string[]>([]);
  const [activeStage, setActiveStage] = useState("all");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [keyword, setKeyword] = useState("");
  const [enterpriseId, setEnterpriseId] = useState<number | undefined>(
    enterpriseIdFromUrl ? Number(enterpriseIdFromUrl) : undefined
  );
  const [ownerId, setOwnerId] = useState<number>();
  const [projectType, setProjectType] = useState<string>();
  const [createdDate, setCreatedDate] = useState<string>();
  const [queryKey, setQueryKey] = useState(0);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<ProjectItem | null>(null);
  const [prefillPayload, setPrefillPayload] =
    useState<Partial<ProjectFormPayload>>();

  const loadData = async () => {
    setLoading(true);
    try {
      const [meta, enterpriseOptions, opportunityResponse, response] =
        await Promise.all([
          fetchCrmMetaOptions(),
          fetchEnterpriseOptions(),
          fetchOpportunities({ stage: "won", page: 1, pageSize: 100 }),
          fetchProjects({
            keyword: keyword || undefined,
            enterpriseId,
            ownerId,
            projectType,
            createdDate,
            projectStage: activeStage === "all" ? undefined : activeStage,
            page,
            pageSize,
          }),
        ]);
      setUsers(meta.users);
      setEnterprises(enterpriseOptions);
      setOpportunities(
        opportunityResponse.items.map((item) => ({
          id: item.id,
          name: `${item.opportunityName} / ${
            item.enterpriseName || "未命名企业"
          }`,
        }))
      );
      setWonOpportunityItems(opportunityResponse.items);
      setItems(response.items);
      setStats(response.stats);
      setStageSummary(response.stageSummary);
      setTotal(response.total);
      setProjectTypeOptions((previous) => {
        const merged = new Set([
          ...previous,
          ...response.items.map((item) => item.projectType).filter(Boolean),
        ]);
        return Array.from(merged);
      });
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载项目列表失败"
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, activeStage, queryKey]);

  useEffect(() => {
    const opportunityId = searchParams.get("opportunityId");
    if (!opportunityId || wonOpportunityItems.length === 0) {
      return;
    }
    const opportunity = wonOpportunityItems.find(
      (item) => item.id === Number(opportunityId)
    );
    if (!opportunity) {
      return;
    }
    setPrefillPayload({
      projectName: `${opportunity.opportunityName}交付项目`,
      enterpriseId: opportunity.enterpriseId,
      ownerId: opportunity.ownerId,
      projectType: opportunity.opportunityType || "培训项目",
      estimatedAmount: opportunity.estimatedAmount,
      actualAmount: opportunity.quoteAmount || opportunity.estimatedAmount,
      serviceTypes: opportunity.certificateType
        ? [opportunity.certificateType]
        : [],
      estimatedPeople: opportunity.estimatedPeople,
      actualPeople: opportunity.estimatedPeople,
      progressPercentage: 0,
      teamMembers: [opportunity.ownerId],
      opportunityIds: [opportunity.id],
      milestones: [],
      deliverables: [],
      description: `由商机「${opportunity.opportunityName}」赢单后创建`,
    });
    setEditingItem(null);
    setModalOpen(true);
    setSearchParams({}, { replace: true });
  }, [searchParams, setSearchParams, wonOpportunityItems]);

  const columns: TableColumnsType<ProjectItem> = [
    {
      title: "项目编号",
      dataIndex: "projectCode",
      width: 112,
      render: (value?: string) => value || "-",
    },
    {
      title: "项目名称",
      dataIndex: "projectName",
      width: 260,
      render: (_, record) => (
        <Link
          className="prototype-link font-medium"
          to={`/crm/projects/${record.id}`}
        >
          {record.projectName}
        </Link>
      ),
    },
    {
      title: "关联企业",
      dataIndex: "enterpriseName",
      width: 160,
      render: (value?: string) => value || "-",
    },
    {
      title: "项目类型",
      dataIndex: "projectType",
      width: 120,
      render: (value?: string) => value || "-",
    },
    {
      title: "项目阶段",
      dataIndex: "projectStageLabel",
      width: 128,
      render: (_, record) => (
        <StageTag
          label={record.projectStageLabel || record.projectStage}
          tone={getProjectStageTone(record.projectStage)}
        />
      ),
    },
    {
      title: "服务类型",
      dataIndex: "serviceTypes",
      width: 280,
      render: (value: string[]) =>
        value?.length ? (
          <div className="flex flex-wrap gap-2">
            {value.map((item) => (
              <Tag key={item} className="crm-service-tag">
                {item}
              </Tag>
            ))}
          </div>
        ) : (
          "-"
        ),
    },
    {
      title: "预计金额",
      dataIndex: "estimatedAmount",
      width: 130,
      render: (value?: number) => (
        <span className="font-semibold text-slate-800">
          {formatCurrency(value)}
        </span>
      ),
    },
    {
      title: "合同总额",
      dataIndex: "actualAmount",
      width: 130,
      render: (value?: number) => (
        <span className="font-semibold text-slate-800">
          {formatCurrency(value)}
        </span>
      ),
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
      title: "创建时间",
      dataIndex: "createdAt",
      width: 128,
      render: (value?: string) => {
        const formatted = formatDateTime(value);
        return formatted === "-" ? "-" : formatted.slice(0, 10);
      },
    },
    {
      title: "操作",
      key: "actions",
      width: 140,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <Link to={`/crm/projects/${record.id}`}>
            <Button size="small" color="default" variant="filled">
              详情
            </Button>
          </Link>
          <PermissionControl permission="crm:project:update">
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

  const submitForm = async (payload: ProjectFormPayload) => {
    setSubmitting(true);
    try {
      if (editingItem) {
        await updateProject(editingItem.id, payload);
        messageApi.success("项目已更新");
      } else {
        await createProject(payload);
        messageApi.success("项目已创建");
      }
      setModalOpen(false);
      setEditingItem(null);
      setPrefillPayload(undefined);
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "项目保存失败");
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
  const projectTypeSelectOptions = useMemo(
    () => projectTypeOptions.map((item) => ({ label: item, value: item })),
    [projectTypeOptions]
  );
  const followUpCount = useMemo(() => {
    const countMap = new Map(
      stageSummary.map((item) => [item.stageCode, item.count])
    );
    return (
      (countMap.get("project_init") || 0) + (countMap.get("preparation") || 0)
    );
  }, [stageSummary]);

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="项目管理"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              icon={<i className="bi bi-download" />}
              onClick={() => {
                if (!items.length) {
                  messageApi.warning("当前列表没有可导出的项目");
                  return;
                }
                exportProjectsToCsv(items);
                messageApi.success("项目列表已导出");
              }}
            >
              导出
            </Button>
            <PermissionControl permission="crm:project:create">
              <Button
                type="primary"
                icon={<i className="bi bi-plus-lg" />}
                onClick={() => {
                  setEditingItem(null);
                  setPrefillPayload(undefined);
                  setModalOpen(true);
                }}
              >
                新建项目
              </Button>
            </PermissionControl>
          </div>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          value={`${stats.total}`}
          label="全部项目"
          className="rounded-xl border-slate-200 px-5 py-4 shadow-[0_1px_3px_rgba(0,0,0,0.05)]"
          valueClassName="text-[18px] font-bold"
          labelClassName="mt-1 text-[13px] text-slate-500"
        />
        <MetricCard
          value={`${stats.deliveryCount}`}
          label="交付中"
          className="rounded-xl border-slate-200 px-5 py-4 shadow-[0_1px_3px_rgba(0,0,0,0.05)]"
          valueClassName="text-[18px] font-bold"
          labelClassName="mt-1 text-[13px] text-slate-500"
        />
        <MetricCard
          value={`${stats.closureCount}`}
          label="已完结"
          className="rounded-xl border-slate-200 px-5 py-4 shadow-[0_1px_3px_rgba(0,0,0,0.05)]"
          valueClassName="text-[18px] font-bold"
          labelClassName="mt-1 text-[13px] text-slate-500"
        />
        <MetricCard
          value={`${followUpCount}`}
          label="商机跟进"
          className="rounded-xl border-slate-200 px-5 py-4 shadow-[0_1px_3px_rgba(0,0,0,0.05)]"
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
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-6">
          <div className="xl:col-span-1">
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="项目名称/企业"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
          </div>
          <div className="xl:col-span-1">
            <label className="prototype-filter-label">项目类型</label>
            <Select
              allowClear
              options={projectTypeSelectOptions}
              placeholder="全部"
              value={projectType}
              onChange={setProjectType}
            />
          </div>
          <div className="xl:col-span-1">
            <label className="prototype-filter-label">负责人</label>
            <Select
              allowClear
              options={ownerOptions}
              placeholder="全部"
              value={ownerId}
              onChange={setOwnerId}
            />
          </div>
          <div className="xl:col-span-1">
            <label className="prototype-filter-label">关联企业</label>
            <Select
              allowClear
              options={enterpriseOptions}
              placeholder="全部"
              value={enterpriseId}
              onChange={setEnterpriseId}
            />
          </div>
          <div className="xl:col-span-1">
            <label className="prototype-filter-label">创建时间</label>
            <DatePicker
              className="w-full"
              placeholder="年 / 月 / 日"
              value={createdDate ? dayjs(createdDate) : null}
              onChange={(value: Dayjs | null) =>
                setCreatedDate(value?.format("YYYY-MM-DD"))
              }
            />
          </div>
          <div className="xl:col-span-1 flex items-end gap-3">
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
                setProjectType(undefined);
                setCreatedDate(undefined);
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
        <DataTable<ProjectItem>
          rowKey="id"
          className="prototype-ant-table crm-project-table"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1680 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>

      <ProjectFormModal
        open={modalOpen}
        initialValues={editingItem}
        enterprises={enterprises}
        opportunities={opportunities}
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

export default ProjectListPage;
