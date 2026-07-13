import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  Button,
  Card,
  Space,
  Spin,
  Tabs,
  Tooltip,
  message,
  type TableColumnsType,
} from "antd";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import StatusTag from "@/components/StatusTag";
import PermissionControl from "@/components/auth/PermissionControl";
import InvoiceApprovalSubmitDrawer from "@/components/finance/InvoiceApprovalSubmitDrawer";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import {
  fetchSystemOrderChannelDetail,
  fetchSystemOrderChannelFundLedgers,
  fetchSystemOrderChannelOrders,
  type SystemOrderChannel,
  type SystemOrderChannelFundLedger,
  type SystemOrderChannelOrder,
  type SystemOrderChannelProductPrice,
  type SystemOrderChannelRelatedContract,
} from "@/api/system";
import { dateTimeOrDash, enumLabel, textOrDash } from "@/pages/crm/cCrmShared";
import "@/styles/common.css";
import "../SystemSupplierDetailPage/index.css";

function channelStatusVariant(value?: string) {
  if (value === "ACTIVE") return "success";
  if (value === "DISABLED") return "danger";
  return "warning";
}

function approvalStatusVariant(value?: string) {
  if (value === "APPROVED") return "success";
  if (value === "APPROVAL_REJECTED") return "danger";
  return "warning";
}

function contractStatusVariant(value?: string) {
  if (value === "ACTIVE" || value === "COMPLETED" || value === "ARCHIVED")
    return "success";
  if (value === "TERMINATED" || value === "VOID") return "danger";
  if (value === "DRAFT") return "info";
  return "warning";
}

/**
 * Render the read-only order channel detail page.
 */
function SystemOrderChannelDetailPage() {
  const params = useParams();
  const navigate = useNavigate();
  const channelId = Number(params.id);
  const [messageApi, contextHolder] = message.useMessage();
  const [detail, setDetail] = useState<SystemOrderChannel | null>(null);
  const [loading, setLoading] = useState(false);
  const [orders, setOrders] = useState<SystemOrderChannelOrder[]>([]);
  const [orderLoading, setOrderLoading] = useState(false);
  const [orderPage, setOrderPage] = useState(1);
  const [orderPageSize, setOrderPageSize] = useState(10);
  const [orderTotal, setOrderTotal] = useState(0);
  const [fundLedgers, setFundLedgers] = useState<
    SystemOrderChannelFundLedger[]
  >([]);
  const [fundLedgerLoading, setFundLedgerLoading] = useState(false);
  const [selectedFundLedgerIds, setSelectedFundLedgerIds] = useState<number[]>(
    [],
  );
  const [invoiceOpen, setInvoiceOpen] = useState(false);

  const selectedFundLedgers = useMemo(
    () =>
      fundLedgers.filter((item) =>
        selectedFundLedgerIds.includes(item.fundLedgerId),
      ),
    [fundLedgers, selectedFundLedgerIds],
  );
  const selectedUnavailableLedgerCount = selectedFundLedgers.filter(
    (item) =>
      Number(item.invoiceAvailableAmount ?? item.ledgerAmount ?? 0) <= 0,
  ).length;

  const loadDetail = async () => {
    if (!channelId) return;
    setLoading(true);
    try {
      setDetail(await fetchSystemOrderChannelDetail(channelId));
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载渠道详情失败",
      );
    } finally {
      setLoading(false);
    }
  };

  const loadOrders = async (page = orderPage, pageSize = orderPageSize) => {
    if (!channelId) return;
    setOrderLoading(true);
    try {
      const response = await fetchSystemOrderChannelOrders(channelId, {
        page,
        pageSize,
      });
      setOrders(response.items);
      setOrderTotal(response.total);
      setOrderPage(response.page);
      setOrderPageSize(response.pageSize);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载关联订单失败",
      );
    } finally {
      setOrderLoading(false);
    }
  };

  const loadFundLedgers = async () => {
    if (!channelId) return;
    setFundLedgerLoading(true);
    try {
      const rows = await fetchSystemOrderChannelFundLedgers(channelId);
      setFundLedgers(rows);
      setSelectedFundLedgerIds((previous) =>
        previous.filter((id) => rows.some((row) => row.fundLedgerId === id)),
      );
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载收款记录失败",
      );
    } finally {
      setFundLedgerLoading(false);
    }
  };

  useEffect(() => {
    void loadDetail();
    void loadOrders(1, orderPageSize);
    void loadFundLedgers();
  }, [channelId]);

  const priceColumns: TableColumnsType<SystemOrderChannelProductPrice> = [
    {
      title: "产品",
      dataIndex: "productNameSnapshot",
      fixed: "left",
      width: 260,
      render: textOrDash,
    },
    {
      title: "底价",
      dataIndex: "basePrice",
      width: 130,
      render: (value?: number) => formatCurrency(value),
    },
    {
      title: "培训费原价",
      dataIndex: "trainingFeeOriginalPrice",
      width: 130,
      render: (value?: number, record?: SystemOrderChannelProductPrice) =>
        formatCurrency(value ?? record?.originalPrice),
    },
    {
      title: "返费金额",
      dataIndex: "rebateAmount",
      width: 130,
      render: (value?: number) => formatCurrency(value),
    },
    {
      title: "来源",
      dataIndex: "sourceType",
      width: 150,
      render: (value?: string) =>
        value === "B_CONTRACT_PRODUCT" ? "渠道合同" : value || "-",
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 110,
      render: (value?: string) =>
        value === "ACTIVE" ? "启用" : textOrDash(value),
    },
    {
      title: "创建人",
      dataIndex: "creatorName",
      width: 150,
      render: (_, record) => (
        <UserProfilePopover
          userId={record.createdBy}
          name={record.creatorName}
        />
      ),
    },
    {
      title: "创建时间",
      dataIndex: "createdAt",
      width: 180,
      render: dateTimeOrDash,
    },
  ];

  const orderColumns: TableColumnsType<SystemOrderChannelOrder> = [
    {
      title: "订单编号",
      dataIndex: "orderNo",
      fixed: "left",
      width: 190,
      render: textOrDash,
    },
    {
      title: "学员",
      dataIndex: "customerName",
      width: 160,
      render: (_, record) => (
        <StudentProfilePopover
          studentId={record.studentId}
          name={record.customerName}
          phone={record.phone}
        />
      ),
    },
    { title: "手机号", dataIndex: "phone", width: 140, render: textOrDash },
    {
      title: "产品",
      dataIndex: "productName",
      width: 240,
      ellipsis: { showTitle: false },
      render: (value?: string, record?: SystemOrderChannelOrder) => (
        <Tooltip title={record?.productName || value || "-"}>
          <span>{value || "-"}</span>
        </Tooltip>
      ),
    },
    {
      title: "成交金额",
      dataIndex: "amount",
      width: 120,
      render: (value?: number) => formatCurrency(value),
    },
    {
      title: "已收金额",
      dataIndex: "paidAmount",
      width: 120,
      render: (value?: number) => formatCurrency(value),
    },
    {
      title: "订单状态",
      dataIndex: "status",
      width: 120,
      render: (value?: string) => enumLabel({}, "C_ORDER_STATUS", value),
    },
    {
      title: "支付状态",
      dataIndex: "paymentStatus",
      width: 120,
      render: (value?: string) => enumLabel({}, "C_PAYMENT_STATUS", value),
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
      title: "成交时间",
      dataIndex: "createdAt",
      width: 180,
      render: dateTimeOrDash,
    },
  ];

  const contractColumns: TableColumnsType<SystemOrderChannelRelatedContract> = [
    {
      title: "合同编号",
      dataIndex: "contractNo",
      fixed: "left",
      width: 180,
      render: textOrDash,
    },
    {
      title: "合同名称",
      dataIndex: "contractName",
      width: 220,
      render: textOrDash,
    },
    {
      title: "合同类型",
      dataIndex: "contractType",
      width: 140,
      render: textOrDash,
    },
    {
      title: "签约对象",
      dataIndex: "entityName",
      width: 180,
      render: textOrDash,
    },
    {
      title: "合同金额",
      dataIndex: "amount",
      width: 130,
      render: (value?: number) => formatCurrency(value),
    },
    {
      title: "已收金额",
      dataIndex: "paidAmount",
      width: 130,
      render: (value?: number) => formatCurrency(value),
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 120,
      render: (value?: string, record?: SystemOrderChannelRelatedContract) => (
        <StatusTag
          variant={contractStatusVariant(value)}
          label={record?.statusLabel || value || "-"}
        />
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
      width: 180,
      render: dateTimeOrDash,
    },
    {
      title: "操作",
      key: "actions",
      width: 110,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <Button
            size="small"
            color="default"
            variant="filled"
            onClick={() => navigate(`/crm/contracts/${record.id}`)}
          >
            查看
          </Button>
        </div>
      ),
    },
  ];

  const fundLedgerColumns: TableColumnsType<SystemOrderChannelFundLedger> = [
    {
      title: "流水号",
      dataIndex: "ledgerNo",
      fixed: "left",
      width: 170,
      render: textOrDash,
    },
    {
      title: "流水金额",
      dataIndex: "ledgerAmount",
      width: 130,
      render: (value?: number) => formatCurrency(value),
    },
    {
      title: "已匹配金额",
      dataIndex: "allocatedAmount",
      width: 130,
      render: (value?: number) => formatCurrency(value),
    },
    {
      title: "剩余可匹配",
      dataIndex: "ledgerUnsettledAmount",
      width: 130,
      render: (value?: number) => formatCurrency(value),
    },
    {
      title: "关联合同",
      dataIndex: "relatedContractNo",
      width: 180,
      render: (value?: string, record?: SystemOrderChannelFundLedger) =>
        value || record?.relatedContractName || "-",
    },
    {
      title: "支付方式",
      dataIndex: "payMethod",
      width: 150,
      render: (value?: string, record?: SystemOrderChannelFundLedger) =>
        record?.payMethodLabel || enumLabel({}, "PAY_METHOD", value),
    },
    {
      title: "到账账户",
      dataIndex: "accountName",
      width: 170,
      render: textOrDash,
    },
    {
      title: "交易对方",
      dataIndex: "counterpartyName",
      width: 170,
      render: textOrDash,
    },
    {
      title: "交易流水号",
      dataIndex: "transactionNo",
      width: 180,
      render: textOrDash,
    },
    {
      title: "收款时间",
      dataIndex: "occurredAt",
      width: 180,
      render: dateTimeOrDash,
    },
  ];

  if (!channelId) {
    return <div className="p-6 text-slate-500">渠道参数不正确</div>;
  }

  return (
    <div>
      {contextHolder}
      <PageHeader
        title={
          <Space>
            <Button
              className="supplier-detail-back-btn"
              onClick={() => navigate("/system/order-channels")}
            >
              <i className="bi bi-arrow-left" />
            </Button>
            渠道详情
          </Space>
        }
        actions={
          detail ? (
            <StatusTag
              variant={channelStatusVariant(detail.status)}
              label={detail.statusLabel || detail.status}
            />
          ) : null
        }
      />
      <Spin spinning={loading}>
        {detail ? (
          <Card className="supplier-summary-card mb-4">
            <div className="supplier-summary-title-row">
              <span className="supplier-summary-icon">
                <i className="bi bi-diagram-3" />
              </span>
              <span className="text-lg font-semibold">
                {detail.channelName}
              </span>
              <StatusTag
                variant={channelStatusVariant(detail.status)}
                label={detail.statusLabel || detail.status}
              />
              <StatusTag
                variant={approvalStatusVariant(detail.approvalStatus)}
                label={detail.approvalStatusLabel || detail.approvalStatus}
              />
            </div>
            <div className="supplier-summary-meta">
              <span>
                <i className="bi bi-upc-scan mr-1" />
                {detail.channelCode}
              </span>
              <span>
                <i className="bi bi-tags mr-1" />
                {detail.channelTypeLabel || detail.channelType}
              </span>
              <span>
                <i className="bi bi-file-earmark-text mr-1" />
                {detail.relatedContracts?.length || 0} 份关联合同
              </span>
              <span>
                <i className="bi bi-boxes mr-1" />
                {detail.productPrices?.length || 0} 个底价产品
              </span>
              <span>
                <i className="bi bi-receipt mr-1" />
                {fundLedgers.length} 条收款记录
              </span>
            </div>
          </Card>
        ) : null}

        <Tabs
          className="supplier-detail-tabs"
          items={[
            {
              key: "base",
              label: (
                <span>
                  <i className="bi bi-info-circle mr-1" />
                  渠道详情
                </span>
              ),
              children: (
                <Card>
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
                    <Info label="渠道编码" value={detail?.channelCode} />
                    <Info label="渠道名称" value={detail?.channelName} />
                    <Info
                      label="渠道类型"
                      value={detail?.channelTypeLabel || detail?.channelType}
                    />
                    <Info
                      label="来源类型"
                      value={
                        detail?.sourceType === "CONTRACT_ENTITY"
                          ? "渠道合同签约对象"
                          : detail?.sourceType
                      }
                    />
                    <Info
                      label="状态"
                      value={detail?.statusLabel || detail?.status}
                    />
                    <Info
                      label="审批状态"
                      value={
                        detail?.approvalStatusLabel || detail?.approvalStatus
                      }
                    />
                    <Info
                      label="创建人"
                      value={
                        <UserProfilePopover
                          userId={detail?.createdBy}
                          name={detail?.creatorName}
                        />
                      }
                    />
                    <Info
                      label="创建时间"
                      value={dateTimeOrDash(detail?.createdAt)}
                    />
                    <Info
                      className="md:col-span-2 xl:col-span-3"
                      label="备注"
                      value={detail?.remark || "-"}
                    />
                  </div>
                </Card>
              ),
            },
            {
              key: "contracts",
              label: (
                <span>
                  <i className="bi bi-file-earmark-text mr-1" />
                  关联合同
                </span>
              ),
              children: (
                <Card>
                  <DataTable<SystemOrderChannelRelatedContract>
                    rowKey="id"
                    columns={contractColumns}
                    dataSource={detail?.relatedContracts || []}
                    pagination={false}
                    scroll={{ x: 1490 }}
                  />
                </Card>
              ),
            },
            {
              key: "prices",
              label: (
                <span>
                  <i className="bi bi-currency-yen mr-1" />
                  底价列表
                </span>
              ),
              children: (
                <Card>
                  <DataTable<SystemOrderChannelProductPrice>
                    rowKey={(record) => record.id || `${record.productId}`}
                    columns={priceColumns}
                    dataSource={detail?.productPrices || []}
                    pagination={false}
                    scroll={{ x: 1320 }}
                  />
                </Card>
              ),
            },
            {
              key: "orders",
              label: (
                <span>
                  <i className="bi bi-receipt mr-1" />
                  关联订单
                </span>
              ),
              children: (
                <Card>
                  <DataTable<SystemOrderChannelOrder>
                    rowKey="id"
                    loading={orderLoading}
                    columns={orderColumns}
                    dataSource={orders}
                    pagination={{
                      current: orderPage,
                      pageSize: orderPageSize,
                      total: orderTotal,
                      showSizeChanger: true,
                      showTotal: (total) => `共 ${total} 条`,
                      onChange: (page, pageSize) =>
                        void loadOrders(page, pageSize),
                    }}
                    scroll={{ x: 1430 }}
                  />
                </Card>
              ),
            },
            {
              key: "fundLedgers",
              label: (
                <span>
                  <i className="bi bi-bank mr-1" />
                  收款记录
                </span>
              ),
              children: (
                <Card>
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                    <div className="text-sm text-slate-500">
                      已选择 {selectedFundLedgerIds.length} 条流水
                      {selectedUnavailableLedgerCount > 0
                        ? "，包含不可开票流水"
                        : ""}
                    </div>
                    <PermissionControl permission="system:order-channel:invoice-apply">
                      <Button
                        type="primary"
                        disabled={
                          !selectedFundLedgerIds.length ||
                          selectedUnavailableLedgerCount > 0
                        }
                        onClick={() => setInvoiceOpen(true)}
                      >
                        统一开票
                      </Button>
                    </PermissionControl>
                  </div>
                  <DataTable<SystemOrderChannelFundLedger>
                    rowKey="id"
                    loading={fundLedgerLoading}
                    columns={fundLedgerColumns}
                    dataSource={fundLedgers}
                    pagination={false}
                    rowSelection={{
                      selectedRowKeys: selectedFundLedgerIds,
                      onChange: (keys) =>
                        setSelectedFundLedgerIds(
                          keys.map((key) => Number(key)),
                        ),
                      getCheckboxProps: (record) => ({
                        disabled:
                          Number(
                            record.invoiceAvailableAmount ??
                              record.ledgerAmount ??
                              0,
                          ) <= 0,
                      }),
                    }}
                    scroll={{ x: 1610 }}
                  />
                </Card>
              ),
            },
          ]}
        />
      </Spin>
      <InvoiceApprovalSubmitDrawer
        open={invoiceOpen}
        sourceMode="channel"
        channelId={channelId}
        channelNo={detail?.channelCode}
        initialFundLedgerIds={selectedFundLedgerIds}
        onClose={() => setInvoiceOpen(false)}
        onSubmitted={async () => {
          setInvoiceOpen(false);
          setSelectedFundLedgerIds([]);
          await loadFundLedgers();
        }}
      />
    </div>
  );
}

function Info({
  label,
  value,
  className,
}: {
  label: string;
  value?: ReactNode;
  className?: string;
}) {
  return (
    <div className={className}>
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-1 min-h-[24px] text-sm font-medium text-slate-800">
        {value || "-"}
      </div>
    </div>
  );
}

export default SystemOrderChannelDetailPage;
