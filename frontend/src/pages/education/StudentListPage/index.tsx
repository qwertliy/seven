import { useEffect, useState } from "react";
import {
  Button,
  DatePicker,
  Form,
  Input,
  Space,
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
import PermissionControl from "@/components/auth/PermissionControl";
import StudentFormModal from "@/pages/education/StudentFormModal";
import {
  fetchStudents,
  type StudentListItem,
  type StudentDetail,
} from "@/api/students";
import { STUDENT_GENDER_LABELS } from "@/constants/student";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  productSelection?: ProductCascadeValue;
  enrolledRange?: [unknown, unknown];
};

/**
 * Render the education student list based on the P0 student-list prototype.
 */
function StudentListPage() {
  const [form] = Form.useForm<FilterValues>();
  const navigate = useNavigate();
  const [items, setItems] = useState<StudentListItem[]>([]);
  const [editingStudent, setEditingStudent] = useState<StudentListItem | null>(null);
  const [creatingStudent, setCreatingStudent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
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

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" onFinish={() => loadStudents(1, pageSize)}>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
            <Form.Item label="关键词" name="keyword" className="mb-0">
              <Input allowClear placeholder="姓名/电话/身份证/编号" />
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
    </div>
  );
}

export default StudentListPage;
