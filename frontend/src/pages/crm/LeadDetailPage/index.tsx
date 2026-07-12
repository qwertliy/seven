import { type ReactNode, useEffect, useState } from "react";
import { Button, Empty, Form, Input, Modal, Space, message } from "antd";
import { Link, useNavigate, useParams } from "react-router-dom";
import PermissionControl from "@/components/auth/PermissionControl";
import useAuth from "@/components/auth/useAuth";
import { hasPermission } from "@/components/auth/permission";
import FollowRecordModal from "@/components/crm/FollowRecordModal";
import OperationTypeTag from "@/components/OperationTypeTag";
import PageHeader from "@/components/PageHeader";
import ReminderModal from "@/components/ReminderModal";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import { submitOnEnter } from "@/utils/form";
import {
  assignCLead,
  checkCDealPaymentQrCode,
  confirmCDeal,
  createCLeadFollowRecord,
  fetchCFieldOptions,
  releaseCLead,
  updateCLead,
  type CLeadItem,
  type COrderItem,
  type CLeadFormPayload,
  type CLeadDetailResponse,
  fetchCContractDetail,
  fetchCLeadDetail,
  fetchCCrmMetaOptions,
  fetchSystemTagOptions,
  type CContractSignInitiation,
  type FieldOptionGroups,
  type FollowRecordItem,
  type OptionItem,
  type SystemTagOptionGroup,
} from "@/api/crm";
import { fetchTargetOperationLogs, type OperationLogItem } from "@/api/operationLogs";
import COrderDetailDrawer from "@/pages/crm/components/COrderDetailDrawer";
import ChinaumsPaymentModal from "@/pages/crm/components/ChinaumsPaymentModal";
import SignInitiationModal from "@/pages/crm/CContractListPage/SignInitiationModal";
import { renderFollowMarkdown } from "../followMarkdown";
import "@/styles/common.css";
import "../detail.css";
import {
  ConfirmDealModal,
  LeadFormModal,
  actionTypeLabelMap,
  dateTimeOrDash,
  enumLabel,
  optionMeta,
  regionOrDash,
  renderCrmTags,
  textOrDash,
  userOptions,
} from "../cCrmShared";
import { formatCurrency } from "@/components/crm/crmShared";
import { canShowCOrderOnlinePay, orderForAutoOnlinePayment } from "../cOrderActions";
import { showCOrderHeadTeacherWechatModal } from "../cOrderEffectiveNotice";

type InfoItem = {
  label: string;
  value?: string | number | null;
  node?: ReactNode;
};

function orderOnlinePaymentAmount(order: COrderItem) {
  if (Number(order.paidAmount || 0) > 0 && Number(order.unpaidAmount || 0) > 0) {
    return Number(order.unpaidAmount || 0);
  }
  if (order.depositEnabled && Number(order.paidAmount || 0) <= 0) {
    return order.depositAmount || undefined;
  }
  return undefined;
}

function orderOnlinePaymentTitle(order?: COrderItem | null) {
  if (!order) return undefined;
  if (Number(order.paidAmount || 0) > 0 && Number(order.unpaidAmount || 0) > 0) {
    return "尾款支付";
  }
  if (order.depositEnabled && Number(order.paidAmount || 0) <= 0) {
    return "定金支付";
  }
  return undefined;
}

function InfoGrid({
  items,
  columns = "four",
}: {
  items: InfoItem[];
  columns?: "one" | "two" | "four";
}) {
  return (
    <div
      className={`crm-info-grid ${
        columns === "one" ? "one" : columns === "two" ? "two" : ""
      }`}
    >
      {items.map((item) => (
        <div key={item.label}>
          <div className="crm-info-label">{item.label}</div>
          <div className="crm-info-value">
            {item.node ?? textOrDash(item.value)}
          </div>
        </div>
      ))}
    </div>
  );
}

function DetailSection({
  title,
  icon,
  action,
  children,
}: {
  title: string;
  icon: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="crm-detail-section">
      <div className="crm-detail-section-header">
        <div className="crm-detail-section-title">
          <i className={icon} />
          {title}
        </div>
        {action}
      </div>
      <div className="crm-detail-section-body">{children}</div>
    </section>
  );
}

function FollowTimeline({
  records,
  onViewDetail,
}: {
  records: FollowRecordItem[];
  onViewDetail: (record: FollowRecordItem) => void;
}) {
  if (!records.length) {
    return <Empty description="暂无跟进记录" />;
  }
  return (
    <div className="crm-follow-scroll">
      <div className="crm-follow-timeline">
        {records.map((record) => (
          <div className="crm-follow-item" key={record.id}>
            <span className="crm-follow-dot" />
            <div className="crm-follow-content">
              <div className="crm-follow-header">
                <StatusTag
                  variant="info"
                  label={enumLabel(
                    {},
                    "FOLLOW_WAY",
                    record.followWay || record.recordType || "other"
                  )}
                />
                <span className="crm-follow-time">
                  {dateTimeOrDash(record.createdAt)} |{" "}
                  {record.creatorName || "系统"}
                </span>
              </div>
              <div className="crm-follow-text">{renderFollowMarkdown(record.content)}</div>
              <div className="crm-follow-meta">
                {record.nextAction ? (
                  <span>下一步：{record.nextAction}</span>
                ) : null}
                <span>下次跟进：{dateTimeOrDash(record.nextFollowTime)}</span>
                <Button
                  type="link"
                  size="small"
                  className="crm-follow-detail-button"
                  onClick={() => onViewDetail(record)}
                >
                  查看详情
                </Button>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function OperationTimeline({ records }: { records: OperationLogItem[] }) {
  if (!records.length) {
    return <Empty description="暂无操作日志" />;
  }
  return (
    <div className="crm-operation-scroll">
      <div className="crm-follow-timeline">
        {records.map((record) => (
          <div className="crm-follow-item" key={record.id}>
            <span className="crm-follow-dot" />
            <div className="crm-follow-content">
              <div className="crm-follow-header">
                {record.success === false ? (
                  <StatusTag variant="danger" label="失败" />
                ) : (
                  <OperationTypeTag value={record.operationType} />
                )}
                <span className="crm-follow-time">
                  {dateTimeOrDash(record.createdAt)} | {record.operatorName || "系统"}
                </span>
              </div>
              <div className="crm-follow-text">{record.content || "-"}</div>
              <div className="crm-follow-meta">
                <span>IP：{record.ip || "-"}</span>
                <span>结果：{record.success === false ? "失败" : "成功"}</span>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function assignmentRecordToOperationLog(record: CLeadDetailResponse["assignmentRecords"][number]): OperationLogItem {
  const actionLabel = actionTypeLabelMap[record.actionType] || record.actionType || "操作";
  return {
    id: -record.id,
    requestId: `assignment-${record.id}`,
    module: "crm",
    moduleName: "CRM管理",
    action: `crm:c-lead:${record.actionType}`,
    operationType: actionLabel,
    content:
      record.content ||
      `${actionLabel}线索${record.reason ? `，原因：${record.reason}` : ""}`,
    operatorId: record.operatorId,
    operatorName: record.operatorName,
    targetType: "crm_c_lead",
    targetId: String(record.leadId),
    targetName: record.leadName,
    success: true,
    createdAt: record.createdAt,
    source: "assignment_record",
  };
}

function mergedOperationRecords(
  logs: OperationLogItem[],
  assignments: CLeadDetailResponse["assignmentRecords"]
) {
  const assignmentLogs = assignments.map(assignmentRecordToOperationLog);
  return [...logs, ...assignmentLogs]
    .sort((left, right) => {
      const leftTime = left.createdAt ? new Date(left.createdAt).getTime() : 0;
      const rightTime = right.createdAt ? new Date(right.createdAt).getTime() : 0;
      return rightTime - leftTime;
    })
    .slice(0, 30);
}

const genderLabels: Record<string, string> = {
  MALE: "男",
  FEMALE: "女",
  UNKNOWN: "未知",
  "1": "男",
  "2": "女",
  "0": "未知",
};

function isDealLead(lead?: CLeadItem | null) {
  if (!lead) return false;
  return (
    lead.dealStatus === "DEAL" ||
    lead.status === "DEAL" ||
    lead.conversionStatus === "DEAL" ||
    lead.conversionStatus === "converted" ||
    Boolean(lead.convertedCustomerId)
  );
}

function leadDealStatusLabel(lead?: CLeadItem | null) {
  return isDealLead(lead) ? "已成交线索" : "未成交线索";
}

function LinkCard({
  title,
  meta,
  to,
  onClick,
  extra,
}: {
  title: ReactNode;
  meta: ReactNode;
  to?: string;
  onClick?: () => void;
  extra?: ReactNode;
}) {
  const content = (
    <div className="group rounded-[8px] border border-slate-100 bg-white px-3 py-3 transition hover:border-blue-200 hover:bg-blue-50/40">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-semibold text-slate-800 group-hover:text-blue-600">{title}</span>
        {extra}
      </div>
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">{meta}</div>
    </div>
  );
  if (to) {
    return (
      <Link className="block" to={to}>
        {content}
      </Link>
    );
  }
  return (
    <button type="button" className="block w-full text-left" onClick={onClick}>
      {content}
    </button>
  );
}

function RelatedCustomerSection({ detail }: { detail: CLeadDetailResponse | null }) {
  const customer = detail?.relatedCustomer;
  if (!customer) return <Empty description="暂无关联客户" />;
  return (
    <LinkCard
      to={`/crm/customers/${customer.id}`}
      title={customer.customerName}
      extra={<StatusTag variant="success" label={enumLabel({}, "CUSTOMER_STATUS", customer.status)} />}
      meta={
        <>
          <span>手机号：{textOrDash(customer.phone)}</span>
          <span>负责人：{textOrDash(customer.ownerName)}</span>
          <span>成交时间：{dateTimeOrDash(detail?.lead.convertedAt)}</span>
        </>
      }
    />
  );
}

function RelatedStudentSection({ detail }: { detail: CLeadDetailResponse | null }) {
  const students = detail?.relatedStudents ?? [];
  if (!students.length) {
    const hasPaidOrder = (detail?.dealOrders ?? []).some((order) => order.paymentStatus === "PAID");
    return (
      <Empty
        description={
          hasPaidOrder ? "暂无关联学员" : "订单支付后自动创建并关联学员"
        }
      />
    );
  }
  return (
    <div className="space-y-3">
      {students.map((student) => (
        <div key={student.id} className="rounded-[8px] border border-slate-100 bg-white px-3 py-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <StudentProfilePopover studentId={student.id} name={student.studentName} phone={student.phone} />
            <span className="text-xs text-slate-400">{student.studentNo}</span>
          </div>
          <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
            <span>手机号：{textOrDash(student.phone)}</span>
            <span>性别：{student.gender ? genderLabels[student.gender] || student.gender : "-"}</span>
            <span>所在地区：{textOrDash(student.region)}</span>
            <span>在职：{student.isEmployed === undefined || student.isEmployed === null ? "-" : student.isEmployed ? "是" : "否"}</span>
            <Link to={`/education/students/${student.id}`}>进入学员详情</Link>
          </div>
        </div>
      ))}
    </div>
  );
}

function DealOrderList({
  orders,
  onOpen,
}: {
  orders: COrderItem[];
  onOpen: (order: COrderItem) => void;
}) {
  if (!orders.length) {
    return <Empty description="暂无成交订单" />;
  }
  return (
    <div className="space-y-3">
      {orders.map((order) => (
        <LinkCard
          key={order.id}
          onClick={() => onOpen(order)}
          title={order.productName}
          extra={<span className="font-semibold text-emerald-600">{formatCurrency(order.amount)}</span>}
          meta={
            <>
              <span>订单：{order.orderNo}</span>
              <span>支付：{enumLabel({}, "C_PAYMENT_STATUS", order.paymentStatus)}</span>
              <span>状态：{enumLabel({}, "C_ORDER_STATUS", order.status)}</span>
              <span>创建：{dateTimeOrDash(order.createdAt)}</span>
            </>
          }
        />
      ))}
    </div>
  );
}

function LeadDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [messageApi, contextHolder] = message.useMessage();
  const [detail, setDetail] = useState<CLeadDetailResponse | null>(null);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [currentUser, setCurrentUser] = useState<OptionItem | null>(null);
  const [ownerScopeType, setOwnerScopeType] = useState("SELF");
  const [fieldOptions, setFieldOptions] = useState<FieldOptionGroups>({});
  const [tagOptionGroups, setTagOptionGroups] = useState<SystemTagOptionGroup[]>([]);
  const [operationLogs, setOperationLogs] = useState<OperationLogItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [followOpen, setFollowOpen] = useState(false);
  const [reminderOpen, setReminderOpen] = useState(false);
  const [assignOpen, setAssignOpen] = useState(false);
  const [editOpen, setEditOpen] = useState(false);
  const [dealOpen, setDealOpen] = useState(false);
  const [followDetailRecord, setFollowDetailRecord] =
    useState<FollowRecordItem | null>(null);
  const [orderDetail, setOrderDetail] = useState<COrderItem | null>(null);
  const [paymentOrder, setPaymentOrder] = useState<COrderItem | null>(null);
  const [signInitiation, setSignInitiation] = useState<CContractSignInitiation | null>(null);
  const [assignForm] = Form.useForm<{ ownerId: number; reason?: string }>();
  const lead = detail?.lead;
  const operationRecords = mergedOperationRecords(
    operationLogs,
    detail?.assignmentRecords ?? []
  );
  const stageMeta = optionMeta(fieldOptions, "CLUE_STAGE", lead?.stage);
  const leadRegion = regionOrDash(lead?.city);

  const loadData = async () => {
    if (!id) return;
    setLoading(true);
    try {
      const [detailResponse, meta, options, tagGroups] = await Promise.all([
        fetchCLeadDetail(Number(id)),
        fetchCCrmMetaOptions(),
        fetchCFieldOptions(),
        fetchSystemTagOptions("LEAD"),
      ]);
      setDetail(detailResponse);
      setUsers(meta.leadUsers);
      setCurrentUser(meta.currentUser);
      setOwnerScopeType(meta.leadOwnerScopeType);
      setFieldOptions(options);
      setTagOptionGroups(tagGroups);
      try {
        const logResponse = await fetchTargetOperationLogs({
          targetType: "crm_c_lead",
          targetId: Number(id),
          page: 1,
          pageSize: 20,
        });
        setOperationLogs(logResponse.items);
      } catch {
        setOperationLogs([]);
      }
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载线索详情失败"
      );
    } finally {
      setLoading(false);
    }
  };

  const openSignedContractInitiation = async (order: COrderItem) => {
    if (!order.contractId) return;
    try {
      const contract = await fetchCContractDetail(order.contractId);
      setSignInitiation({
        contract,
        signUrl: "",
        expiresAt: contract.signUrlExpiresAt,
      });
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载合同签署信息失败");
    }
  };

  async function openPaymentOrder(order: COrderItem) {
    try {
      const paymentAmount = orderOnlinePaymentAmount(order);
      await checkCDealPaymentQrCode(order.id, {
        amountCent: paymentAmount ? Math.round(paymentAmount * 100) : undefined,
        expireMinutes: 30,
      });
      setPaymentOrder(order);
      return true;
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "当前订单不支持在线支付");
      return false;
    }
  }

  useEffect(() => {
    void loadData();
  }, [id]);

  const submitEdit = async (payload: CLeadFormPayload) => {
    if (!lead) return;
    setSubmitting(true);
    try {
      await updateCLead(lead.id, payload);
      messageApi.success("线索已更新");
      setEditOpen(false);
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "更新失败");
    } finally {
      setSubmitting(false);
    }
  };

  const submitAssign = async () => {
    if (!lead) return;
    const values = await assignForm.validateFields();
    setSubmitting(true);
    try {
      await assignCLead(lead.id, values);
      messageApi.success("线索已转移");
      setAssignOpen(false);
      assignForm.resetFields();
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "转移失败");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title={
          <Space split={<span className="text-slate-300">|</span>} wrap>
            <Link
              className="prototype-link inline-flex items-center gap-2 text-sm font-normal"
              to="/crm/leads"
            >
              <i className="bi bi-arrow-left" />
              返回列表
            </Link>
            <span>线索详情</span>
            <span className="text-sm font-normal text-slate-500">
              X{String(lead?.id || id || "").padStart(6, "0")}
            </span>
          </Space>
        }
        actions={
          <Space wrap>
            <PermissionControl permission="crm:c-lead:assign-manage">
              <Button
                icon={<i className="bi bi-arrow-repeat" />}
                onClick={() => setAssignOpen(true)}
              >
                转移
              </Button>
            </PermissionControl>
            <PermissionControl permission="crm:c-lead:release">
              <Button
                danger
                icon={<i className="bi bi-archive" />}
                loading={loading}
                onClick={async () => {
                  if (!lead) return;
                  await releaseCLead(lead.id, {
                    reason: "详情页手动退回公海",
                    poolMethod: "returned",
                  });
                  messageApi.success("已退回公海");
                  await loadData();
                }}
              >
                退回公海
              </Button>
            </PermissionControl>
            <PermissionControl permission="crm:c-deal:create">
              <Button
                type="primary"
                icon={<i className="bi bi-check-circle" />}
                onClick={() => setDealOpen(true)}
              >
                确认成交
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      <div className="crm-action-panel">
        <PermissionControl permission="crm:c-lead:follow">
          <Button
            type="primary"
            ghost
            icon={<i className="bi bi-chat-dots" />}
            onClick={() => setFollowOpen(true)}
          >
            添加跟进
          </Button>
        </PermissionControl>
        <PermissionControl permission="crm:c-lead:reminder">
          <Button
            icon={<i className="bi bi-calendar" />}
            onClick={() => setReminderOpen(true)}
          >
            设置提醒
          </Button>
        </PermissionControl>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(320px,1fr)]">
        <div>
          <DetailSection
            title="基本信息"
            icon="bi bi-person"
            action={
              <PermissionControl permission="crm:c-lead:update">
                <Button
                  size="small"
                  icon={<i className="bi bi-pencil" />}
                  onClick={() => setEditOpen(true)}
                >
                  编辑
                </Button>
              </PermissionControl>
            }
          >
            <InfoGrid
              items={[
                { label: "客户姓名", value: lead?.leadName },
                { label: "联系电话", value: lead?.phone },
                { label: "微信号", value: lead?.wechat },
                {
                  label: "性别",
                  value: enumLabel(fieldOptions, "SEX", lead?.sex),
                },
                {
                  label: "年龄",
                  value: lead?.age ? `${lead.age}岁` : undefined,
                },
                {
                  label: "所在地区",
                  value: leadRegion !== "-" ? leadRegion : lead?.address,
                },
                { label: "工作单位", value: lead?.companyName },
                { label: "职务", value: lead?.profession },
                { label: "线索标签", node: renderCrmTags(lead?.tags) },
              ]}
            />
          </DetailSection>

          <DetailSection title="意向信息" icon="bi bi-bullseye">
            <InfoGrid
              items={[
                { label: "意向证书", value: lead?.profession },
                {
                  label: "意向班型",
                  value: enumLabel(
                    fieldOptions,
                    "MEDIA_SOURCE",
                    lead?.mediaSource
                  ),
                },
                {
                  label: "意向度",
                  node: (
                    <StatusTag
                      variant="danger"
                      label={
                        enumLabel(
                          fieldOptions,
                          "CLUE_LEVEL",
                          lead?.clueLevel
                        ) || String(textOrDash(lead?.intentionLevel))
                      }
                    />
                  ),
                },
                { label: "预算范围", value: "-" },
                { label: "决策因素", value: "-" },
                {
                  label: "来源渠道",
                  node: (
                    <StatusTag
                      variant="info"
                      label={enumLabel(
                        fieldOptions,
                        "CLUE_CHANNEL",
                        lead?.channel || lead?.sourceCode
                      )}
                    />
                  ),
                },
                {
                  label: "来源详情",
                  value: enumLabel(
                    fieldOptions,
                    "CLUE_CHANNEL_DETAIL",
                    lead?.channelDetail
                  ),
                },
              ]}
            />
          </DetailSection>

          <DetailSection
            title="跟进记录"
            icon="bi bi-clock-history"
            action={
              <PermissionControl permission="crm:c-lead:follow">
                <Button
                  type="primary"
                  size="small"
                  icon={<i className="bi bi-plus" />}
                  onClick={() => setFollowOpen(true)}
                >
                  添加跟进
                </Button>
              </PermissionControl>
            }
          >
            <FollowTimeline
              records={detail?.followRecords ?? []}
              onViewDetail={setFollowDetailRecord}
            />
          </DetailSection>

          <DetailSection title="操作日志" icon="bi bi-journal-check">
            <OperationTimeline records={operationRecords} />
          </DetailSection>
        </div>

        <aside>
          <DetailSection title="状态信息" icon="bi bi-info-circle">
            <InfoGrid
              columns="two"
              items={[
                {
                  label: "线索阶段",
                  node: (
                    <span
                      className="inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium"
                      style={{
                        background: stageMeta?.color ? `${stageMeta.color}22` : "#eff6ff",
                        color: stageMeta?.color || "#2563eb",
                      }}
                    >
                      {enumLabel(fieldOptions, "CLUE_STAGE", lead?.stage)}
                    </span>
                  ),
                },
                {
                  label: "跟进状态",
                  node: (
                    <StatusTag
                      variant={
                        lead?.followStatus === "in_progress"
                          ? "success"
                          : "warning"
                      }
                      label={enumLabel(
                        fieldOptions,
                        "FOLLOW_STATUS",
                        lead?.followStatus || "pending"
                      )}
                    />
                  ),
                },
                {
                  label: "成交状态",
                  node: (
                    <StatusTag
                      variant={isDealLead(lead) ? "success" : "warning"}
                      label={leadDealStatusLabel(lead)}
                    />
                  ),
                },
                { label: "归属销售", value: lead?.ownerName },
                { label: "创建时间", value: dateTimeOrDash(lead?.createdAt) },
                {
                  label: "最近跟进",
                  value: dateTimeOrDash(lead?.lastFollowTime),
                },
                {
                  label: "跟进次数",
                  value: lead?.followCount ? `${lead.followCount}次` : "0次",
                },
                {
                  label: "下次跟进",
                  value: dateTimeOrDash(lead?.nextFollowTime),
                },
                { label: "线索标签", node: renderCrmTags(lead?.tags) },
              ]}
            />
          </DetailSection>

          <DetailSection title="成交订单" icon="bi bi-receipt">
            <DealOrderList orders={detail?.dealOrders ?? []} onOpen={setOrderDetail} />
          </DetailSection>

          <DetailSection title="关联客户" icon="bi bi-person-check">
            <RelatedCustomerSection detail={detail} />
          </DetailSection>

          <DetailSection title="关联学员" icon="bi bi-mortarboard">
            <RelatedStudentSection detail={detail} />
          </DetailSection>

          <DetailSection title="转介绍信息" icon="bi bi-share">
            <InfoGrid
              columns="one"
              items={[
                { label: "推荐人", value: "-" },
                { label: "合伙人", value: "-" },
              ]}
            />
          </DetailSection>

          <DetailSection title="备注" icon="bi bi-journal-text">
            <div className="min-h-[64px] text-sm leading-7 text-slate-700">
              {textOrDash(lead?.remark)}
            </div>
          </DetailSection>
        </aside>
      </div>

      <FollowRecordModal
        open={followOpen}
        onCancel={() => setFollowOpen(false)}
        onSubmit={async (payload) => {
          if (!id) return;
          await createCLeadFollowRecord(Number(id), payload);
          messageApi.success("跟进已记录");
          setFollowOpen(false);
          await loadData();
        }}
      />
      <Modal
        title="跟进记录详情"
        open={Boolean(followDetailRecord)}
        onCancel={() => setFollowDetailRecord(null)}
        footer={null}
        width={720}
      >
        {followDetailRecord ? (
          <div className="crm-follow-detail-modal">
            <InfoGrid
              columns="two"
              items={[
                {
                  label: "跟进方式",
                  value: enumLabel(
                    {},
                    "FOLLOW_WAY",
                    followDetailRecord.followWay ||
                      followDetailRecord.recordType ||
                      "other"
                  ),
                },
                {
                  label: "跟进人",
                  value: followDetailRecord.creatorName || "系统",
                },
                {
                  label: "跟进时间",
                  value: dateTimeOrDash(followDetailRecord.createdAt),
                },
                {
                  label: "下次跟进",
                  value: dateTimeOrDash(followDetailRecord.nextFollowTime),
                },
              ]}
            />
            {followDetailRecord.nextAction ? (
              <div className="mt-4">
                <div className="crm-info-label">下一步</div>
                <div className="crm-info-value">
                  {followDetailRecord.nextAction}
                </div>
              </div>
            ) : null}
            <div className="mt-4">
              <div className="crm-info-label">跟进内容</div>
              <div className="crm-follow-detail-content">
                {renderFollowMarkdown(followDetailRecord.content)}
              </div>
            </div>
          </div>
        ) : null}
      </Modal>
      <COrderDetailDrawer
        open={Boolean(orderDetail)}
        order={orderDetail}
        onClose={() => setOrderDetail(null)}
        onPay={(order) => void openPaymentOrder(order)}
      />
      <ChinaumsPaymentModal
        open={Boolean(paymentOrder)}
        order={paymentOrder}
        paymentAmount={paymentOrder ? orderOnlinePaymentAmount(paymentOrder) : undefined}
        paymentTitle={orderOnlinePaymentTitle(paymentOrder)}
        onClose={() => setPaymentOrder(null)}
        onViewSignedContract={(order) => void openSignedContractInitiation(order)}
        onPaid={async () => {
          await loadData();
          setPaymentOrder(null);
          setOrderDetail(null);
          messageApi.success("订单支付成功");
        }}
      />
      <SignInitiationModal
        value={signInitiation}
        onClose={() => setSignInitiation(null)}
        onNextPayment={() => setSignInitiation(null)}
      />

      <ReminderModal
        open={reminderOpen}
        bizType="c_lead"
        bizId={lead?.id}
        bizTitle={lead?.leadName}
        title="线索跟进提醒"
        defaultContent={
          lead?.reminderContent ||
          (lead?.leadName ? `请按计划跟进线索：${lead.leadName}` : undefined)
        }
        defaultReminderTime={lead?.nextFollowTime}
        defaultReceiverId={lead?.ownerId || currentUser?.id}
        receiverOptions={users}
        onCancel={() => setReminderOpen(false)}
        onSuccess={loadData}
      />

      <LeadFormModal
        open={editOpen}
        loading={submitting}
        initialValues={lead ?? null}
        users={users}
        currentUser={currentUser}
        ownerScopeType={ownerScopeType}
        fieldOptions={fieldOptions}
        tagOptionGroups={tagOptionGroups}
        onCancel={() => setEditOpen(false)}
        onSubmit={submitEdit}
      />
      {lead ? (
        <ConfirmDealModal
          open={dealOpen}
          loading={submitting}
          sourceType="lead"
          sourceId={lead.id}
          fieldOptions={fieldOptions}
          initialValues={{
            customerName: lead.leadName,
            phone: lead.phone,
            sex: lead.sex,
            wechat: lead.wechat,
            education: lead.education,
            city: lead.city,
            address: lead.address,
          }}
          onCancel={() => setDealOpen(false)}
          onSubmit={async (payload) => {
            setSubmitting(true);
            try {
              const result = await confirmCDeal(payload);
              const autoPaymentOrder = hasPermission(user, "crm:c-deal:pay")
                ? orderForAutoOnlinePayment(result.order, payload, result.requiresApproval)
                : null;
              showCOrderHeadTeacherWechatModal(result.order);
              messageApi.success(result.requiresApproval ? "成交已确认，待审批" : autoPaymentOrder ? "成交已确认，已进入在线支付" : "成交已确认");
              setDealOpen(false);
              if (autoPaymentOrder) {
                void openPaymentOrder(autoPaymentOrder);
                await loadData();
              } else {
                navigate("/crm/deals", {
                  state: {
                    openOrder: {
                      ...result.order,
                      paymentBusinessSubjectId: payload.dealPayMethod !== "BANK_TRANSFER" && payload.dealPayMethod !== "FREE_SERVICE" ? payload.businessSubjectId : undefined,
                    },
                  },
                });
              }
            } catch (error) {
              messageApi.error(
                error instanceof Error ? error.message : "确认成交失败"
              );
            } finally {
              setSubmitting(false);
            }
          }}
        />
      ) : null}

      <Modal
        destroyOnHidden
        open={assignOpen}
        title="转移线索"
        confirmLoading={submitting}
        onCancel={() => setAssignOpen(false)}
        onOk={submitAssign}
      >
        <Form
          form={assignForm}
          layout="vertical"
          onKeyDown={submitOnEnter(submitAssign)}
        >
          <Form.Item
            label="接收销售"
            name="ownerId"
            rules={[{ required: true, message: "请选择接收销售" }]}
          >
            <Select options={userOptions(users)} placeholder="请选择接收销售" />
          </Form.Item>
          <Form.Item label="转移说明" name="reason">
            <Input.TextArea rows={3} placeholder="请输入转移原因" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

export default LeadDetailPage;
