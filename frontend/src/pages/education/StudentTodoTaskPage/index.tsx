import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Button,
  DatePicker,
  Descriptions,
  Form,
  Input,
  Modal,
  Select,
  Space,
  Timeline,
  Tooltip,
  message,
  type TableColumnsType,
} from "antd";
import { Bell, Plus, RefreshCw, RotateCcw, Search, XCircle } from "lucide-react";
import {
  cancelStudentTodo,
  createStudentTodo,
  fetchStudentTodoDetail,
  fetchStudentTodos,
  reopenStudentTodo,
  urgeStudentTodo,
  type StudentTodoActionType,
  type StudentTodoCreatePayload,
  type StudentTodoPriority,
  type StudentTodoStatus,
  type StudentTodoTask,
  type StudentTodoTaskType,
} from "@/api/studentTodos";
import { fetchStudents, type StudentListItem } from "@/api/students";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import PermissionControl from "@/components/auth/PermissionControl";
import StatusTag from "@/components/StatusTag";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  taskType?: StudentTodoTaskType;
  status?: StudentTodoStatus;
  createdRange?: [{ format: (pattern: string) => string }, { format: (pattern: string) => string }];
};

type CreateFormValues = {
  studentId: number;
  taskType: StudentTodoTaskType;
  title: string;
  content: string;
  priority: StudentTodoPriority;
  dueAt?: { format: (pattern: string) => string };
  actionType?: StudentTodoActionType;
  actionUrl?: string;
  remark?: string;
};

const TASK_TYPE_OPTIONS: { label: string; value: StudentTodoTaskType }[] = [
  { label: "资料填写", value: "MATERIAL_FILL" },
  { label: "资料驳回补充", value: "MATERIAL_REJECTED" },
  { label: "待支付", value: "PAYMENT_PENDING" },
  { label: "考试通知确认", value: "EXAM_NOTICE_CONFIRM" },
  { label: "考试报名确认", value: "EXAM_REGISTRATION_CONFIRM" },
  { label: "约课确认", value: "COURSE_BOOKING_CONFIRM" },
  { label: "发票重提", value: "INVOICE_RESUBMIT" },
  { label: "证书领取确认", value: "CERTIFICATE_RECEIVE_CONFIRM" },
  { label: "自定义通知", value: "CUSTOM_NOTICE" },
];

const STATUS_OPTIONS: { label: string; value: StudentTodoStatus }[] = [
  { label: "待处理", value: "PENDING" },
  { label: "已查看", value: "VIEWED" },
  { label: "办理中", value: "IN_PROGRESS" },
  { label: "已提交", value: "SUBMITTED" },
  { label: "已驳回", value: "REJECTED" },
  { label: "已完成", value: "COMPLETED" },
  { label: "已取消", value: "CANCELED" },
  { label: "已过期", value: "EXPIRED" },
];

const PRIORITY_OPTIONS: { label: string; value: StudentTodoPriority }[] = [
  { label: "低", value: "LOW" },
  { label: "普通", value: "NORMAL" },
  { label: "高", value: "HIGH" },
  { label: "紧急", value: "URGENT" },
];

const ACTION_TYPE_OPTIONS: { label: string; value: StudentTodoActionType }[] = [
  { label: "打开资料表单", value: "OPEN_MATERIAL_FORM" },
  { label: "打开支付", value: "OPEN_PAYMENT" },
  { label: "确认考试通知", value: "CONFIRM_EXAM_NOTICE" },
  { label: "打开自定义链接", value: "OPEN_CUSTOM_URL" },
  { label: "仅确认", value: "CONFIRM_ONLY" },
];

const statusLabelMap = Object.fromEntries(STATUS_OPTIONS.map((item) => [item.value, item.label])) as Record<StudentTodoStatus, string>;
const taskTypeLabelMap = Object.fromEntries(TASK_TYPE_OPTIONS.map((item) => [item.value, item.label])) as Record<StudentTodoTaskType, string>;
const priorityLabelMap = Object.fromEntries(PRIORITY_OPTIONS.map((item) => [item.value, item.label])) as Record<StudentTodoPriority, string>;

function statusVariant(status: StudentTodoStatus) {
  if (status === "COMPLETED") return "success";
  if (status === "CANCELED" || status === "EXPIRED") return "info";
  if (status === "REJECTED") return "danger";
  if (status === "SUBMITTED") return "warning";
  return "warning";
}

function priorityVariant(priority: StudentTodoPriority) {
  if (priority === "URGENT") return "danger";
  if (priority === "HIGH") return "warning";
  if (priority === "LOW") return "info";
  return "info";
}

/**
 * Render admin learner todo task management page.
 */
function StudentTodoTaskPage() {
  const [filterForm] = Form.useForm<FilterValues>();
  const [createForm] = Form.useForm<CreateFormValues>();
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<StudentTodoTask[]>([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [createOpen, setCreateOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [studentOptions, setStudentOptions] = useState<{ label: string; value: number }[]>([]);
  const [studentLoading, setStudentLoading] = useState(false);
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detail, setDetail] = useState<StudentTodoTask | null>(null);

  const loadTodos = useCallback(async (nextPage: number, nextPageSize: number) => {
    const values = filterForm.getFieldsValue();
    const range = values.createdRange;
    setLoading(true);
    try {
      const data = await fetchStudentTodos({
        keyword: values.keyword?.trim(),
        taskType: values.taskType,
        status: values.status,
        startTime: range?.[0]?.format("YYYY-MM-DD 00:00:00"),
        endTime: range?.[1]?.format("YYYY-MM-DD 23:59:59"),
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(data.items);
      setPage(data.page);
      setPageSize(data.pageSize);
      setTotal(data.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "学员待办加载失败");
    } finally {
      setLoading(false);
    }
  }, [filterForm, messageApi]);

  const loadStudentOptions = useCallback(async (keyword?: string) => {
    setStudentLoading(true);
    try {
      const data = await fetchStudents({ keyword: keyword?.trim(), page: 1, pageSize: 10 });
      setStudentOptions(
        data.items.map((item: StudentListItem) => ({
          label: `${item.studentName || "-"} ${item.phone || ""}`,
          value: item.id,
        })),
      );
    } catch {
      setStudentOptions([]);
    } finally {
      setStudentLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadTodos(1, 10);
    void loadStudentOptions();
  }, [loadStudentOptions, loadTodos]);

  const openDetail = async (taskId: number) => {
    setDetailOpen(true);
    setDetailLoading(true);
    try {
      setDetail(await fetchStudentTodoDetail(taskId));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "学员待办详情加载失败");
    } finally {
      setDetailLoading(false);
    }
  };

  const refreshCurrent = () => loadTodos(page, pageSize);

  const submitCreate = async () => {
    const values = await createForm.validateFields();
    const payload: StudentTodoCreatePayload = {
      studentId: values.studentId,
      taskType: values.taskType,
      title: values.title.trim(),
      content: values.content.trim(),
      priority: values.priority,
      dueAt: values.dueAt?.format("YYYY-MM-DD HH:mm:ss"),
      actionType: values.actionType,
      actionUrl: values.actionUrl?.trim(),
      remark: values.remark?.trim(),
    };
    setSaving(true);
    try {
      await createStudentTodo(payload);
      messageApi.success("学员待办已创建");
      setCreateOpen(false);
      createForm.resetFields();
      await loadTodos(1, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "学员待办创建失败");
    } finally {
      setSaving(false);
    }
  };

  const handleUrge = async (record: StudentTodoTask) => {
    try {
      await urgeStudentTodo(record.id);
      messageApi.success("催办已发送");
      await refreshCurrent();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "催办失败");
    }
  };

  const handleCancel = (record: StudentTodoTask) => {
    Modal.confirm({
      title: "取消学员待办",
      content: `确认取消【${record.title}】吗？`,
      okText: "确认",
      cancelText: "返回",
      onOk: async () => {
        try {
          await cancelStudentTodo(record.id, "后台取消");
          messageApi.success("学员待办已取消");
          await refreshCurrent();
        } catch (error) {
          messageApi.error(error instanceof Error ? error.message : "取消失败");
        }
      },
    });
  };

  const handleReopen = async (record: StudentTodoTask) => {
    try {
      await reopenStudentTodo(record.id);
      messageApi.success("学员待办已重新打开");
      await refreshCurrent();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "重新打开失败");
    }
  };

  const columns = useMemo<TableColumnsType<StudentTodoTask>>(
    () => [
      {
        title: "待办标题",
        dataIndex: "title",
        width: 260,
        fixed: "left",
        render: (value, record) => (
          <div className="max-w-[260px]">
            <button
              type="button"
              className="prototype-link block max-w-full truncate border-0 bg-transparent p-0 text-left font-medium"
              onClick={() => void openDetail(record.id)}
            >
              {value || "-"}
            </button>
            <div className="truncate text-xs text-slate-400">{record.taskNo}</div>
          </div>
        ),
      },
      {
        title: "学员",
        dataIndex: ["student", "studentName"],
        width: 170,
        fixed: "left",
        render: (_, record) => (
          <StudentProfilePopover
            studentId={record.student?.id || record.studentId}
            name={record.student?.studentName}
            phone={record.student?.phone}
            maskPhone
          />
        ),
      },
      {
        title: "类型",
        dataIndex: "taskType",
        width: 150,
        render: (value: StudentTodoTaskType) => taskTypeLabelMap[value] || value,
      },
      {
        title: "状态",
        dataIndex: "status",
        width: 110,
        render: (value: StudentTodoStatus) => <StatusTag variant={statusVariant(value)} label={statusLabelMap[value] || value} />,
      },
      {
        title: "优先级",
        dataIndex: "priority",
        width: 100,
        render: (value: StudentTodoPriority) => <StatusTag variant={priorityVariant(value)} label={priorityLabelMap[value] || value} />,
      },
      {
        title: "关联订单",
        dataIndex: ["order", "orderNo"],
        width: 220,
        render: (_, record) => record.order ? (
          <div className="max-w-[220px]">
            <div className="truncate font-medium text-slate-800">{record.order.orderNo || "-"}</div>
            <div className="truncate text-xs text-slate-400">{record.order.productName || record.order.certificateName || "-"}</div>
          </div>
        ) : "-",
      },
      {
        title: "截止时间",
        dataIndex: "dueAt",
        width: 170,
        render: (value?: string) => formatDateTime(value),
      },
      {
        title: "催办次数",
        dataIndex: "urgeCount",
        width: 100,
      },
      {
        title: "创建时间",
        dataIndex: "createdAt",
        width: 170,
        render: (value?: string) => formatDateTime(value),
      },
      {
        title: "操作",
        key: "actions",
        width: 240,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions pr-2">
            <Space size={8}>
              <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record.id)}>
                查看
              </Button>
              {["PENDING", "VIEWED", "IN_PROGRESS", "SUBMITTED", "REJECTED"].includes(record.status) ? (
                <PermissionControl permission="education:student-todo:urge">
                  <Tooltip title="催办">
                    <Button size="small" color="default" variant="filled" icon={<Bell size={14} />} onClick={() => void handleUrge(record)} />
                  </Tooltip>
                </PermissionControl>
              ) : null}
              {["PENDING", "VIEWED", "IN_PROGRESS", "SUBMITTED", "REJECTED"].includes(record.status) ? (
                <PermissionControl permission="education:student-todo:cancel">
                  <Tooltip title="取消">
                    <Button size="small" color="danger" variant="filled" icon={<XCircle size={14} />} onClick={() => handleCancel(record)} />
                  </Tooltip>
                </PermissionControl>
              ) : null}
              {record.status === "CANCELED" || record.status === "EXPIRED" ? (
                <PermissionControl permission="education:student-todo:reopen">
                  <Tooltip title="重新打开">
                    <Button size="small" color="default" variant="filled" icon={<RotateCcw size={14} />} onClick={() => void handleReopen(record)} />
                  </Tooltip>
                </PermissionControl>
              ) : null}
            </Space>
          </div>
        ),
      },
    ],
    [],
  );

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="学员待办"
        actions={
          <PermissionControl permission="education:student-todo:create">
            <Button type="primary" icon={<Plus size={16} />} onClick={() => setCreateOpen(true)}>
              新增待办
            </Button>
          </PermissionControl>
        }
      />

      <div className="prototype-filter-card">
        <Form form={filterForm} layout="vertical" onFinish={() => void loadTodos(1, pageSize)}>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
            <Form.Item label="关键词" name="keyword" className="mb-0">
              <Input allowClear placeholder="标题/内容/待办编号" />
            </Form.Item>
            <Form.Item label="待办类型" name="taskType" className="mb-0">
              <Select allowClear showSearch optionFilterProp="label" options={TASK_TYPE_OPTIONS} placeholder="全部类型" />
            </Form.Item>
            <Form.Item label="状态" name="status" className="mb-0">
              <Select allowClear showSearch optionFilterProp="label" options={STATUS_OPTIONS} placeholder="全部状态" />
            </Form.Item>
            <Form.Item label="创建时间" name="createdRange" className="mb-0">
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
                    filterForm.resetFields();
                    void loadTodos(1, pageSize);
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
        <DataTable<StudentTodoTask>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          scroll={{ x: 1540 }}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            showTotal: (count) => `共 ${count} 条记录`,
            onChange: (nextPage, nextPageSize) => void loadTodos(nextPage, nextPageSize),
          }}
        />
      </div>

      <Modal
        title="新增学员待办"
        open={createOpen}
        confirmLoading={saving}
        width={720}
        onCancel={() => setCreateOpen(false)}
        onOk={() => void submitCreate()}
      >
        <Form form={createForm} layout="vertical" initialValues={{ priority: "NORMAL", taskType: "CUSTOM_NOTICE" }}>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <Form.Item label="学员" name="studentId" rules={[{ required: true, message: "请选择学员" }]}>
              <Select
                showSearch
                filterOption={false}
                loading={studentLoading}
                options={studentOptions}
                placeholder="搜索学员姓名/手机号"
                onSearch={(value) => void loadStudentOptions(value)}
                onFocus={() => void loadStudentOptions()}
              />
            </Form.Item>
            <Form.Item label="待办类型" name="taskType" rules={[{ required: true, message: "请选择待办类型" }]}>
              <Select showSearch optionFilterProp="label" options={TASK_TYPE_OPTIONS} />
            </Form.Item>
            <Form.Item label="优先级" name="priority" rules={[{ required: true, message: "请选择优先级" }]}>
              <Select showSearch optionFilterProp="label" options={PRIORITY_OPTIONS} />
            </Form.Item>
            <Form.Item label="截止时间" name="dueAt">
              <DatePicker showTime className="w-full" />
            </Form.Item>
            <Form.Item label="办理动作" name="actionType">
              <Select allowClear showSearch optionFilterProp="label" options={ACTION_TYPE_OPTIONS} placeholder="选择办理动作" />
            </Form.Item>
            <Form.Item label="跳转地址" name="actionUrl" rules={[{ max: 500, message: "跳转地址不能超过500个字符" }]}>
              <Input allowClear placeholder="/pages/..." />
            </Form.Item>
          </div>
          <Form.Item label="标题" name="title" rules={[{ required: true, message: "请输入标题" }, { max: 255, message: "标题不能超过255个字符" }]}>
            <Input allowClear placeholder="请输入待办标题" />
          </Form.Item>
          <Form.Item label="内容" name="content" rules={[{ required: true, message: "请输入内容" }, { max: 2000, message: "内容不能超过2000个字符" }]}>
            <Input.TextArea rows={4} showCount maxLength={2000} placeholder="请输入学员端展示内容" />
          </Form.Item>
          <Form.Item label="备注" name="remark" rules={[{ max: 1000, message: "备注不能超过1000个字符" }]}>
            <Input.TextArea rows={2} showCount maxLength={1000} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="学员待办详情"
        open={detailOpen}
        width={820}
        footer={null}
        loading={detailLoading}
        onCancel={() => {
          setDetailOpen(false);
          setDetail(null);
        }}
      >
        {detail ? (
          <Space direction="vertical" size={16} className="w-full">
            <Descriptions size="small" column={2} bordered>
              <Descriptions.Item label="待办编号">{detail.taskNo}</Descriptions.Item>
              <Descriptions.Item label="状态">
                <StatusTag variant={statusVariant(detail.status)} label={statusLabelMap[detail.status] || detail.status} />
              </Descriptions.Item>
              <Descriptions.Item label="学员">{detail.student?.studentName || "-"}</Descriptions.Item>
              <Descriptions.Item label="手机号">{detail.student?.phone || "-"}</Descriptions.Item>
              <Descriptions.Item label="类型">{taskTypeLabelMap[detail.taskType] || detail.taskType}</Descriptions.Item>
              <Descriptions.Item label="优先级">{priorityLabelMap[detail.priority] || detail.priority}</Descriptions.Item>
              <Descriptions.Item label="截止时间">{formatDateTime(detail.dueAt)}</Descriptions.Item>
              <Descriptions.Item label="创建时间">{formatDateTime(detail.createdAt)}</Descriptions.Item>
              <Descriptions.Item label="标题" span={2}>{detail.title}</Descriptions.Item>
              <Descriptions.Item label="内容" span={2}>{detail.content}</Descriptions.Item>
              <Descriptions.Item label="备注" span={2}>{detail.remark || "-"}</Descriptions.Item>
            </Descriptions>
            <Timeline
              items={(detail.events || []).map((event) => ({
                children: (
                  <div>
                    <div className="text-sm text-slate-800">{event.content}</div>
                    <div className="text-xs text-slate-400">
                      {event.actorName || event.actorType} · {formatDateTime(event.createdAt)}
                    </div>
                  </div>
                ),
              }))}
            />
          </Space>
        ) : null}
      </Modal>
    </div>
  );
}

export default StudentTodoTaskPage;
