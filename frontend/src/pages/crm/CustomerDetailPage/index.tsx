import { type ReactNode, useEffect, useMemo, useState } from "react";
import { Button, Empty, Spin, Tabs, Tooltip, message, type TableColumnsType } from "antd";
import { Link, useNavigate, useParams } from "react-router-dom";
import DataTable from "@/components/DataTable";
import PermissionControl from "@/components/auth/PermissionControl";
import useAuth from "@/components/auth/useAuth";
import { hasPermission } from "@/components/auth/permission";
import FollowRecordModal from "@/components/crm/FollowRecordModal";
import ReminderModal from "@/components/ReminderModal";
import StatusTag from "@/components/StatusTag";
import COrderStatusTag from "@/components/COrderStatusTag";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import {
  checkCDealPaymentQrCode,
  confirmCDeal,
  createCCustomerFollowRecord,
  fetchCContractDetail,
  fetchCCrmMetaOptions,
  fetchCFieldOptions,
  fetchCCustomerDetail,
  type CContractSignInitiation,
  type CCustomerDetailResponse,
  type CConfirmDealPayload,
  type FieldOptionGroups,
  type CLeadItem,
  type COrderItem,
  type FollowRecordItem,
  type OptionItem,
} from "@/api/crm";
import {
  fetchAiPhoneCustomerLeadMatchDetail,
  type AiPhoneCustomerDetail,
  type AiPhoneCustomerLeadItem,
} from "@/api/aiPhone";
import { formatCurrency } from "@/components/crm/crmShared";
import COrderDetailDrawer from "@/pages/crm/components/COrderDetailDrawer";
import ChinaumsPaymentModal from "@/pages/crm/components/ChinaumsPaymentModal";
import SignInitiationModal from "@/pages/crm/CContractListPage/SignInitiationModal";
import AiCustomerDetailView from "@/pages/aiPhone/components/AiCustomerDetailView";
import { renderFollowMarkdown } from "../followMarkdown";
import "@/styles/common.css";
import "../detail.css";
import {
  ClueLevelBadge,
  ConfirmDealModal,
  dateTimeOrDash,
  enumLabel,
  regionOrDash,
  renderCrmTags,
  textOrDash,
} from "../cCrmShared";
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
  columns = "two",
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
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <section className="crm-detail-section">
      <div className="crm-detail-section-header">
        <div className="crm-detail-section-title">{title}</div>
      </div>
      <div className="crm-detail-section-body">{children}</div>
    </section>
  );
}

function FollowTimeline({ records }: { records: FollowRecordItem[] }) {
  if (!records.length) {
    return <Empty description="暂无跟进记录" />;
  }
  return (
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
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

function LeadCard({
  lead,
  fieldOptions,
}: {
  lead: CLeadItem;
  fieldOptions: FieldOptionGroups;
}) {
  const clueLevelLabel = enumLabel(fieldOptions, "CLUE_LEVEL", lead.clueLevel);
  const isDeal = lead.conversionStatus === "DEAL" || Boolean(lead.convertedCustomerId);
  const levelClass = clueLevelLabel.includes("高")
    ? "high"
    : clueLevelLabel.includes("低")
    ? "low"
    : "";
  return (
    <div className={`crm-lead-card ${levelClass}`}>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <Link
          className="prototype-link text-base font-semibold"
          to={`/crm/leads/${lead.id}`}
        >
          {lead.profession || lead.leadName}
        </Link>
        <ClueLevelBadge
          value={lead.clueLevel}
          label={clueLevelLabel === "-" ? "未标记" : clueLevelLabel}
        />
      </div>
      {isDeal ? (
        <div className="mb-2 inline-flex items-center rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">
          已成交{lead.convertedAt ? ` · ${dateTimeOrDash(lead.convertedAt)}` : ""}
        </div>
      ) : (
        <div className="mb-2 inline-flex items-center rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-500">
          未成交
        </div>
      )}
      <div className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-slate-500">
        <span>
          来源：
          {enumLabel(
            fieldOptions,
            "CLUE_CHANNEL",
            lead.channel || lead.sourceCode
          )}
        </span>
        <span>创建：{dateTimeOrDash(lead.createdAt)}</span>
        <span>归属：{textOrDash(lead.ownerName)}</span>
        <span>阶段：{enumLabel(fieldOptions, "CLUE_STAGE", lead.stage)}</span>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <StatusTag
          variant={lead.followStatus === "in_progress" ? "success" : "warning"}
          label={enumLabel(
            fieldOptions,
            "FOLLOW_STATUS",
            lead.followStatus || "pending"
          )}
        />
        <span className="text-xs text-slate-500">
          最近跟进：{dateTimeOrDash(lead.lastFollowTime)}
        </span>
      </div>
    </div>
  );
}

function DealOrderList({
  detail,
  onOpen,
  onPay,
}: {
  detail: CCustomerDetailResponse | null;
  onOpen: (order: COrderItem) => void;
  onPay: (order: COrderItem) => void;
}) {
  const orders = detail?.dealOrders ?? [];
  const columns: TableColumnsType<COrderItem> = [
    { title: "订单编号", dataIndex: "orderNo", width: 210 },
    {
      title: "学员",
      dataIndex: "customerName",
      width: 150,
      render: (_, record) => (
        <StudentProfilePopover
          studentId={record.studentId}
          name={record.customerName}
          phone={record.phone}
        />
      ),
    },
    {
      title: "报名项目",
      dataIndex: "productName",
      width: 220,
      ellipsis: { showTitle: false },
      render: (value?: string) => (
        <Tooltip placement="topLeft" title={value || "-"}>
          <span>{value || "-"}</span>
        </Tooltip>
      ),
    },
    {
      title: "成交金额",
      dataIndex: "amount",
      width: 120,
      render: (value?: number) => (
        <span className="font-semibold text-emerald-600">
          {formatCurrency(value)}
        </span>
      ),
    },
    { title: "已收金额", dataIndex: "paidAmount", width: 120, render: formatCurrency },
    {
      title: "订单状态",
      dataIndex: "status",
      width: 150,
      render: (value: string | undefined, record) => (
        <COrderStatusTag
          status={value}
          refundStatus={record.refundStatus}
          orderEffectStatus={record.orderEffectStatus}
          orderEffectReason={record.orderEffectReason}
          paidAmount={record.paidAmount}
          refundedAmount={record.refundedAmount}
          depositEnabled={record.depositEnabled}
        />
      ),
    },
    {
      title: "支付状态",
      dataIndex: "paymentStatus",
      width: 120,
      render: (value?: string) => enumLabel({}, "C_PAYMENT_STATUS", value),
    },
    { title: "创建时间", dataIndex: "createdAt", width: 170, render: dateTimeOrDash },
    { title: "支付时间", dataIndex: "paidAt", width: 170, render: dateTimeOrDash },
    {
      title: "操作",
      key: "actions",
      width: 170,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <Button
            size="small"
            color="default"
            variant="filled"
            onClick={() => onOpen(record)}
          >
            查看
          </Button>
          {canShowCOrderOnlinePay(record) ? (
            <Button
              size="small"
              type="primary"
              onClick={() => onPay(record)}
            >
              继续支付
            </Button>
          ) : null}
        </div>
      ),
    },
  ];

  return (
    <DataTable<COrderItem>
      rowKey="id"
      columns={columns}
      dataSource={orders}
      pagination={false}
      locale={{ emptyText: <Empty description="暂无成交订单" /> }}
      scroll={{ x: 1390 }}
    />
  );
}

function ContractList({ detail }: { detail: CCustomerDetailResponse | null }) {
  const contracts = detail?.contracts ?? [];
  if (!contracts.length) return <Empty description="暂无合同" />;
  return (
    <div className="space-y-3">
      {contracts.map((contract) => (
        <div key={contract.id} className="rounded-[8px] border border-slate-100 bg-white px-3 py-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-slate-800">{contract.contractName}</span>
            <StatusTag
              variant={contract.status === "APPROVED" || contract.status === "ACTIVE" ? "success" : "warning"}
              label={enumLabel({}, "C_CONTRACT_STATUS", contract.status)}
            />
          </div>
          <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
            <span>合同：{contract.contractNo}</span>
            <span>订单：{contract.orderNo || "-"}</span>
            <span>金额：{formatCurrency(contract.amount)}</span>
            <span>签署：{enumLabel({}, "C_SIGN_STATUS", contract.signStatus)}</span>
          </div>
        </div>
      ))}
    </div>
  );
}

function CustomerDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [messageApi, contextHolder] = message.useMessage();
  const [detail, setDetail] = useState<CCustomerDetailResponse | null>(null);
  const [fieldOptions, setFieldOptions] = useState<FieldOptionGroups>({});
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [currentUser, setCurrentUser] = useState<OptionItem | null>(null);
  const [followOpen, setFollowOpen] = useState(false);
  const [reminderOpen, setReminderOpen] = useState(false);
  const [dealOpen, setDealOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [activeTab, setActiveTab] = useState("basic");
  const [orderDetail, setOrderDetail] = useState<COrderItem | null>(null);
  const [paymentOrder, setPaymentOrder] = useState<COrderItem | null>(null);
  const [signInitiation, setSignInitiation] = useState<CContractSignInitiation | null>(null);
  const [aiLeadLoading, setAiLeadLoading] = useState(false);
  const [aiLeadMatch, setAiLeadMatch] = useState<{
    matched: boolean;
    matchedCount: number;
    detail: AiPhoneCustomerDetail | null;
    lead: AiPhoneCustomerLeadItem | null;
  } | null>(null);
  const customer = detail?.customer;
  const customerRegion = regionOrDash(customer?.city);
  const latestStudentOrder = detail?.dealOrders?.find((order) => order.studentId) ?? null;

  const loadData = async () => {
    if (!id) return;
    try {
      const [detailResponse, fieldOptionResponse, meta] = await Promise.all([
        fetchCCustomerDetail(Number(id)),
        fetchCFieldOptions(),
        fetchCCrmMetaOptions(),
      ]);
      setDetail(detailResponse);
      setFieldOptions(fieldOptionResponse);
      setUsers(meta.customerUsers);
      setCurrentUser(meta.currentUser);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载客户详情失败"
      );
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

  const loadAiLeadMatch = async (phone?: string | null) => {
    if (!phone) {
      setAiLeadMatch({ matched: false, matchedCount: 0, detail: null, lead: null });
      return;
    }
    setAiLeadLoading(true);
    try {
      setAiLeadMatch(await fetchAiPhoneCustomerLeadMatchDetail(phone));
    } catch (error) {
      setAiLeadMatch(null);
      messageApi.error(error instanceof Error ? error.message : "加载AI客户线索失败");
    } finally {
      setAiLeadLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [id]);

  useEffect(() => {
    if (customer?.phone) {
      void loadAiLeadMatch(customer.phone);
    } else if (detail) {
      setAiLeadMatch({ matched: false, matchedCount: 0, detail: null, lead: null });
    }
  }, [customer?.phone, detail]);

  const basicItems = useMemo(
    () => [
      { label: "客户姓名", value: customer?.customerName },
      {
        label: "客户类型",
        value: enumLabel(fieldOptions, "CLIENT_TYPE", customer?.customerType),
      },
      { label: "手机号", value: customer?.phone },
      { label: "微信号", value: customer?.wechat },
      {
        label: "来源渠道",
        value: enumLabel(fieldOptions, "CLUE_SOURCE", customer?.sourceCode),
      },
      {
        label: "所在地区",
        value: customerRegion !== "-" ? customerRegion : customer?.address,
      },
      { label: "意向证书", value: "-" },
      { label: "意向班型", value: "-" },
      { label: "预算范围", value: "-" },
      { label: "决策因素", value: "-" },
      { label: "预计成交金额", value: "-" },
      { label: "创建时间", value: dateTimeOrDash(customer?.createdAt) },
    ],
    [customer, customerRegion, fieldOptions]
  );
  const dealInitialValues = useMemo<Partial<CConfirmDealPayload>>(
    () => {
      if (!customer) return {};
      if (latestStudentOrder?.studentId) {
        return {
          studentDealMode: "EXISTING",
          studentId: latestStudentOrder.studentId,
          customerName: latestStudentOrder.customerName || customer.customerName,
          phone: latestStudentOrder.phone || customer.phone,
          sex: customer.sex,
          wechat: customer.wechat,
          education: customer.education,
          city: customer.city,
          address: customer.address,
        };
      }
      return {
        customerName: customer.customerName,
        phone: customer.phone,
        sex: customer.sex,
        wechat: customer.wechat,
        education: customer.education,
        city: customer.city,
        address: customer.address,
      };
    },
    [customer, latestStudentOrder],
  );

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <div className="mb-4">
        <Link
          className="prototype-link inline-flex items-center gap-2 text-sm"
          to="/crm/customers"
        >
          <i className="bi bi-arrow-left" />
          返回客户列表
        </Link>
      </div>

      <div className="crm-customer-header">
        <div className="crm-customer-avatar">
          {(customer?.customerName || "客").slice(0, 1)}
        </div>
        <div className="crm-customer-basic">
          <div className="crm-customer-name">
            {customer?.customerName || "客户详情"}
          </div>
          <div className="crm-customer-tags">
            <StatusTag
              variant="warning"
              label={
                enumLabel(
                  fieldOptions,
                  "CUSTOMER_LIFECYCLE",
                  customer?.lifecycleStage
                ) === "-"
                  ? "未分层"
                  : enumLabel(
                      fieldOptions,
                      "CUSTOMER_LIFECYCLE",
                      customer?.lifecycleStage
                    )
              }
            />
            <StatusTag
              variant="info"
              label={
                enumLabel(
                  fieldOptions,
                  "CLIENT_TYPE",
                  customer?.customerType
                ) === "-"
                  ? "个人客户"
                  : enumLabel(
                      fieldOptions,
                      "CLIENT_TYPE",
                      customer?.customerType
                    )
              }
            />
            {customer?.sourceCode ? (
              <StatusTag
                variant="success"
                label={enumLabel(
                  fieldOptions,
                  "CLUE_SOURCE",
                  customer.sourceCode
                )}
              />
            ) : null}
            {renderCrmTags(customer?.tags)}
          </div>
          <div className="crm-customer-contact">
            <span>
              <i className="bi bi-telephone mr-1" />
              {textOrDash(customer?.phone)}
            </span>
            <span>
              <i className="bi bi-wechat mr-1" />
              {textOrDash(customer?.wechat)}
            </span>
            <span>
              <i className="bi bi-geo-alt mr-1" />
              {regionOrDash(customer?.city)}
            </span>
            <span>
              <i className="bi bi-clock mr-1" />
              创建于 {dateTimeOrDash(customer?.createdAt)}
            </span>
          </div>
        </div>
        <div className="crm-customer-actions">
          <PermissionControl permission="crm:c-customer:follow">
            <Button
              type="primary"
              icon={<i className="bi bi-chat-dots" />}
              onClick={() => setFollowOpen(true)}
            >
              添加跟进
            </Button>
          </PermissionControl>
          <PermissionControl permission="crm:c-customer:reminder">
            <Button
              icon={<i className="bi bi-calendar" />}
              onClick={() => setReminderOpen(true)}
            >
              设置提醒
            </Button>
          </PermissionControl>
          <PermissionControl permission="crm:c-deal:create">
            <Button
              type="primary"
              icon={<i className="bi bi-check-circle" />}
              onClick={() => setDealOpen(true)}
            >
              发起成交
            </Button>
          </PermissionControl>
        </div>
      </div>

      <div className="crm-customer-tabs">
        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          items={[
            { key: "basic", label: "基本信息" },
            {
              key: "leads",
              label: `关联线索 ${
                detail?.relatedLeads?.length
                  ? `(${detail.relatedLeads.length})`
                  : ""
              }`,
            },
            {
              key: "orders",
              label: `订单 ${
                detail?.dealOrders?.length ? `(${detail.dealOrders.length})` : ""
              }`,
            },
            {
              key: "aiLead",
              label: `AI客户线索 ${
                aiLeadMatch?.matchedCount ? `(${aiLeadMatch.matchedCount})` : ""
              }`,
            },
            { key: "follow", label: "跟进记录" },
            {
              key: "contract",
              label: `合同 ${detail?.contracts?.length ? `(${detail.contracts.length})` : ""}`,
            },
          ]}
        />
      </div>

      {activeTab === "basic" ? (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(320px,1fr)]">
          <DetailSection title="基本信息">
            <InfoGrid items={basicItems} />
          </DetailSection>
          <DetailSection title="跟进信息">
            <InfoGrid
              columns="one"
              items={[
                { label: "归属销售", value: customer?.ownerName },
                {
                  label: "跟进状态",
                  node: (
                    <StatusTag
                      variant="success"
                      label={
                        customer?.status === "ACTIVE"
                          ? "待成交"
                          : enumLabel(
                              fieldOptions,
                              "CUSTOMER_STATUS",
                              customer?.status
                            )
                      }
                    />
                  ),
                },
                {
                  label: "跟进次数",
                  value: detail?.followRecords?.length
                    ? `${detail.followRecords.length}次`
                    : "0次",
                },
                {
                  label: "最近跟进",
                  value: dateTimeOrDash(customer?.lastFollowTime),
                },
                {
                  label: "下次跟进",
                  value: dateTimeOrDash(customer?.nextFollowTime),
                },
              ]}
            />
          </DetailSection>
        </div>
      ) : null}

      {activeTab === "leads" ? (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(320px,1fr)]">
          <DetailSection
            title={`关联线索 共 ${detail?.relatedLeads?.length ?? 0} 条`}
          >
            {detail?.relatedLeads?.length ? (
              detail.relatedLeads.map((lead) => (
                <LeadCard
                  key={lead.id}
                  lead={lead}
                  fieldOptions={fieldOptions}
                />
              ))
            ) : (
              <Empty description="暂无关联线索" />
            )}
          </DetailSection>
          <div>
            <DetailSection title="基本信息">
              <InfoGrid columns="one" items={basicItems.slice(1, 8)} />
            </DetailSection>
            <DetailSection title="跟进信息">
              <InfoGrid
                columns="one"
                items={[
                  { label: "归属销售", value: customer?.ownerName },
                  {
                    label: "跟进状态",
                    node: (
                      <StatusTag
                        variant="success"
                        label={
                          customer?.status === "ACTIVE"
                            ? "待成交"
                            : enumLabel(
                                fieldOptions,
                                "CUSTOMER_STATUS",
                                customer?.status
                              )
                        }
                      />
                    ),
                  },
                  {
                    label: "跟进次数",
                    value: detail?.followRecords?.length
                      ? `${detail.followRecords.length}次`
                      : "0次",
                  },
                  {
                    label: "最近跟进",
                    value: dateTimeOrDash(customer?.lastFollowTime),
                  },
                  {
                    label: "下次跟进",
                    value: dateTimeOrDash(customer?.nextFollowTime),
                  },
                ]}
              />
            </DetailSection>
          </div>
        </div>
      ) : null}

      {activeTab === "follow" ? (
        <DetailSection title="跟进记录">
          <FollowTimeline records={detail?.followRecords ?? []} />
        </DetailSection>
      ) : null}

      {activeTab === "aiLead" ? (
        <DetailSection title="AI客户线索关联">
          {aiLeadLoading ? (
            <div className="flex min-h-[240px] items-center justify-center">
              <Spin tip="正在匹配AI客户线索" />
            </div>
          ) : aiLeadMatch?.detail ? (
            <div className="overflow-hidden rounded-[8px] border border-slate-100">
              <AiCustomerDetailView detail={aiLeadMatch.detail} />
            </div>
          ) : (
            <Empty description="暂无匹配的AI客户线索" />
          )}
        </DetailSection>
      ) : null}

      {activeTab === "contract" ? (
        <DetailSection title={`合同 共 ${detail?.contracts?.length ?? 0} 份`}>
          <ContractList detail={detail} />
        </DetailSection>
      ) : null}

      {activeTab === "orders" ? (
        <DetailSection title={`成交订单 共 ${detail?.dealOrders?.length ?? 0} 单`}>
          <DealOrderList
            detail={detail}
            onOpen={setOrderDetail}
            onPay={(order) => void openPaymentOrder(order)}
          />
        </DetailSection>
      ) : null}

      <FollowRecordModal
        open={followOpen}
        onCancel={() => setFollowOpen(false)}
        onSubmit={async (payload) => {
          if (!id) return;
          await createCCustomerFollowRecord(Number(id), payload);
          messageApi.success("跟进已记录");
          setFollowOpen(false);
          await loadData();
        }}
      />
      <ReminderModal
        open={reminderOpen}
        bizType="c_customer"
        bizId={customer?.id}
        bizTitle={customer?.customerName}
        title="客户跟进提醒"
        defaultContent={
          customer?.customerName
            ? `请按计划跟进客户：${customer.customerName}`
            : undefined
        }
        defaultReminderTime={customer?.nextFollowTime}
        defaultReceiverId={customer?.ownerId || currentUser?.id}
        receiverOptions={users}
        onCancel={() => setReminderOpen(false)}
        onSuccess={loadData}
      />
      {customer ? (
        <ConfirmDealModal
          open={dealOpen}
          loading={submitting}
          title="发起成交"
          sourceType="customer"
          sourceId={customer.id}
          fieldOptions={fieldOptions}
          lockStudentBinding={Boolean(latestStudentOrder?.studentId)}
          initialValues={dealInitialValues}
          onCancel={() => setDealOpen(false)}
          onSubmit={async (payload) => {
            setSubmitting(true);
            try {
              const result = await confirmCDeal(payload);
              const autoPaymentOrder = hasPermission(user, "crm:c-deal:pay")
                ? orderForAutoOnlinePayment(result.order, payload, result.requiresApproval)
                : null;
              showCOrderHeadTeacherWechatModal(result.order);
              messageApi.success(result.requiresApproval ? "成交已发起，待审批" : autoPaymentOrder ? "成交已发起，已进入在线支付" : "成交已发起");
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
                error instanceof Error ? error.message : "发起成交失败"
              );
            } finally {
              setSubmitting(false);
            }
          }}
        />
      ) : null}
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
    </div>
  );
}

export default CustomerDetailPage;
