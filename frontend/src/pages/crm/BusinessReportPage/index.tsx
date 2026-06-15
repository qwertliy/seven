import { useCallback, useEffect, useMemo, useState } from "react";
import dayjs, { type Dayjs } from "dayjs";
import {
  Button,
  DatePicker,
  Form,
  Input,
  Modal,
  Progress,
  Select,
  Space,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import { DownloadOutlined, ReloadOutlined, SearchOutlined, SettingOutlined, SyncOutlined } from "@ant-design/icons";
import {
  fetchBusinessEnrollmentReport,
  syncBusinessEnrollmentReport,
  type BusinessReportGroupItem,
  type BusinessReportTeacherItem,
} from "@/api/crm";
import PermissionControl from "@/components/auth/PermissionControl";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import MetricCard from "@/components/crm/MetricCard";
import { formatCurrency } from "@/components/crm/crmShared";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";
import "./index.css";

type FilterValues = {
  month?: Dayjs;
  department?: string;
  groupName?: string;
  keyword?: string;
};

type MonthShortcutKey = "lastMonth" | "currentMonth" | "quarterStart" | "yearStart" | "custom";
type ProductKey = "intermediateCount" | "seniorCount" | "registeredCount" | "electricianCount" | "venueCount";
type ProductTagRecord = Pick<BusinessReportTeacherItem, ProductKey>;
type WorkTypeSetting = { key: ProductKey; label: string; color: string; keywords: string; description: string };

const defaultWorkTypeSettings: WorkTypeSetting[] = [
  {
    key: "intermediateCount",
    label: "中级消防设施操作员",
    color: "blue",
    keywords: "默认分类",
    description: "未命中高级、注销师、电工、合场时，默认归入中级消防设施操作员。",
  },
  {
    key: "seniorCount",
    label: "高级消防设施操作员",
    color: "geekblue",
    keywords: "高级/高消",
    description: "工种、等级、证书、产品或课程文本命中“高级 / 高消”。",
  },
  {
    key: "registeredCount",
    label: "注销师",
    color: "purple",
    keywords: "注册/注消/注销",
    description: "工种、证书、产品或课程文本命中“注册 / 注消 / 注销”。",
  },
  {
    key: "electricianCount",
    label: "电工",
    color: "cyan",
    keywords: "电工",
    description: "工种、证书、产品或课程文本命中“电工”。",
  },
  {
    key: "venueCount",
    label: "合场",
    color: "green",
    keywords: "合场/场地/实训",
    description: "当前不是系统工种，暂按“合场 / 场地 / 实训”等业务关键词归类。",
  },
];

const emptySummary = {
  studentCount: 0,
  teacherCount: 0,
  performanceAmount: 0,
  refundAmount: 0,
  afterRefundAmount: 0,
  targetAmount: 0,
  completionRate: 0,
};

const monthShortcutOptions: Array<{ key: MonthShortcutKey; label: string; getValue: () => Dayjs }> = [
  { key: "lastMonth", label: "上月", getValue: () => dayjs().subtract(1, "month").startOf("month") },
  { key: "currentMonth", label: "本月", getValue: () => dayjs().startOf("month") },
  {
    key: "quarterStart",
    label: "本季度",
    getValue: () => {
      const now = dayjs();
      return now.month(Math.floor(now.month() / 3) * 3).startOf("month");
    },
  },
  { key: "yearStart", label: "今年", getValue: () => dayjs().startOf("year") },
];

function getDefaultMonth() {
  return dayjs().subtract(1, "month").startOf("month");
}

function getYearMonth(value?: Dayjs) {
  const month = value ?? getDefaultMonth();
  return {
    year: month.year(),
    month: month.month() + 1,
  };
}

function toWorkTypePayload(items: WorkTypeSetting[]) {
  return items.map(({ key, label, color, keywords }) => ({ key, label, color, keywords }));
}

function formatReportMonth(value: string) {
  const month = dayjs(`${value}-01`);
  return month.isValid() ? month.format("YYYY年MM月") : value;
}

function formatWan(value: number | null | undefined) {
  const safeValue = Number(value ?? 0) / 10000;
  return `${safeValue.toLocaleString("zh-CN", { maximumFractionDigits: 2, minimumFractionDigits: 2 })}万`;
}

function formatWanWithSign(value: number | null | undefined) {
  const safeValue = Number(value ?? 0);
  const prefix = safeValue > 0 ? "+" : safeValue < 0 ? "-" : "";
  return `${prefix}${formatWan(Math.abs(safeValue))}`;
}

function ProductTags({ fields, record }: { fields: WorkTypeSetting[]; record: ProductTagRecord }) {
  return (
    <div className="business-report-tags">
      {fields.map((item) => {
        const value = Number(record[item.key] ?? 0);
        if (!value) return null;
        return (
          <Tag key={item.key} color={item.color}>
            {item.label} {value}人
          </Tag>
        );
      })}
    </div>
  );
}

function CompletionCell({ value }: { value: number }) {
  const status = value >= 80 ? "success" : value >= 50 ? "normal" : "exception";
  return (
    <div className="business-report-circle-progress">
      <Progress
        type="circle"
        percent={Number(value.toFixed(2))}
        size={48}
        status={status}
        format={(percent) => `${Number(percent ?? 0).toFixed(0)}%`}
      />
    </div>
  );
}

function BusinessReportPage() {
  const [form] = Form.useForm<FilterValues>();
  const [workTypeForm] = Form.useForm<{ items: WorkTypeSetting[] }>();
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [workTypeSettings, setWorkTypeSettings] = useState<WorkTypeSetting[]>(defaultWorkTypeSettings);
  const [groups, setGroups] = useState<BusinessReportGroupItem[]>([]);
  const [summary, setSummary] = useState(emptySummary);
  const [productSummaries, setProductSummaries] = useState(
    defaultWorkTypeSettings.map((item) => ({ ...item, total: 0 })),
  );
  const [filterOptions, setFilterOptions] = useState<{ departments: string[]; groups: string[] }>({
    departments: [],
    groups: [],
  });
  const [monthShortcut, setMonthShortcut] = useState<MonthShortcutKey>("lastMonth");
  const [reportMonth, setReportMonth] = useState(getDefaultMonth().format("YYYY-MM"));
  const [lastSyncedAt, setLastSyncedAt] = useState<string | undefined>();
  const [workTypeModalOpen, setWorkTypeModalOpen] = useState(false);

  const loadReport = useCallback(
    async (values?: FilterValues) => {
      const currentValues = values ?? form.getFieldsValue();
      const { year, month } = getYearMonth(currentValues.month);
      setLoading(true);
      try {
        const data = await fetchBusinessEnrollmentReport({
          year,
          month,
          department: currentValues.department,
          groupName: currentValues.groupName,
          keyword: currentValues.keyword?.trim(),
          workTypes: toWorkTypePayload(workTypeSettings),
        });
        setGroups(data.groups);
        setSummary(data.summary);
        setProductSummaries(
          workTypeSettings.map((item) => ({
            ...item,
            total: data.productSummaries.find((summaryItem) => summaryItem.key === item.key)?.total ?? 0,
          })),
        );
        setFilterOptions(data.filterOptions);
        setReportMonth(data.month);
        setLastSyncedAt(data.lastSyncedAt);
      } finally {
        setLoading(false);
      }
    },
    [form, workTypeSettings],
  );

  useEffect(() => {
    const month = getDefaultMonth();
    form.setFieldsValue({ month });
    void loadReport({ month });
  }, [form]);

  const handleSearch = (values: FilterValues) => {
    void loadReport(values);
  };

  const handleReset = () => {
    const month = getDefaultMonth();
    const values = { month };
    form.setFieldsValue(values);
    setMonthShortcut("lastMonth");
    setReportMonth(month.format("YYYY-MM"));
    void loadReport(values);
  };

  const handleMonthShortcut = (key: MonthShortcutKey) => {
    const option = monthShortcutOptions.find((item) => item.key === key);
    if (!option) return;
    const month = option.getValue();
    const values = { ...form.getFieldsValue(), month };
    setMonthShortcut(key);
    setReportMonth(month.format("YYYY-MM"));
    form.setFieldsValue(values);
    void loadReport(values);
  };

  const handleReportMonthChange = (month: Dayjs | null) => {
    if (!month) return;
    setMonthShortcut("custom");
    setReportMonth(month.format("YYYY-MM"));
  };

  const handleSync = async () => {
    const values = form.getFieldsValue();
    const { year, month } = getYearMonth(values.month);
    setSyncing(true);
    try {
      await syncBusinessEnrollmentReport({ year, month, workTypes: toWorkTypePayload(workTypeSettings) });
      await loadReport(values);
      message.success("统计完成，已刷新业务报表");
    } finally {
      setSyncing(false);
    }
  };

  const handleExport = () => {
    message.info("导出功能暂未接入，当前仅保留入口");
  };

  const openWorkTypeModal = () => {
    workTypeForm.setFieldsValue({ items: workTypeSettings });
    setWorkTypeModalOpen(true);
  };

  const handleSaveWorkTypes = async () => {
    const values = await workTypeForm.validateFields();
    const nextItems = defaultWorkTypeSettings.map((defaultItem, index) => ({
      ...defaultItem,
      label: values.items?.[index]?.label?.trim() || defaultItem.label,
      keywords: values.items?.[index]?.keywords?.trim() || defaultItem.keywords,
    }));
    setWorkTypeSettings(nextItems);
    setProductSummaries((current) =>
      nextItems.map((item) => ({
        ...item,
        total: current.find((summaryItem) => summaryItem.key === item.key)?.total ?? 0,
      })),
    );
    setWorkTypeModalOpen(false);
    message.success("统计工种设置已更新");
  };

  const handleResetWorkTypes = () => {
    workTypeForm.setFieldsValue({ items: defaultWorkTypeSettings });
  };

  const departmentOptions = useMemo(
    () => filterOptions.departments.map((item) => ({ label: item, value: item })),
    [filterOptions.departments],
  );
  const groupOptions = useMemo(
    () => filterOptions.groups.map((item) => ({ label: item, value: item })),
    [filterOptions.groups],
  );

  const groupColumns: TableColumnsType<BusinessReportGroupItem> = [
    {
      title: "团队/小组",
      dataIndex: "groupName",
      width: 220,
      fixed: "left",
      render: (_, record) => (
        <div>
          <div className="business-report-main-text">{record.groupName}</div>
          <div className="business-report-sub-text">
            {record.department} · {record.teacherCount} 名老师
          </div>
        </div>
      ),
    },
    {
      title: "招生结构",
      key: "products",
      width: 260,
      render: (_, record) => <ProductTags fields={workTypeSettings} record={record} />,
    },
    {
      title: "招生人数",
      dataIndex: "studentCount",
      width: 110,
      align: "right",
      sorter: (a, b) => a.studentCount - b.studentCount,
      render: (value: number) => `${value}人`,
    },
    {
      title: "业绩合计",
      dataIndex: "performanceAmount",
      width: 130,
      align: "right",
      sorter: (a, b) => a.performanceAmount - b.performanceAmount,
      render: (value: number) => formatWan(value),
    },
    {
      title: "当月退费",
      dataIndex: "refundAmount",
      width: 120,
      align: "right",
      render: (value: number) => <span className={value < 0 ? "business-report-negative" : ""}>{formatWan(value)}</span>,
    },
    {
      title: "退费后业绩合计",
      dataIndex: "afterRefundAmount",
      width: 150,
      align: "right",
      sorter: (a, b) => a.afterRefundAmount - b.afterRefundAmount,
      render: (value: number) => <span className="business-report-amount">{formatWan(value)}</span>,
    },
    {
      title: "招生目标金额",
      dataIndex: "targetAmount",
      width: 140,
      align: "right",
      render: (value: number) => (value ? formatWan(value) : "-"),
    },
    {
      title: "完成率",
      dataIndex: "completionRate",
      width: 100,
      align: "center",
      render: (value: number) => <CompletionCell value={value} />,
    },
    {
      title: "差额",
      dataIndex: "differenceAmount",
      width: 120,
      align: "right",
      sorter: (a, b) => a.differenceAmount - b.differenceAmount,
      render: (value: number) => (
        <span className={value < 0 ? "business-report-negative" : "business-report-amount"}>{formatWanWithSign(value)}</span>
      ),
    },
  ];

  const teacherColumns: TableColumnsType<BusinessReportTeacherItem> = [
    {
      title: "招生老师",
      dataIndex: "teacherName",
      width: 140,
      fixed: "left",
      render: (value: string) => <span className="business-report-main-text">{value}</span>,
    },
    {
      title: "招生结构",
      key: "products",
      width: 240,
      render: (_, record) => <ProductTags fields={workTypeSettings} record={record} />,
    },
    { title: "人数", dataIndex: "studentCount", width: 90, align: "right", render: (value: number) => `${value}人` },
    {
      title: "业绩",
      dataIndex: "performanceAmount",
      width: 110,
      align: "right",
      render: (value: number) => formatWan(value),
    },
    {
      title: "退费",
      dataIndex: "refundAmount",
      width: 100,
      align: "right",
      render: (value: number) => <span className={value < 0 ? "business-report-negative" : ""}>{formatWan(value)}</span>,
    },
    {
      title: "退费后业绩合计",
      dataIndex: "afterRefundAmount",
      width: 150,
      align: "right",
      render: (value: number) => formatWan(value),
    },
    {
      title: "招生目标金额",
      dataIndex: "targetAmount",
      width: 140,
      align: "right",
      render: (value: number) => (value ? formatWan(value) : "-"),
    },
    {
      title: "完成率",
      dataIndex: "completionRate",
      width: 100,
      align: "center",
      render: (value: number) => <CompletionCell value={value} />,
    },
    {
      title: "差额",
      key: "differenceAmount",
      width: 120,
      align: "right",
      render: (_, record) => {
        const value = record.afterRefundAmount - record.targetAmount;
        return <span className={value < 0 ? "business-report-negative" : "business-report-amount"}>{formatWanWithSign(value)}</span>;
      },
    },
  ];

  return (
    <div className="prototype-page-shell business-report-page">
      <PageHeader title="招生看板" />

      <div className="business-report-month-banner">
        <div>
          <div className="business-report-month-label">当前统计年月</div>
          <div className="business-report-month-value">{formatReportMonth(reportMonth)}</div>
        </div>
        <div className="business-report-month-meta">
          {loading ? "正在刷新统计数据" : `数据口径：${reportMonth} 月订单实时汇总`}
        </div>
      </div>

      <div className="business-report-overview">
        <MetricCard value={`${summary.studentCount}人`} label={`${reportMonth} 招生人数`} accent="text-blue-600" />
        <MetricCard value={`${summary.teacherCount}人`} label="招生老师" accent="text-slate-900" />
        <MetricCard value={`${summary.completionRate.toFixed(2)}%`} label="目标完成率" accent="text-emerald-600" />
        <MetricCard value={formatCurrency(summary.performanceAmount)} label="业绩合计" accent="text-indigo-600" />
        <MetricCard value={formatCurrency(summary.afterRefundAmount)} label="退费后业绩" accent="text-emerald-600" />
        <MetricCard value={formatCurrency(summary.refundAmount)} label="当月退费" accent="text-red-600" />
      </div>

      <div className="business-report-product-strip">
        <div className="business-report-product-header">
          <div className="business-report-section-title">证书招生汇总</div>
          <div className="business-report-section-subtitle">当前筛选范围内各证书品类招生人数</div>
        </div>
        <div className="business-report-product-list">
          {productSummaries.map((item) => (
            <div className="business-report-product-item" key={item.key}>
              <Tag color={item.color}>{item.label}</Tag>
              <span>{item.total}人</span>
            </div>
          ))}
        </div>
      </div>

      <div className="business-report-toolbar">
        <div className="business-report-toolbar-main">
          <PermissionControl permission="crm:business-report:sync">
            <Button type="primary" icon={<SyncOutlined />} loading={syncing} onClick={handleSync}>
              开始统计（测试）
            </Button>
          </PermissionControl>
          <PermissionControl anyOf={["crm:business-report:export", "crm:business-report:menu"]}>
            <Button icon={<DownloadOutlined />} onClick={handleExport}>
              导出
            </Button>
          </PermissionControl>
          <PermissionControl anyOf={["crm:business-report:work-type-setting", "crm:business-report:menu"]}>
            <Button icon={<SettingOutlined />} onClick={openWorkTypeModal}>
              设置统计工种
            </Button>
          </PermissionControl>
        </div>
        <div className="business-report-toolbar-meta">
          {lastSyncedAt ? `最近统计：${formatDateTime(lastSyncedAt)}` : "当前月份暂无统计记录"}
        </div>
      </div>

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" onFinish={handleSearch}>
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-5">
            <Form.Item label="报表月份" name="month" className="mb-0">
              <DatePicker
                picker="month"
                className="w-full"
                placeholder="选择月份"
                allowClear={false}
                onChange={handleReportMonthChange}
              />
            </Form.Item>
            <Form.Item label="团队" name="department" className="mb-0">
              <Select allowClear showSearch placeholder="全部团队" optionFilterProp="label" options={departmentOptions} />
            </Form.Item>
            <Form.Item label="业务小组" name="groupName" className="mb-0">
              <Select allowClear showSearch placeholder="全部小组" optionFilterProp="label" options={groupOptions} />
            </Form.Item>
            <Form.Item label="关键字" name="keyword" className="mb-0">
              <Input allowClear placeholder="招生老师/团队/小组" />
            </Form.Item>
          </div>
        </Form>
      </div>

      <div className="business-report-timebar">
        <div className="business-report-timebar-label">月份快捷筛选</div>
        <Space wrap>
          {monthShortcutOptions.map((item) => (
            <Button
              key={item.key}
              type={monthShortcut === item.key ? "primary" : "default"}
              onClick={() => handleMonthShortcut(item.key)}
            >
              {item.label}
            </Button>
          ))}
        </Space>
        <div className="business-report-timebar-actions">
          <Button type="primary" icon={<SearchOutlined />} loading={loading} onClick={() => form.submit()}>
            查询
          </Button>
          <Button icon={<ReloadOutlined />} onClick={handleReset}>
            重置
          </Button>
        </div>
      </div>

      <div className="prototype-table-card business-report-table-card">
        <div className="business-report-section-header">
          <div>
            <div className="business-report-section-title">团队招生汇总</div>
            <div className="business-report-section-subtitle">展开后查看招生老师明细，数据按当前月份订单实时计算。</div>
          </div>
          <Tag color={lastSyncedAt ? "success" : "default"}>{lastSyncedAt ? "动态数据" : "暂无统计"}</Tag>
        </div>
        <DataTable<BusinessReportGroupItem>
          rowKey="key"
          columns={groupColumns}
          dataSource={groups}
          loading={loading}
          pagination={false}
          expandable={{
            expandedRowRender: (record) => (
              <div className="business-report-expand">
                <DataTable<BusinessReportTeacherItem>
                  rowKey="key"
                  columns={teacherColumns}
                  dataSource={record.teachers}
                  pagination={false}
                  scroll={{ x: 1220 }}
                />
              </div>
            ),
          }}
          scroll={{ x: 1500 }}
        />
      </div>

      <Modal
        title="设置统计工种"
        open={workTypeModalOpen}
        okText="保存设置"
        cancelText="取消"
        width={640}
        onOk={handleSaveWorkTypes}
        onCancel={() => setWorkTypeModalOpen(false)}
      >
        <Form form={workTypeForm} layout="vertical" initialValues={{ items: workTypeSettings }}>
          <div className="business-report-work-type-list">
            {defaultWorkTypeSettings.map((item, index) => (
              <div className="business-report-work-type-item" key={item.key}>
                <div className="business-report-work-type-index">{index + 1}</div>
                <div>
                  <Form.Item
                    className="business-report-work-type-form-item"
                    label="统计名称"
                    name={["items", index, "label"]}
                    rules={[{ required: true, message: "请输入统计名称" }, { max: 30, message: "统计名称不能超过30个字" }]}
                  >
                    <Input placeholder="请输入统计名称" />
                  </Form.Item>
                  <Form.Item
                    className="business-report-work-type-form-item"
                    label="匹配关键词"
                    name={["items", index, "keywords"]}
                    rules={[{ required: true, message: "请输入匹配关键词" }, { max: 80, message: "匹配关键词不能超过80个字" }]}
                  >
                    <Input placeholder="多个关键词用 / 分隔" />
                  </Form.Item>
                  <div className="business-report-work-type-desc">{item.description}</div>
                </div>
              </div>
            ))}
          </div>
        </Form>
        <div className="business-report-work-type-tip">
          当前设置会随查询传给后端，并参与本次页面实时统计；中级消防设施操作员作为未命中其它关键词时的默认分类。
          <Button type="link" size="small" onClick={handleResetWorkTypes}>
            恢复默认
          </Button>
        </div>
      </Modal>
    </div>
  );
}

export default BusinessReportPage;
