import { useEffect, useMemo, useState } from "react";
import {
  Avatar,
  Button,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Statistic,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import { PlusOutlined, ReloadOutlined, SearchOutlined, StarFilled, UserSwitchOutlined } from "@ant-design/icons";
import type { ColumnsType } from "antd/es/table";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import {
  createEducationTeacher,
  deleteEducationTeacher,
  fetchEducationSiteOptions,
  fetchEducationTeacherStats,
  fetchEducationTeacherSystemUsers,
  fetchEducationTeachers,
  updateEducationTeacher,
  type CommonStatus,
  type EducationSiteOption,
  type EducationTeacherItem,
  type EducationTeacherPayload,
  type TeacherSystemUserOption,
  type TeacherStats,
  type TeacherType,
} from "@/api/booking";
import { formatDateTime } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  teacherType?: TeacherType;
  subject?: string;
  siteId?: number;
  status?: CommonStatus;
};

const TEACHER_TYPE_LABELS: Record<TeacherType, string> = {
  FULL_TIME: "专职",
  PART_TIME: "兼职",
};

const STATUS_LABELS: Record<CommonStatus, string> = {
  ACTIVE: "在职",
  DISABLED: "离职",
};

const TEACHER_TYPE_OPTIONS = [
  { label: "专职", value: "FULL_TIME" },
  { label: "兼职", value: "PART_TIME" },
];

const SUBJECT_OPTIONS = [
  { label: "消防设施操作员", value: "消防设施操作员" },
  { label: "注册安全工程师", value: "注册安全工程师" },
  { label: "一级消防工程师", value: "一级消防工程师" },
];

const STATUS_OPTIONS = [
  { label: "在职", value: "ACTIVE" },
  { label: "离职", value: "DISABLED" },
];

const DEFAULT_STATS: TeacherStats = {
  totalCount: 0,
  fullTimeCount: 0,
  partTimeCount: 0,
  averageRating: 0,
};

function teacherTypeTag(value: TeacherType) {
  return <Tag color={value === "FULL_TIME" ? "blue" : "orange"}>{TEACHER_TYPE_LABELS[value]}</Tag>;
}

function statusTag(value: CommonStatus) {
  return <Tag color={value === "ACTIVE" ? "green" : "default"}>{STATUS_LABELS[value]}</Tag>;
}

/**
 * Render the education teacher list page based on the P0 teacher prototype.
 */
function TeacherListPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [filterForm] = Form.useForm<FilterValues>();
  const [teacherForm] = Form.useForm<EducationTeacherPayload>();
  const [items, setItems] = useState<EducationTeacherItem[]>([]);
  const [siteOptions, setSiteOptions] = useState<EducationSiteOption[]>([]);
  const [stats, setStats] = useState<TeacherStats>(DEFAULT_STATS);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [userMatchOpen, setUserMatchOpen] = useState(false);
  const [userLoading, setUserLoading] = useState(false);
  const [userKeyword, setUserKeyword] = useState("");
  const [userItems, setUserItems] = useState<TeacherSystemUserOption[]>([]);
  const [userPage, setUserPage] = useState(1);
  const [userPageSize, setUserPageSize] = useState(10);
  const [userTotal, setUserTotal] = useState(0);
  const [editingItem, setEditingItem] = useState<EducationTeacherItem | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);

  const siteSelectOptions = useMemo(
    () => siteOptions.map((item) => ({ label: item.siteName, value: item.id })),
    [siteOptions],
  );

  async function loadSiteOptions() {
    try {
      setSiteOptions(await fetchEducationSiteOptions());
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "站点选项加载失败");
    }
  }

  async function loadStats() {
    try {
      setStats(await fetchEducationTeacherStats());
    } catch {
      setStats(DEFAULT_STATS);
    }
  }

  async function loadTeachers(nextPage = page, nextPageSize = pageSize) {
    const values = filterForm.getFieldsValue();
    setLoading(true);
    try {
      const data = await fetchEducationTeachers({
        keyword: values.keyword?.trim(),
        teacherType: values.teacherType,
        subject: values.subject,
        siteId: values.siteId,
        status: values.status,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(data.items);
      setPage(data.page);
      setPageSize(data.pageSize);
      setTotal(data.total);
      void loadStats();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "讲师列表加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadSiteOptions();
    void loadStats();
    void loadTeachers(1, pageSize);
  }, []);

  function openCreateModal() {
    setEditingItem(null);
    teacherForm.setFieldsValue({
      teacherType: "FULL_TIME",
      userId: undefined,
      subjects: [],
      siteIds: [],
      studentCount: 0,
      status: "ACTIVE",
    });
    setModalOpen(true);
  }

  function openEditModal(record: EducationTeacherItem) {
    setEditingItem(record);
    teacherForm.setFieldsValue({
      teacherName: record.teacherName,
      teacherType: record.teacherType,
      userId: record.userId,
      phone: record.phone,
      avatarUrl: record.avatarUrl,
      subjects: record.subjects,
      siteIds: record.siteIds,
      studentCount: record.studentCount,
      rating: record.rating,
      status: record.status,
      remark: record.remark,
    });
    setModalOpen(true);
  }

  async function submitTeacher() {
    setSaving(true);
    try {
      const values = await teacherForm.validateFields();
      const payload: EducationTeacherPayload = {
        ...values,
        subjects: values.subjects || [],
        siteIds: values.siteIds || [],
        studentCount: values.studentCount ?? 0,
      };
      if (editingItem) {
        await updateEducationTeacher(editingItem.id, payload);
      } else {
        await createEducationTeacher(payload);
      }
      messageApi.success("讲师已保存");
      setModalOpen(false);
      setEditingItem(null);
      void loadTeachers(editingItem ? page : 1, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存讲师失败");
    } finally {
      setSaving(false);
    }
  }

  async function removeTeacher(record: EducationTeacherItem) {
    try {
      await deleteEducationTeacher(record.id);
      messageApi.success("讲师已删除");
      void loadTeachers(1, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "删除讲师失败");
    }
  }

  async function loadSystemUsers(nextPage = userPage, nextPageSize = userPageSize, nextKeyword = userKeyword) {
    setUserLoading(true);
    try {
      const data = await fetchEducationTeacherSystemUsers({
        keyword: nextKeyword.trim(),
        page: nextPage,
        pageSize: nextPageSize,
      });
      setUserItems(data.items);
      setUserPage(data.page);
      setUserPageSize(data.pageSize);
      setUserTotal(data.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "系统老师列表加载失败");
    } finally {
      setUserLoading(false);
    }
  }

  function openUserMatchModal() {
    setUserMatchOpen(true);
    void loadSystemUsers(1, userPageSize, userKeyword);
  }

  function selectSystemUser(record: TeacherSystemUserOption) {
    teacherForm.setFieldsValue({
      userId: record.id,
      teacherName: record.realName,
      phone: record.phone,
      avatarUrl: record.avatar,
    });
    setUserMatchOpen(false);
    messageApi.success("已匹配系统老师");
  }

  const userColumns: ColumnsType<TeacherSystemUserOption> = [
    {
      title: "姓名",
      dataIndex: "realName",
      width: 150,
      render: (value: string, record) => (
        <div className="flex items-center gap-2">
          <Avatar size="small" src={record.avatar}>{value?.slice(0, 1) || "用"}</Avatar>
          <span>{value}</span>
        </div>
      ),
    },
    { title: "账号", dataIndex: "username", width: 120 },
    { title: "手机号", dataIndex: "phone", width: 130, render: (value) => value || "-" },
    { title: "部门", dataIndex: "departmentName", width: 160, render: (value) => value || "-" },
    { title: "岗位", dataIndex: "postName", width: 140, render: (value) => value || "-" },
    {
      title: "操作",
      key: "actions",
      width: 90,
      render: (_, record) => (
        <Button size="small" color="default" variant="filled" onClick={() => selectSystemUser(record)}>
          选择
        </Button>
      ),
    },
  ];

  const columns: TableColumnsType<EducationTeacherItem> = [
    {
      title: "讲师姓名",
      dataIndex: "teacherName",
      width: 150,
      render: (value: string, record) => (
        <div className="flex items-center gap-2">
          <Avatar size="small" src={record.avatarUrl}>{value?.slice(0, 1) || "讲"}</Avatar>
          <span>{value}</span>
        </div>
      ),
    },
    {
      title: "讲师类型",
      dataIndex: "teacherType",
      width: 100,
      render: (value: TeacherType) => teacherTypeTag(value),
    },
    {
      title: "授课科目",
      dataIndex: "subjects",
      width: 240,
      render: (value: string[]) => (value?.length ? value.map((item) => <Tag key={item}>{item}</Tag>) : "-"),
    },
    {
      title: "教学站点",
      dataIndex: "sites",
      width: 220,
      render: (_, record) => (record.sites.length ? record.sites.map((item) => <Tag key={item.siteId}>{item.siteName}</Tag>) : "-"),
    },
    { title: "课程数", dataIndex: "courseCount", width: 90 },
    { title: "学员数", dataIndex: "studentCount", width: 100 },
    {
      title: "评分",
      dataIndex: "rating",
      width: 90,
      render: (value?: number) => (value ? <span className="text-amber-500"><StarFilled /> {value.toFixed(1)}</span> : "-"),
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 90,
      render: (value: CommonStatus) => statusTag(value),
    },
    { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value) => formatDateTime(value) },
    {
      title: "操作",
      key: "actions",
      width: 160,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="education:teacher:update">
            <Button size="small" color="default" variant="filled" onClick={() => openEditModal(record)}>
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl permission="education:schedule:create">
            <Button size="small" color="default" variant="filled" onClick={() => messageApi.info("可在排课管理中选择该讲师排课")}>
              排课
            </Button>
          </PermissionControl>
          <PermissionControl permission="education:teacher:delete">
            <Popconfirm title="确认删除该讲师？" onConfirm={() => removeTeacher(record)}>
              <Button size="small" color="danger" variant="filled">
                删除
              </Button>
            </Popconfirm>
          </PermissionControl>
        </div>
      ),
    },
  ];

  function search() {
    void loadTeachers(1, pageSize);
  }

  function resetSearch() {
    filterForm.resetFields();
    void loadTeachers(1, pageSize);
  }

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="讲师列表"
        actions={
          <PermissionControl permission="education:teacher:create">
            <Button type="primary" icon={<PlusOutlined />} onClick={openCreateModal}>
              新增讲师
            </Button>
          </PermissionControl>
        }
      />

      <div className="mb-5 grid grid-cols-1 gap-4 md:grid-cols-4">
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="讲师总数" value={stats.totalCount} />
        </div>
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="专职讲师" value={stats.fullTimeCount} />
        </div>
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="兼职讲师" value={stats.partTimeCount} />
        </div>
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="平均评分" value={stats.averageRating} precision={1} />
        </div>
      </div>

      <Form form={filterForm} className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3 xl:grid-cols-5">
          <Form.Item name="keyword" label="关键词" className="mb-0">
            <Input allowClear placeholder="讲师姓名 / 手机号" />
          </Form.Item>
          <Form.Item name="teacherType" label="讲师类型" className="mb-0">
            <Select allowClear options={TEACHER_TYPE_OPTIONS} placeholder="全部类型" />
          </Form.Item>
          <Form.Item name="subject" label="授课科目" className="mb-0">
            <Select allowClear options={SUBJECT_OPTIONS} placeholder="全部科目" />
          </Form.Item>
          <Form.Item name="siteId" label="教学站点" className="mb-0">
            <Select allowClear options={siteSelectOptions} placeholder="全部站点" />
          </Form.Item>
          <Form.Item name="status" label="状态" className="mb-0">
            <Select allowClear options={STATUS_OPTIONS} placeholder="全部状态" />
          </Form.Item>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" icon={<SearchOutlined />} onClick={search}>
            查询
          </Button>
          <Button icon={<ReloadOutlined />} onClick={resetSearch}>
            重置
          </Button>
        </div>
      </Form>

      <div className="prototype-table-card">
        <DataTable<EducationTeacherItem>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          onChange={(pagination) => {
            void loadTeachers(pagination.current || 1, pagination.pageSize || 10);
          }}
        />
      </div>

      <Modal
        title={
          <div className="flex items-center justify-between gap-3 pr-8">
            <span>{editingItem ? "编辑讲师" : "新增讲师"}</span>
            <Button icon={<UserSwitchOutlined />} onClick={openUserMatchModal}>
              系统老师匹配
            </Button>
          </div>
        }
        open={modalOpen}
        confirmLoading={saving}
        onOk={submitTeacher}
        onCancel={() => {
          setModalOpen(false);
          setEditingItem(null);
        }}
        destroyOnHidden
        width={720}
      >
        <Form
          form={teacherForm}
          layout="vertical"
          initialValues={{ teacherType: "FULL_TIME", subjects: [], siteIds: [], studentCount: 0, status: "ACTIVE" }}
          onKeyDown={submitOnEnter(submitTeacher)}
        >
          <Form.Item name="userId" hidden>
            <Input />
          </Form.Item>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Form.Item name="teacherName" label="讲师姓名" rules={[{ required: true, message: "请输入讲师姓名" }, { max: 64, message: "讲师姓名不能超过64个字符" }]}>
              <Input placeholder="请输入讲师姓名" />
            </Form.Item>
            <Form.Item name="teacherType" label="讲师类型" rules={[{ required: true, message: "请选择讲师类型" }]}>
              <Select options={TEACHER_TYPE_OPTIONS} searchMode="off" />
            </Form.Item>
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Form.Item name="phone" label="手机号" rules={[{ max: 32, message: "手机号不能超过32个字符" }]}>
              <Input placeholder="请输入手机号" />
            </Form.Item>
            <Form.Item name="avatarUrl" label="头像地址" rules={[{ max: 512, message: "头像地址不能超过512个字符" }]}>
              <Input placeholder="请输入头像地址" />
            </Form.Item>
          </div>
          <Form.Item name="subjects" label="授课科目" rules={[{ required: true, message: "请选择授课科目" }]}>
            <Select mode="multiple" options={SUBJECT_OPTIONS} placeholder="请选择授课科目" />
          </Form.Item>
          <Form.Item name="siteIds" label="教学站点" rules={[{ required: true, message: "请选择教学站点" }]}>
            <Select mode="multiple" allowClear options={siteSelectOptions} placeholder="请选择教学站点" />
          </Form.Item>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <Form.Item name="studentCount" label="学员数" rules={[{ required: true, message: "请输入学员数" }]}>
              <InputNumber min={0} max={1000000} className="w-full" />
            </Form.Item>
            <Form.Item name="rating" label="评分">
              <InputNumber min={0} max={5} step={0.1} precision={1} className="w-full" />
            </Form.Item>
            <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
              <Select options={STATUS_OPTIONS} searchMode="off" />
            </Form.Item>
          </div>
          <Form.Item name="remark" label="备注" rules={[{ max: 1000, message: "备注不能超过1000个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="系统老师匹配"
        open={userMatchOpen}
        footer={null}
        onCancel={() => setUserMatchOpen(false)}
        destroyOnHidden
        width={820}
      >
        <div className="mb-4 flex flex-col gap-3 md:flex-row">
          <Input.Search
            allowClear
            value={userKeyword}
            placeholder="搜索姓名 / 账号 / 手机号 / 邮箱"
            onChange={(event) => setUserKeyword(event.target.value)}
            onSearch={(value) => {
              setUserKeyword(value);
              void loadSystemUsers(1, userPageSize, value);
            }}
          />
          <Button icon={<ReloadOutlined />} onClick={() => loadSystemUsers(1, userPageSize, userKeyword)}>
            刷新
          </Button>
        </div>
        <DataTable<TeacherSystemUserOption>
          rowKey="id"
          columns={userColumns}
          dataSource={userItems}
          loading={userLoading}
          pagination={{ current: userPage, pageSize: userPageSize, total: userTotal, showSizeChanger: true }}
          onChange={(pagination) => {
            void loadSystemUsers(pagination.current || 1, pagination.pageSize || 10, userKeyword);
          }}
        />
      </Modal>
    </div>
  );
}

export default TeacherListPage;
