import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Avatar,
  Button,
  Card,
  Empty,
  List,
  Space,
  message,
  type TableColumnsType,
} from "antd";
import { Link, useParams } from "react-router-dom";
import {
  changeOpportunityStage,
  createEnterpriseContact,
  createOpportunityBidding,
  createOpportunityContact,
  createOpportunityIntelligenceRecord,
  createOpportunityFollowRecord,
  fetchContactOptions,
  fetchCrmMetaOptions,
  fetchEnterpriseOptions,
  fetchOpportunityIntelligenceRecords,
  fetchOpportunityDetail,
  updateOpportunity,
  updateOpportunityBidding,
  updateOpportunityContact,
  updateOpportunityIntelligenceRecord,
  type EnterpriseContactFormPayload,
  type EnterpriseContactItem,
  type FollowRecordItem,
  type OpportunityFormPayload,
  type OpportunityBiddingFormPayload,
  type OpportunityBiddingItem,
  type OpportunityContactFormPayload,
  type OpportunityContactItem,
  type OpportunityIntelligenceRecordFormPayload,
  type OpportunityIntelligenceRecordItem,
  type OpportunityDetailResponse,
  type OptionItem,
  type ProjectItem,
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
  getOpportunityStageTone,
} from "@/components/crm/crmShared";
import PageHeader from "@/components/PageHeader";
import "@/styles/common.css";
import OpportunityFormModal from "../OpportunityListPage/OpportunityFormModal";
import ContactFormModal from "../EnterpriseDetailPage/ContactFormModal";
import BiddingFormModal from "./BiddingFormModal";
import OpportunityContactModal from "./OpportunityContactModal";
import OpportunityIntelligenceModal from "./OpportunityIntelligenceModal";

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

const opportunityFinalStageCodes = ["won", "lost"];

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
      "opportunity"
    )} 变更为 ${getCrmStageLabel(item.toStage, "opportunity")}`;
  }
  return item.content;
}

/**
 * Filter opportunity stages by bidding visibility.
 */
function filterOpportunityStages(stages: StageOption[], needBidding: boolean) {
  return stages.filter((item) => needBidding || item.code !== "bidding");
}

/**
 * Collapse won/lost into one completion step for detail-stage navigation.
 */
function buildOpportunityFlowStages(stages: StageOption[], needBidding: boolean) {
  const visibleStages = filterOpportunityStages(stages, needBidding);
  return visibleStages.reduce<StageOption[]>((acc, item) => {
    if (opportunityFinalStageCodes.includes(item.code)) {
      if (!acc.some((stage) => stage.code === "completion")) {
        acc.push({ code: "completion", label: "完成" });
      }
      return acc;
    }
    acc.push(item);
    return acc;
  }, []);
}

/**
 * Convert actual won/lost stages to the shared completion step code.
 */
function getOpportunityFlowStageCode(stageCode: string) {
  return opportunityFinalStageCodes.includes(stageCode)
    ? "completion"
    : stageCode;
}

/**
 * Return whether a clicked stage should open the advance modal.
 */
function canOpenOpportunityStageChange(
  currentStage: string,
  targetStage: string
) {
  if (opportunityFinalStageCodes.includes(currentStage)) {
    return false;
  }
  return currentStage !== targetStage;
}

function buildOpportunityContractPath(opportunity: OpportunityDetailResponse["opportunity"]) {
  const params = new URLSearchParams({
    opportunityId: String(opportunity.id),
    enterpriseId: String(opportunity.enterpriseId),
    ownerId: String(opportunity.ownerId),
    name: opportunity.opportunityName,
  });
  const amount = opportunity.quoteAmount || opportunity.estimatedAmount;
  if (amount !== undefined && amount !== null) {
    params.set("amount", String(amount));
  }
  return `/crm/contracts?${params.toString()}`;
}

function OpportunityDetailPage() {
  const { id } = useParams();
  const opportunityId = Number(id);
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [followSaving, setFollowSaving] = useState(false);
  const [stageSaving, setStageSaving] = useState(false);
  const [contactSaving, setContactSaving] = useState(false);
  const [biddingSaving, setBiddingSaving] = useState(false);
  const [enterpriseContactSaving, setEnterpriseContactSaving] = useState(false);
  const [opportunitySaving, setOpportunitySaving] = useState(false);
  const [detail, setDetail] = useState<OpportunityDetailResponse | null>(null);
  const [contactOptions, setContactOptions] = useState<EnterpriseContactItem[]>(
    []
  );
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [enterprises, setEnterprises] = useState<OptionItem[]>([]);
  const [opportunityStages, setOpportunityStages] = useState<StageOption[]>([]);
  const [selectedStage, setSelectedStage] = useState<string>();
  const [followModalOpen, setFollowModalOpen] = useState(false);
  const [stageModalOpen, setStageModalOpen] = useState(false);
  const [stageModalTarget, setStageModalTarget] = useState<string>();
  const [contactModalOpen, setContactModalOpen] = useState(false);
  const [enterpriseContactModalOpen, setEnterpriseContactModalOpen] =
    useState(false);
  const [opportunityEditOpen, setOpportunityEditOpen] = useState(false);
  const [contactEditing, setContactEditing] =
    useState<OpportunityContactItem | null>(null);
  const [intelligenceModalOpen, setIntelligenceModalOpen] = useState(false);
  const [intelligenceEditing, setIntelligenceEditing] =
    useState<OpportunityIntelligenceRecordItem | null>(null);
  const [intelligenceRecords, setIntelligenceRecords] = useState<
    OpportunityIntelligenceRecordItem[]
  >([]);
  const [biddingModalOpen, setBiddingModalOpen] = useState(false);
  const [biddingEditing, setBiddingEditing] =
    useState<OpportunityBiddingItem | null>(null);

  const loadData = async () => {
    if (!opportunityId) {
      return;
    }
    setLoading(true);
    try {
      const [meta, enterpriseOptions, response] = await Promise.all([
        fetchCrmMetaOptions(),
        fetchEnterpriseOptions(),
        fetchOpportunityDetail(opportunityId),
      ]);
      setOpportunityStages(meta.opportunityStages);
      setUsers(meta.users);
      setEnterprises(enterpriseOptions);
      setDetail(response);
      setSelectedStage(
        !response.opportunity.needBidding &&
          response.opportunity.stage === "bidding"
          ? "all"
          : response.opportunity.stage
      );
      const contacts = await fetchContactOptions(response.enterprise.id);
      setContactOptions(contacts);
      setIntelligenceRecords(
        await fetchOpportunityIntelligenceRecords(opportunityId)
      );
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载商机详情失败"
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [opportunityId]);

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

  const visibleOpportunityStages = useMemo(() => {
    if (!detail) {
      return [];
    }
    return filterOpportunityStages(
      opportunityStages,
      detail.opportunity.needBidding
    );
  }, [detail, opportunityStages]);

  const opportunityFlowStages = useMemo(() => {
    if (!detail) {
      return [];
    }
    return buildOpportunityFlowStages(
      opportunityStages,
      detail.opportunity.needBidding
    );
  }, [detail, opportunityStages]);

  const followStageTabs = useMemo(() => {
    if (!detail) {
      return [];
    }
    const filteredSummary = detail.followSummary.filter(
      (item) => detail.opportunity.needBidding || item.stageCode !== "bidding"
    );
    const totalCount = filteredSummary.reduce(
      (sum, item) => sum + item.count,
      0
    );
    return [
      { stageCode: "all", label: "全部", count: totalCount },
      ...filteredSummary,
    ];
  }, [detail]);
  const contactIntelligenceItems = useMemo(
    () => intelligenceRecords,
    [intelligenceRecords]
  );

  const projectColumns: TableColumnsType<ProjectItem> = [
    {
      title: "项目名称",
      dataIndex: "projectName",
      render: (_, record) => (
        <Link className="prototype-link" to={`/crm/projects/${record.id}`}>
          {record.projectName}
        </Link>
      ),
    },
    { title: "项目阶段", dataIndex: "projectStageLabel" },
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
      await createOpportunityFollowRecord(opportunityId, payload);
      messageApi.success("跟进已记录");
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
    lostReason?: string;
    competitorName?: string;
    reactivatable?: boolean;
  }) => {
    setStageSaving(true);
    try {
      await changeOpportunityStage(opportunityId, payload);
      messageApi.success("商机阶段已更新");
      setStageModalOpen(false);
      setStageModalTarget(undefined);
      void loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "阶段推进失败");
    } finally {
      setStageSaving(false);
    }
  };

  const submitContact = async (payload: OpportunityContactFormPayload) => {
    setContactSaving(true);
    try {
      if (contactEditing) {
        await updateOpportunityContact(contactEditing.id, payload);
        messageApi.success("关键人/内线已更新");
      } else {
        await createOpportunityContact(opportunityId, payload);
        messageApi.success("关键人/内线已新增");
      }
      setContactModalOpen(false);
      setContactEditing(null);
      void loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setContactSaving(false);
    }
  };

  const submitIntelligence = async (payload: {
    opportunityContactId: number;
    intelligenceTime?: string;
    intelligenceNote: string;
  }) => {
    setContactSaving(true);
    try {
      if (intelligenceEditing) {
        await updateOpportunityIntelligenceRecord(intelligenceEditing.id, {
          intelligenceTime: payload.intelligenceTime,
          intelligenceNote: payload.intelligenceNote,
        });
        messageApi.success("商机情报已更新");
      } else {
        await createOpportunityIntelligenceRecord(opportunityId, payload);
        messageApi.success("商机情报已新增");
      }
      setIntelligenceModalOpen(false);
      setIntelligenceEditing(null);
      void loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "商机情报保存失败");
    } finally {
      setContactSaving(false);
    }
  };

  const submitEnterpriseContact = async (
    payload:
      | EnterpriseContactFormPayload
      | Omit<EnterpriseContactFormPayload, "enterpriseId">
  ) => {
    if (!detail) {
      return;
    }
    setEnterpriseContactSaving(true);
    try {
      await createEnterpriseContact(payload as EnterpriseContactFormPayload);
      messageApi.success("企业联系人已新增");
      setEnterpriseContactModalOpen(false);
      setContactModalOpen(true);
      const refreshedContacts = await fetchContactOptions(detail.enterprise.id);
      setContactOptions(refreshedContacts);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "企业联系人保存失败"
      );
    } finally {
      setEnterpriseContactSaving(false);
    }
  };

  const submitOpportunity = async (payload: OpportunityFormPayload) => {
    if (!detail) {
      return;
    }
    setOpportunitySaving(true);
    try {
      await updateOpportunity(detail.opportunity.id, payload);
      messageApi.success("商机信息已更新");
      setOpportunityEditOpen(false);
      void loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "商机更新失败");
    } finally {
      setOpportunitySaving(false);
    }
  };

  const submitBidding = async (payload: OpportunityBiddingFormPayload) => {
    setBiddingSaving(true);
    try {
      if (biddingEditing) {
        await updateOpportunityBidding(biddingEditing.id, payload);
        messageApi.success("招投标已更新");
      } else {
        await createOpportunityBidding(opportunityId, payload);
        messageApi.success("招投标已新增");
      }
      setBiddingModalOpen(false);
      setBiddingEditing(null);
      void loadData();
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "招投标保存失败"
      );
    } finally {
      setBiddingSaving(false);
    }
  };

  const openStageModal = (targetStage?: string) => {
    setStageModalTarget(targetStage);
    setStageModalOpen(true);
  };

  if (!detail) {
    return (
      <div className="prototype-page-shell">
        {contextHolder}
        <Card loading={loading} />
      </div>
    );
  }

  const {
    opportunity,
    enterprise,
    opportunityContract,
    contacts,
    biddings,
    relatedProjects,
  } = detail;

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="商机详情"
        actions={
          <Space>
            <Link to="/crm/opportunities">
              <Button>返回列表</Button>
            </Link>
            <PermissionControl permission="crm:opportunity:update">
              <Button onClick={() => setOpportunityEditOpen(true)}>
                编辑商机
              </Button>
            </PermissionControl>
            {opportunity.stage === "won" ? (
              opportunityContract?.id || opportunity.contractId ? (
                <Link
                  to={`/crm/contracts/${
                    opportunityContract?.id || opportunity.contractId
                  }`}
                >
                  <Button type="primary">查看合同</Button>
                </Link>
              ) : (
                <PermissionControl permission="crm:contract:create">
                  <Link to={buildOpportunityContractPath(opportunity)}>
                    <Button type="primary">签合同</Button>
                  </Link>
                </PermissionControl>
              )
            ) : null}
            <PermissionControl permission="crm:follow:create">
              <Button onClick={() => setFollowModalOpen(true)}>新增跟进</Button>
            </PermissionControl>
          </Space>
        }
      />

      <div className="mb-4 rounded-lg bg-[linear-gradient(135deg,#1e3a5f_0%,#2d5a87_100%)] p-6 text-white shadow-sm">
        <div className="text-sm text-blue-100">商机主档</div>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <h2 className="text-[28px] font-semibold">
            {opportunity.opportunityName}
          </h2>
          <StageTag
            label={opportunity.stageLabel || opportunity.stage}
            tone={getOpportunityStageTone(opportunity.stage)}
          />
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <span className="inline-flex rounded-full bg-white/20 px-3 py-1 text-xs">
            {enterprise.enterpriseName}
          </span>
          <span className="inline-flex rounded-full bg-white/20 px-3 py-1 text-xs">
            {opportunity.opportunityType || "未设置类型"}
          </span>
          <span className="inline-flex rounded-full bg-white/20 px-3 py-1 text-xs">
            {opportunity.certificateType || "未设置方向"}
          </span>
        </div>
        <div className="mt-4 flex flex-wrap gap-8 text-sm text-slate-100">
          <span>负责人：{opportunity.ownerName || "-"}</span>
          <span>预计金额：{formatCurrency(opportunity.estimatedAmount)}</span>
          <span>当前报价：{formatCurrency(opportunity.quoteAmount)}</span>
          <span>预计成交：{opportunity.expectedCloseDate || "-"}</span>
        </div>
      </div>

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          value={formatCurrency(opportunity.estimatedAmount)}
          label="预计金额"
        />
        <MetricCard
          value={formatCurrency(opportunity.quoteAmount)}
          label="当前报价"
          accent="text-blue-600"
        />
        <MetricCard
          value={`${opportunity.probability ?? 0}%`}
          label="成交概率"
          accent="text-amber-600"
        />
        <MetricCard
          value={`${contacts.length}`}
          label="关键人/内线"
          accent="text-emerald-600"
        />
      </div>

      <div className="mb-4">
        <div className="rounded-[12px] border border-slate-200 bg-white p-4">
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <span className="text-xs text-slate-400">当前阶段</span>
            <span className="text-lg font-semibold text-slate-900">
              {opportunity.stageLabel || opportunity.stage}
            </span>
            <StageTag
              label={opportunity.stageLabel || opportunity.stage}
              tone={getOpportunityStageTone(opportunity.stage)}
            />
          </div>
          <div className="flex flex-wrap gap-3 md:flex-nowrap">
            {opportunityFlowStages.map((item, index) => {
              const flowStageCode = getOpportunityFlowStageCode(
                opportunity.stage
              );
              const currentIndex = opportunityFlowStages.findIndex(
                (stageItem) => stageItem.code === flowStageCode
              );
              const isDone = currentIndex > index;
              const isCurrent = item.code === flowStageCode;
              const isCompletion = item.code === "completion";
              const targetStage = isCompletion ? undefined : item.code;
              const canOpenStageChange =
                !isDone &&
                canOpenOpportunityStageChange(opportunity.stage, item.code);
              const statusLabel = isCurrent
                ? isCompletion
                  ? opportunity.stageLabel || opportunity.stage
                  : "当前阶段"
                : isDone
                ? "已完成"
                : "待推进";
              const currentToneClasses =
                isCompletion && opportunity.stage === "lost"
                  ? {
                      card: "border-rose-200 bg-rose-50 shadow-[0_4px_12px_rgba(225,29,72,0.10)]",
                      index: "bg-rose-600 text-white",
                      status: "bg-rose-100 text-rose-700",
                    }
                  : {
                      card: "border-blue-200 bg-blue-50 shadow-[0_4px_12px_rgba(74,144,226,0.12)]",
                      index: "bg-blue-600 text-white",
                      status: "bg-blue-100 text-blue-700",
                    };
              const doneToneClasses = {
                card: "border-emerald-100 bg-emerald-50/70",
                index: "bg-emerald-500 text-white",
                status: "bg-emerald-100 text-emerald-700",
              };
              const pendingToneClasses = {
                card: "border-slate-200 bg-white",
                index: "bg-slate-100 text-slate-500",
                status: "bg-slate-100 text-slate-500",
              };
              const toneClasses = isCurrent
                ? currentToneClasses
                : isDone
                ? doneToneClasses
                : pendingToneClasses;
              const stageDescription = isCurrent
                ? isCompletion
                  ? "该商机已完成"
                  : "当前正在推进的阶段"
                : isDone
                ? "该阶段已完成"
                : isCompletion
                ? "推进完成后选择赢单或输单"
                : "点击推进到该阶段";
              const stageCardContent = (
                <>
                  <div className="flex items-center justify-between gap-3">
                    <span
                      className={`inline-flex h-7 w-7 items-center justify-center rounded-full text-xs font-semibold ${toneClasses.index}`}
                    >
                      {index + 1}
                    </span>
                    <span
                      className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] ${toneClasses.status}`}
                    >
                      {statusLabel}
                    </span>
                  </div>
                  <div className="mt-3 truncate text-sm font-semibold text-slate-900 md:text-[13px]">
                    {item.label}
                  </div>
                  <div className="mt-1 text-xs leading-5 text-slate-500">
                    {stageDescription}
                  </div>
                </>
              );
              return (
                <PermissionControl
                  key={item.code}
                  permission="crm:opportunity:change-stage"
                  fallback={
                    <div
                      className={`min-w-[calc(50%-6px)] flex-1 rounded-[12px] border px-4 py-3 md:min-w-0 ${toneClasses.card}`}
                    >
                      {stageCardContent}
                    </div>
                  }
                >
                  <button
                    type="button"
                    disabled={!canOpenStageChange || stageSaving}
                    onClick={() => openStageModal(targetStage)}
                    className={`min-w-[calc(50%-6px)] flex-1 rounded-[12px] border px-4 py-3 text-left transition md:min-w-0 ${
                      canOpenStageChange
                        ? "cursor-pointer hover:-translate-y-0.5 hover:border-blue-300 hover:shadow-[0_8px_18px_rgba(37,99,235,0.12)]"
                        : "cursor-default"
                    } ${toneClasses.card}`}
                  >
                    {stageCardContent}
                  </button>
                </PermissionControl>
              );
            })}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1.2fr_0.8fr]">
        <div className="space-y-4">
          <Card title="阶段跟进" className="rounded-lg">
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
                                {getCrmStageLabel(
                                  item.stageCode,
                                  "opportunity"
                                )}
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
                          <div className="mt-2 rounded-lg bg-white px-2.5 py-2 text-xs text-slate-500 ring-1 ring-slate-200">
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
            title="关联项目"
            extra={
              <div className="flex flex-wrap items-center gap-2">
                {opportunity.stage === "won" ? (
                  <PermissionControl permission="crm:project:create">
                    <Link to={`/crm/projects?opportunityId=${opportunity.id}`}>
                      <Button size="small" type="primary">
                        创建项目
                      </Button>
                    </Link>
                  </PermissionControl>
                ) : null}
                <Link to="/crm/projects">前往项目列表</Link>
              </div>
            }
            className="rounded-lg"
          >
            <DataTable<ProjectItem>
              rowKey="id"
              columns={projectColumns}
              dataSource={relatedProjects}
              pagination={false}
              locale={{ emptyText: "暂无关联项目" }}
            />
          </Card>
        </div>

        <div className="space-y-4">
          <Card
            title="关键人/内线"
            extra={
              <PermissionControl permission="crm:opportunity:update">
                <Button
                  type="primary"
                  onClick={() => {
                    setContactEditing(null);
                    setContactModalOpen(true);
                  }}
                >
                  新增关键人/内线
                </Button>
              </PermissionControl>
            }
            className="rounded-lg"
          >
            {contacts.length === 0 ? (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="暂无关键人/内线"
              />
            ) : (
              <div className="space-y-1.5">
                {contacts.map((item) => (
                  <div
                    key={item.id}
                    className={`rounded-[10px] border px-3 py-2 ${
                      item.isInsideSource
                        ? "border-emerald-100 bg-emerald-50/40"
                        : item.isKeyPerson
                        ? "border-blue-100 bg-blue-50/40"
                        : "border-slate-200 bg-white"
                    }`}
                  >
                    <div className="flex items-start gap-2.5">
                      <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-900 text-[11px] font-semibold text-white">
                        {getNameAvatarText(item.contactName)}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="text-[14px] font-semibold leading-5 text-slate-900">
                                {item.contactName}
                              </span>
                              {item.isKeyPerson ? (
                                <span className="rounded-[4px] bg-blue-50 px-1.5 py-0.5 text-[10px] leading-4 text-blue-600">
                                  关键人
                                </span>
                              ) : null}
                              {item.isInsideSource ? (
                                <span className="rounded-[4px] bg-emerald-50 px-1.5 py-0.5 text-[10px] leading-4 text-emerald-600">
                                  内线
                                </span>
                              ) : null}
                              {item.department ? (
                                <span className="rounded-[4px] bg-slate-100 px-1.5 py-0.5 text-[10px] leading-4 text-slate-600">
                                  {item.department}
                                </span>
                              ) : null}
                              {item.position ? (
                                <span className="rounded-[4px] bg-slate-100 px-1.5 py-0.5 text-[10px] leading-4 text-slate-600">
                                  {item.position}
                                </span>
                              ) : null}
                              {item.roleType ? (
                                <span className="rounded-[4px] bg-slate-100 px-1.5 py-0.5 text-[10px] leading-4 text-slate-600">
                                  {item.roleType}
                                </span>
                              ) : null}
                            </div>
                          </div>
                          <PermissionControl permission="crm:opportunity:update">
                            <Button
                              size="small"
                              color="default"
                              variant="filled"
                              className="shrink-0"
                              onClick={() => {
                                setContactEditing(item);
                                setContactModalOpen(true);
                              }}
                            >
                              编辑
                            </Button>
                          </PermissionControl>
                        </div>
                        <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-[12px] leading-5 text-slate-500">
                          <span>电话：{item.phone || "-"}</span>
                          <span>邮箱：{item.email || "-"}</span>
                          <span>影响力：{item.influenceLevel || "-"}</span>
                          <span>态度：{item.attitude || "-"}</span>
                          <span>关系：{item.relationshipLevel || "-"}</span>
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>

          <Card
            title="商机情报"
            extra={
            <PermissionControl permission="crm:opportunity:update">
              <Button
                type="primary"
                onClick={() => {
                    setIntelligenceEditing(null);
                    setIntelligenceModalOpen(true);
                }}
              >
                新增商机情报
              </Button>
              </PermissionControl>
            }
            className="rounded-lg"
          >
            {contactIntelligenceItems.length === 0 ? (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无商机情报" />
            ) : (
              <div className="space-y-1.5">
                {contactIntelligenceItems.map((item) => (
                  <div
                    key={item.id}
                    className="rounded-[10px] border border-slate-200 bg-white px-3 py-2"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-[14px] font-semibold leading-5 text-slate-900">
                            {item.contactName}
                          </span>
                        </div>
                        <div className="mt-1 text-[12px] leading-5 text-slate-500">
                          {item.department || "-"} · {item.position || "-"} ·{" "}
                          {item.phone || "-"}
                        </div>
                        <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[10px] leading-4 text-slate-500">
                          <span className="rounded-[4px] bg-slate-100 px-1.5 py-0.5">
                            {item.sourceType === "manual" ? "手动记录" : "情报记录"}
                          </span>
                          {item.opportunityName ? (
                            <span className="rounded-[4px] bg-slate-100 px-1.5 py-0.5">
                              {item.opportunityName}
                            </span>
                          ) : null}
                          <span>{formatDateTime(item.intelligenceTime || item.createdAt)}</span>
                        </div>
                      </div>
                    </div>
                    <div className="mt-2 text-[12px] leading-5 text-slate-600">
                      情报：{item.intelligenceNote || "-"}
                    </div>
                    <div className="mt-2 text-right">
                      <PermissionControl permission="crm:opportunity:update">
                        <Button
                          size="small"
                          color="default"
                          variant="filled"
                          onClick={() => {
                            setIntelligenceEditing(item);
                            setIntelligenceModalOpen(true);
                          }}
                        >
                          编辑情报
                        </Button>
                      </PermissionControl>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>

          {opportunity.needBidding ? (
            <Card
              title="招投标"
              extra={
                <PermissionControl permission="crm:opportunity:update">
                  <Button
                    type="primary"
                    onClick={() => {
                      setBiddingEditing(null);
                      setBiddingModalOpen(true);
                    }}
                  >
                    新增
                  </Button>
                </PermissionControl>
              }
              className="rounded-lg"
            >
              {biddings.length === 0 ? (
                <Empty
                  image={Empty.PRESENTED_IMAGE_SIMPLE}
                  description="暂无招投标记录"
                />
              ) : (
                <List
                  dataSource={biddings}
                  renderItem={(item) => (
                    <List.Item
                      actions={[
                        <PermissionControl
                          key="edit"
                          permission="crm:opportunity:update"
                        >
                          <Button
                            type="link"
                            onClick={() => {
                              setBiddingEditing(item);
                              setBiddingModalOpen(true);
                            }}
                          >
                            编辑
                          </Button>
                        </PermissionControl>,
                      ]}
                    >
                      <List.Item.Meta
                        title={item.biddingName}
                        description={`状态：${item.status} / 截止：${
                          item.bidDeadline || "-"
                        } / 金额：${formatCurrency(item.bidAmount)}`}
                      />
                    </List.Item>
                  )}
                />
              )}
            </Card>
          ) : null}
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
        currentStage={opportunity.stageLabel || opportunity.stage}
        stages={
          stageModalTarget
            ? visibleOpportunityStages.filter(
                (item) => item.code === stageModalTarget
              )
            : visibleOpportunityStages.filter((item) =>
                opportunityFinalStageCodes.includes(item.code)
              )
        }
        showLostFields
        defaultTargetStage={stageModalTarget}
        loading={stageSaving}
        onCancel={() => {
          setStageModalOpen(false);
          setStageModalTarget(undefined);
        }}
        onSubmit={submitStageChange}
      />

      <OpportunityContactModal
        open={contactModalOpen}
        contacts={contactOptions}
        canCreateEnterpriseContact={!contactEditing}
        initialValues={contactEditing}
        loading={contactSaving}
        onCancel={() => {
          setContactModalOpen(false);
          setContactEditing(null);
        }}
        onCreateEnterpriseContact={() => setEnterpriseContactModalOpen(true)}
        onSubmit={submitContact}
      />

      <OpportunityIntelligenceModal
        open={intelligenceModalOpen}
        contacts={contacts}
        initialValues={intelligenceEditing}
        loading={contactSaving}
        onCancel={() => {
          setIntelligenceModalOpen(false);
          setIntelligenceEditing(null);
        }}
        onSubmit={submitIntelligence}
      />

      <ContactFormModal
        open={enterpriseContactModalOpen}
        enterpriseId={enterprise.id}
        loading={enterpriseContactSaving}
        onCancel={() => setEnterpriseContactModalOpen(false)}
        onSubmit={submitEnterpriseContact}
      />

      <OpportunityFormModal
        open={opportunityEditOpen}
        initialValues={opportunity}
        enterprises={enterprises}
        users={users}
        loading={opportunitySaving}
        onCancel={() => setOpportunityEditOpen(false)}
        onSubmit={submitOpportunity}
      />

      {opportunity.needBidding ? (
        <BiddingFormModal
          open={biddingModalOpen}
          initialValues={biddingEditing}
          loading={biddingSaving}
          onCancel={() => {
            setBiddingModalOpen(false);
            setBiddingEditing(null);
          }}
          onSubmit={submitBidding}
        />
      ) : null}
    </div>
  );
}

export default OpportunityDetailPage;
