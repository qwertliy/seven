import { useEffect, useState } from "react";
import { Button, Card, DatePicker, Drawer, Form, Input, Modal, Space, Spin, Statistic, Tooltip, message, type TableColumnsType } from "antd";
import { Download, RefreshCw, Search, Send, Truck } from "lucide-react";
import type { CContractItem, CContractSignInitiation, COrderItem, COrderProductChangeApplication, OptionItem } from "@/api/crm";
import { cancelCDealOrder, fetchCCrmMetaOptions, fetchCContractDetail } from "@/api/crm";
import { fetchStudentOrders, type StudentOrderListItem, type StudentOrderListStats } from "@/api/students";
import COrderStatusTag from "@/components/COrderStatusTag";
import AcademicTeacherSelect from "@/components/AcademicTeacherSelect";
import DataTable from "@/components/DataTable";
import MaskedCopyText from "@/components/MaskedCopyText";
import PageHeader from "@/components/PageHeader";
import ProductCascadeSelector, { type ProductCascadeValue } from "@/components/ProductCascadeSelector";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import PermissionControl from "@/components/auth/PermissionControl";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import StatusTag from "@/components/StatusTag";
import SupplierExpenseApplicationSubmitModal from "@/components/finance/SupplierExpenseApplicationSubmitModal";
import ChinaumsPaymentModal from "@/pages/crm/components/ChinaumsPaymentModal";
import RefundApplicationModal from "@/pages/crm/components/RefundApplicationModal";
import OrderLedgerDrawer from "@/pages/crm/components/OrderLedgerDrawer";
import ProductChangeApplicationDrawer from "@/pages/crm/components/ProductChangeApplicationDrawer";
import ProductChangePaymentModal from "@/pages/crm/components/ProductChangePaymentModal";
import StudentReplacementApplicationDrawer from "@/pages/crm/components/StudentReplacementApplicationDrawer";
import COrderActions from "@/pages/crm/components/COrderActions";
import COrderDetailDrawer from "@/pages/crm/components/COrderDetailDrawer";
import SignInitiationModal from "@/pages/crm/CContractListPage/SignInitiationModal";
import InvoiceApprovalSubmitDrawer from "@/components/finance/InvoiceApprovalSubmitDrawer";
import StudentOrderSupplierAssignModal from "./components/StudentOrderSupplierAssignModal";
import { STUDENT_GENDER_LABELS } from "@/constants/student";
import { formatDateTime } from "@/utils/date";
import { formatCurrency } from "@/components/crm/crmShared";
import { enumLabel, fixedEnumLabels } from "@/pages/crm/cCrmShared";
import useAuth from "@/components/auth/useAuth";
import { canAccessCOrderRow } from "@/components/auth/permission";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  teacherId?: number;
  productSelection?: ProductCascadeValue;
  effectiveRange?: [unknown, unknown];
};

const defaultStats: StudentOrderListStats = {
  total: 0,
  paidCount: 0,
  freeServiceCount: 0,
  totalAmount: 0,
  paidAmount: 0,
};

/**
 * Render effective student orders for education order management.
 */
function StudentOrderListPage() {
  const { user } = useAuth();
  const [form] = Form.useForm<FilterValues>();
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<StudentOrderListItem[]>([]);
  const [stats, setStats] = useState<StudentOrderListStats>(defaultStats);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [supplierAssignOpen, setSupplierAssignOpen] = useState(false);
  const [supplierExpenseOpen, setSupplierExpenseOpen] = useState(false);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();
  const [paymentOrder, setPaymentOrder] = useState<COrderItem | null>(null);
  const [refundOrder, setRefundOrder] = useState<COrderItem | null>(null);
  const [productChangeOrder, setProductChangeOrder] = useState<COrderItem | null>(null);
  const [productChangePaying, setProductChangePaying] = useState<COrderProductChangeApplication | null>(null);
  const [studentReplacementOrder, setStudentReplacementOrder] = useState<COrderItem | null>(null);
  const [ledgerOrder, setLedgerOrder] = useState<COrderItem | null>(null);
  const [detailOrder, setDetailOrder] = useState<COrderItem | null>(null);
  const [contractPreview, setContractPreview] = useState<CContractItem | null>(null);
  const [signInitiation, setSignInitiation] = useState<CContractSignInitiation | null>(null);
  const [contractLoading, setContractLoading] = useState(false);
  const [invoiceOpen, setInvoiceOpen] = useState(false);
  const [invoiceOrders, setInvoiceOrders] = useState<COrderItem[]>([]);
  const canSeeOrderActions = (record: StudentOrderListItem) => canAccessCOrderRow(user, record);

  /**
   * Load paginated student orders with current filters.
   */
  async function loadOrders(nextPage = page, nextPageSize = pageSize) {
    const values = form.getFieldsValue();
    const range = values.effectiveRange as
      | [{ format: (pattern: string) => string }, { format: (pattern: string) => string }]
      | undefined;
    setLoading(true);
    try {
      const data = await fetchStudentOrders({
        keyword: values.keyword?.trim(),
        teacherId: values.teacherId,
        productId: values.productSelection?.productId,
        certificateId: values.productSelection?.certificateId,
        workTypeId: values.productSelection?.workTypeId,
        workLevelId: values.productSelection?.workLevelId,
        workDirectionId: values.productSelection?.workDirectionId,
        effectiveStart: range?.[0]?.format("YYYY-MM-DD"),
        effectiveEnd: range?.[1]?.format("YYYY-MM-DD"),
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(data.items);
      setStats(data.stats);
      setTotal(data.total);
      setPage(data.page);
      setPageSize(data.pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "订单列表加载失败");
    } finally {
      setLoading(false);
    }
  }

  /**
   * Load page-level meta options.
   */
  async function loadMeta() {
    try {
      const meta = await fetchCCrmMetaOptions();
      setUsers(meta.customerUsers);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载基础选项失败");
    }
  }

  /**
   * Load contract preview for one order.
   */
  async function openContractPreview(record: COrderItem) {
    if (!record.contractId) return;
    setContractLoading(true);
    try {
      setContractPreview(await fetchCContractDetail(record.contractId));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载合同预览失败");
    } finally {
      setContractLoading(false);
    }
  }

  /**
   * Load contract initiation data before payment.
   */
  async function openSignedContractInitiation(record: COrderItem) {
    if (!record.contractId) return;
    setContractLoading(true);
    try {
      const contract = await fetchCContractDetail(record.contractId);
      setSignInitiation({
        contract,
        signUrl: "",
        expiresAt: contract.signUrlExpiresAt,
      });
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载合同签署信息失败");
    } finally {
      setContractLoading(false);
    }
  }

  function handleCancelOrder(record: COrderItem) {
    let reason = "";
    Modal.confirm({
      title: "取消订单",
      content: (
        <Input.TextArea
          rows={4}
          maxLength={500}
          showCount
          placeholder="请输入取消原因"
          onChange={(event) => {
            reason = event.target.value;
          }}
        />
      ),
      okText: "确认取消",
      cancelText: "返回",
      centered: true,
      onOk: async () => {
        try {
          const normalizedReason = reason.trim();
          if (!normalizedReason) {
            throw new Error("取消原因不能为空");
          }
          await cancelCDealOrder(record.id, { reason: normalizedReason });
          messageApi.success("订单已取消");
          void loadOrders();
        } catch (error) {
          messageApi.error(error instanceof Error ? error.message : "取消订单失败");
          throw error;
        }
      },
    });
  }

  useEffect(() => {
    void loadMeta();
    void loadOrders(1, 10);
  }, []);

  const columns: TableColumnsType<StudentOrderListItem> = [
    { title: "订单号", dataIndex: "orderNo", width: 180, fixed: "left" },
    {
      title: "学员",
      dataIndex: "studentName",
      width: 170,
      fixed: "left",
      render: (_, record) => (
        <StudentProfilePopover
          studentId={record.studentId}
          name={record.studentName}
          phone={record.phone}
          maskPhone
          idCardNo={record.idCardNo}
          certificateName={record.certificateName}
        />
      ),
    },
    {
      title: "性别",
      dataIndex: "gender",
      width: 80,
      render: (value) => STUDENT_GENDER_LABELS[String(value)] ?? "-",
    },
    {
      title: "身份证号",
      dataIndex: "idCardNo",
      width: 190,
      render: (value) => (
        <MaskedCopyText
          value={value}
          masked
          maskType="idCard"
          tooltipTitle="点击复制身份证号"
          copySuccessMessage="身份证号已复制"
          copyErrorMessage="复制身份证号失败"
        />
      ),
    },
    {
      title: "产品/证书",
      dataIndex: "productName",
      width: 260,
      render: (value, record) => (
        <div className="max-w-[280px]">
          <div className="truncate font-medium text-slate-800">{value || "-"}</div>
          <div className="truncate text-xs text-slate-400">{record.certificateName || "-"}</div>
        </div>
      ),
    },
    {
      title: "班级名称",
      dataIndex: "className",
      width: 180,
      render: (value?: string) =>
        value ? (
          <Tooltip title={value}>
            <span className="block max-w-[180px] truncate text-slate-800">{value}</span>
          </Tooltip>
        ) : (
          "-"
        ),
    },
    {
      title: "班主任",
      dataIndex: "teacherName",
      width: 150,
      render: (_, record) => <UserProfilePopover userId={record.teacherId} name={record.teacherName} fallback="未分配" />,
    },
    {
      title: "订单金额",
      dataIndex: "amount",
      width: 130,
      render: (value) => <span className="font-semibold text-slate-800">{formatCurrency(value)}</span>,
    },
    {
      title: "实付金额",
      dataIndex: "paidAmount",
      width: 130,
      render: (value) => <span className="font-semibold text-emerald-600">{formatCurrency(value)}</span>,
    },
    {
      title: "支付方式",
      dataIndex: "dealPayMethod",
      width: 130,
      render: (value?: string) => enumLabel({ DEAL_PAY_METHOD: fixedEnumLabels.DEAL_PAY_METHOD }, "DEAL_PAY_METHOD", value),
    },
    {
      title: "订单状态",
      dataIndex: "status",
      width: 160,
      render: (_, record) => (
        <COrderStatusTag
          status={record.status}
          refundStatus={record.refundStatus}
          orderEffectStatus={record.orderEffectStatus}
          orderEffectReason={record.orderEffectReason}
          paidAmount={record.paidAmount}
        />
      ),
    },
    {
      title: "供应商",
      dataIndex: "supplierNameSnapshot",
      width: 190,
      render: (_, record) =>
        record.supplierNameSnapshot ? (
          <div className="max-w-[190px]">
            <div className="truncate font-medium text-slate-800">{record.supplierNameSnapshot}</div>
            <div className="truncate text-xs text-slate-400">{record.supplierProductNameSnapshot || "-"}</div>
          </div>
        ) : (
          <StatusTag variant="info" label="未分配" />
        ),
    },
    {
      title: "合作价格",
      dataIndex: "supplierPriceSnapshot",
      width: 130,
      render: (_, record) =>
        record.supplierPriceSnapshot !== undefined && record.supplierPriceSnapshot !== null
          ? `${formatCurrency(record.supplierPriceSnapshot)}${record.supplierPriceUnitSnapshot ? `/${record.supplierPriceUnitSnapshot}` : ""}`
          : "-",
    },
    {
      title: "供应支出状态",
      dataIndex: "supplierExpenseApprovalStatus",
      width: 180,
      render: (_, record) => {
        if (record.supplierExpensePaymentStatus) {
          return (
            <StatusTag
              variant={record.supplierExpensePaymentStatus === "PAID" ? "success" : "warning"}
              label={enumLabel({}, "SUPPLIER_EXPENSE_PAYMENT_STATUS", record.supplierExpensePaymentStatus)}
            />
          );
        }
        if (record.supplierExpenseApprovalStatus) {
          const tag = (
            <StatusTag
              variant={
                record.supplierExpenseApprovalStatus === "APPROVED"
                  ? "success"
                  : record.supplierExpenseApprovalStatus === "APPROVAL_REJECTED"
                    ? "danger"
                    : "warning"
              }
              label={enumLabel({}, "REFUND_APPROVAL_STATUS", record.supplierExpenseApprovalStatus)}
            />
          );
          if (!record.supplierExpenseApprovalInstanceId) return tag;
          return (
            <button
              type="button"
              className="cursor-pointer border-0 bg-transparent p-0"
              onClick={() => setApprovalInstanceId(record.supplierExpenseApprovalInstanceId)}
              title="查看审批进程"
            >
              {tag}
            </button>
          );
        }
        return <StatusTag variant="info" label="未申请" />;
      },
    },
    {
      title: "负责人",
      dataIndex: "ownerName",
      width: 150,
      render: (_, record) => <UserProfilePopover userId={record.ownerId} name={record.ownerName} fallback="-" />,
    },
    {
      title: "生效时间",
      dataIndex: "effectiveAt",
      width: 180,
      render: (value) => formatDateTime(value),
    },
    {
      title: "下单时间",
      dataIndex: "createdAt",
      width: 180,
      render: (value) => formatDateTime(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 150,
      fixed: "right",
      render: (_, record) => (
        canSeeOrderActions(record) ? (
          <COrderActions
            order={record}
            onView={setDetailOrder}
            onContractPreview={(order) => void openContractPreview(order)}
            onPay={setPaymentOrder}
            onCancel={handleCancelOrder}
            onRefund={setRefundOrder}
            onProductChange={setProductChangeOrder}
            onStudentReplacement={setStudentReplacementOrder}
            onLedger={setLedgerOrder}
            onInvoice={(order) => {
              setInvoiceOrders([order]);
              setInvoiceOpen(true);
            }}
          />
        ) : (
          <Button size="small" color="default" variant="filled" onClick={() => setDetailOrder(record)}>
            查看
          </Button>
        )
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="学员订单"
        actions={
          <Space wrap>
            <PermissionControl permission="education:student-order:supplier-assign">
              <Button icon={<Truck size={16} />} onClick={() => setSupplierAssignOpen(true)}>
                分配供应商
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:student-order:supplier-expense-apply">
              <Button type="primary" icon={<Send size={16} />} onClick={() => setSupplierExpenseOpen(true)}>
                申请供应商支出
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:student-order:export">
              <Button icon={<Download size={16} />}>导出</Button>
            </PermissionControl>
          </Space>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-4">
        <Card size="small">
          <Statistic title="有效订单" value={stats.total} />
        </Card>
        <Card size="small">
          <Statistic title="已支付订单" value={stats.paidCount} />
        </Card>
        <Card size="small">
          <Statistic title="免费服务" value={stats.freeServiceCount} />
        </Card>
        <Card size="small">
          <Statistic title="实收金额" value={formatCurrency(stats.paidAmount)} />
        </Card>
      </div>

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" onFinish={() => loadOrders(1, pageSize)}>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
            <Form.Item label="关键词" name="keyword" className="mb-0">
              <Input allowClear placeholder="订单号/学员姓名/电话/身份证" />
            </Form.Item>
            <Form.Item label="班主任" name="teacherId" className="mb-0">
              <AcademicTeacherSelect allowClear includeInactive placeholder="全部班主任" />
            </Form.Item>
            <Form.Item label="证书/产品" name="productSelection" className="mb-0">
              <ProductCascadeSelector placeholder="工种/等级/方向/证书/产品" />
            </Form.Item>
            <Form.Item label="生效时间" name="effectiveRange" className="mb-0">
              <DatePicker.RangePicker />
            </Form.Item>
            <Form.Item label=" " className="mb-0">
              <Space>
                <Button type="primary" htmlType="submit" icon={<Search size={16} />}>
                  查询
                </Button>
                <Button
                  icon={<RefreshCw size={16} />}
                  onClick={() => {
                    form.resetFields();
                    void loadOrders(1, pageSize);
                  }}
                >
                  重置
                </Button>
              </Space>
            </Form.Item>
          </div>
        </Form>
      </div>

      <div className="prototype-table-card">
        <DataTable<StudentOrderListItem>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          scroll={{ x: 2420 }}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            showTotal: (count) => `共 ${count} 条记录`,
            onChange: (nextPage, nextPageSize) => void loadOrders(nextPage, nextPageSize),
          }}
        />
      </div>

      <StudentOrderSupplierAssignModal
        open={supplierAssignOpen}
        onClose={() => setSupplierAssignOpen(false)}
        onAssigned={() => loadOrders(page, pageSize)}
      />
      <SupplierExpenseApplicationSubmitModal
        open={supplierExpenseOpen}
        onClose={() => setSupplierExpenseOpen(false)}
        onSubmitted={() => loadOrders(page, pageSize)}
      />
      <ApprovalDetailDrawer
        open={Boolean(approvalInstanceId)}
        instanceId={approvalInstanceId}
        onClose={() => setApprovalInstanceId(undefined)}
      />
      <Drawer
        open={Boolean(contractPreview)}
        title="电子合同预览"
        width={940}
        onClose={() => setContractPreview(null)}
      >
        <Spin spinning={contractLoading}>
          <div
            className="contract-admin-preview-paper mx-auto min-h-[1123px] w-[794px] rounded-[4px] border border-slate-200 bg-white px-[72px] py-[74px] text-[16px] leading-8 text-slate-900 shadow-sm"
            dangerouslySetInnerHTML={{ __html: contractPreview?.content || "" }}
          />
        </Spin>
        <style>
          {`
            .contract-admin-preview-paper .contract-signature-result {
              display: inline-flex;
              align-items: center;
              vertical-align: middle;
            }
            .contract-admin-preview-paper .contract-signature-result img {
              width: 120px;
              height: auto;
              max-height: 48px;
              object-fit: contain;
            }
          `}
        </style>
      </Drawer>
      <ChinaumsPaymentModal
        open={Boolean(paymentOrder)}
        order={paymentOrder}
        onClose={() => setPaymentOrder(null)}
        onViewSignedContract={(order) => void openSignedContractInitiation(order)}
        onPaid={async () => {
          await loadOrders();
          setPaymentOrder(null);
          messageApi.success("订单支付成功");
        }}
      />
      <SignInitiationModal
        value={signInitiation}
        onClose={() => setSignInitiation(null)}
        onNextPayment={() => setSignInitiation(null)}
      />
      <RefundApplicationModal
        open={Boolean(refundOrder)}
        order={refundOrder}
        onClose={() => setRefundOrder(null)}
        onSubmitted={async () => {
          await loadOrders();
          setRefundOrder(null);
        }}
      />
      <OrderLedgerDrawer open={Boolean(ledgerOrder)} order={ledgerOrder} onClose={() => setLedgerOrder(null)} />
      <ProductChangeApplicationDrawer
        open={Boolean(productChangeOrder)}
        order={productChangeOrder}
        users={users}
        onClose={() => setProductChangeOrder(null)}
        onSuccess={async (item) => {
          setProductChangeOrder(null);
          await loadOrders();
          if (Number(item.extraPaymentAmount || 0) > 0) {
            setProductChangePaying(item);
          }
        }}
      />
      <ProductChangePaymentModal
        open={Boolean(productChangePaying)}
        item={productChangePaying}
        onClose={() => setProductChangePaying(null)}
        onPaid={async () => {
          await loadOrders();
          setProductChangePaying(null);
        }}
      />
      <StudentReplacementApplicationDrawer
        open={Boolean(studentReplacementOrder)}
        order={studentReplacementOrder}
        onClose={() => setStudentReplacementOrder(null)}
        onSubmitted={async () => {
          await loadOrders();
          setStudentReplacementOrder(null);
        }}
      />
      <COrderDetailDrawer
        open={Boolean(detailOrder)}
        order={detailOrder}
        onClose={() => setDetailOrder(null)}
        onPay={setPaymentOrder}
      />
      <InvoiceApprovalSubmitDrawer
        open={invoiceOpen}
        sourceMode="orders"
        orders={invoiceOrders}
        onClose={() => {
          setInvoiceOpen(false);
          setInvoiceOrders([]);
        }}
        onSubmitted={async () => {
          await loadOrders();
          setInvoiceOrders([]);
        }}
      />
    </div>
  );
}

export default StudentOrderListPage;
