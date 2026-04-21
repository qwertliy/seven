import { useEffect, useMemo, useState } from "react";
import { Avatar, Button, Card, Empty, List, Space, message } from "antd";
import { Link, useParams } from "react-router-dom";
import {
  createEnterpriseContact,
  fetchCrmMetaOptions,
  fetchEnterpriseDetail,
  updateEnterprise,
  updateEnterpriseContact,
  type EnterpriseContactFormPayload,
  type EnterpriseContactItem,
  type EnterpriseDetailResponse,
  type EnterpriseFormPayload,
  type OptionItem,
} from "@/api/crm";
import PermissionControl from "@/components/auth/PermissionControl";
import MetricCard from "@/components/crm/MetricCard";
import StageTag from "@/components/crm/StageTag";
import {
  formatCurrency,
  getCrmStageLabel,
  getEnterpriseStatusLabel,
  getNameAvatarText,
  formatDateTime,
  getOpportunityStageTone,
  getProjectStageTone,
} from "@/components/crm/crmShared";
import PageHeader from "@/components/PageHeader";
import "@/styles/common.css";
import EnterpriseFormModal from "../EnterpriseListPage/EnterpriseFormModal";
import ContactFormModal from "./ContactFormModal";

const opportunityFlow = [
  { code: "initial_contact", label: "初步接触" },
  { code: "requirement_analysis", label: "需求确认" },
  { code: "proposal_quote", label: "方案报价" },
  { code: "commercial_negotiation", label: "商务谈判" },
  { code: "won", label: "赢单" },
];

const projectFlow = [
  { code: "project_init", label: "项目立项" },
  { code: "preparation", label: "启动准备" },
  { code: "delivery_execution", label: "交付执行" },
  { code: "stage_acceptance", label: "阶段验收" },
  { code: "project_closure", label: "项目结项" },
];

function buildFlowStepState(
  currentCode: string,
  steps: Array<{ code: string; label: string }>,
) {
  const activeIndex = steps.findIndex((item) => item.code === currentCode);
  return steps.map((item, index) => ({
    ...item,
    done: activeIndex >= 0 && index < activeIndex,
    current: index === activeIndex,
    pending: activeIndex < 0 || index > activeIndex,
  }));
}

/**
 * Return compact summary text for one enterprise contact.
 */
function buildContactSummary(item: EnterpriseContactItem) {
  return [item.position, item.department].filter(Boolean).join(" · ") || "未设置岗位信息";
}

/**
 * Return compact business label for one follow record row.
 */
function getFollowRecordBizLabel(bizType: string) {
  return bizType === "project" ? "项目跟进" : "商机跟进";
}

function EnterpriseDetailPage() {
  const { id } = useParams();
  const enterpriseId = Number(id);
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [savingEnterprise, setSavingEnterprise] = useState(false);
  const [savingContact, setSavingContact] = useState(false);
  const [detail, setDetail] = useState<EnterpriseDetailResponse | null>(null);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [editingEnterprise, setEditingEnterprise] = useState(false);
  const [editingContact, setEditingContact] = useState<EnterpriseContactItem | null>(null);
  const [contactModalOpen, setContactModalOpen] = useState(false);

  const loadData = async () => {
    if (!enterpriseId) {
      return;
    }
    setLoading(true);
    try {
      const [meta, response] = await Promise.all([
        fetchCrmMetaOptions(),
        fetchEnterpriseDetail(enterpriseId),
      ]);
      setUsers(meta.users);
      setDetail(response);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载企业详情失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [enterpriseId]);

  const submitEnterprise = async (payload: EnterpriseFormPayload) => {
    if (!detail) {
      return;
    }
    setSavingEnterprise(true);
    try {
      await updateEnterprise(detail.enterprise.id, payload);
      messageApi.success("企业信息已更新");
      setEditingEnterprise(false);
      void loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "企业更新失败");
    } finally {
      setSavingEnterprise(false);
    }
  };

  const submitContact = async (
    payload: EnterpriseContactFormPayload | Omit<EnterpriseContactFormPayload, "enterpriseId">,
  ) => {
    setSavingContact(true);
    try {
      if (editingContact) {
        await updateEnterpriseContact(editingContact.id, payload);
        messageApi.success("联系人已更新");
      } else {
        await createEnterpriseContact(payload as EnterpriseContactFormPayload);
        messageApi.success("联系人已新增");
      }
      setContactModalOpen(false);
      setEditingContact(null);
      void loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "联系人保存失败");
    } finally {
      setSavingContact(false);
    }
  };

  const sortedContacts = useMemo(() => detail?.contacts ?? [], [detail?.contacts]);
  const primaryContacts = useMemo(
    () => sortedContacts.filter((item) => item.isPrimary),
    [sortedContacts],
  );

  if (!detail) {
    return (
      <div className="prototype-page-shell">
        {contextHolder}
        <Card loading={loading} />
      </div>
    );
  }

  const { enterprise, contacts, opportunities, projects, recentFollowRecords, summary } =
    detail;

  return (
    <div className="prototype-page-shell">
      {contextHolder}

      <div className="mb-4">
        <Link className="prototype-link inline-flex items-center gap-2" to="/crm/enterprises">
          <i className="bi bi-arrow-left" />
          返回企业列表
        </Link>
      </div>

      <div className="mb-4 rounded-[8px] bg-[linear-gradient(135deg,#1e3a5f_0%,#2d5a87_100%)] p-6 text-white shadow-sm">
        <div className="text-2xl font-semibold">{enterprise.enterpriseName}</div>
        <div className="mt-3 flex flex-wrap gap-2">
          <span className="inline-flex rounded-full bg-emerald-500/20 px-3 py-1 text-xs text-emerald-100">
            {getEnterpriseStatusLabel(enterprise.status)}
          </span>
          <span className="inline-flex rounded-full bg-white/20 px-3 py-1 text-xs">
            {enterprise.industry || "未设置行业"}
          </span>
          <span className="inline-flex rounded-full bg-white/20 px-3 py-1 text-xs">
            {enterprise.customerLevel || "未设置客户等级"}
          </span>
        </div>
        <div className="mt-4 flex flex-wrap gap-8 text-sm text-slate-100">
          <span>
            <i className="bi bi-geo-alt mr-1" />
            {[enterprise.province, enterprise.city].filter(Boolean).join(" ") || "-"}
          </span>
          <span>
            <i className="bi bi-telephone mr-1" />
            {enterprise.contactPhone || "-"}
          </span>
          <span>
            <i className="bi bi-person mr-1" />
            {enterprise.contactName || "-"}
          </span>
          <span>
            <i className="bi bi-briefcase mr-1" />
            {enterprise.ownerName || "-"}
          </span>
        </div>
      </div>

      <PageHeader
        title="企业详情"
        actions={
          <Space>
            <PermissionControl permission="crm:enterprise:update">
              <Button type="primary" onClick={() => setEditingEnterprise(true)}>
                编辑企业
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          value={`${summary.opportunityCount}`}
          label="全部商机"
          valueClassName="text-[18px] font-bold"
          labelClassName="mt-1 text-[13px] text-slate-500"
        />
        <MetricCard
          value={`${summary.wonOpportunityCount}`}
          label="已赢单商机"
          valueClassName="text-[18px] font-bold"
          labelClassName="mt-1 text-[13px] text-slate-500"
        />
        <MetricCard
          value={`${summary.projectCount}`}
          label="全部项目"
          valueClassName="text-[18px] font-bold"
          labelClassName="mt-1 text-[13px] text-slate-500"
        />
        <MetricCard
          value={`${summary.activeProjectCount}`}
          label="执行中项目"
          valueClassName="text-[18px] font-bold"
          labelClassName="mt-1 text-[13px] text-slate-500"
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1.8fr)_minmax(320px,0.95fr)]">
        <div className="space-y-4">
          <Card
            className="rounded-[8px]"
            title="商机项目推进"
            extra={
              <div className="flex items-center gap-2">
                <Link className="prototype-link text-sm" to="/crm/opportunities">
                  商机列表
                </Link>
                <Link className="prototype-link text-sm" to="/crm/projects">
                  项目列表
                </Link>
              </div>
            }
          >
            <div className="space-y-3">
              {opportunities.length === 0 && projects.length === 0 ? (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无商机和项目推进记录" />
              ) : null}

              {opportunities.map((item) => {
                const steps = buildFlowStepState(item.stage, opportunityFlow);
                return (
                  <div
                    key={`opportunity-${item.id}`}
                    className="rounded-[8px] border border-slate-200 bg-white p-4"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="text-[15px] font-semibold text-slate-900">
                          <Link className="prototype-link" to={`/crm/opportunities/${item.id}`}>
                            {item.opportunityName}
                          </Link>
                        </div>
                        <div className="mt-1 text-xs text-slate-500">
                          负责人：{item.ownerName || "-"} · 预计成交：{item.expectedCloseDate || "-"}
                        </div>
                      </div>
                      <div className="text-lg font-bold text-emerald-600">
                        {formatCurrency(item.estimatedAmount)}
                      </div>
                    </div>
                    <div className="mt-3 flex items-center gap-2 text-sm text-slate-500">
                      <span>当前阶段：</span>
                      <StageTag
                        label={item.stageLabel || item.stage}
                        tone={getOpportunityStageTone(item.stage)}
                      />
                    </div>
                    <div className="mt-4 flex items-start">
                      {steps.map((step, index) => (
                        <div key={step.code} className="relative flex flex-1 flex-col items-center text-center">
                          {index < steps.length - 1 ? (
                            <div
                              className={`absolute left-1/2 top-[10px] h-[2px] w-full ${
                                step.done ? "bg-emerald-500" : "bg-slate-200"
                              }`}
                            />
                          ) : null}
                          <div
                            className={`relative z-[1] inline-flex h-5 w-5 items-center justify-center rounded-full text-[10px] ${
                              step.current
                                ? "bg-[#4A90E2] text-white"
                                : step.done
                                  ? "bg-emerald-500 text-white"
                                  : "bg-slate-200 text-slate-500"
                            }`}
                          >
                            {step.done ? <i className="bi bi-check" /> : index + 1}
                          </div>
                          <div
                            className={`mt-1 text-[11px] ${
                              step.current
                                ? "font-medium text-[#4A90E2]"
                                : step.done
                                  ? "text-emerald-600"
                                  : "text-slate-500"
                            }`}
                          >
                            {step.label}
                          </div>
                        </div>
                      ))}
                    </div>
                    <div className="mt-4 text-right">
                      <Link to={`/crm/opportunities/${item.id}`}>
                        <Button size="small" color="default" variant="filled">
                          查看详情
                        </Button>
                      </Link>
                    </div>
                  </div>
                );
              })}

              {projects.map((item) => {
                const steps = buildFlowStepState(item.projectStage, projectFlow);
                return (
                  <div
                    key={`project-${item.id}`}
                    className="rounded-[8px] border border-slate-200 bg-white p-4"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="text-[15px] font-semibold text-slate-900">
                          <Link className="prototype-link" to={`/crm/projects/${item.id}`}>
                            {item.projectName}
                          </Link>
                        </div>
                        <div className="mt-1 text-xs text-slate-500">
                          负责人：{item.ownerName || "-"} · 项目类型：{item.projectType || "-"}
                        </div>
                      </div>
                      <div className="text-lg font-bold text-emerald-600">
                        {formatCurrency(item.estimatedAmount)}
                      </div>
                    </div>
                    <div className="mt-3 flex items-center gap-2 text-sm text-slate-500">
                      <span>当前阶段：</span>
                      <StageTag
                        label={item.projectStageLabel || item.projectStage}
                        tone={getProjectStageTone(item.projectStage)}
                      />
                    </div>
                    <div className="mt-4 flex items-start">
                      {steps.map((step, index) => (
                        <div key={step.code} className="relative flex flex-1 flex-col items-center text-center">
                          {index < steps.length - 1 ? (
                            <div
                              className={`absolute left-1/2 top-[10px] h-[2px] w-full ${
                                step.done ? "bg-emerald-500" : "bg-slate-200"
                              }`}
                            />
                          ) : null}
                          <div
                            className={`relative z-[1] inline-flex h-5 w-5 items-center justify-center rounded-full text-[10px] ${
                              step.current
                                ? "bg-[#4A90E2] text-white"
                                : step.done
                                  ? "bg-emerald-500 text-white"
                                  : "bg-slate-200 text-slate-500"
                            }`}
                          >
                            {step.done ? <i className="bi bi-check" /> : index + 1}
                          </div>
                          <div
                            className={`mt-1 text-[11px] ${
                              step.current
                                ? "font-medium text-[#4A90E2]"
                                : step.done
                                  ? "text-emerald-600"
                                  : "text-slate-500"
                            }`}
                          >
                            {step.label}
                          </div>
                        </div>
                      ))}
                    </div>
                    <div className="mt-4 text-right">
                      <Link to={`/crm/projects/${item.id}`}>
                        <Button size="small" color="default" variant="filled">
                          查看详情
                        </Button>
                      </Link>
                    </div>
                  </div>
                );
              })}
            </div>
          </Card>

          <Card className="rounded-[8px]" title="最近跟进">
            {recentFollowRecords.length === 0 ? (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无跟进记录" />
            ) : (
              <List
                dataSource={recentFollowRecords}
                renderItem={(item) => (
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
                                  item.bizType === "project" ? "project" : "opportunity",
                                )}
                              </span>
                            ) : null}
                          </div>
                          <span className="text-[11px] text-slate-400">
                            {formatDateTime(item.createdAt)}
                          </span>
                        </div>
                        <div className="mt-1.5 text-[13px] leading-6 text-slate-700">
                          {item.content}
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
        </div>

        <div className="space-y-4">
          <Card
            className="rounded-[8px]"
            title="企业联系人"
            extra={
              <PermissionControl permission="crm:enterprise:update">
                <Button
                  size="small"
                  type="primary"
                  onClick={() => {
                    setEditingContact(null);
                    setContactModalOpen(true);
                  }}
                >
                  新增联系人
                </Button>
              </PermissionControl>
            }
          >
            {contacts.length === 0 ? (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无联系人" />
            ) : (
              <div className="space-y-2.5">
                {contacts.map((item) => (
                  <div
                    key={item.id}
                    className={`rounded-[10px] border px-3 py-2.5 ${
                      item.isPrimary
                        ? "border-rose-100 bg-rose-50/60"
                        : "border-slate-200 bg-slate-50/80"
                    }`}
                  >
                    <div className="flex items-start gap-3">
                      <div
                        className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-semibold text-white ${
                          item.isPrimary ? "bg-rose-500" : "bg-blue-500"
                        }`}
                      >
                        {getNameAvatarText(item.name)}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="text-sm font-semibold leading-5 text-slate-900">
                                {item.name}
                              </span>
                              {item.isPrimary ? (
                                <span className="rounded-[4px] bg-rose-50 px-1.5 py-0.5 text-[10px] leading-4 text-rose-600">
                                  主要联系人
                                </span>
                              ) : null}
                              {item.communicationPreference ? (
                                <span className="rounded-[4px] bg-blue-50 px-1.5 py-0.5 text-[10px] leading-4 text-blue-600">
                                  {item.communicationPreference}
                                </span>
                              ) : null}
                            </div>
                            <div className="mt-0.5 text-[12px] leading-5 text-slate-500">
                              {buildContactSummary(item)}
                            </div>
                          </div>
                          <PermissionControl permission="crm:enterprise:update">
                            <Button
                              size="small"
                              color="default"
                              variant="filled"
                              className="shrink-0"
                              onClick={() => {
                                setEditingContact(item);
                                setContactModalOpen(true);
                              }}
                            >
                              编辑
                            </Button>
                          </PermissionControl>
                        </div>
                        <div className="mt-2 flex flex-wrap gap-1.5 text-[12px] leading-5 text-slate-500">
                          <span className="rounded-[6px] bg-white px-2 py-1 ring-1 ring-slate-200">
                            电话：{item.phone || "-"}
                          </span>
                          <span className="rounded-[6px] bg-white px-2 py-1 ring-1 ring-slate-200">
                            邮箱：{item.email || "-"}
                          </span>
                          <span className="rounded-[6px] bg-white px-2 py-1 ring-1 ring-slate-200">
                            微信：{item.wechat || "-"}
                          </span>
                          <span className="rounded-[6px] bg-white px-2 py-1 ring-1 ring-slate-200">
                            频次：{item.contactFrequency ?? 0}
                          </span>
                        </div>
                        {item.remark ? (
                          <div className="mt-2 rounded-[8px] bg-white px-2.5 py-2 text-[12px] leading-5 text-slate-500 ring-1 ring-slate-200">
                            备注：{item.remark}
                          </div>
                        ) : null}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>

          {primaryContacts.length > 0 ? (
            <Card className="rounded-[8px]" title="关键人信息">
              <div className="space-y-2">
                {primaryContacts.map((item) => (
                  <div
                    key={item.id}
                    className="flex items-center gap-3 rounded-[10px] border border-rose-100 bg-rose-50/60 px-3 py-2.5"
                  >
                    <div className="flex h-9 w-9 items-center justify-center rounded-full bg-rose-500 text-sm font-semibold text-white">
                      {item.name.slice(0, 1)}
                    </div>
                    <div className="flex-1">
                      <div className="text-sm font-semibold text-slate-900">{item.name}</div>
                      <div className="text-xs text-slate-500">
                        {item.position || "-"} · {item.department || "-"} · {item.phone || "-"}
                      </div>
                    </div>
                    <span className="rounded-[4px] bg-rose-50 px-2 py-0.5 text-[11px] text-rose-600">
                      决策联系人
                    </span>
                  </div>
                ))}
              </div>
            </Card>
          ) : null}

          <Card className="rounded-[8px]" title="企业信息">
            <div className="space-y-3 text-sm">
              <div>
                <div className="text-slate-400">统一社会信用代码</div>
                <div className="mt-1 text-slate-800">{enterprise.unifiedSocialCreditCode || "-"}</div>
              </div>
              <div>
                <div className="text-slate-400">企业规模</div>
                <div className="mt-1 text-slate-800">{enterprise.companySize || "-"}</div>
              </div>
              <div>
                <div className="text-slate-400">客户等级</div>
                <div className="mt-1 text-slate-800">{enterprise.customerLevel || "-"}</div>
              </div>
              <div>
                <div className="text-slate-400">生命周期</div>
                <div className="mt-1 text-slate-800">{enterprise.lifecycleStage || "-"}</div>
              </div>
              <div>
                <div className="text-slate-400">地址</div>
                <div className="mt-1 text-slate-800">{enterprise.address || "-"}</div>
              </div>
              <div>
                <div className="text-slate-400">备注</div>
                <div className="mt-1 text-slate-800">{enterprise.remark || "-"}</div>
              </div>
            </div>
          </Card>

          <Card className="rounded-[8px]" title="合作统计">
            <div className="space-y-3 text-sm">
              <div>
                <div className="text-slate-400">累计合作金额</div>
                <div className="mt-1 font-semibold text-emerald-600">
                  {formatCurrency(enterprise.totalContractValue)}
                </div>
              </div>
              <div>
                <div className="text-slate-400">累计培训人数</div>
                <div className="mt-1 text-slate-800">{enterprise.totalTrainees || 0}人</div>
              </div>
              <div>
                <div className="text-slate-400">活跃项目</div>
                <div className="mt-1 text-slate-800">{enterprise.activeProjects || 0}</div>
              </div>
              <div>
                <div className="text-slate-400">负责人</div>
                <div className="mt-1 text-slate-800">{enterprise.ownerName || "-"}</div>
              </div>
            </div>
          </Card>
        </div>
      </div>

      <EnterpriseFormModal
        open={editingEnterprise}
        initialValues={enterprise}
        users={users}
        loading={savingEnterprise}
        onCancel={() => setEditingEnterprise(false)}
        onSubmit={submitEnterprise}
      />

      <ContactFormModal
        open={contactModalOpen}
        enterpriseId={enterprise.id}
        initialValues={editingContact}
        loading={savingContact}
        onCancel={() => {
          setContactModalOpen(false);
          setEditingContact(null);
        }}
        onSubmit={submitContact}
      />
    </div>
  );
}

export default EnterpriseDetailPage;
