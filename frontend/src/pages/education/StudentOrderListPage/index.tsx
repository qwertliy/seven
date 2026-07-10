import { useCallback, useEffect, useMemo, useState } from "react";
import { Button, Card, DatePicker, Form, Input, Space, Statistic, Tooltip, message, type TableColumnsType } from "antd";
import { Download, RefreshCw, Search, Send, Truck } from "lucide-react";
import { fetchStudentOrders, type StudentOrderListItem, type StudentOrderListStats } from "@/api/students";
import AcademicTeacherSelect from "@/components/AcademicTeacherSelect";
import DataTable from "@/components/DataTable";
import MaskedCopyText from "@/components/MaskedCopyText";
import PageHeader from "@/components/PageHeader";
import ProductCascadeSelector, { type ProductCascadeValue } from "@/components/ProductCascadeSelector";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import PermissionControl from "@/components/auth/PermissionControl";
import useAuth from "@/components/auth/useAuth";
import { hasPermission } from "@/components/auth/permission";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import StatusTag from "@/components/StatusTag";
import InvoiceApprovalSubmitDrawer from "@/components/finance/InvoiceApprovalSubmitDrawer";
import SupplierExpenseApplicationSubmitModal from "@/components/finance/SupplierExpenseApplicationSubmitModal";
import StudentOrderSupplierAssignModal from "./components/StudentOrderSupplierAssignModal";
import { STUDENT_GENDER_LABELS } from "@/constants/student";
import { formatDateTime } from "@/utils/date";
import { formatCurrency } from "@/components/crm/crmShared";
import { enumLabel } from "@/pages/crm/cCrmShared";
import { canApplyCOrderAnyInvoice } from "@/pages/crm/cOrderActions";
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

const SUPPLIER_EXPENSE_APPLY_PERMISSION = "education:student-order:supplier-expense-apply";

/**
 * Render effective student orders for education order management.
 */
function StudentOrderListPage() {
  const [form] = Form.useForm<FilterValues>();
  const [messageApi, contextHolder] = message.useMessage();
  const { user } = useAuth();
  const [items, setItems] = useState<StudentOrderListItem[]>([]);
  const [stats, setStats] = useState<StudentOrderListStats>(defaultStats);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [supplierAssignOpen, setSupplierAssignOpen] = useState(false);
  const [supplierExpenseOpen, setSupplierExpenseOpen] = useState(false);
  const [invoiceOpen, setInvoiceOpen] = useState(false);
  const [invoiceOrders, setInvoiceOrders] = useState<StudentOrderListItem[]>([]);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();

  /**
   * Load paginated student orders with current filters.
   */
  const loadOrders = useCallback(async (nextPage: number, nextPageSize: number) => {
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
  }, [form, messageApi]);

  useEffect(() => {
    void loadOrders(1, 10);
  }, [loadOrders]);

  const canApplySupplierExpense = hasPermission(user, SUPPLIER_EXPENSE_APPLY_PERMISSION);
  const tableScrollX = canApplySupplierExpense ? 1510 : 1010;

  const supplierExpenseColumns = useMemo<TableColumnsType<StudentOrderListItem>>(
    () => [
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
    ],
    [],
  );

  const columns: TableColumnsType<StudentOrderListItem> = [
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
          hideOrderRecords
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
    ...(canApplySupplierExpense ? supplierExpenseColumns : []),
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
      title: "操作",
      key: "actions",
      width: 230,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions pr-2">
          <Space size={8}>
            <StudentProfilePopover
              studentId={record.studentId}
              name={record.studentName}
              phone={record.phone}
              idCardNo={record.idCardNo}
              certificateName={record.certificateName}
              maskPhone
              hideOrderRecords
              trigger={(openStudentDetail) => (
                <Button size="small" color="default" variant="filled" onClick={openStudentDetail}>
                  查看
                </Button>
              )}
            />
            <PermissionControl permission="crm:c-deal:invoice-apply">
              {canApplyCOrderAnyInvoice(record) ? (
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  onClick={() => {
                    setInvoiceOrders([record]);
                    setInvoiceOpen(true);
                  }}
                >
                  开票
                </Button>
              ) : null}
            </PermissionControl>
          </Space>
        </div>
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
            <PermissionControl permission={SUPPLIER_EXPENSE_APPLY_PERMISSION}>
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

      <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-2">
        <Card size="small">
          <Statistic title="记录数" value={stats.total} />
        </Card>
        <Card size="small">
          <Statistic title="免费服务" value={stats.freeServiceCount} />
        </Card>
      </div>

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" onFinish={() => loadOrders(1, pageSize)}>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
            <Form.Item label="关键词" name="keyword" className="mb-0">
              <Input allowClear placeholder="学员姓名/电话/身份证" />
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
          scroll={{ x: tableScrollX }}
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
      <InvoiceApprovalSubmitDrawer
        open={invoiceOpen}
        sourceMode="orders"
        orders={invoiceOrders}
        onClose={() => {
          setInvoiceOpen(false);
          setInvoiceOrders([]);
        }}
        onSubmitted={async () => {
          await loadOrders(page, pageSize);
        }}
      />
      <ApprovalDetailDrawer
        open={Boolean(approvalInstanceId)}
        instanceId={approvalInstanceId}
        onClose={() => setApprovalInstanceId(undefined)}
      />
    </div>
  );
}

export default StudentOrderListPage;
