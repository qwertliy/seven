import { useEffect, useState } from "react";
import {
  Button,
  Card,
  DatePicker,
  Drawer,
  Form,
  Input,
  Popover,
  Select,
  Space,
  Statistic,
  message,
  type TableColumnsType,
} from "antd";
import { DownloadOutlined, PlusOutlined, SearchOutlined, ReloadOutlined } from "@ant-design/icons";
import { useNavigate } from "react-router-dom";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import ProductCascadeSelector, {
  type ProductCascadeValue,
} from "@/components/ProductCascadeSelector";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import PermissionControl from "@/components/auth/PermissionControl";
import COrderStatusTag from "@/components/COrderStatusTag";
import StatusTag from "@/components/StatusTag";
import StudentFormModal from "@/pages/education/StudentFormModal";
import StudentMaterialDrawer from "@/pages/education/FireOperatorLifecyclePage/StudentMaterialDrawer";
import OrderExamStatusButton from "@/pages/education/components/OrderExamStatusButton";
import {
  fetchStudents,
  type StudentListItem,
  type StudentListStats,
  type StudentDetail,
  type StudentOrderPreview,
  type StudentStatus,
} from "@/api/students";
import { STUDENT_GENDER_LABELS } from "@/constants/student";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  studentStatus?: StudentStatus;
  productSelection?: ProductCascadeValue;
  enrolledRange?: [unknown, unknown];
};

const STUDENT_STATUS_LABELS: Record<StudentStatus, string> = {
  ACTIVE: "在学",
  PENDING: "待确认",
  COMPLETED: "已完成",
  REFUNDED: "已退费",
};

const defaultStats: StudentListStats = {
  total: 0,
  activeCount: 0,
  pendingCount: 0,
  completedCount: 0,
  refundedCount: 0,
};

function money(value?: number) {
  return new Intl.NumberFormat("zh-CN", {
    style: "currency",
    currency: "CNY",
    maximumFractionDigits: 0,
  }).format(value ?? 0);
}

function statusTag(status: StudentStatus) {
  if (status === "ACTIVE") {
    return <StatusTag variant="success" label={STUDENT_STATUS_LABELS[status]} />;
  }
  if (status === "COMPLETED") {
    return <StatusTag variant="info" label={STUDENT_STATUS_LABELS[status]} />;
  }
  if (status === "REFUNDED") {
    return <StatusTag variant="danger" label={STUDENT_STATUS_LABELS[status]} />;
  }
  return <StatusTag variant="warning" label={STUDENT_STATUS_LABELS[status]} />;
}

function renderOrderPreview(order: StudentOrderPreview) {
  return (
    <div key={order.id} className="border-b border-slate-100 py-2 last:border-b-0">
      <div className="max-w-[320px] truncate font-medium text-slate-800">
        {order.productName || "-"}
      </div>
      <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
        <COrderStatusTag
          status={order.status}
          orderEffectStatus={order.orderEffectStatus}
          orderEffectReason={order.orderEffectReason}
        />
        <OrderExamStatusButton orderId={order.id} examStatus={order.examStatus} examNextAction={order.examNextAction} />
        <span>教务：{order.teacherName || "未分配"}</span>
        <span>{formatDateTime(order.createdAt)}</span>
      </div>
    </div>
  );
}

/**
 * Render the education student list based on the P0 student-list prototype.
 */
function StudentListPage() {
  const [form] = Form.useForm<FilterValues>();
  const navigate = useNavigate();
  const [items, setItems] = useState<StudentListItem[]>([]);
  const [stats, setStats] = useState<StudentListStats>(defaultStats);
  const [selectedStudent, setSelectedStudent] = useState<StudentListItem | null>(null);
  const [materialStudent, setMaterialStudent] = useState<StudentListItem | null>(null);
  const [materialMode, setMaterialMode] = useState<"fill" | "view">("view");
  const [editingStudent, setEditingStudent] = useState<StudentListItem | null>(null);
  const [creatingStudent, setCreatingStudent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);

  async function loadStudents(nextPage = page, nextPageSize = pageSize) {
    const values = form.getFieldsValue();
    const range = values.enrolledRange as
      | [{ format: (pattern: string) => string }, { format: (pattern: string) => string }]
      | undefined;
    setLoading(true);
    try {
      const data = await fetchStudents({
        keyword: values.keyword?.trim(),
        studentStatus: values.studentStatus,
        productId: values.productSelection?.productId,
        certificateId: values.productSelection?.certificateId,
        workTypeId: values.productSelection?.workTypeId,
        workLevelId: values.productSelection?.workLevelId,
        workDirectionId: values.productSelection?.workDirectionId,
        enrolledStart: range?.[0]?.format("YYYY-MM-DD"),
        enrolledEnd: range?.[1]?.format("YYYY-MM-DD"),
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(data.items);
      setStats(data.stats);
      setTotal(data.total);
      setPage(data.page);
      setPageSize(data.pageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "学员列表加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadStudents(1, pageSize);
  }, []);

  const columns: TableColumnsType<StudentListItem> = [
    {
      title: "学员姓名",
      dataIndex: "studentName",
      width: 130,
      render: (_, record) => (
        <StudentProfilePopover
          studentId={record.id}
          name={record.studentName}
          phone={record.phone}
          idCardNo={record.idCardNo}
          certificateName={record.latestCertificateName}
        />
      ),
    },
    {
      title: "身份证号",
      dataIndex: "idCardNo",
      width: 190,
      render: (value) => value || "-",
    },
    {
      title: "性别",
      dataIndex: "gender",
      width: 80,
      render: (value) => STUDENT_GENDER_LABELS[String(value)] ?? "-",
    },
    {
      title: "所在地区",
      dataIndex: "region",
      width: 110,
      render: (value) => value || "-",
    },
    {
      title: "报名产品",
      dataIndex: "latestProductName",
      width: 240,
      render: (value, record) => (
        <div className="max-w-[260px]">
          <div className="truncate font-medium text-slate-800">{value || "-"}</div>
          <div className="truncate text-xs text-slate-400">{record.latestCertificateName || "-"}</div>
        </div>
      ),
    },
    {
      title: "订单数",
      dataIndex: "orderCount",
      width: 90,
      render: (value, record) => (
        <Popover
          placement="right"
          content={
            <div className="max-h-[320px] min-w-[340px] overflow-y-auto">
              {(record.orderPreviews || []).map(renderOrderPreview)}
            </div>
          }
        >
          <Button
            size="small"
            color="primary"
            variant="filled"
            onClick={() => setSelectedStudent(record)}
          >
            {value} 笔
          </Button>
        </Popover>
      ),
    },
    {
      title: "支付摘要",
      dataIndex: "latestPaymentStatus",
      width: 150,
      render: (value, record) => (
        <div>
          <COrderStatusTag
            status={record.latestOrderStatus}
            orderEffectStatus={record.latestOrderEffectStatus}
            orderEffectReason={record.latestOrderEffectReason}
          />
          <div className="text-xs text-slate-400">
            {money(record.latestPaidAmount)} / {money(record.latestAmount)}
          </div>
        </div>
      ),
    },
    {
      title: "学习状态",
      dataIndex: "studentStatus",
      width: 100,
      render: (value: StudentStatus) => statusTag(value),
    },
    {
      title: "负责人",
      dataIndex: "ownerName",
      width: 150,
      render: (_, record) => (
        <UserProfilePopover
          userId={record.ownerId || record.sourceOwnerId}
          name={record.ownerName || record.sourceOwnerName}
        />
      ),
    },
    {
      title: "注册时间",
      dataIndex: "firstEnrolledAt",
      width: 170,
      render: (value) => formatDateTime(value),
    },
    {
      title: "最近报名",
      dataIndex: "lastEnrolledAt",
      width: 170,
      render: (value) => formatDateTime(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 220,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="education:student:detail">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => navigate(`/education/students/${record.id}`)}
            >
              详情
            </Button>
          </PermissionControl>
          <PermissionControl permission="education:student:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => setEditingStudent(record)}
            >
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl permission="education:student:material:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => {
                setMaterialMode("fill");
                setMaterialStudent(record);
              }}
            >
              填写资料
            </Button>
          </PermissionControl>
          <PermissionControl permission="education:student:detail">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => {
                setMaterialMode("view");
                setMaterialStudent(record);
              }}
            >
              查看资料
            </Button>
          </PermissionControl>
          <Button size="small" color="default" variant="filled" disabled>
            学习记录
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="学员列表"
        actions={
          <Space>
            <PermissionControl permission="education:student:export">
              <Button icon={<DownloadOutlined />}>导出</Button>
            </PermissionControl>
            <PermissionControl permission="education:student:create">
              <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreatingStudent(true)}>
                新增学员
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-4">
        <Card size="small">
          <Statistic title="学员总数" value={stats.total} />
        </Card>
        <Card size="small">
          <Statistic title="在学学员" value={stats.activeCount} />
        </Card>
        <Card size="small">
          <Statistic title="待确认" value={stats.pendingCount} />
        </Card>
        <Card size="small">
          <Statistic title="已完成/退费" value={stats.completedCount + stats.refundedCount} />
        </Card>
      </div>

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" onFinish={() => loadStudents(1, pageSize)}>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
            <Form.Item label="关键词" name="keyword" className="mb-0">
              <Input allowClear placeholder="姓名/电话/身份证/编号" />
            </Form.Item>
            <Form.Item label="学习状态" name="studentStatus" className="mb-0">
              <Select
                allowClear
                placeholder="全部状态"
                options={Object.entries(STUDENT_STATUS_LABELS).map(([value, label]) => ({ value, label }))}
              />
            </Form.Item>
            <Form.Item label="报名产品" name="productSelection" className="mb-0">
              <ProductCascadeSelector placeholder="工种/等级/方向/证书/产品" />
            </Form.Item>
            <Form.Item label="注册时间" name="enrolledRange" className="mb-0">
              <DatePicker.RangePicker className="w-full" />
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
                    loadStudents(1, pageSize);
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
        <DataTable<StudentListItem>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            showTotal: (count) => `共 ${count} 条记录`,
            onChange: (nextPage, nextPageSize) => loadStudents(nextPage, nextPageSize),
          }}
        />
      </div>

      <Drawer
        open={Boolean(selectedStudent)}
        width={720}
        title={selectedStudent ? `${selectedStudent.studentName}的订单` : "订单列表"}
        onClose={() => setSelectedStudent(null)}
      >
        <DataTable<StudentOrderPreview>
          rowKey="id"
          columns={[
            {
              title: "产品",
              dataIndex: "productName",
              width: 260,
              render: (value, record) => (
                <div>
                  <div className="font-medium text-slate-800">{value || "-"}</div>
                  <div className="text-xs text-slate-400">{record.certificateName || "-"}</div>
                </div>
              ),
            },
            {
              title: "订单号",
              dataIndex: "orderNo",
              width: 170,
            },
            {
              title: "金额",
              dataIndex: "amount",
              width: 130,
              render: (value, record) => (
                <span>
                  {money(record.paidAmount)} / {money(value)}
                </span>
              ),
            },
              {
                title: "状态",
                dataIndex: "status",
                width: 120,
                render: (_, record) => (
                  <COrderStatusTag
                    status={record.status}
                    orderEffectStatus={record.orderEffectStatus}
                    orderEffectReason={record.orderEffectReason}
                  />
                ),
              },
            {
              title: "考试状态",
              dataIndex: "examStatus",
              width: 150,
              render: (_, record) => <OrderExamStatusButton orderId={record.id} examStatus={record.examStatus} examNextAction={record.examNextAction} />,
            },
            {
              title: "教务老师",
              dataIndex: "teacherName",
              width: 140,
              render: (_, record) => <UserProfilePopover userId={record.teacherId} name={record.teacherName || "未分配"} />,
            },
            {
              title: "报名时间",
              dataIndex: "createdAt",
              width: 170,
              render: (value) => formatDateTime(value),
            },
          ]}
          dataSource={selectedStudent?.orderPreviews ?? []}
          pagination={false}
        />
      </Drawer>

      {editingStudent ? (
        <StudentFormModal
          student={editingStudent}
          onClose={() => setEditingStudent(null)}
          onSaved={(saved: StudentDetail) => {
            setEditingStudent(null);
            setItems((prevItems) =>
              prevItems.map((item) =>
                item.id === saved.id
                  ? {
                      ...item,
                      studentName: saved.studentName,
                      phone: saved.phone,
                      idCardNo: saved.idCardNo,
                      gender: saved.gender,
                      age: saved.age,
                      wechat: saved.wechat,
                      studentStatus: saved.studentStatus,
                      remark: saved.remark,
                      updatedAt: saved.updatedAt,
                    }
                  : item,
              ),
            );
            loadStudents(page, pageSize);
          }}
        />
      ) : null}

      {creatingStudent ? (
        <StudentFormModal
          student={{}}
          onClose={() => setCreatingStudent(false)}
          onSaved={() => {
            setCreatingStudent(false);
            loadStudents(1, pageSize);
          }}
        />
      ) : null}

      <StudentMaterialDrawer
        open={Boolean(materialStudent)}
        source="student"
        mode={materialMode}
        record={materialStudent}
        onClose={() => {
          setMaterialStudent(null);
          loadStudents(page, pageSize);
        }}
      />
    </div>
  );
}

export default StudentListPage;
