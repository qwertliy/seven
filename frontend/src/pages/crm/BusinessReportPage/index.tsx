import { useCallback, useEffect, useMemo, useState } from "react";
import dayjs, { type Dayjs } from "dayjs";
import {
  Button,
  DatePicker,
  Form,
  Input,
  Progress,
  Select,
  Space,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import { ReloadOutlined, SearchOutlined, SyncOutlined } from "@ant-design/icons";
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

type MonthShortcutKey = "lastMonth" | "currentMonth" | "quarterStart" | "yearStart";
type ProductKey = "intermediateCount" | "seniorCount" | "registeredCount" | "electricianCount" | "venueCount";
type ProductTagRecord = Pick<BusinessReportTeacherItem, ProductKey>;

const productFields: Array<{ key: ProductKey; label: string; color: string }> = [
  { key: "intermediateCount", label: "中消", color: "blue" },
  { key: "seniorCount", label: "高消", color: "geekblue" },
  { key: "registeredCount", label: "注消", color: "purple" },
  { key: "electricianCount", label: "电工", color: "cyan" },
  { key: "venueCount", label: "合场", color: "green" },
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

function formatWan(value: number | null | undefined) {
  const safeValue = Number(value ?? 0) / 10000;
  return `${safeValue.toLocaleString("zh-CN", { maximumFractionDigits: 2, minimumFractionDigits: 2 })}万`;
}

function ProductTags({ record }: { record: ProductTagRecord }) {
  return (
    <div className="business-report-tags">
      {productFields.map((item) => {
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
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [groups, setGroups] = useState<BusinessReportGroupItem[]>([]);
  const [summary, setSummary] = useState(emptySummary);
  const [productSummaries, setProductSummaries] = useState(
    productFields.map((item) => ({ ...item, total: 0 })),
  );
  const [filterOptions, setFilterOptions] = useState<{ departments: string[]; groups: string[] }>({
    departments: [],
    groups: [],
  });
  const [monthShortcut, setMonthShortcut] = useState<MonthShortcutKey>("lastMonth");
  const [reportMonth, setReportMonth] = useState(getDefaultMonth().format("YYYY-MM"));
  const [lastSyncedAt, setLastSyncedAt] = useState<string | undefined>();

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
        });
        setGroups(data.groups);
        setSummary(data.summary);
        setProductSummaries(
          productFields.map((item) => ({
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
    [form],
  );

  useEffect(() => {
    const month = getDefaultMonth();
    form.setFieldsValue({ month });
    void loadReport({ month });
  }, [form, loadReport]);

  const handleSearch = (values: FilterValues) => {
    void loadReport(values);
  };

  const handleReset = () => {
    const month = getDefaultMonth();
    const values = { month };
    form.setFieldsValue(values);
    setMonthShortcut("lastMonth");
    void loadReport(values);
  };

  const handleMonthShortcut = (key: MonthShortcutKey) => {
    const option = monthShortcutOptions.find((item) => item.key === key);
    if (!option) return;
    const month = option.getValue();
    const values = { ...form.getFieldsValue(), month };
    setMonthShortcut(key);
    form.setFieldsValue(values);
    void loadReport(values);
  };

  const handleSync = async () => {
    const values = form.getFieldsValue();
    const { year, month } = getYearMonth(values.month);
    setSyncing(true);
    try {
      await syncBusinessEnrollmentReport({ year, month });
      await loadReport(values);
      message.success("统计完成，已刷新业务报表");
    } finally {
      setSyncing(false);
    }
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
      render: (_, record) => <ProductTags record={record} />,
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
      render: (value: number) => <span className={value < 0 ? "business-report-negative" : "business-report-amount"}>{formatWan(value)}</span>,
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
      render: (_, record) => <ProductTags record={record} />,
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
        return <span className={value < 0 ? "business-report-negative" : "business-report-amount"}>{formatWan(value)}</span>;
      },
    },
  ];

  return (
    <div className="prototype-page-shell business-report-page">
      <PageHeader title="业务报表" />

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
        </div>
        <div className="business-report-toolbar-meta">
          {lastSyncedAt ? `最近统计：${formatDateTime(lastSyncedAt)}` : "当前月份暂无统计记录"}
        </div>
      </div>

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" onFinish={handleSearch}>
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-5">
            <Form.Item label="报表月份" name="month" className="mb-0">
              <DatePicker picker="month" className="w-full" placeholder="选择月份" allowClear={false} />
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
            <div className="business-report-section-subtitle">展开后查看招生老师明细，数据来自招生统计表。</div>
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
    </div>
  );
}

export default BusinessReportPage;
