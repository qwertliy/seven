import { useEffect, useMemo, useState } from "react";
import {
  Button,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Select,
  Space,
  Switch,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import { DeleteOutlined, PlusOutlined, ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import DataTable from "@/components/DataTable";
import AcademicTeacherSelect from "@/components/AcademicTeacherSelect";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import UserProfilePopover from "@/components/UserProfilePopover";
import { fetchCertificateOptions, type CertificateOptionItem } from "@/api/certificates";
import { fetchCourseProductOptions, type CourseProductOption } from "@/api/courseProduct";
import {
  createEducationClassRule,
  deleteEducationClassRule,
  fetchEducationClassRules,
  updateEducationClassRule,
  type EducationClassRuleItem,
  type EducationClassRulePayload,
  type EducationClassRuleTeacher,
  type EducationClassStatus,
} from "@/api/educationClasses";
import { formatDateTimeSecond } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import "./index.css";

const STATUS_LABELS: Record<EducationClassStatus, string> = {
  ACTIVE: "启用",
  DISABLED: "停用",
};

const STATUS_OPTIONS = [
  { label: "启用", value: "ACTIVE" },
  { label: "停用", value: "DISABLED" },
];

function statusTag(value: EducationClassStatus) {
  return <Tag color={value === "ACTIVE" ? "green" : "default"}>{STATUS_LABELS[value] || value}</Tag>;
}

function teacherSummary(teachers: EducationClassRuleTeacher[]) {
  if (!teachers.length) {
    return "";
  }
  return (
    <Space className="class-rule-teacher-list" size={[6, 6]} wrap>
      {teachers.map((item) => (
        <Tag className="class-rule-teacher-tag" key={item.teacherId}>
          <UserProfilePopover userId={item.teacherId} name={item.teacherName || `用户${item.teacherId}`} compact />
          <span className="class-rule-teacher-separator">:</span>
          <span className="class-rule-teacher-weight">{item.weight}</span>
        </Tag>
      ))}
    </Space>
  );
}

function ClassRulePage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [filterForm] = Form.useForm();
  const [ruleForm] = Form.useForm<EducationClassRulePayload>();
  const [items, setItems] = useState<EducationClassRuleItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [certificates, setCertificates] = useState<CertificateOptionItem[]>([]);
  const [productOptions, setProductOptions] = useState<CourseProductOption[]>([]);
  const [editingRule, setEditingRule] = useState<EducationClassRuleItem | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [selectedCertificateId, setSelectedCertificateId] = useState<number | undefined>();
  const [statusUpdatingIds, setStatusUpdatingIds] = useState<Set<number>>(new Set());

  async function loadRules(nextPage = page, nextPageSize = pageSize) {
    setLoading(true);
    try {
      const values = filterForm.getFieldsValue();
      const data = await fetchEducationClassRules({
        keyword: values.keyword,
        certificateId: values.certificateId,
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

  async function loadProducts(certificateId?: number, keyword?: string) {
    const data = await fetchCourseProductOptions({
      certificateId,
      keyword,
      page: 1,
      pageSize: 100,
    });
    setProductOptions(data.items);
  }

  function openCreateModal() {
    setEditingRule(null);
    setSelectedCertificateId(undefined);
    setProductOptions([]);
    ruleForm.resetFields();
    ruleForm.setFieldsValue({ status: "ACTIVE", defaultCapacity: 50, teachers: [{ weight: 1 }] } as EducationClassRulePayload);
    setModalOpen(true);
  }

  async function openEditModal(record: EducationClassRuleItem) {
    setEditingRule(record);
    setSelectedCertificateId(record.certificateId);
    await loadProducts(record.certificateId);
    ruleForm.setFieldsValue({
      ruleName: record.ruleName,
      certificateId: record.certificateId,
      productIds: record.productIds,
      teachers: record.teachers.map((item) => ({ teacherId: item.teacherId, weight: item.weight })),
      defaultCapacity: record.defaultCapacity,
      status: record.status,
      remark: record.remark,
    });
    setModalOpen(true);
  }

  async function submitRule() {
    let values: EducationClassRulePayload;
    try {
      values = await ruleForm.validateFields();
    } catch {
      messageApi.warning("请先完整填写分班规则信息");
      return;
    }
    setSaving(true);
    try {
      if (editingRule) {
        await updateEducationClassRule(editingRule.id, values);
        messageApi.success("分班规则已更新");
      } else {
        await createEducationClassRule(values);
        messageApi.success("分班规则已新增");
      }
      setModalOpen(false);
      void loadRules(editingRule ? page : 1, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "分班规则保存失败");
    } finally {
      setSaving(false);
    }
  }

  async function removeRule(record: EducationClassRuleItem) {
    await deleteEducationClassRule(record.id);
    messageApi.success("分班规则已删除");
    void loadRules(page, pageSize);
  }

  async function toggleRuleStatus(record: EducationClassRuleItem, checked: boolean) {
    const nextStatus: EducationClassStatus = checked ? "ACTIVE" : "DISABLED";
    setStatusUpdatingIds((prev) => new Set(prev).add(record.id));
    try {
      await updateEducationClassRule(record.id, {
        ruleName: record.ruleName,
        certificateId: record.certificateId,
        productIds: record.productIds,
        teachers: record.teachers.map((item) => ({ teacherId: item.teacherId, weight: item.weight })),
        defaultCapacity: record.defaultCapacity,
        status: nextStatus,
        remark: record.remark,
      });
      messageApi.success(nextStatus === "ACTIVE" ? "分班规则已启用" : "分班规则已停用");
      setItems((prev) => prev.map((item) => (item.id === record.id ? { ...item, status: nextStatus } : item)));
    } finally {
      setStatusUpdatingIds((prev) => {
        const next = new Set(prev);
        next.delete(record.id);
        return next;
      });
    }
  }

  useEffect(() => {
    void fetchCertificateOptions().then(setCertificates);
    void loadRules(1, 10);
  }, []);

  const certificateOptions = certificates.map((item) => ({
    label: item.certificateName,
    value: item.id,
  }));
  const productSelectOptions = productOptions.map((item) => ({
    label: item.productName,
    value: item.id,
  }));
  const selectedProducts = Form.useWatch("productIds", ruleForm);
  const selectedTeachers = Form.useWatch("teachers", ruleForm);
  const selectedSummary = useMemo(() => {
    const productCount = Array.isArray(selectedProducts) ? selectedProducts.length : 0;
    const teacherCount = Array.isArray(selectedTeachers) ? selectedTeachers.filter((item) => item?.teacherId).length : 0;
    return `已选 ${productCount} 个产品，${teacherCount} 名班主任`;
  }, [selectedProducts, selectedTeachers]);

  const columns: TableColumnsType<EducationClassRuleItem> = [
    { title: "规则名称", dataIndex: "ruleName", width: 220 },
    { title: "证书", dataIndex: "certificateName", width: 260 },
    { title: "适用产品数", dataIndex: "productCount", width: 110, render: (value) => `${value || 0}个` },
    { title: "班主任配置", dataIndex: "teachers", width: 420, render: (value: EducationClassRuleTeacher[]) => teacherSummary(value) },
    { title: "默认容量", dataIndex: "defaultCapacity", width: 96 },
    {
      title: "状态",
      dataIndex: "status",
      width: 112,
      render: (value: EducationClassStatus, record) => (
        <PermissionControl permission="education:class-rule:update" fallback={statusTag(value)}>
          <Switch
            checked={value === "ACTIVE"}
            checkedChildren="启用"
            unCheckedChildren="停用"
            loading={statusUpdatingIds.has(record.id)}
            onChange={(checked) => toggleRuleStatus(record, checked)}
          />
        </PermissionControl>
      ),
    },
    { title: "创建时间", dataIndex: "createdAt", width: 168, render: (value) => formatDateTimeSecond(value) },
    {
      title: "操作",
      key: "actions",
      width: 132,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="education:class-rule:update">
            <Button size="small" color="default" variant="filled" onClick={() => openEditModal(record)}>
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl permission="education:class-rule:delete">
            <Popconfirm title="确认删除该分班规则？" okText="删除" cancelText="取消" onConfirm={() => removeRule(record)}>
              <Button size="small" color="danger" variant="filled">
                删除
              </Button>
            </Popconfirm>
          </PermissionControl>
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="分班规则"
        actions={
          <Space wrap>
            <Button icon={<ReloadOutlined />} onClick={() => loadRules(page, pageSize)}>
              刷新
            </Button>
            <PermissionControl permission="education:class-rule:create">
              <Button type="primary" icon={<PlusOutlined />} onClick={openCreateModal}>
                新增规则
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      <Form form={filterForm} className="prototype-filter-card" onKeyDown={submitOnEnter(() => loadRules(1, pageSize))}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <Form.Item name="keyword" label="关键词" className="mb-0">
            <Input allowClear placeholder="规则名称 / 证书" />
          </Form.Item>
          <Form.Item name="certificateId" label="证书" className="mb-0">
            <Select allowClear showSearch options={certificateOptions} placeholder="全部证书" optionFilterProp="label" />
          </Form.Item>
          <Form.Item name="status" label="状态" className="mb-0">
            <Select allowClear options={STATUS_OPTIONS} placeholder="全部状态" />
          </Form.Item>
          <div className="flex items-end justify-end gap-3">
            <Button type="primary" icon={<SearchOutlined />} onClick={() => loadRules(1, pageSize)}>
              查询
            </Button>
            <Button
              icon={<ReloadOutlined />}
              onClick={() => {
                filterForm.resetFields();
                void loadRules(1, pageSize);
              }}
            >
              重置
            </Button>
          </div>
        </div>
      </Form>

      <div className="prototype-table-card">
        <DataTable<EducationClassRuleItem>
          className="class-rule-table"
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          onChange={(pagination) => loadRules(pagination.current || 1, pagination.pageSize || 10)}
        />
      </div>

      <Modal
        title={editingRule ? "编辑分班规则" : "新增分班规则"}
        open={modalOpen}
        width={760}
        confirmLoading={saving}
        onOk={submitRule}
        onCancel={() => setModalOpen(false)}
        destroyOnHidden
      >
        <Form form={ruleForm} layout="vertical" onKeyDown={submitOnEnter(submitRule)}>
          <Form.Item name="ruleName" label="规则名称" rules={[{ required: true, message: "请输入规则名称" }, { max: 128, message: "规则名称不能超过128个字符" }]}>
            <Input allowClear placeholder="请输入规则名称" />
          </Form.Item>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Form.Item name="certificateId" label="证书" rules={[{ required: true, message: "请选择证书" }]}>
              <Select
                showSearch
                options={certificateOptions}
                placeholder="先选择证书"
                optionFilterProp="label"
                onChange={(value) => {
                  setSelectedCertificateId(value);
                  ruleForm.setFieldValue("productIds", []);
                  void loadProducts(value);
                }}
              />
            </Form.Item>
            <Form.Item name="productIds" label="适用产品" rules={[{ required: true, message: "请选择适用产品" }]}>
              <Select
                mode="multiple"
                showSearch
                filterOption={false}
                disabled={!selectedCertificateId}
                options={productSelectOptions}
                placeholder="选择该证书下的产品"
                onSearch={(value) => loadProducts(selectedCertificateId, value)}
              />
            </Form.Item>
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Form.Item name="defaultCapacity" label="默认班级容量" rules={[{ required: true, message: "请输入默认容量" }]}>
              <InputNumber className="w-full" min={1} max={100000} />
            </Form.Item>
            <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
              <Select options={STATUS_OPTIONS} />
            </Form.Item>
          </div>
          <div className="mb-2 flex items-center justify-between">
            <div className="font-medium text-slate-900">班主任权重</div>
            <div className="text-xs text-slate-500">{selectedSummary}</div>
          </div>
          <Form.List name="teachers" rules={[{ validator: async (_, value) => (value?.length ? Promise.resolve() : Promise.reject(new Error("至少配置一名班主任"))) }]}>
            {(fields, { add, remove }) => (
              <div className="space-y-3">
                {fields.map((field) => (
                  <div key={field.key} className="grid grid-cols-[minmax(0,1fr)_120px_40px] gap-3">
                    <Form.Item {...field} name={[field.name, "teacherId"]} className="mb-0" rules={[{ required: true, message: "请选择班主任" }]}>
                      <AcademicTeacherSelect placeholder="请选择教务老师" />
                    </Form.Item>
                    <Form.Item {...field} name={[field.name, "weight"]} className="mb-0" rules={[{ required: true, message: "权重必填" }]}>
                      <InputNumber className="w-full" min={1} max={10000} placeholder="权重" />
                    </Form.Item>
                    <PermissionControl permission={editingRule ? "education:class-rule:update" : "education:class-rule:create"}>
                      <Button icon={<DeleteOutlined />} onClick={() => remove(field.name)} />
                    </PermissionControl>
                  </div>
                ))}
                <PermissionControl permission={editingRule ? "education:class-rule:update" : "education:class-rule:create"}>
                  <Button block icon={<PlusOutlined />} onClick={() => add({ weight: 1 })}>
                    添加班主任
                  </Button>
                </PermissionControl>
              </div>
            )}
          </Form.List>
          <Form.Item name="remark" label="备注" className="mt-4" rules={[{ max: 1000, message: "备注不能超过1000个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

export default ClassRulePage;
