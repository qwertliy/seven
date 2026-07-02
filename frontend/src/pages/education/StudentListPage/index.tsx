import { useEffect, useState } from "react";
import {
  Button,
  Form,
  Input,
  Space,
  message,
  type TableColumnsType,
} from "antd";
import { DownloadOutlined } from "@ant-design/icons";
import { useNavigate } from "react-router-dom";
import DataTable from "@/components/DataTable";
import AcademicTeacherSelect from "@/components/AcademicTeacherSelect";
import ApplicationDateShortcutBar, { type ApplicationDateRangeKey, type ApplicationDateRangeValue } from "@/components/finance/ApplicationDateShortcutBar";
import MaskedCopyText from "@/components/MaskedCopyText";
import PageHeader from "@/components/PageHeader";
import ProductCascadeSelector, {
  type ProductCascadeValue,
} from "@/components/ProductCascadeSelector";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import PermissionControl from "@/components/auth/PermissionControl";
import useAuth from "@/components/auth/useAuth";
import StudentFormModal from "@/pages/education/StudentFormModal";
import {
  fetchStudents,
  type StudentListItem,
} from "@/api/students";
import { STUDENT_GENDER_LABELS } from "@/constants/student";
import { formatDateTime } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  teacherId?: number;
  productSelection?: ProductCascadeValue;
};

/**
 * Render the education student list based on the P0 student-list prototype.
 */
function StudentListPage() {
  const { user } = useAuth();
  const [form] = Form.useForm<FilterValues>();
  const navigate = useNavigate();
  const [items, setItems] = useState<StudentListItem[]>([]);
  const [editingStudent, setEditingStudent] = useState<StudentListItem | null>(null);
  const [loading, setLoading] = useState(false);
  const [enrolledRangeKey, setEnrolledRangeKey] = useState<ApplicationDateRangeKey>("all");
  const [enrolledRange, setEnrolledRange] = useState<ApplicationDateRangeValue>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);

  async function loadStudents(nextPage = page, nextPageSize = pageSize, nextEnrolledRange = enrolledRange) {
    const values = form.getFieldsValue();
    setLoading(true);
    try {
      const data = await fetchStudents({
        keyword: values.keyword?.trim(),
        teacherId: values.teacherId,
        productId: values.productSelection?.productId,
        certificateId: values.productSelection?.certificateId,
        workTypeId: values.productSelection?.workTypeId,
        workLevelId: values.productSelection?.workLevelId,
        workDirectionId: values.productSelection?.workDirectionId,
        enrolledStart: nextEnrolledRange?.[0]?.format("YYYY-MM-DD"),
        enrolledEnd: nextEnrolledRange?.[1]?.format("YYYY-MM-DD"),
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(data.items);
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

  const search = (nextRange = enrolledRange) => {
    void loadStudents(1, pageSize, nextRange);
  };

  const resetSearch = () => {
    form.resetFields();
    setEnrolledRangeKey("all");
    setEnrolledRange(null);
    void loadStudents(1, pageSize, null);
  };

  function canEditStudentRow(record: StudentListItem) {
    if (!user) {
      return false;
    }
    const relatedIds = [
      record.ownerId,
      record.sourceOwnerId,
      record.recruiterId,
      ...record.orderPreviews.map((order) => order.teacherId),
    ].filter(
      (value): value is number => typeof value === "number" && value > 0,
    );
    if (!relatedIds.length) {
      return false;
    }
    return relatedIds.includes(user.id);
  }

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
          maskPhone
          idCardNo={record.idCardNo}
          certificateName={record.latestCertificateName}
        />
      ),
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
      render: (value) => `${value || 0} 笔`,
    },
    {
      title: "注册时间",
      dataIndex: "firstEnrolledAt",
      width: 170,
      render: (value) => formatDateTime(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 120,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="education:student:detail">
          <Button size="small" color="default" variant="filled" onClick={() => navigate(`/education/students/${record.id}`)}>
            详情
          </Button>
          </PermissionControl>
          {canEditStudentRow(record) ? (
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
          ) : null}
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
          </Space>
        }
      />

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" onFinish={() => search()} onKeyDown={submitOnEnter(() => search())}>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <Form.Item label="关键词" name="keyword" className="mb-0">
              <Input allowClear placeholder="姓名/电话/身份证/编号" />
            </Form.Item>
            <Form.Item label="班主任" name="teacherId" className="mb-0">
              <AcademicTeacherSelect allowClear includeInactive placeholder="全部班主任" />
            </Form.Item>
            <Form.Item label="报名产品" name="productSelection" className="mb-0">
              <ProductCascadeSelector placeholder="工种/等级/方向/证书/产品" />
            </Form.Item>
          </div>
        </Form>
      </div>

      <ApplicationDateShortcutBar
        rangeKey={enrolledRangeKey}
        range={enrolledRange}
        onRangeKeyChange={setEnrolledRangeKey}
        onRangeChange={setEnrolledRange}
        onSearch={search}
        onReset={resetSearch}
      />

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

      {editingStudent ? (
        <StudentFormModal
          student={editingStudent}
          onClose={() => setEditingStudent(null)}
          onSaved={() => {
            setEditingStudent(null);
            loadStudents(page, pageSize);
          }}
        />
      ) : null}
    </div>
  );
}

export default StudentListPage;
