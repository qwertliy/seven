import { useEffect, useState } from "react";
import { Button, DatePicker, Form, Input, Space, Statistic, Card, type TableColumnsType, message } from "antd";
import { DownloadOutlined, ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import COrderStatusTag from "@/components/COrderStatusTag";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import ProductCascadeSelector, { type ProductCascadeValue } from "@/components/ProductCascadeSelector";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import PermissionControl from "@/components/auth/PermissionControl";
import { fetchStudentOrders, type StudentOrderListItem, type StudentOrderListStats } from "@/api/students";
import { STUDENT_GENDER_LABELS } from "@/constants/student";
import { formatDateTime } from "@/utils/date";
import { formatCurrency } from "@/components/crm/crmShared";
import { enumLabel } from "@/pages/crm/cCrmShared";
import "@/styles/common.css";
import "./index.css";

type FilterValues = {
  keyword?: string;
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
  const [form] = Form.useForm<FilterValues>();
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<StudentOrderListItem[]>([]);
  const [stats, setStats] = useState<StudentOrderListStats>(defaultStats);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);

  async function loadOrders(nextPage = page, nextPageSize = pageSize) {
    const values = form.getFieldsValue();
    const range = values.effectiveRange as
      | [{ format: (pattern: string) => string }, { format: (pattern: string) => string }]
      | undefined;
    setLoading(true);
    try {
      const data = await fetchStudentOrders({
        keyword: values.keyword?.trim(),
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

  useEffect(() => {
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
    { title: "身份证号", dataIndex: "idCardNo", width: 190, render: (value) => value || "-" },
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
      render: (value?: string) => enumLabel({}, "DEAL_PAY_METHOD", value),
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
      title: "负责人",
      dataIndex: "ownerName",
      width: 150,
      render: (_, record) => <UserProfilePopover userId={record.ownerId} name={record.ownerName} fallback="-" />,
    },
    {
      title: "班主任",
      dataIndex: "teacherName",
      width: 150,
      render: (_, record) => <UserProfilePopover userId={record.teacherId} name={record.teacherName} fallback="未分配" />,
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
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="订单管理"
        actions={
          <PermissionControl permission="education:student-order:export">
            <Button icon={<DownloadOutlined />}>导出</Button>
          </PermissionControl>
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
          <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
            <Form.Item label="关键词" name="keyword" className="mb-0">
              <Input allowClear placeholder="订单号/学员姓名/电话/身份证" />
            </Form.Item>
            <Form.Item label="证书/产品" name="productSelection" className="mb-0">
              <ProductCascadeSelector placeholder="工种/等级/方向/证书/产品" />
            </Form.Item>
            <Form.Item label="生效时间" name="effectiveRange" className="mb-0">
              <DatePicker.RangePicker size="large" className="student-order-date-range w-full" />
            </Form.Item>
            <Form.Item label=" " className="mb-0">
              <Space>
                <Button type="primary" htmlType="submit" icon={<SearchOutlined />}>
                  查询
                </Button>
                <Button
                  icon={<ReloadOutlined />}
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
          scroll={{ x: 1920 }}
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
    </div>
  );
}

export default StudentOrderListPage;
