import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  Empty,
  Form,
  Input,
  Modal,
  Progress,
  Spin,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import {
  ArrowLeft,
  Building2,
  CalendarDays,
  Download,
  FileText,
  FolderKanban,
  UserRound,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { submitBizApproval } from "@/api/approval";
import {
  allocateContractFundLedger,
  fetchContractFundLedgerAllocations,
  fetchContractDetail,
  fetchContractMatchableFundLedgers,
  fetchContractRelatedOrders,
  type FinanceFundLedgerAllocationItem,
  type FinanceFundLedgerItem,
  type COrderItem,
  type ContractDetailResponse,
  type ContractItem,
} from "@/api/crm";
import type { FileAsset } from "@/api/storage";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import PermissionControl from "@/components/auth/PermissionControl";
import InvoiceApprovalSubmitDrawer from "@/components/finance/InvoiceApprovalSubmitDrawer";
import StageTag from "@/components/crm/StageTag";
import { formatCurrency, formatDateTime } from "@/components/crm/crmShared";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import FilePreviewModal from "@/components/FilePreviewModal";
import Select from "@/components/Select";
import { enumLabel } from "../cCrmShared";
import "@/styles/common.css";
import "../detail.css";

type DetailItem = { label: string; value?: ReactNode };

const contractStatusToneMap: Record<
  string,
  "neutral" | "info" | "warning" | "success" | "danger"
> = {
  DRAFT: "neutral",
  PENDING_REVIEW: "warning",
  APPROVED: "warning",
  ACTIVE: "success",
  COMPLETED: "success",
  ARCHIVED: "success",
  TERMINATED: "danger",
  VOID: "danger",
};

const approvalStatusLabelMap: Record<string, string> = {
  RUNNING: "审批中",
  APPROVED: "已通过",
  REJECTED: "已驳回",
  CANCELED: "已撤回",
};

const approvalActionLabelMap: Record<string, string> = {
  SUBMIT: "提交审批",
  APPROVE: "审批通过",
  REJECT: "审批驳回",
  CANCEL: "撤回审批",
  TRANSFER: "转交审批",
};

/**
 * Return a short date text for date-only fields.
 */
function dateOrDash(value?: string | null) {
  if (!value) {
    return "-";
  }
  return value.includes("T") ? formatDateTime(value).slice(0, 10) : value;
}

/**
 * Return the effective contract period text.
 */
function buildContractPeriod(contract?: ContractItem | null) {
  if (!contract) {
    return "-";
  }
  if (contract.startDate && contract.endDate) {
    return `${dateOrDash(contract.startDate)} ~ ${dateOrDash(
      contract.endDate
    )}`;
  }
  return dateOrDash(contract.startDate || contract.endDate);
}

/**
 * Return safe percentage for contract payment progress.
 */
function getPaymentProgress(contract?: ContractItem | null) {
  if (!contract?.amount || contract.amount <= 0) {
    return 0;
  }
  const paidAmount = contract.paidAmount || 0;
  return Math.min(
    100,
    Math.max(0, Math.round((paidAmount / contract.amount) * 100))
  );
}

/**
 * Format file size into a compact Chinese display.
 */
function formatFileSize(size?: number) {
  if (!size) {
    return "大小未知";
  }
  if (size >= 1024 * 1024) {
    return `${(size / 1024 / 1024).toFixed(1)}MB`;
  }
  if (size >= 1024) {
    return `${Math.round(size / 1024)}KB`;
  }
  return `${size}B`;
}

/**
 * Render one reusable detail card matching the contract prototype.
 */
function DetailCard({
  title,
  action,
  children,
  className = "",
}: {
  title: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`crm-contract-detail-card ${className}`}>
      <div className="crm-detail-section-header">
        <div className="crm-detail-section-title">{title}</div>
        {action}
      </div>
      <div className="crm-detail-section-body">{children}</div>
    </section>
  );
}

/**
 * Render label/value details in a responsive single-column grid by default.
 */
function DetailGrid({ items }: { items: DetailItem[] }) {
  return (
    <div className="crm-info-grid one">
      {items.map((item) => (
        <div key={item.label}>
          <div className="crm-info-label">{item.label}</div>
          <div className="crm-info-value">{item.value || "-"}</div>
        </div>
      ))}
    </div>
  );
}

/**
 * Render a table-friendly status tag for contract status.
 */
function ContractStatusTag({ contract }: { contract?: ContractItem | null }) {
  const status = contract?.status || "";
  return (
    <StageTag
      label={contract?.statusLabel || status || "-"}
      tone={contractStatusToneMap[status] || "info"}
    />
  );
}

/**
 * Render the enterprise contract detail page.
 */
function ContractDetailPage() {
  const { id } = useParams();
  const contractId = Number(id);
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [detail, setDetail] = useState<ContractDetailResponse | null>(null);
  const [fundAllocations, setFundAllocations] = useState<FinanceFundLedgerAllocationItem[]>([]);
  const [allocateOpen, setAllocateOpen] = useState(false);
  const [allocateLoading, setAllocateLoading] = useState(false);
  const [matchableLedgers, setMatchableLedgers] = useState<FinanceFundLedgerItem[]>([]);
  const [orderModalOpen, setOrderModalOpen] = useState(false);
  const [orderModalLoading, setOrderModalLoading] = useState(false);
  const [orderModalRows, setOrderModalRows] = useState<COrderItem[]>([]);
  const [orderModalPage, setOrderModalPage] = useState(1);
  const [orderModalPageSize, setOrderModalPageSize] = useState(10);
  const [orderModalTotal, setOrderModalTotal] = useState(0);
  const [allocateForm] = Form.useForm<{ ledgerId?: number; remark?: string }>();
  const [previewFile, setPreviewFile] = useState<FileAsset | null>(null);
  const [approvalOpen, setApprovalOpen] = useState(false);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();
  const [invoiceOpen, setInvoiceOpen] = useState(false);

  const contract = detail?.contract;
  const enterprise = detail?.enterprise;
  const primaryContact = detail?.primaryContact;
  const project = detail?.project;
  const products = detail?.products || [];
  const relatedOrders = detail?.relatedOrders || [];
  const relatedOrderTotal = detail?.relatedOrderTotal || 0;
  const channel = detail?.channel;
  const paidAmount = contract?.paidAmount || 0;
  const totalAmount = contract?.amount || 0;
  const pendingAmount = Math.max(0, totalAmount - paidAmount);
  const paymentProgress = getPaymentProgress(contract);
  const loadData = useCallback(async () => {
    if (!contractId) {
      return;
    }
    setLoading(true);
    try {
      const [response, allocationResponse] = await Promise.all([
        fetchContractDetail(contractId),
        fetchContractFundLedgerAllocations(contractId),
      ]);
      setDetail(response);
      setFundAllocations(allocationResponse);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载合同详情失败"
      );
    } finally {
      setLoading(false);
    }
  }, [contractId, messageApi]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const loadRelatedOrders = useCallback(
    async (page = orderModalPage, pageSize = orderModalPageSize) => {
      if (!contractId) {
        return;
      }
      setOrderModalLoading(true);
      try {
        const response = await fetchContractRelatedOrders(contractId, {
          page,
          pageSize,
        });
        setOrderModalRows(response.items);
        setOrderModalPage(response.page);
        setOrderModalPageSize(response.pageSize);
        setOrderModalTotal(response.total);
      } catch (error) {
        messageApi.error(
          error instanceof Error ? error.message : "加载关联订单学员失败"
        );
      } finally {
        setOrderModalLoading(false);
      }
    },
    [contractId, messageApi, orderModalPage, orderModalPageSize]
  );

  const openOrderModal = () => {
    setOrderModalOpen(true);
    void loadRelatedOrders(1, orderModalPageSize);
  };

  const paymentRows = useMemo(() => fundAllocations, [fundAllocations]);

  const paymentColumns: TableColumnsType<FinanceFundLedgerAllocationItem> = [
    { title: "流水号", dataIndex: "ledgerNo", width: 160 },
    { title: "关联订单", dataIndex: "sourceSnapshot", width: 150, render: (value?: Record<string, unknown>) => String(value?.orderNo || "-") },
    {
      title: "已匹配金额",
      dataIndex: "allocatedAmount",
      width: 140,
      render: (value?: number) => (
        <span className="font-semibold text-emerald-600">
          {formatCurrency(value)}
        </span>
      ),
    },
    { title: "流水金额", dataIndex: "ledgerAmount", width: 120, render: (value?: number) => formatCurrency(value) },
    { title: "剩余可匹配", dataIndex: "ledgerUnsettledAmount", width: 120, render: (value?: number) => formatCurrency(value) },
    { title: "到账账户", dataIndex: "accountName", width: 160 },
    { title: "交易对方", dataIndex: "counterpartyName", width: 160 },
    { title: "来源", dataIndex: "sourceSnapshot", width: 150, render: (value?: Record<string, unknown>) => value?.orderNo ? "订单成交匹配" : "渠道关联流水" },
    {
      title: "收款时间",
      dataIndex: "occurredAt",
      width: 170,
      render: (value?: string) => formatDateTime(value),
    },
  ];

  const openAllocateModal = async () => {
    try {
      const response = await fetchContractMatchableFundLedgers(contractId, { page: 1, pageSize: 10 });
      setMatchableLedgers(response.items);
      setAllocateOpen(true);
      allocateForm.resetFields();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载可关联流水失败");
    }
  };

  const submitAllocate = async () => {
    const values = await allocateForm.validateFields();
    if (!values.ledgerId) {
      messageApi.warning("请选择收款流水");
      return;
    }
    setAllocateLoading(true);
    try {
      await allocateContractFundLedger(contractId, values.ledgerId, {
        targetType: "CHANNEL",
        targetId: channel?.id || contractId,
        remark: values.remark,
      });
      messageApi.success("收款流水已关联到合同渠道");
      setAllocateOpen(false);
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "关联收款流水失败");
    } finally {
      setAllocateLoading(false);
    }
  };

  const orderColumns: TableColumnsType<COrderItem> = [
    {
      title: "订单编号",
      dataIndex: "orderNo",
      width: 160,
      render: (value?: string) => value || "-",
    },
    {
      title: "学员",
      dataIndex: "studentName",
      width: 170,
      render: (_, record) => (
        <StudentProfilePopover
          studentId={record.studentId}
          name={record.studentName || record.customerName}
          phone={record.phone}
        />
      ),
    },
    {
      title: "产品",
      dataIndex: "productName",
      width: 180,
      render: (value?: string) => value || "-",
    },
    {
      title: "成交金额",
      dataIndex: "amount",
      width: 120,
      render: (value?: number) => formatCurrency(value),
    },
    {
      title: "支付状态",
      dataIndex: "paymentStatus",
      width: 120,
      render: (value?: string) => enumLabel({}, "C_PAYMENT_STATUS", value),
    },
    {
      title: "创建时间",
      dataIndex: "createdAt",
      width: 170,
      render: (value?: string) => formatDateTime(value),
    },
  ];

  const productColumns: TableColumnsType<(typeof products)[number]> = [
    {
      title: "产品",
      dataIndex: "productNameSnapshot",
      width: 220,
      fixed: "left",
      render: (value?: string) => value || "-",
    },
    {
      title: "产品价格",
      dataIndex: "productPrice",
      width: 130,
      render: (value?: number) => formatCurrency(value),
    },
    {
      title: "合同价",
      dataIndex: "contractPrice",
      width: 130,
      render: (value?: number) => (
        <span className="font-semibold text-emerald-600">
          {formatCurrency(value)}
        </span>
      ),
    },
    {
      title: "备注",
      dataIndex: "remark",
      width: 180,
      render: (value?: string) => value || "-",
    },
  ];

  const approvalItems: DetailItem[] = (detail?.approvalRecords || []).map(
    (item) => ({
      label: item.instanceNo,
      value: (
        <div className="flex flex-col gap-1">
          <div className="flex items-center justify-between gap-2">
            <span className="font-medium text-slate-800">
              {item.currentNodeName || item.title}
            </span>
            <ApprovalStatusTag status={item.status} />
          </div>
          <span className="text-xs text-slate-500">
            {formatDateTime(
              item.latestActionAt ||
                item.finishedAt ||
                item.submittedAt ||
                item.createdAt
            )}
            {" · "}
            {approvalActionLabelMap[item.latestAction || ""] ||
              approvalStatusLabelMap[item.status] ||
              item.status}
          </span>
        </div>
      ),
    })
  );

  return (
    <div className="prototype-page-shell crm-contract-detail-page">
      {contextHolder}
      <div className="mb-4">
        <Link
          className="prototype-link inline-flex items-center gap-2 text-sm"
          to="/crm/contracts"
        >
          <ArrowLeft size={16} />
          返回合同列表
        </Link>
      </div>

      <Spin spinning={loading}>
        <div className="crm-contract-hero">
          <div className="min-w-0 flex-1">
            <div className="crm-contract-no">
              合同编号：{contract?.contractNo || "-"}
            </div>
            <div className="crm-contract-name">
              {contract?.contractName || "合同详情"}
            </div>
            <div className="crm-contract-meta">
              <span>
                <Building2 size={16} />
                {contract?.enterpriseName ||
                  enterprise?.enterpriseName ||
                  "未关联企业"}
              </span>
              <span>
                <CalendarDays size={16} />
                有效期：{buildContractPeriod(contract)}
              </span>
              <span>
                <UserRound size={16} />
                负责人：{contract?.ownerName || "-"}
              </span>
            </div>
          </div>
          <div className="crm-contract-hero-actions">
            <ContractStatusTag contract={contract} />
            {contract?.approvalSummary?.instance?.id ? (
              <button
                type="button"
                className="inline-flex cursor-pointer border-0 bg-transparent p-0"
                onClick={() => {
                  setApprovalInstanceId(contract.approvalSummary!.instance!.id);
                  setApprovalOpen(true);
                }}
              >
                <ApprovalStatusTag status={contract.approvalSummary.instance.status} />
              </button>
            ) : null}
            <PermissionControl permission="crm:contract:submit-approval">
              {contract && contract.approvalSummary?.canSubmit !== false ? (
                <Button
                  type="primary"
                  onClick={async () => {
                    try {
                      await submitBizApproval("crm_contract", contract.id, {
                        comment: "合同详情页提交审批",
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
                  {contract?.approvalSummary?.hasApproval
                    ? "重新提交"
                    : "提交审批"}
                </Button>
              ) : null}
            </PermissionControl>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
          <div className="min-w-0">
            <DetailCard title="合同条款">
              <div className="crm-contract-clause">
                {contract?.remark ? (
                  contract.remark
                ) : (
                  <>
                    <p>
                      <strong>第一条 合同范围</strong>
                    </p>
                    <p>
                      本合同围绕企业培训服务、项目交付及双方约定事项执行，具体内容以合同附件和审批记录为准。
                    </p>
                    <p>
                      <strong>第二条 金额及支付</strong>
                    </p>
                    <p>
                      合同总金额为 {formatCurrency(contract?.amount)}
                      ，当前已收款 {formatCurrency(contract?.paidAmount)}
                      ，待收款 {formatCurrency(pendingAmount)}。
                    </p>
                    <p>
                      <strong>第三条 有效期限</strong>
                    </p>
                    <p>
                      合同有效期为 {buildContractPeriod(contract)}，签署方式为纸质合同。
                    </p>
                  </>
                )}
              </div>
            </DetailCard>

            <DetailCard
              title="收款记录"
              action={(
                <div className="flex flex-wrap gap-2">
                  <PermissionControl permission="crm:contract:invoice-apply">
                    <Button onClick={() => setInvoiceOpen(true)}>
                      统一开票
                    </Button>
                  </PermissionControl>
                  <PermissionControl permission="crm:contract:receive-payment">
                    <Button type="primary" onClick={() => void openAllocateModal()}>
                      关联渠道流水
                    </Button>
                  </PermissionControl>
                </div>
              )}
            >
              {paymentRows.length ? (
                <DataTable
                  rowKey="id"
                  className="prototype-ant-table"
                  columns={paymentColumns}
                  dataSource={paymentRows}
                  pagination={false}
                  scroll={{ x: 1220 }}
                />
              ) : (
                <Empty
                  description={
                    pendingAmount > 0
                      ? `暂无渠道收款流水，待收款 ${formatCurrency(pendingAmount)}`
                      : "暂无收款记录"
                  }
                />
              )}
            </DetailCard>

            <DetailCard
              title="关联订单学员"
              action={relatedOrderTotal > relatedOrders.length ? (
                <Button type="link" onClick={openOrderModal}>
                  还有 {relatedOrderTotal - relatedOrders.length} 条，查看全部
                </Button>
              ) : null}
            >
              {relatedOrders.length ? (
                <DataTable
                  rowKey="id"
                  className="prototype-ant-table"
                  columns={orderColumns}
                  dataSource={relatedOrders}
                  pagination={false}
                  scroll={{ x: 920 }}
                />
              ) : (
                <Empty description="暂无关联订单学员" />
              )}
            </DetailCard>

            <DetailCard title="签约产品">
              {products.length ? (
                <DataTable
                  rowKey="id"
                  className="prototype-ant-table"
                  columns={productColumns}
                  dataSource={products}
                  pagination={false}
                  scroll={{ x: 760 }}
                />
              ) : (
                <Empty description="暂无签约产品" />
              )}
            </DetailCard>

            <DetailCard title="合同文件">
              {contract?.attachments?.length ? (
                <div className="flex flex-col gap-2">
                  {contract.attachments.map((file) => (
                    <div
                      className="crm-contract-file"
                      key={file.key || file.name}
                    >
                      <FileText className="text-rose-500" size={28} />
                      <div className="min-w-0 flex-1">
                        <div className="truncate font-medium text-slate-900">
                          {file.name}
                        </div>
                        <div className="text-xs text-slate-500">
                          {formatFileSize(file.size)} ·{" "}
                          {file.uploadedAt
                            ? `${formatDateTime(file.uploadedAt)}上传`
                            : "上传时间未知"}
                        </div>
                      </div>
                      <Button size="small" onClick={() => setPreviewFile(file)}>
                        查看
                      </Button>
                      <Button
                        size="small"
                        icon={<Download size={14} />}
                        onClick={() => setPreviewFile(file)}
                      >
                        下载
                      </Button>
                    </div>
                  ))}
                </div>
              ) : (
                <Empty description="暂无合同文件" />
              )}
            </DetailCard>
          </div>

          <aside className="min-w-0">
            <div className="crm-contract-amount-box">
              <div className="crm-contract-amount-row">
                <span>合同金额</span>
                <strong>{formatCurrency(totalAmount)}</strong>
              </div>
              <div className="crm-contract-amount-row">
                <span>已收款</span>
                <strong className="text-emerald-600">
                  {formatCurrency(paidAmount)}
                </strong>
              </div>
              <div className="crm-contract-amount-row">
                <span>待收款</span>
                <strong className="text-amber-600">
                  {formatCurrency(pendingAmount)}
                </strong>
              </div>
              <div className="crm-contract-amount-row">
                <span>收款进度</span>
                <strong>{paymentProgress}%</strong>
              </div>
              <Progress
                percent={paymentProgress}
                showInfo={false}
                strokeColor="#16a34a"
              />
            </div>

            <DetailCard title="合同信息">
              <DetailGrid
                items={[
                  { label: "合同编号", value: contract?.contractNo },
                  { label: "合同类型", value: contract?.contractType },
                  {
                    label: "合同状态",
                    value: <ContractStatusTag contract={contract} />,
                  },
                  { label: "签订日期", value: dateOrDash(contract?.signDate) },
                  { label: "生效日期", value: dateOrDash(contract?.startDate) },
                  { label: "到期日期", value: dateOrDash(contract?.endDate) },
                  {
                    label: "自动续约",
                    value: contract?.autoRenew ? "是" : "否",
                  },
                  {
                    label: "关联项目",
                    value: project ? (
                      <Link
                        className="prototype-link"
                        to={`/crm/projects/${project.id}`}
                      >
                        {project.projectName}
                      </Link>
                    ) : (
                      "-"
                    ),
                  },
                ]}
              />
            </DetailCard>

            <DetailCard title="甲方信息">
              <DetailGrid
                items={[
                  {
                    label: "企业名称",
                    value: enterprise ? (
                      <Link
                        className="prototype-link"
                        to={`/crm/enterprises/${enterprise.id}`}
                      >
                        {enterprise.enterpriseName}
                      </Link>
                    ) : (
                      contract?.enterpriseName
                    ),
                  },
                  {
                    label: "联系人",
                    value: primaryContact?.name || enterprise?.contactName,
                  },
                  {
                    label: "联系电话",
                    value: primaryContact?.phone || enterprise?.contactPhone,
                  },
                  { label: "地址", value: enterprise?.address },
                ]}
              />
            </DetailCard>

            <DetailCard title="关联渠道">
              {channel ? (
                <DetailGrid
                  items={[
                    {
                      label: "渠道名称",
                      value: (
                        <Link
                          className="prototype-link"
                          to={`/system/order-channels?id=${channel.id}`}
                        >
                          {channel.channelName}
                        </Link>
                      ),
                    },
                    { label: "渠道编码", value: channel.channelCode },
                    {
                      label: "渠道类型",
                      value: <Tag color="blue">B端合同</Tag>,
                    },
                    {
                      label: "产品底价",
                      value: `${channel.productPrices?.length || 0} 个产品`,
                    },
                    {
                      label: "状态",
                      value: channel.status === "ACTIVE" ? "启用" : channel.status,
                    },
                  ]}
                />
              ) : (
                <Empty description="审批通过后自动生成渠道" />
              )}
            </DetailCard>

            <DetailCard title="审批记录">
              {approvalItems.length ? (
                <DetailGrid items={approvalItems} />
              ) : (
                <Empty description="暂无审批记录" />
              )}
            </DetailCard>

            {project ? (
              <DetailCard title="关联项目">
                <div className="flex items-start gap-3">
                  <FolderKanban className="mt-1 text-blue-500" size={22} />
                  <div className="min-w-0">
                    <Link
                      className="prototype-link font-medium"
                      to={`/crm/projects/${project.id}`}
                    >
                      {project.projectName}
                    </Link>
                    <div className="mt-1 text-xs text-slate-500">
                      {project.projectType} · 进度{" "}
                      {project.progressPercentage || 0}%
                    </div>
                  </div>
                </div>
              </DetailCard>
            ) : null}
          </aside>
        </div>
      </Spin>

      <FilePreviewModal
        open={Boolean(previewFile)}
        file={previewFile}
        bizType="crm_contract"
        bizId={contract?.id}
        onClose={() => setPreviewFile(null)}
      />
      <ApprovalDetailDrawer
        open={approvalOpen}
        instanceId={approvalInstanceId}
        onClose={() => {
          setApprovalOpen(false);
          setApprovalInstanceId(undefined);
        }}
      />
      <InvoiceApprovalSubmitDrawer
        open={invoiceOpen}
        sourceMode="contract"
        contractId={contractId}
        contractNo={contract?.contractNo}
        onClose={() => setInvoiceOpen(false)}
        onSubmitted={loadData}
      />
      <Modal
        open={allocateOpen}
        width={860}
        title="关联渠道收款流水"
        confirmLoading={allocateLoading}
        onCancel={() => setAllocateOpen(false)}
        onOk={submitAllocate}
      >
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 rounded-[8px] border border-slate-100 bg-slate-50 p-3 text-sm md:grid-cols-4">
            <div>
              <div className="text-xs text-slate-500">合同编号</div>
              <div className="mt-1 font-medium text-slate-800">{contract?.contractNo || "-"}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">企业名称</div>
              <div className="mt-1 font-medium text-slate-800">{contract?.enterpriseName || enterprise?.enterpriseName || "-"}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">当前渠道</div>
              <div className="mt-1 font-medium text-slate-800">{channel?.channelName || "-"}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">待收款</div>
              <div className="mt-1 font-medium text-slate-800">{formatCurrency(pendingAmount)}</div>
            </div>
          </div>
          <Form form={allocateForm} layout="vertical">
            <Form.Item label="收款流水" name="ledgerId" rules={[{ required: true, message: "请选择收款流水" }]}>
              <Select
                showSearch
                searchMode="remote"
                placeholder="请选择未关联渠道或当前渠道流水"
                onSearch={(keyword) => {
                  fetchContractMatchableFundLedgers(contractId, {
                    keyword,
                    page: 1,
                    pageSize: 10,
                  })
                    .then((response) => setMatchableLedgers(response.items))
                    .catch(() => setMatchableLedgers([]));
                }}
                options={matchableLedgers.map((item) => ({
                  value: item.id,
                  label: `${item.ledgerNo} / ${item.counterpartyName || "未知对方"} / 剩余 ${formatCurrency(item.unsettledAmount)}`,
                }))}
              />
            </Form.Item>
            <Form.Item label="备注" name="remark">
              <Input.TextArea rows={3} placeholder="可填写关联说明" />
            </Form.Item>
          </Form>
        </div>
      </Modal>
      <Modal
        open={orderModalOpen}
        width={980}
        title="关联订单学员"
        footer={null}
        onCancel={() => setOrderModalOpen(false)}
      >
        <DataTable<COrderItem>
          rowKey="id"
          className="prototype-ant-table"
          loading={orderModalLoading}
          columns={orderColumns}
          dataSource={orderModalRows}
          pagination={{
            current: orderModalPage,
            pageSize: orderModalPageSize,
            total: orderModalTotal,
            showSizeChanger: true,
            showTotal: (total) => `共 ${total} 条`,
            onChange: (page, pageSize) => {
              void loadRelatedOrders(page, pageSize);
            },
          }}
          scroll={{ x: 920 }}
        />
      </Modal>
    </div>
  );
}

export default ContractDetailPage;
