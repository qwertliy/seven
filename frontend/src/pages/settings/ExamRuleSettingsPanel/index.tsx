import { useEffect, useMemo, useState } from "react";
import {
  Button,
  Card,
  DatePicker,
  Drawer,
  Form,
  Input,
  InputNumber,
  Radio,
  Select,
  Space,
  Switch,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import dayjs from "dayjs";
import { PlusOutlined, ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import DataTable from "@/components/DataTable";
import PermissionControl from "@/components/auth/PermissionControl";
import StatusTag from "@/components/StatusTag";
import { fetchWorkTypes, type WorkTypeItem } from "@/api/certificates";
import {
  createExamRule,
  fetchExamRules,
  updateExamRule,
  type ExamRule,
  type ExamRulePayload,
} from "@/api/educationLifecycle";

type FilterValues = {
  keyword?: string;
  workTypeId?: number;
  status?: string;
};

type WorkTypeRuleRow = WorkTypeItem & {
  rule?: ExamRule;
};

const STATUS_OPTIONS = [
  { value: "ACTIVE", label: "启用" },
  { value: "DISABLED", label: "停用" },
];

const DEFAULT_TIME_NODES = [
  { examMonthDay: "05-01", sort: 1, required: true },
  { examMonthDay: "06-02", sort: 2, required: true },
];

const EXAM_MONTH_DAY_PATTERN = /^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$/;
const EXAM_DATE_YEAR = 2000;

function examMonthDayValueProps(value?: string) {
  if (!value || !EXAM_MONTH_DAY_PATTERN.test(value)) {
    return { value: undefined };
  }
  return { value: dayjs(`${EXAM_DATE_YEAR}-${value}`, "YYYY-MM-DD") };
}

function normalizeExamMonthDay(value: dayjs.Dayjs | null) {
  return value ? value.format("MM-DD") : undefined;
}

function statusTag(status: string) {
  return status === "ACTIVE" ? (
    <StatusTag variant="success" label="启用" />
  ) : (
    <StatusTag variant="info" label="停用" />
  );
}

/** Render work-type exam rule settings inside the system settings page. */
function ExamRuleSettingsPanel() {
  const [filterForm] = Form.useForm<FilterValues>();
  const [form] = Form.useForm<ExamRulePayload>();
  const [items, setItems] = useState<WorkTypeRuleRow[]>([]);
  const [workTypes, setWorkTypes] = useState<WorkTypeItem[]>([]);
  const [editing, setEditing] = useState<ExamRule | null>(null);
  const [editingWorkType, setEditingWorkType] = useState<WorkTypeRuleRow | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const subjectMode = Form.useWatch("subjectMode", form);

  function listFieldProps(field: { name: number; key: number; fieldKey?: number }) {
    return { name: field.name, fieldKey: field.fieldKey };
  }

  const workTypeOptions = useMemo(
    () => workTypes.map((item) => ({ value: item.id, label: item.name })),
    [workTypes],
  );

  async function fetchAllRules(status?: string) {
    const firstPage = await fetchExamRules({ status, page: 1, pageSize: 200 });
    const allRules = [...firstPage.items];
    const totalPages = Math.ceil(firstPage.total / firstPage.pageSize);
    for (let currentPage = 2; currentPage <= totalPages; currentPage += 1) {
      const pageData = await fetchExamRules({ status, page: currentPage, pageSize: 200 });
      allRules.push(...pageData.items);
    }
    return allRules;
  }

  async function loadRules(nextPage = page, nextPageSize = pageSize) {
    const values = filterForm.getFieldsValue();
    setLoading(true);
    try {
      const [workTypeList, ruleItems] = await Promise.all([
        fetchWorkTypes({ keyword: values.keyword?.trim(), status: "ACTIVE" }),
        fetchAllRules(values.status),
      ]);
      const ruleMap = new Map(ruleItems.map((item) => [item.workTypeId, item]));
      const filteredRows = workTypeList
        .filter((item) => (values.workTypeId ? item.id === values.workTypeId : true))
        .filter((item) => {
          if (!values.status) {
            return true;
          }
          return ruleMap.get(item.id)?.status === values.status;
        })
        .map((item) => ({ ...item, rule: ruleMap.get(item.id) }));
      const start = (nextPage - 1) * nextPageSize;
      setItems(filteredRows.slice(start, start + nextPageSize));
      setTotal(filteredRows.length);
      setPage(nextPage);
      setPageSize(nextPageSize);
      setWorkTypes(workTypeList);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "工种考试规则加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadRules(1, pageSize);
  }, []);

  function openDrawer(row: WorkTypeRuleRow) {
    const record = row.rule;
    setEditing(record || null);
    setEditingWorkType(row);
    setDrawerOpen(true);
    form.setFieldsValue(
      record
        ? {
            workTypeId: record.workTypeId,
            ruleName: record.ruleName,
            subjectMode: record.subjectMode,
            timeNodes: record.timeNodes,
            subjects: record.subjects,
            sites: record.sites,
            freeMakeupCount: record.freeMakeupCount,
            freeMakeupValidDays: record.freeMakeupValidDays,
            status: record.status,
            remark: record.remark,
          }
        : {
            workTypeId: row.id,
            ruleName: `${row.name}考试规则`,
            subjectMode: "SINGLE",
            timeNodes: DEFAULT_TIME_NODES,
            subjects: [{ subjectCode: "DEFAULT", subjectName: "考试科目", passScore: 60, sort: 1, required: true }],
            sites: [],
            freeMakeupCount: 0,
            freeMakeupValidDays: 365,
            status: "ACTIVE",
          },
    );
  }

  async function submit() {
    const values = await form.validateFields();
    const payload: ExamRulePayload = {
      ...values,
      subjectMode: values.subjectMode,
      timeNodes: (values.timeNodes || []).map((item, index) => ({ ...item, sort: item.sort ?? index + 1, required: item.required !== false })),
      subjects: (values.subjects || []).map((item, index) => ({
        ...item,
        subjectCode: item.subjectCode?.trim() || (values.subjectMode === "SINGLE" ? "DEFAULT" : `SUBJECT_${index + 1}`),
        subjectName: item.subjectName?.trim() || "考试科目",
        sort: item.sort ?? index + 1,
        required: item.required !== false,
      })),
      sites: (values.sites || []).map((item, index) => ({
        ...item,
        siteName: item.siteName?.trim() || "",
        sort: item.sort ?? index + 1,
      })),
    };
    if (editing) {
      await updateExamRule(editing.id, payload);
      message.success("考试规则已更新");
    } else {
      await createExamRule(payload);
      message.success("考试规则已配置");
    }
    setDrawerOpen(false);
    setEditing(null);
    setEditingWorkType(null);
    form.resetFields();
    loadRules();
  }

  const columns: TableColumnsType<WorkTypeRuleRow> = [
    { title: "工种", dataIndex: "name", width: 180 },
    {
      title: "配置状态",
      width: 110,
      render: (_, record) => (record.rule ? <StatusTag variant="success" label="已配置" /> : <StatusTag variant="warning" label="未配置" />),
    },
    {
      title: "规则名称",
      width: 220,
      render: (_, record) => record.rule?.ruleName || "-",
    },
    {
      title: "科目",
      width: 250,
      render: (_, record) => (
        <Space size={4} wrap>
          {(record.rule?.subjects || []).map((item) => (
            <Tag key={item.subjectCode} color="blue">
              {item.subjectName} {item.passScore ?? "-"}分
            </Tag>
          ))}
          {!record.rule ? <span className="text-slate-400">-</span> : null}
        </Space>
      ),
    },
    {
      title: "考试站点",
      width: 240,
      render: (_, record) => record.rule ? (
        <Space size={4} wrap>
          {(record.rule.sites || []).map((item) => (
            <Tag key={item.id || item.siteName} color="cyan">
              {item.siteName}
            </Tag>
          ))}
          {!record.rule.sites?.length ? <span className="text-slate-400">-</span> : null}
        </Space>
      ) : "-",
    },
    {
      title: "免费补考",
      width: 160,
      render: (_, record) => record.rule ? `${record.rule.freeMakeupCount} 次 / ${record.rule.freeMakeupValidDays ?? "-"} 天` : "-",
    },
    { title: "规则状态", width: 100, render: (_, record) => (record.rule ? statusTag(record.rule.status) : "-") },
    {
      title: "操作",
      key: "actions",
      width: 90,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission={record.rule ? "education:exam-rule:update" : "education:exam-rule:create"}>
            <Button size="small" color="default" variant="filled" onClick={() => openDrawer(record)}>
              配置规则
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  return (
    <section className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
      <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div>
          <div className="text-base font-semibold text-slate-900">考试规则配置</div>
          <div className="mt-1 text-sm text-slate-500">所有工种都在这里维护年度考试日期、科目和免费补考规则；资料模板在学员资料中统一配置</div>
        </div>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => loadRules()}>
            刷新
          </Button>
        </Space>
      </div>

      <Card className="mb-4">
        <Form form={filterForm} layout="vertical">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
            <Form.Item name="keyword" label="关键词" className="mb-0">
              <Input allowClear placeholder="工种名称" />
            </Form.Item>
            <Form.Item name="workTypeId" label="工种" className="mb-0">
              <Select allowClear showSearch optionFilterProp="label" options={workTypeOptions} placeholder="全部工种" />
            </Form.Item>
            <Form.Item name="status" label="状态" className="mb-0">
              <Select allowClear options={STATUS_OPTIONS} placeholder="全部状态" />
            </Form.Item>
            <Form.Item label="操作" className="mb-0">
              <Button type="primary" icon={<SearchOutlined />} onClick={() => loadRules(1, pageSize)}>
                查询
              </Button>
            </Form.Item>
          </div>
        </Form>
      </Card>

      <DataTable<WorkTypeRuleRow>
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
          onChange: (nextPage, nextPageSize) => loadRules(nextPage, nextPageSize),
        }}
      />

      <Drawer
        width={860}
        open={drawerOpen}
        title={editingWorkType ? `配置${editingWorkType.name}考试规则` : "配置考试规则"}
        destroyOnClose
        onClose={() => setDrawerOpen(false)}
        extra={(
          <PermissionControl permission={editing ? "education:exam-rule:update" : "education:exam-rule:create"}>
            <Button type="primary" onClick={submit}>保存</Button>
          </PermissionControl>
        )}
      >
        <Form form={form} layout="vertical">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Form.Item name="workTypeId" label="工种" rules={[{ required: true, message: "请选择工种" }]}>
              <Select disabled showSearch optionFilterProp="label" options={workTypeOptions} placeholder="请选择工种" />
            </Form.Item>
            <Form.Item name="ruleName" label="规则名称" rules={[{ max: 100, message: "规则名称不能超过100个字符" }]}>
              <Input placeholder="不填则使用工种名+考试规则" />
            </Form.Item>
            <Form.Item name="subjectMode" label="科目模式" rules={[{ required: true, message: "请选择科目模式" }]}>
              <Radio.Group
                options={[
                  { value: "SINGLE", label: "单科目考试" },
                  { value: "MULTI", label: "多科目考试" },
                ]}
              />
            </Form.Item>
            <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
              <Select options={STATUS_OPTIONS} />
            </Form.Item>
            <Form.Item name="freeMakeupCount" label="允许免费补考次数" rules={[{ required: true, message: "请输入免费补考次数" }]}>
              <InputNumber min={0} max={100} className="w-full" />
            </Form.Item>
            <Form.Item name="freeMakeupValidDays" label="免费补考期限天数">
              <InputNumber min={0} max={3650} className="w-full" />
            </Form.Item>
          </div>

          <Form.List name="timeNodes">
            {(fields, { add, remove }) => (
              <Card size="small" title="年度考试日期" className="mb-4">
                <div className="space-y-3">
                  {fields.map((field, index) => (
                    <div key={field.key} className="grid grid-cols-1 gap-3 rounded-[8px] bg-slate-50 p-3 md:grid-cols-4">
                      <Form.Item
                        {...listFieldProps(field)}
                        name={[field.name, "examMonthDay"]}
                        label="考试日期"
                        rules={[
                          { required: true, message: "请输入考试日期" },
                          {
                            pattern: EXAM_MONTH_DAY_PATTERN,
                            message: "格式为 MM-DD，例如 05-01",
                          },
                        ]}
                        getValueProps={examMonthDayValueProps}
                        normalize={normalizeExamMonthDay}
                        className="mb-0"
                      >
                        <DatePicker
                          className="w-full"
                          format="MM-DD"
                          placeholder="选择考试日期"
                          allowClear
                        />
                      </Form.Item>
                      <Form.Item {...listFieldProps(field)} name={[field.name, "required"]} label="必选" valuePropName="checked" className="mb-0">
                        <Switch />
                      </Form.Item>
                      <Form.Item label="操作" className="mb-0">
                        <PermissionControl permission={editing ? "education:exam-rule:update" : "education:exam-rule:create"}>
                          <Button danger disabled={fields.length <= 1} onClick={() => remove(field.name)}>
                            删除
                          </Button>
                        </PermissionControl>
                      </Form.Item>
                      <Form.Item {...listFieldProps(field)} name={[field.name, "sort"]} hidden initialValue={index + 1}>
                        <InputNumber />
                      </Form.Item>
                    </div>
                  ))}
                  <PermissionControl permission={editing ? "education:exam-rule:update" : "education:exam-rule:create"}>
                    <Button icon={<PlusOutlined />} onClick={() => add({ examMonthDay: "", required: true, sort: fields.length + 1 })}>
                      添加考试日期
                    </Button>
                  </PermissionControl>
                </div>
              </Card>
            )}
          </Form.List>

          <Form.List name="sites">
            {(fields, { add, remove }) => (
              <Card size="small" title="考试站点" className="mb-4">
                <div className="space-y-3">
                  {fields.map((field, index) => (
                    <div key={field.key} className="grid grid-cols-1 gap-3 rounded-[8px] bg-slate-50 p-3 md:grid-cols-[1fr_96px]">
                      <Form.Item
                        {...listFieldProps(field)}
                        name={[field.name, "siteName"]}
                        label="站点名称"
                        rules={[
                          { required: true, message: "请输入站点名称" },
                          { max: 255, message: "站点名称不能超过255个字符" },
                        ]}
                        className="mb-0"
                      >
                        <Input placeholder="请输入考试站点名称" />
                      </Form.Item>
                      <Form.Item label="操作" className="mb-0">
                        <PermissionControl permission={editing ? "education:exam-rule:update" : "education:exam-rule:create"}>
                          <Button danger onClick={() => remove(field.name)}>
                            删除
                          </Button>
                        </PermissionControl>
                      </Form.Item>
                      <Form.Item {...listFieldProps(field)} name={[field.name, "sort"]} hidden initialValue={index + 1}>
                        <InputNumber />
                      </Form.Item>
                    </div>
                  ))}
                  <PermissionControl permission={editing ? "education:exam-rule:update" : "education:exam-rule:create"}>
                    <Button icon={<PlusOutlined />} onClick={() => add({ siteName: "", sort: fields.length + 1 })}>
                      添加考试站点
                    </Button>
                  </PermissionControl>
                </div>
              </Card>
            )}
          </Form.List>

          <Form.List name="subjects">
            {(fields, { add, remove }) => (
              <Card size="small" title="考试科目" className="mb-4">
                <div className="space-y-3">
                  {fields.map((field, index) => (
                    <div key={field.key} className="grid grid-cols-1 gap-3 rounded-[8px] bg-slate-50 p-3 md:grid-cols-5">
                      <Form.Item {...listFieldProps(field)} name={[field.name, "subjectCode"]} label="科目编码" rules={[{ required: true, message: "请输入科目编码" }]} className="mb-0">
                        <Input disabled={subjectMode === "SINGLE"} placeholder="THEORY" />
                      </Form.Item>
                      <Form.Item {...listFieldProps(field)} name={[field.name, "subjectName"]} label="科目名称" rules={[{ required: true, message: "请输入科目名称" }]} className="mb-0">
                        <Input disabled={subjectMode === "SINGLE"} placeholder="科目名称" />
                      </Form.Item>
                      <Form.Item {...listFieldProps(field)} name={[field.name, "passScore"]} label="及格分数" rules={[{ required: true, message: "请输入及格分数" }]} className="mb-0">
                        <InputNumber min={0} max={1000} className="w-full" />
                      </Form.Item>
                      <Form.Item {...listFieldProps(field)} name={[field.name, "required"]} label="必考" valuePropName="checked" className="mb-0">
                        <Switch />
                      </Form.Item>
                      <Form.Item label="操作" className="mb-0">
                        <PermissionControl permission={editing ? "education:exam-rule:update" : "education:exam-rule:create"}>
                          <Button danger disabled={subjectMode === "SINGLE" || fields.length <= 1} onClick={() => remove(field.name)}>
                            删除
                          </Button>
                        </PermissionControl>
                      </Form.Item>
                      <Form.Item {...listFieldProps(field)} name={[field.name, "sort"]} hidden initialValue={index + 1}>
                        <InputNumber />
                      </Form.Item>
                    </div>
                  ))}
                  {subjectMode === "MULTI" ? (
                    <PermissionControl permission={editing ? "education:exam-rule:update" : "education:exam-rule:create"}>
                      <Button icon={<PlusOutlined />} onClick={() => add({ subjectCode: "", subjectName: "", passScore: 60, required: true, sort: fields.length + 1 })}>
                        添加科目
                      </Button>
                    </PermissionControl>
                  ) : null}
                </div>
              </Card>
            )}
          </Form.List>
        </Form>
      </Drawer>
    </section>
  );
}

export default ExamRuleSettingsPanel;
