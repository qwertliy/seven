import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Avatar,
  Button,
  Card,
  Empty,
  List,
  Progress,
  Space,
  message,
  type TableColumnsType,
} from "antd";
import { Link, useParams } from "react-router-dom";
import {
  changeProjectStage,
  createProjectFollowRecord,
  fetchCrmMetaOptions,
  fetchEnterpriseOptions,
  fetchOpportunities,
  fetchProjectDetail,
  updateProject,
  type FollowRecordItem,
  type OpportunityItem,
  type OptionItem,
  type ProjectDetailResponse,
  type ProjectFormPayload,
  type StageOption,
} from "@/api/crm";
import PermissionControl from "@/components/auth/PermissionControl";
import FollowRecordModal from "@/components/crm/FollowRecordModal";
import MetricCard from "@/components/crm/MetricCard";
import StageChangeModal from "@/components/crm/StageChangeModal";
import StageTag from "@/components/crm/StageTag";
import {
  formatCurrency,
  formatDateTime,
  getCrmStageLabel,
  getNameAvatarText,
  getProjectStageTone,
} from "@/components/crm/crmShared";
import PageHeader from "@/components/PageHeader";
import "@/styles/common.css";
import ProjectFormModal from "../ProjectListPage/ProjectFormModal";

const stageDotClassMap: Record<string, string> = {
  all: "bg-slate-500",
  project_init: "bg-slate-500",
  preparation: "bg-blue-500",
  delivery_execution: "bg-amber-500",
  stage_acceptance: "bg-violet-500",
  project_closure: "bg-emerald-500",
  terminated: "bg-rose-500",
};

/**
 * Return compact service type summary text.
 */
function buildServiceTypeSummary(items: string[]) {
  return items.length ? items.join(" / ") : "未设置服务类型";
}

const clickableStageCodes = new Set([
  "project_init",
  "preparation",
  "delivery_execution",
  "stage_acceptance",
  "project_closure",
]);

/**
 * Build localized stage transition description.
 */
function buildStageTransitionText(
  fromStage: string,
  toStage: string
) {
  return `阶段由 ${getCrmStageLabel(fromStage, "project")} 变更为 ${getCrmStageLabel(
    toStage,
    "project"
  )}`;
}

/**
 * Return compact business label for one follow record.
 */
function getFollowRecordBizLabel(bizType: string) {
  return bizType === "project" ? "项目跟进" : "商机跟进";
}

/**
 * Normalize old stage-change copy to localized labels on the page.
 */
function formatFollowRecordContent(item: FollowRecordItem) {
  if (
    item.recordType === "stage_change" &&
    item.fromStage &&
    item.toStage &&
    item.content.includes(item.fromStage) &&
    item.content.includes(item.toStage)
  ) {
    return `阶段由 ${getCrmStageLabel(
      item.fromStage,
      "project"
    )} 变更为 ${getCrmStageLabel(item.toStage, "project")}`;
  }
  return item.content;
}

function ProjectDetailPage() {
  const { id } = useParams();
  const projectId = Number(id);
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [followSaving, setFollowSaving] = useState(false);
  const [stageSaving, setStageSaving] = useState(false);
  const [projectSaving, setProjectSaving] = useState(false);
  const [detail, setDetail] = useState<ProjectDetailResponse | null>(null);
  const [projectStages, setProjectStages] = useState<StageOption[]>([]);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [enterprises, setEnterprises] = useState<OptionItem[]>([]);
  const [opportunities, setOpportunities] = useState<OptionItem[]>([]);
  const [selectedStage, setSelectedStage] = useState<string>();
  const [followModalOpen, setFollowModalOpen] = useState(false);
  const [stageModalOpen, setStageModalOpen] = useState(false);
  const [projectEditOpen, setProjectEditOpen] = useState(false);

  const loadData = async () => {
    if (!projectId) {
      return;
    }
    setLoading(true);
    try {
      const [meta, enterpriseOptions, opportunityResponse, response] =
        await Promise.all([
          fetchCrmMetaOptions(),
          fetchEnterpriseOptions(),
          fetchOpportunities({ stage: "won", page: 1, pageSize: 100 }),
          fetchProjectDetail(projectId),
        ]);
      setProjectStages(meta.projectStages);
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
      setDetail(response);
      setSelectedStage(response.project.projectStage);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载项目详情失败"
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [projectId]);

  const followRecords = useMemo(() => {
    if (!detail) {
      return [];
    }
    if (!selectedStage || selectedStage === "all") {
      return detail.followRecords;
    }
    return detail.followRecords.filter(
      (item) => item.stageCode === selectedStage
    );
  }, [detail, selectedStage]);

  const followStageTabs = useMemo(() => {
    if (!detail) {
      return [];
    }
    const totalCount = detail.followSummary.reduce(
      (sum, item) => sum + item.count,
      0
    );
    return [
      { stageCode: "all", label: "全部", count: totalCount },
      ...detail.followSummary,
    ];
  }, [detail]);

  const opportunityColumns: TableColumnsType<OpportunityItem> = [
    {
      title: "来源商机",
      dataIndex: "opportunityName",
      render: (_, record) => (
        <Link className="prototype-link" to={`/crm/opportunities/${record.id}`}>
          {record.opportunityName}
        </Link>
      ),
    },
    {
      title: "阶段",
      dataIndex: "stageLabel",
      render: (_, record) => record.stageLabel || record.stage || "-",
    },
    {
      title: "预计金额",
      dataIndex: "estimatedAmount",
      render: (value?: number) => formatCurrency(value),
    },
  ];

  const submitFollowRecord = async (payload: {
    followWay?: string;
    content: string;
    nextAction?: string;
    nextFollowTime?: string;
  }) => {
    setFollowSaving(true);
    try {
      await createProjectFollowRecord(projectId, payload);
      messageApi.success("项目跟进已记录");
      setFollowModalOpen(false);
      void loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "跟进保存失败");
    } finally {
      setFollowSaving(false);
    }
  };

  const submitStageChange = async (payload: {
    toStage: string;
    changeReason?: string;
  }) => {
    setStageSaving(true);
    try {
      await changeProjectStage(projectId, payload);
      messageApi.success("项目阶段已更新");
      setStageModalOpen(false);
      void loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "阶段推进失败");
    } finally {
      setStageSaving(false);
    }
  };

  const handleStageCardClick = (toStage: string) => {
    if (toStage === project.projectStage) {
      return;
    }
    void submitStageChange({
      toStage,
      changeReason: buildStageTransitionText(project.projectStage, toStage),
    });
  };

  const submitProject = async (payload: ProjectFormPayload) => {
    if (!detail) {
      return;
    }
    setProjectSaving(true);
    try {
      await updateProject(detail.project.id, payload);
      messageApi.success("项目信息已更新");
      setProjectEditOpen(false);
      void loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "项目更新失败");
    } finally {
      setProjectSaving(false);
    }
  };

  if (!detail) {
    return (
      <div className="prototype-page-shell">
        {contextHolder}
        <Card loading={loading} />
      </div>
    );
  }

  const { project, enterprise, relatedOpportunities } = detail;

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="项目详情"
        actions={
          <Space>
            <Link to="/crm/projects">
              <Button>返回列表</Button>
            </Link>
            <PermissionControl permission="crm:project:update">
              <Button onClick={() => setProjectEditOpen(true)}>编辑项目</Button>
            </PermissionControl>
            <PermissionControl permission="crm:project:change-stage">
              <Button type="primary" onClick={() => setStageModalOpen(true)}>
                推进阶段
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      <div className="mb-4 rounded-[8px] bg-[linear-gradient(135deg,#0f172a_0%,#1d4ed8_55%,#0f766e_100%)] p-6 text-white shadow-sm">
        <div className="text-sm text-cyan-100">项目主档</div>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <h2 className="text-[28px] font-semibold">{project.projectName}</h2>
          <StageTag
            label={project.projectStageLabel || project.projectStage}
            tone={getProjectStageTone(project.projectStage)}
          />
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <span className="inline-flex rounded-full bg-white/20 px-3 py-1 text-xs">
            {enterprise.enterpriseName}
          </span>
          <span className="inline-flex rounded-full bg-white/20 px-3 py-1 text-xs">
            {project.projectType || "未设置类型"}
          </span>
          <span className="inline-flex rounded-full bg-white/20 px-3 py-1 text-xs">
            {buildServiceTypeSummary(project.serviceTypes)}
          </span>
        </div>
        <div className="mt-4 flex flex-wrap gap-8 text-sm text-slate-100">
          <span>项目编号：{project.projectCode || "-"}</span>
          <span>负责人：{project.ownerName || "-"}</span>
          <span>预计金额：{formatCurrency(project.estimatedAmount)}</span>
          <span>实际金额：{formatCurrency(project.actualAmount)}</span>
        </div>
      </div>

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          value={formatCurrency(project.estimatedAmount)}
          label="预计金额"
        />
        <MetricCard
          value={formatCurrency(project.actualAmount)}
          label="实际金额"
          accent="text-blue-600"
        />
        <MetricCard
          value={`${project.progressPercentage}%`}
          label="项目进度"
          accent="text-amber-600"
        />
        <MetricCard
          value={`${relatedOpportunities.length}`}
          label="来源商机"
          accent="text-emerald-600"
        />
      </div>

      <div className="mb-4">
        <div className="rounded-[12px] border border-slate-200 bg-white p-4">
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <span className="text-xs text-slate-400">当前阶段</span>
            <span className="text-lg font-semibold text-slate-900">
              {project.projectStageLabel || project.projectStage}
            </span>
            <StageTag
              label={project.projectStageLabel || project.projectStage}
              tone={getProjectStageTone(project.projectStage)}
            />
          </div>
          <div className="flex flex-wrap gap-3 md:flex-nowrap">
            {projectStages.map((item, index) => {
              const currentIndex = projectStages.findIndex(
                (stageItem) => stageItem.code === project.projectStage
              );
              const isDone = currentIndex > index;
              const isCurrent = item.code === project.projectStage;
              const isClickable = clickableStageCodes.has(item.code);
              const statusLabel = isCurrent
                ? "当前阶段"
                : isDone
                ? "已完成"
                : "待推进";
              return (
                <div
                  key={item.code}
                  role={isClickable ? "button" : undefined}
                  tabIndex={isClickable ? 0 : undefined}
                  onClick={
                    isClickable
                      ? () => handleStageCardClick(item.code)
                      : undefined
                  }
                  onKeyDown={
                    isClickable
                      ? (event) => {
                          if (event.key === "Enter" || event.key === " ") {
                            event.preventDefault();
                            handleStageCardClick(item.code);
                          }
                        }
                      : undefined
                  }
                  className={`min-w-[calc(50%-6px)] flex-1 rounded-[12px] border px-4 py-3 md:min-w-0 ${
                    isClickable
                      ? "cursor-pointer transition-colors hover:border-blue-300 hover:bg-blue-50/60"
                      : ""
                  } ${
                    isCurrent
                      ? "border-blue-200 bg-blue-50 shadow-[0_4px_12px_rgba(74,144,226,0.12)]"
                      : isDone
                      ? "border-emerald-100 bg-emerald-50/70"
                      : "border-slate-200 bg-white"
                  }`}
                >
                  <div className="flex items-center justify-between gap-3">
                    <span
                      className={`inline-flex h-7 w-7 items-center justify-center rounded-full text-xs font-semibold ${
                        isCurrent
                          ? "bg-blue-600 text-white"
                          : isDone
                          ? "bg-emerald-500 text-white"
                          : "bg-slate-100 text-slate-500"
                      }`}
                    >
                      {index + 1}
                    </span>
                    <span
                      className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] ${
                        isCurrent
                          ? "bg-blue-100 text-blue-700"
                          : isDone
                          ? "bg-emerald-100 text-emerald-700"
                          : "bg-slate-100 text-slate-500"
                      }`}
                    >
                      {statusLabel}
                    </span>
                  </div>
                  <div className="mt-3 truncate text-sm font-semibold text-slate-900 md:text-[13px]">
                    {item.label}
                  </div>
                  <div className="mt-1 text-xs leading-5 text-slate-500">
                    {isCurrent
                      ? "当前正在推进的阶段"
                      : isDone
                      ? "该阶段已完成"
                      : isClickable
                      ? "点击可直接推进到该阶段"
                      : "后续可推进到该阶段"}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1.2fr_0.8fr]">
        <div className="space-y-4">
          <Card
            title="阶段跟进"
            extra={
              <PermissionControl permission="crm:follow:create">
                <Button type="primary" onClick={() => setFollowModalOpen(true)}>
                  新增跟进
                </Button>
              </PermissionControl>
            }
            className="rounded-[8px]"
          >
            <div className="crm-project-stage-tabs mb-4">
              {followStageTabs.map((item) => (
                <button
                  key={item.stageCode}
                  type="button"
                  className={`crm-project-stage-tab ${
                    selectedStage === item.stageCode ? "active" : ""
                  }`}
                  onClick={() => setSelectedStage(item.stageCode)}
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
            {followRecords.length === 0 ? (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="当前阶段暂无跟进"
              />
            ) : (
              <List
                dataSource={followRecords}
                renderItem={(item: FollowRecordItem) => (
                  <List.Item className="!items-start !px-0 !py-3">
                    <div className="flex w-full gap-3 rounded-[10px] border border-slate-100 bg-slate-50/80 px-3 py-3">
                      <Avatar
                        size={36}
                        src={item.creatorAvatar}
                        className="shrink-0 bg-slate-900 text-[13px] font-semibold text-white"
                      >
                        {getNameAvatarText(item.creatorName)}
                      </Avatar>
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex min-w-0 flex-wrap items-center gap-2">
                            <span className="text-sm font-semibold text-slate-900">
                              {item.creatorName || "系统"}
                            </span>
                            <span className="rounded-full bg-white px-2 py-0.5 text-[11px] text-slate-500 ring-1 ring-slate-200">
                              {getFollowRecordBizLabel(item.bizType)}
                            </span>
                            {item.stageCode ? (
                              <span className="rounded-full bg-blue-50 px-2 py-0.5 text-[11px] text-blue-600 ring-1 ring-blue-100">
                                {getCrmStageLabel(item.stageCode, "project")}
                              </span>
                            ) : null}
                          </div>
                          <span className="text-[11px] text-slate-400">
                            {formatDateTime(item.createdAt)}
                          </span>
                        </div>
                        <div className="mt-1.5 text-[13px] leading-6 text-slate-700">
                          {formatFollowRecordContent(item)}
                        </div>
                        {item.nextAction ? (
                          <div className="mt-2 rounded-[8px] bg-white px-2.5 py-2 text-xs text-slate-500 ring-1 ring-slate-200">
                            下一步：{item.nextAction}
                          </div>
                        ) : null}
                      </div>
                    </div>
                  </List.Item>
                )}
              />
            )}
          </Card>

          <Card
            title="来源商机"
            extra={<Link to="/crm/opportunities">前往商机列表</Link>}
            className="rounded-[8px]"
          >
            <DataTable<OpportunityItem>
              rowKey="id"
              columns={opportunityColumns}
              dataSource={relatedOpportunities}
              pagination={false}
              locale={{ emptyText: "暂无来源商机" }}
            />
          </Card>
        </div>

        <div className="space-y-4">
          <Card title="项目概览" className="rounded-[8px]">
            <div className="space-y-3">
              <div className="rounded-[10px] bg-slate-50 px-3 py-3">
                <div className="mb-2 flex items-center justify-between text-sm">
                  <span className="font-medium text-slate-900">执行进度</span>
                  <span className="text-slate-500">
                    {project.progressPercentage}%
                  </span>
                </div>
                <Progress
                  percent={project.progressPercentage}
                  strokeColor="#2563eb"
                  showInfo={false}
                />
              </div>
              <div className="grid grid-cols-1 gap-2 text-sm text-slate-600 sm:grid-cols-2">
                <div className="rounded-[10px] bg-slate-50 px-3 py-2.5">
                  服务类型：{buildServiceTypeSummary(project.serviceTypes)}
                </div>
                <div className="rounded-[10px] bg-slate-50 px-3 py-2.5">
                  预计周期：{project.estimatedPeriod || "-"}
                </div>
                <div className="rounded-[10px] bg-slate-50 px-3 py-2.5">
                  开始日期：{project.startDate || "-"}
                </div>
                <div className="rounded-[10px] bg-slate-50 px-3 py-2.5">
                  计划结束：{project.plannedEndDate || "-"}
                </div>
                <div className="rounded-[10px] bg-slate-50 px-3 py-2.5">
                  实际结束：{project.actualEndDate || "-"}
                </div>
                <div className="rounded-[10px] bg-slate-50 px-3 py-2.5">
                  团队人数：{project.teamMembers.length}
                </div>
              </div>
              <div className="rounded-[10px] bg-slate-50 px-3 py-3 text-sm text-slate-600">
                项目描述：{project.description || "-"}
              </div>
            </div>
          </Card>

          <Card title="交付与结项" className="rounded-[8px]">
            <div className="space-y-2.5 text-sm text-slate-600">
              <div className="rounded-[10px] bg-slate-50 px-3 py-2.5">
                预算：{formatCurrency(project.budget)}
              </div>
              <div className="rounded-[10px] bg-slate-50 px-3 py-2.5">
                实际成本：{formatCurrency(project.actualCost)}
              </div>
              <div className="rounded-[10px] bg-slate-50 px-3 py-2.5">
                利润：{formatCurrency(project.profit)}
              </div>
              <div className="rounded-[10px] bg-slate-50 px-3 py-2.5">
                利润率：{project.profitRate ? `${project.profitRate}%` : "-"}
              </div>
              <div className="rounded-[10px] bg-slate-50 px-3 py-3">
                结项总结：{project.closureSummary || "-"}
              </div>
            </div>
          </Card>
        </div>
      </div>

      <FollowRecordModal
        open={followModalOpen}
        loading={followSaving}
        onCancel={() => setFollowModalOpen(false)}
        onSubmit={submitFollowRecord}
      />

      <StageChangeModal
        open={stageModalOpen}
        currentStage={project.projectStageLabel || project.projectStage}
        stages={projectStages}
        loading={stageSaving}
        onCancel={() => setStageModalOpen(false)}
        onSubmit={submitStageChange}
      />

      <ProjectFormModal
        open={projectEditOpen}
        initialValues={project}
        enterprises={enterprises}
        opportunities={opportunities}
        users={users}
        loading={projectSaving}
        onCancel={() => setProjectEditOpen(false)}
        onSubmit={submitProject}
      />
    </div>
  );
}

export default ProjectDetailPage;
