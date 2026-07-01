import { useEffect, useMemo, useState, type Key } from "react";
import {
  Button,
  Descriptions,
  Drawer,
  Empty,
  Form,
  Image,
  Input,
  Modal,
  Popconfirm,
  Select,
  Space,
  Switch,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import { FileDown, FileUp, Plus, RefreshCw, Search, UserPlus } from "lucide-react";
import DataTable from "@/components/DataTable";
import AcademicTeacherSelect from "@/components/AcademicTeacherSelect";
import MaskedCopyText from "@/components/MaskedCopyText";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import { formatDateTimeSecond } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import type { OperationLogItem } from "@/api/operationLogs";
import {
  createEducationClass,
  exportEducationClassStudents,
  fetchClassEligibleStudents,
  fetchEducationClass,
  fetchEducationClassOperationLogs,
  fetchEducationClassRules,
  fetchEducationClasses,
  pullEducationClassStudents,
  removeEducationClassStudent,
  transferEducationClassStudent,
  updateEducationClass,
  type EducationClassDetail,
  type EducationClassGenerationMethod,
  type EducationClassItem,
  type EducationClassPayload,
  type EducationClassRuleItem,
  type EducationClassStatus,
  type EducationClassStudent,
  type EligibleClassStudent,
} from "@/api/educationClasses";
import { fetchCourseProductOptions, type CourseProductOption } from "@/api/courseProduct";
import ClassStudentImportModal from "./components/ClassStudentImportModal";

const GENERATION_METHOD_LABELS: Record<EducationClassGenerationMethod, string> = {
  MANUAL: "手动创建",
  RULE: "规则生成",
  SYSTEM: "系统生成",
};

const STATUS_LABELS: Record<EducationClassStatus, string> = {
  ACTIVE: "启用",
  DISABLED: "停用",
};

const STATUS_OPTIONS = [
  { label: "启用", value: "ACTIVE" },
  { label: "停用", value: "DISABLED" },
];

const GENERATION_METHOD_OPTIONS = [
  { label: "手动创建", value: "MANUAL" },
  { label: "规则生成", value: "RULE" },
  { label: "系统生成", value: "SYSTEM" },
];

function statusTag(value: EducationClassStatus) {
  return <Tag color={value === "ACTIVE" ? "green" : "default"}>{STATUS_LABELS[value] || value}</Tag>;
}

function renderHeadTeacherWechatQrCode(value?: string) {
  return value ? (
    <Image
      src={value}
      alt="班主任微信二维码"
      width={44}
      height={44}
      className="rounded-[8px] object-cover"
    />
  ) : (
    <span className="text-slate-400">-</span>
  );
}

function operationLogList(loading: boolean, records: OperationLogItem[]) {
  if (loading) {
    return <div className="py-8 text-center text-slate-500">操作日志加载中</div>;
  }
  if (!records.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无操作日志" />;
  }
  return (
    <div className="space-y-3">
      {records.map((record) => (
        <div key={record.id} className="rounded-[8px] border border-slate-100 bg-slate-50 px-3 py-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-medium text-slate-900">{record.content || "操作记录"}</div>
            <Tag color={record.success === false ? "red" : "green"}>{record.success === false ? "失败" : "成功"}</Tag>
          </div>
          <div className="mt-2 grid grid-cols-1 gap-2 text-xs text-slate-500 md:grid-cols-2">
            <span>操作人：{record.operatorName || "系统"}</span>
            <span>操作时间：{formatDateTimeSecond(record.createdAt, "")}</span>
            <span>对象：{record.targetDisplay || record.targetName || record.targetId || ""}</span>
            <span>请求：{record.requestMethod || ""} {record.requestPath || ""}</span>
          </div>
        </div>
      ))}
    </div>
  );
}

function ClassListPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [filterForm] = Form.useForm();
  const [classForm] = Form.useForm<EducationClassPayload>();
  const [studentFilterForm] = Form.useForm();
  const [items, setItems] = useState<EducationClassItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [productOptions, setProductOptions] = useState<CourseProductOption[]>([]);
  const [classRuleOptions, setClassRuleOptions] = useState<EducationClassRuleItem[]>([]);
  const [editingClass, setEditingClass] = useState<EducationClassItem | null>(null);
  const [classModalOpen, setClassModalOpen] = useState(false);
  const [classSaving, setClassSaving] = useState(false);
  const [detailOpen, setDetailOpen] = useState(false);
  const [activeClass, setActiveClass] = useState<EducationClassDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [studentModalOpen, setStudentModalOpen] = useState(false);
  const [studentItems, setStudentItems] = useState<EligibleClassStudent[]>([]);
  const [studentLoading, setStudentLoading] = useState(false);
  const [studentPage, setStudentPage] = useState(1);
  const [studentPageSize, setStudentPageSize] = useState(10);
  const [studentTotal, setStudentTotal] = useState(0);
  const [selectedOrderIds, setSelectedOrderIds] = useState<Key[]>([]);
  const [pulling, setPulling] = useState(false);
  const [transferForm] = Form.useForm<{ targetClassId: number }>();
  const [transferModalOpen, setTransferModalOpen] = useState(false);
  const [transferringStudent, setTransferringStudent] = useState<EducationClassStudent | null>(null);
  const [transferring, setTransferring] = useState(false);
  const [transferClassOptions, setTransferClassOptions] = useState<EducationClassItem[]>([]);
  const [transferClassLoading, setTransferClassLoading] = useState(false);
  const [operationLogOpen, setOperationLogOpen] = useState(false);
  const [operationLogs, setOperationLogs] = useState<OperationLogItem[]>([]);
  const [operationLogLoading, setOperationLogLoading] = useState(false);
  const [statusUpdatingIds, setStatusUpdatingIds] = useState<Set<number>>(new Set());
  const [importModalOpen, setImportModalOpen] = useState(false);
  const [exporting, setExporting] = useState(false);

  async function loadProducts(keyword?: string) {
    const data = await fetchCourseProductOptions({ keyword, page: 1, pageSize: 50 });
    setProductOptions(data.items);
  }

  async function loadClassRules(keyword?: string) {
    const data = await fetchEducationClassRules({ keyword, status: "ACTIVE", page: 1, pageSize: 50 });
    setClassRuleOptions(data.items);
  }

  async function loadClasses(nextPage = page, nextPageSize = pageSize) {
    setLoading(true);
    try {
      const values = filterForm.getFieldsValue();
      const data = await fetchEducationClasses({
        keyword: values.keyword,
        headTeacherId: values.headTeacherId,
        status: values.status,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(data.items);
      setPage(data.page);
      setPageSize(data.pageSize);
      setTotal(data.total);
    } finally {
      setLoading(false);
    }
  }

  async function loadTransferClassOptions(keyword?: string) {
    if (!activeClass) {
      return;
    }
    setTransferClassLoading(true);
    try {
      const data = await fetchEducationClasses({ keyword, status: "ACTIVE", page: 1, pageSize: 50 });
      setTransferClassOptions(data.items.filter((item) => item.id !== activeClass.id));
    } finally {
      setTransferClassLoading(false);
    }
  }

  async function openDetail(record: EducationClassItem) {
    setDetailOpen(true);
    setDetailLoading(true);
    try {
      setActiveClass(await fetchEducationClass(record.id));
    } finally {
      setDetailLoading(false);
    }
  }

  async function refreshActiveClass() {
    if (!activeClass) {
      return;
    }
    setActiveClass(await fetchEducationClass(activeClass.id));
    void loadClasses(page, pageSize);
  }

  function openCreateModal() {
    setEditingClass(null);
    classForm.resetFields();
    classForm.setFieldsValue({ generationMethod: "MANUAL", status: "ACTIVE" } as EducationClassPayload);
    void loadClassRules();
    setClassModalOpen(true);
  }

  function openEditModal(record: EducationClassItem) {
    setEditingClass(record);
    classForm.setFieldsValue({
      className: record.className,
      generationMethod: record.generationMethod,
      ruleId: record.ruleId,
      headTeacherId: record.headTeacherId,
      status: record.status,
      remark: record.remark,
    });
    if (record.generationMethod === "RULE") {
      void loadClassRules();
    }
    setClassModalOpen(true);
  }

  async function toggleClassStatus(record: EducationClassItem, checked: boolean) {
    const nextStatus: EducationClassStatus = checked ? "ACTIVE" : "DISABLED";
    setStatusUpdatingIds((prev) => new Set(prev).add(record.id));
    try {
      await updateEducationClass(record.id, {
        className: record.className,
        generationMethod: record.generationMethod,
        ruleId: record.generationMethod === "RULE" ? record.ruleId : undefined,
        headTeacherId: record.headTeacherId,
        status: nextStatus,
        remark: record.remark,
      });
      messageApi.success(nextStatus === "ACTIVE" ? "班级已启用" : "班级已停用");
      setItems((prev) => prev.map((item) => (item.id === record.id ? { ...item, status: nextStatus } : item)));
      if (activeClass?.id === record.id) {
        setActiveClass({ ...activeClass, status: nextStatus });
      }
    } finally {
      setStatusUpdatingIds((prev) => {
        const next = new Set(prev);
        next.delete(record.id);
        return next;
      });
    }
  }

  async function submitClass() {
    const values = await classForm.validateFields();
    setClassSaving(true);
    try {
      if (editingClass) {
        await updateEducationClass(editingClass.id, values);
        messageApi.success("班级已更新");
      } else {
        await createEducationClass(values);
        messageApi.success("班级已新增");
      }
      setClassModalOpen(false);
      void loadClasses(editingClass ? page : 1, pageSize);
    } finally {
      setClassSaving(false);
    }
  }

  async function loadEligibleStudents(nextPage = studentPage, nextPageSize = studentPageSize) {
    if (!activeClass) {
      return;
    }
    setStudentLoading(true);
    try {
      const values = studentFilterForm.getFieldsValue();
      const data = await fetchClassEligibleStudents(activeClass.id, {
        keyword: values.keyword,
        productId: values.productId,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setStudentItems(data.items);
      setStudentPage(data.page);
      setStudentPageSize(data.pageSize);
      setStudentTotal(data.total);
    } finally {
      setStudentLoading(false);
    }
  }

  async function openPullModal() {
    setSelectedOrderIds([]);
    setStudentModalOpen(true);
    await loadEligibleStudents(1, studentPageSize);
  }

  async function submitPullStudents() {
    if (!activeClass || selectedOrderIds.length === 0) {
      messageApi.warning("请选择要拉取的学员");
      return;
    }
    setPulling(true);
    try {
      const detail = await pullEducationClassStudents(activeClass.id, selectedOrderIds.map(Number));
      setActiveClass(detail);
      setStudentModalOpen(false);
      messageApi.success("学员已拉取到班级");
      void loadClasses(page, pageSize);
    } finally {
      setPulling(false);
    }
  }

  async function removeStudent(record: EducationClassStudent) {
    if (!activeClass) {
      return;
    }
    const detail = await removeEducationClassStudent(activeClass.id, record.id);
    setActiveClass(detail);
    messageApi.success("学员已移除");
    void loadClasses(page, pageSize);
  }

  async function openTransferModal(record: EducationClassStudent) {
    setTransferringStudent(record);
    transferForm.resetFields();
    setTransferModalOpen(true);
    await loadTransferClassOptions();
  }

  async function submitTransferStudent() {
    if (!activeClass || !transferringStudent) {
      return;
    }
    const values = await transferForm.validateFields();
    setTransferring(true);
    try {
      const detail = await transferEducationClassStudent(activeClass.id, transferringStudent.id, values.targetClassId);
      setActiveClass(detail);
      setTransferModalOpen(false);
      setTransferringStudent(null);
      messageApi.success("学员已转出到目标班级");
      void loadClasses(page, pageSize);
    } finally {
      setTransferring(false);
    }
  }

  async function openOperationLogs() {
    if (!activeClass) {
      return;
    }
    setOperationLogOpen(true);
    setOperationLogLoading(true);
    try {
      const data = await fetchEducationClassOperationLogs(activeClass.id, { page: 1, pageSize: 50 });
      setOperationLogs(data.items);
    } finally {
      setOperationLogLoading(false);
    }
  }

  function downloadBlob(blob: Blob, filename: string) {
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
  }

  async function exportClassStudents() {
    if (!activeClass) {
      return;
    }
    setExporting(true);
    try {
      const blob = await exportEducationClassStudents(activeClass.id);
      downloadBlob(blob, `${activeClass.className || "班级"}学员信息.xlsx`);
      messageApi.success("班级学员已导出");
    } finally {
      setExporting(false);
    }
  }

  useEffect(() => {
    void loadProducts();
    void loadClassRules();
    void loadClasses(1, 10);
  }, []);
  const productSelectOptions = productOptions.map((item) => ({
    label: item.productName,
    value: item.id,
  }));
  const classRuleSelectOptions = classRuleOptions.map((item) => ({
    label: item.ruleName,
    value: item.id,
  }));
  const watchedGenerationMethod = Form.useWatch("generationMethod", classForm);
  const watchedRuleId = Form.useWatch("ruleId", classForm);
  const selectedRule = useMemo(
    () => classRuleOptions.find((item) => item.id === watchedRuleId),
    [classRuleOptions, watchedRuleId],
  );
  const selectedRuleTeacherOptions = (selectedRule?.teachers || []).map((item) => ({
    label: item.teacherName || `用户${item.teacherId}`,
    value: item.teacherId,
  }));

  const columns: TableColumnsType<EducationClassItem> = [
    { title: "班级名称", dataIndex: "className", width: 180 },
    { title: "班级号", dataIndex: "classNo", width: 170 },
    { title: "生成方式", dataIndex: "generationMethod", width: 110, render: (value: EducationClassGenerationMethod) => GENERATION_METHOD_LABELS[value] || value },
    { title: "班主任", dataIndex: "headTeacherName", width: 150, render: (_, record) => <UserProfilePopover userId={record.headTeacherId} name={record.headTeacherName} /> },
    { title: "微信二维码", dataIndex: "headTeacherWechatQrCodeUrl", width: 120, render: renderHeadTeacherWechatQrCode },
    { title: "学员总数", dataIndex: "studentCount", width: 100, render: (value) => `${value || 0}人` },
    { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value) => formatDateTimeSecond(value) },
    {
      title: "状态",
      dataIndex: "status",
      width: 120,
      render: (value: EducationClassStatus, record) => (
        <PermissionControl permission="education:class:update" fallback={statusTag(value)}>
          <Switch
            checked={value === "ACTIVE"}
            checkedChildren="启用"
            unCheckedChildren="停用"
            loading={statusUpdatingIds.has(record.id)}
            onChange={(checked) => toggleClassStatus(record, checked)}
          />
        </PermissionControl>
      ),
    },
    {
      title: "操作",
      key: "actions",
      width: 150,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <Button size="small" color="default" variant="filled" onClick={() => openDetail(record)}>
            查看
          </Button>
          <PermissionControl permission="education:class:update">
            <Button size="small" color="default" variant="filled" onClick={() => openEditModal(record)}>
              编辑
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  const detailStudentColumns: TableColumnsType<EducationClassStudent> = [
    { title: "订单ID", dataIndex: "orderId", width: 90, render: (value) => value || "" },
    {
      title: "学员",
      dataIndex: "studentName",
      width: 150,
      render: (_, record) => (
        <StudentProfilePopover
          studentId={record.studentId}
          name={record.studentName}
          phone={record.phone}
          idCardNo={record.idCardNo}
          maskPhone
          maskIdCard
        />
      ),
    },
    {
      title: "身份证号",
      dataIndex: "idCardNo",
      width: 180,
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
      title: "班主任",
      dataIndex: "orderHeadTeacherName",
      width: 140,
      render: (_, record) => (
        record.orderHeadTeacherId || record.orderHeadTeacherName
          ? <UserProfilePopover userId={record.orderHeadTeacherId} name={record.orderHeadTeacherName} />
          : ""
      ),
    },
    { title: "产品", dataIndex: "productName", width: 180, render: (value) => value || "" },
    { title: "加入时间", dataIndex: "joinedAt", width: 170, render: (value) => formatDateTimeSecond(value, "") },
    {
      title: "操作",
      key: "actions",
      width: 150,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="education:class:student:transfer">
            <Button size="small" color="default" variant="filled" onClick={() => openTransferModal(record)}>
              转出
            </Button>
          </PermissionControl>
          <PermissionControl permission="education:class:student:remove">
            <Popconfirm title="确认移除该学员？" okText="移除" cancelText="取消" onConfirm={() => removeStudent(record)}>
              <Button size="small" color="danger" variant="filled">
                删除
              </Button>
            </Popconfirm>
          </PermissionControl>
        </div>
      ),
    },
  ];

  const pulledStudentIds = useMemo(() => new Set((activeClass?.students || []).map((item) => item.studentId)), [activeClass]);
  const eligibleColumns: TableColumnsType<EligibleClassStudent> = [
    {
      title: "学员",
      dataIndex: "studentName",
      width: 180,
      render: (_, record) => (
        <StudentProfilePopover
          studentId={record.studentId}
          name={record.studentName}
          phone={record.phone}
          idCardNo={record.idCardNo}
          maskPhone
          maskIdCard
        />
      ),
    },
    {
      title: "身份证号",
      dataIndex: "idCardNo",
      width: 180,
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
    { title: "订单号", dataIndex: "orderNo", width: 180 },
    { title: "产品", dataIndex: "productName", width: 180, render: (value) => value || "" },
    { title: "证书", dataIndex: "certificateName", width: 180, render: (value) => value || "" },
    { title: "入班状态", dataIndex: "inCurrentClass", width: 110, render: (_, record) => (record.inCurrentClass || pulledStudentIds.has(record.studentId) ? <Tag>已在本班</Tag> : <Tag color="blue">可拉取</Tag>) },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="班级列表"
        actions={
          <Space wrap>
            <Button icon={<RefreshCw size={16} />} onClick={() => loadClasses(page, pageSize)}>
              刷新
            </Button>
            <PermissionControl permission="education:class:create">
              <Button type="primary" icon={<Plus size={16} />} onClick={openCreateModal}>
                新增班级
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      <Form form={filterForm} className="prototype-filter-card" onKeyDown={submitOnEnter(() => loadClasses(1, pageSize))}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <Form.Item name="keyword" label="关键词" className="mb-0">
            <Input allowClear placeholder="班级名称 / 班级号" />
          </Form.Item>
          <Form.Item name="headTeacherId" label="班主任" className="mb-0">
            <AcademicTeacherSelect allowClear includeInactive placeholder="全部班主任" />
          </Form.Item>
          <Form.Item name="status" label="状态" className="mb-0">
            <Select allowClear options={STATUS_OPTIONS} placeholder="全部状态" />
          </Form.Item>
          <div className="flex items-end justify-end gap-3">
            <Button type="primary" icon={<Search size={16} />} onClick={() => loadClasses(1, pageSize)}>
              查询
            </Button>
            <Button
              icon={<RefreshCw size={16} />}
              onClick={() => {
                filterForm.resetFields();
                void loadClasses(1, pageSize);
              }}
            >
              重置
            </Button>
          </div>
        </div>
      </Form>

      <div className="prototype-table-card">
        <DataTable<EducationClassItem>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          onChange={(pagination) => loadClasses(pagination.current || 1, pagination.pageSize || 10)}
        />
      </div>

      <Modal
        title={editingClass ? "编辑班级" : "新增班级"}
        open={classModalOpen}
        confirmLoading={classSaving}
        onOk={submitClass}
        onCancel={() => setClassModalOpen(false)}
        destroyOnHidden
      >
        <Form form={classForm} layout="vertical" onKeyDown={submitOnEnter(submitClass)}>
          <Form.Item
            name="className"
            label="班级名称"
            extra="建议格式：证书简称_202602_1班，其中年月请填写 6 位数字"
            rules={[{ required: true, message: "请输入班级名称" }, { max: 128, message: "班级名称不能超过128个字符" }]}
          >
            <Input allowClear placeholder="例如：消操初级_202602_1班" />
          </Form.Item>
          <Form.Item
            name="generationMethod"
            label="生成方式"
            extra={
              <div className="mt-1 rounded-md border border-slate-100 bg-slate-50 p-3">
                <div className="grid grid-cols-1 gap-2">
                  <div className="flex items-start gap-3 rounded-md border border-amber-100 bg-amber-50 px-3 py-2">
                    <span className="mt-0.5 rounded bg-amber-500 px-1.5 py-0.5 text-xs font-medium text-white">手动</span>
                    <div className="min-w-0 text-xs leading-5 text-amber-900">
                      需在班级详情内，完成学员手动添加。
                    </div>
                  </div>
                  <div className="flex items-start gap-3 rounded-md border border-blue-100 bg-blue-50 px-3 py-2">
                    <span className="mt-0.5 rounded bg-blue-500 px-1.5 py-0.5 text-xs font-medium text-white">规则</span>
                    <div className="min-w-0 text-xs leading-5 text-blue-900">
                      可参与智能分班，由规则匹配并分配。
                    </div>
                  </div>
                </div>
              </div>
            }
            rules={[{ required: true, message: "请选择生成方式" }]}
          >
            <Select
              options={GENERATION_METHOD_OPTIONS}
              onChange={(value) => {
                if (value === "RULE") {
                  void loadClassRules();
                }
                classForm.setFieldsValue({ ruleId: undefined, headTeacherId: undefined } as Partial<EducationClassPayload>);
              }}
            />
          </Form.Item>
          {watchedGenerationMethod === "RULE" ? (
            <Form.Item name="ruleId" label="分班规则" rules={[{ required: true, message: "请选择分班规则" }]}>
              <Select
                allowClear
                showSearch
                filterOption={false}
                options={classRuleSelectOptions}
                placeholder="搜索并选择分班规则"
                onSearch={(value) => loadClassRules(value)}
                onChange={() => classForm.setFieldsValue({ headTeacherId: undefined } as Partial<EducationClassPayload>)}
              />
            </Form.Item>
          ) : null}
          <Form.Item name="headTeacherId" label="班主任" rules={[{ required: true, message: "请选择班主任" }]}>
            {watchedGenerationMethod === "RULE" ? (
              <Select
                disabled={!selectedRule}
                options={selectedRuleTeacherOptions}
                placeholder={selectedRule ? "请选择规则关联班主任" : "请先选择分班规则"}
              />
            ) : (
              <AcademicTeacherSelect placeholder="请选择班主任" />
            )}
          </Form.Item>
          <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
            <Select options={STATUS_OPTIONS} />
          </Form.Item>
          <Form.Item name="remark" label="备注" rules={[{ max: 1000, message: "备注不能超过1000个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>

      <Drawer
        title="班级详情"
        width={1040}
        open={detailOpen}
        destroyOnClose
        onClose={() => {
          setDetailOpen(false);
          setActiveClass(null);
        }}
        extra={
          activeClass ? (
            <Space wrap>
              <PermissionControl permission="education:class:student:add">
                <Button icon={<UserPlus size={16} />} onClick={openPullModal}>
                  拉取学员
                </Button>
              </PermissionControl>
              <PermissionControl permission="education:class:student:import">
                <Button icon={<FileUp size={16} />} onClick={() => setImportModalOpen(true)}>
                  导入
                </Button>
              </PermissionControl>
              <PermissionControl permission="education:class:student:export">
                <Button icon={<FileDown size={16} />} loading={exporting} onClick={exportClassStudents}>
                  导出
                </Button>
              </PermissionControl>
              <Button onClick={openOperationLogs}>操作日志</Button>
            </Space>
          ) : null
        }
      >
        {activeClass ? (
          <div className="space-y-5">
            <Descriptions bordered size="small" column={{ xs: 1, md: 2 }}>
              <Descriptions.Item label="班级名称">{activeClass.className}</Descriptions.Item>
              <Descriptions.Item label="班级号">{activeClass.classNo}</Descriptions.Item>
              <Descriptions.Item label="生成方式">{GENERATION_METHOD_LABELS[activeClass.generationMethod]}</Descriptions.Item>
              <Descriptions.Item label="班主任"><UserProfilePopover userId={activeClass.headTeacherId} name={activeClass.headTeacherName} /></Descriptions.Item>
              <Descriptions.Item label="微信二维码">{renderHeadTeacherWechatQrCode(activeClass.headTeacherWechatQrCodeUrl)}</Descriptions.Item>
              <Descriptions.Item label="学员总数">{activeClass.studentCount || 0}人</Descriptions.Item>
              <Descriptions.Item label="创建时间">{formatDateTimeSecond(activeClass.createdAt)}</Descriptions.Item>
              <Descriptions.Item label="状态">{statusTag(activeClass.status)}</Descriptions.Item>
              <Descriptions.Item label="备注">{activeClass.remark || ""}</Descriptions.Item>
            </Descriptions>
            <div>
              <div className="mb-3 flex items-center justify-between">
                <div className="text-base font-semibold text-slate-900">班级学员</div>
                <Button size="small" onClick={refreshActiveClass}>刷新</Button>
              </div>
              <DataTable<EducationClassStudent>
                rowKey="id"
                columns={detailStudentColumns}
                dataSource={activeClass.students}
                loading={detailLoading}
                pagination={{ pageSize: 10 }}
              />
            </div>
          </div>
        ) : detailLoading ? (
          <div className="py-16 text-center text-slate-500">班级详情加载中</div>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无班级详情" />
        )}
      </Drawer>

      <Modal
        title="拉取已报名学员"
        open={studentModalOpen}
        width={980}
        confirmLoading={pulling}
        onOk={submitPullStudents}
        onCancel={() => setStudentModalOpen(false)}
        destroyOnHidden
      >
        <Form form={studentFilterForm} className="mb-4" onKeyDown={submitOnEnter(() => loadEligibleStudents(1, studentPageSize))}>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <Form.Item name="keyword" label="关键词" className="mb-0">
              <Input allowClear placeholder="姓名 / 身份证号 / 订单号" />
            </Form.Item>
            <Form.Item name="productId" label="产品" className="mb-0">
              <Select allowClear showSearch filterOption={false} options={productSelectOptions} placeholder="全部产品" onSearch={(value) => loadProducts(value)} />
            </Form.Item>
            <div className="flex items-end justify-end gap-3">
              <Button type="primary" icon={<Search size={16} />} onClick={() => loadEligibleStudents(1, studentPageSize)}>
                查询
              </Button>
              <Button
                icon={<RefreshCw size={16} />}
                onClick={() => {
                  studentFilterForm.resetFields();
                  void loadEligibleStudents(1, studentPageSize);
                }}
              >
                重置
              </Button>
            </div>
          </div>
        </Form>
        <DataTable<EligibleClassStudent>
          rowKey="orderId"
          columns={eligibleColumns}
          dataSource={studentItems}
          loading={studentLoading}
          rowSelection={{
            selectedRowKeys: selectedOrderIds,
            preserveSelectedRowKeys: true,
            onChange: setSelectedOrderIds,
            getCheckboxProps: (record) => ({ disabled: record.inCurrentClass || pulledStudentIds.has(record.studentId) }),
          }}
          pagination={{ current: studentPage, pageSize: studentPageSize, total: studentTotal, showSizeChanger: true }}
          onChange={(pagination) => loadEligibleStudents(pagination.current || 1, pagination.pageSize || 10)}
        />
      </Modal>

      <Modal
        title="转出学员"
        open={transferModalOpen}
        confirmLoading={transferring}
        onOk={submitTransferStudent}
        onCancel={() => {
          setTransferModalOpen(false);
          setTransferringStudent(null);
        }}
        destroyOnHidden
      >
        <Form form={transferForm} layout="vertical" onKeyDown={submitOnEnter(submitTransferStudent)}>
          <div className="mb-4 rounded-[8px] border border-slate-100 bg-slate-50 px-3 py-3 text-sm text-slate-700">
            当前学员：{transferringStudent?.studentName || "-"}
          </div>
          <Form.Item name="targetClassId" label="目标班级" rules={[{ required: true, message: "请选择目标班级" }]}>
            <Select
              allowClear
              showSearch
              filterOption={false}
              loading={transferClassLoading}
              options={transferClassOptions.map((item) => ({
                label: `${item.className}（${item.headTeacherName || "-"}，${item.studentCount || 0}人）`,
                value: item.id,
              }))}
              placeholder="搜索并选择目标班级"
              onSearch={(value) => loadTransferClassOptions(value)}
              onDropdownVisibleChange={(open) => {
                if (open) {
                  void loadTransferClassOptions();
                }
              }}
            />
          </Form.Item>
        </Form>
      </Modal>

      <Modal title="操作日志" open={operationLogOpen} footer={null} width={860} destroyOnHidden onCancel={() => setOperationLogOpen(false)}>
        {operationLogList(operationLogLoading, operationLogs)}
      </Modal>

      <ClassStudentImportModal
        classItem={activeClass}
        open={importModalOpen}
        onClose={() => setImportModalOpen(false)}
        onImported={(detail) => {
          setActiveClass(detail);
          void loadClasses(page, pageSize);
        }}
      />
    </div>
  );
}

export default ClassListPage;
