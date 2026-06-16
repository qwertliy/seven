import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import dayjs, { type Dayjs } from "dayjs";
import { Button, DatePicker, Form, Input, Modal, Progress, Select, Space, Tag, message, type TableColumnsType } from "antd";
import { DownloadOutlined, ReloadOutlined, SearchOutlined, SettingOutlined, PlusOutlined, CloseOutlined } from "@ant-design/icons";
import {
  exportBusinessEnrollmentReport,
  fetchBusinessEnrollmentReport,
  fetchBusinessReportWorkTypeSettings,
  updateBusinessReportWorkTypeSettings,
  type BusinessReportGroupItem,
  type BusinessReportTeacherItem,
} from "@/api/crm";
import { fetchWorkTypes, type WorkTypeItem } from "@/api/certificates";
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

function formatReportMonth(value: string) {
  const month = dayjs(`${value}-01`);
  return month.isValid() ? month.format("YYYY年M月") : value;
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

function CompletionCell({ value }: { value: number }) {
  const status = value >= 80 ? "success" : value >= 50 ? "normal" : "exception";
  return (
    <div className="business-report-circle-progress">
      <Progress type="circle" percent={Number(value.toFixed(2))} size={48} status={status} format={(percent) => `${Number(percent ?? 0).toFixed(0)}%`} />
    </div>
  );
}

function BusinessReportPage() {
  const [form] = Form.useForm<FilterValues>();
  const [loading, setLoading] = useState(false);
  const [savingWorkTypes, setSavingWorkTypes] = useState(false);
  const [groups, setGroups] = useState<BusinessReportGroupItem[]>([]);
  const [summary, setSummary] = useState(emptySummary);
  const [productSummaries, setProductSummaries] = useState<Array<{ key: string; label: string; color: string; total: number }>>([]);
  const [filterOptions, setFilterOptions] = useState<{ departments: string[]; groups: string[] }>({ departments: [], groups: [] });
  const [monthShortcut, setMonthShortcut] = useState<MonthShortcutKey>("lastMonth");
  const [reportMonth, setReportMonth] = useState(getDefaultMonth().format("YYYY-MM"));
  const [lastSyncedAt, setLastSyncedAt] = useState<string | undefined>();
  const [workTypeModalOpen, setWorkTypeModalOpen] = useState(false);
  const [pendingWorkTypeName, setPendingWorkTypeName] = useState<string | undefined>();
  const [allWorkTypes, setAllWorkTypes] = useState<WorkTypeItem[]>([]);
  const [selectedWorkTypeNames, setSelectedWorkTypeNames] = useState<string[]>([]);
  const selectedWorkTypeNamesRef = useRef<string[]>([]);

  const loadReport = useCallback(
    async (values?: FilterValues, selectedNamesOverride?: string[]) => {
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
          selectedNames: selectedNamesOverride ?? selectedWorkTypeNamesRef.current,
        });
        setGroups(data.groups);
        setSummary(data.summary);
        setProductSummaries(data.productSummaries);
        setFilterOptions(data.filterOptions);
        setReportMonth(data.month);
        setLastSyncedAt(data.lastSyncedAt);
      } finally {
        setLoading(false);
      }
    },
    [form],
  );

  const loadWorkTypeSettings = useCallback(async () => {
    const [settings, workTypes] = await Promise.all([fetchBusinessReportWorkTypeSettings(), fetchWorkTypes({ status: "ACTIVE" })]);
    setAllWorkTypes(workTypes);
    const nextSelectedNames = settings.selectedNames.length ? settings.selectedNames : settings.defaultSelectedNames;
    selectedWorkTypeNamesRef.current = nextSelectedNames;
    setSelectedWorkTypeNames(nextSelectedNames);
    return nextSelectedNames;
  }, []);

  useEffect(() => {
    const month = getDefaultMonth();
    form.setFieldsValue({ month });
    void (async () => {
      const selectedNames = await loadWorkTypeSettings();
      await loadReport({ month }, selectedNames);
    })();
  }, [form, loadReport, loadWorkTypeSettings]);

  const handleSearch = (values: FilterValues) => {
    void loadReport(values, selectedWorkTypeNamesRef.current);
  };

  const handleReset = () => {
    const month = getDefaultMonth();
    const values = { month };
    form.setFieldsValue(values);
    setMonthShortcut("lastMonth");
    setReportMonth(month.format("YYYY-MM"));
    void loadReport(values, selectedWorkTypeNamesRef.current);
  };

  const handleMonthShortcut = (key: MonthShortcutKey) => {
    const option = monthShortcutOptions.find((item) => item.key === key);
    if (!option) return;
    const month = option.getValue();
    const values = { ...form.getFieldsValue(), month };
    setMonthShortcut(key);
    setReportMonth(month.format("YYYY-MM"));
    form.setFieldsValue(values);
    void loadReport(values, selectedWorkTypeNamesRef.current);
  };

  const handleReportMonthChange = (month: Dayjs | null) => {
    if (!month) return;
    setMonthShortcut("custom");
    setReportMonth(month.format("YYYY-MM"));
  };

  const handleExport = () => {
    void (async () => {
      const values = form.getFieldsValue();
      const { year, month } = getYearMonth(values.month);
      try {
        const blob = await exportBusinessEnrollmentReport({
          year,
          month,
          department: values.department,
          groupName: values.groupName,
          keyword: values.keyword?.trim(),
          selectedNames: selectedWorkTypeNamesRef.current,
        });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = `招生看板-${year}${String(month).padStart(2, "0")}.xlsx`;
        link.click();
        URL.revokeObjectURL(url);
        message.success("导出完成");
      } catch (error) {
        message.error(error instanceof Error ? error.message : "导出招生看板失败");
      }
    })();
  };

  const openWorkTypeModal = () => {
    setPendingWorkTypeName(undefined);
    setWorkTypeModalOpen(true);
  };

  const handleAddWorkType = (name: string) => {
    const current = selectedWorkTypeNames;
    if (current.includes(name)) return;
    const next = [...current, name];
    selectedWorkTypeNamesRef.current = next;
    setSelectedWorkTypeNames(next);
  };

  const handleRemoveWorkType = (name: string) => {
    setSelectedWorkTypeNames((current) => {
      const next = current.filter((item) => item !== name);
      selectedWorkTypeNamesRef.current = next;
      return next;
    });
  };

  const handleSaveWorkTypes = async () => {
    setSavingWorkTypes(true);
    try {
      const selected = Array.from(new Set(selectedWorkTypeNames.filter(Boolean)));
      if (!selected.length) {
        message.error("请至少选择一个统计工种");
        return;
      }
      const next = await updateBusinessReportWorkTypeSettings({ selectedNames: selected });
      selectedWorkTypeNamesRef.current = next.selectedNames;
      setSelectedWorkTypeNames(next.selectedNames);
      message.success("统计工种设置已更新");
      setWorkTypeModalOpen(false);
      await loadReport(undefined, next.selectedNames);
    } finally {
      setSavingWorkTypes(false);
    }
  };

  const selectableWorkTypeOptions = useMemo(
    () => allWorkTypes.map((item) => ({ label: item.name, value: item.name })),
    [allWorkTypes],
  );
  const selectedWorkTypeItems = useMemo(
    () =>
      selectedWorkTypeNames.map((name, index) => {
        const found = allWorkTypes.find((item) => item.name === name);
        return found ?? { id: -(index + 1), name, code: undefined, sort: index, status: "ACTIVE", selected: true };
      }),
    [allWorkTypes, selectedWorkTypeNames],
  );

  const renderWorkTypeTags = useCallback((workTypeCounts?: Array<{ name: string; total: number }>) => {
    if (!workTypeCounts?.length) return <span className="business-report-sub-text">-</span>;
    const countMap = new Map(workTypeCounts.map((item) => [item.name, item.total]));
    return (
      <div className="business-report-tags">
        {selectedWorkTypeItems.map((item) => {
          const total = countMap.get(item.name) ?? 0;
          if (!total) return null;
          return (
            <Tag key={item.id} color="blue">
              {item.name} {total}人
            </Tag>
          );
        })}
      </div>
    );
  }, [selectedWorkTypeItems]);

  const departmentOptions = useMemo(() => filterOptions.departments.map((item) => ({ label: item, value: item })), [filterOptions.departments]);
  const groupOptions = useMemo(() => filterOptions.groups.map((item) => ({ label: item, value: item })), [filterOptions.groups]);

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
            {record.department} · {record.teacherCount}名老师
          </div>
        </div>
      ),
    },
    {
      title: "招生结构",
      key: "products",
      width: 260,
      render: (_, record) => renderWorkTypeTags(record.workTypeCounts),
    },
    { title: "招生人数", dataIndex: "studentCount", width: 110, align: "right", sorter: (a, b) => a.studentCount - b.studentCount, render: (value: number) => `${value}人` },
    { title: "业绩合计", dataIndex: "performanceAmount", width: 130, align: "right", sorter: (a, b) => a.performanceAmount - b.performanceAmount, render: (value: number) => formatWan(value) },
    { title: "当月退费", dataIndex: "refundAmount", width: 120, align: "right", render: (value: number) => <span className={value < 0 ? "business-report-negative" : ""}>{formatWan(value)}</span> },
    { title: "退费后业绩合计", dataIndex: "afterRefundAmount", width: 150, align: "right", sorter: (a, b) => a.afterRefundAmount - b.afterRefundAmount, render: (value: number) => <span className="business-report-amount">{formatWan(value)}</span> },
    { title: "招生目标金额", dataIndex: "targetAmount", width: 140, align: "right", render: (value: number) => (value ? formatWan(value) : "-") },
    { title: "完成率", dataIndex: "completionRate", width: 100, align: "center", render: (value: number) => <CompletionCell value={value} /> },
    {
      title: "差额",
      dataIndex: "differenceAmount",
      width: 120,
      align: "right",
      sorter: (a, b) => a.differenceAmount - b.differenceAmount,
      render: (value: number) => <span className={value < 0 ? "business-report-negative" : "business-report-amount"}>{formatWanWithSign(value)}</span>,
    },
  ];

  const teacherColumns: TableColumnsType<BusinessReportTeacherItem> = [
    { title: "招生老师", dataIndex: "teacherName", width: 140, fixed: "left", render: (value: string) => <span className="business-report-main-text">{value}</span> },
    {
      title: "招生结构",
      key: "products",
      width: 240,
      render: (_, record) => renderWorkTypeTags(record.workTypeCounts),
    },
    { title: "人数", dataIndex: "studentCount", width: 90, align: "right", render: (value: number) => `${value}人` },
    { title: "业绩", dataIndex: "performanceAmount", width: 110, align: "right", render: (value: number) => formatWan(value) },
    { title: "退费", dataIndex: "refundAmount", width: 100, align: "right", render: (value: number) => <span className={value < 0 ? "business-report-negative" : ""}>{formatWan(value)}</span> },
    { title: "退费后业绩合计", dataIndex: "afterRefundAmount", width: 150, align: "right", render: (value: number) => formatWan(value) },
    { title: "招生目标金额", dataIndex: "targetAmount", width: 140, align: "right", render: (value: number) => (value ? formatWan(value) : "-") },
    { title: "完成率", dataIndex: "completionRate", width: 100, align: "center", render: (value: number) => <CompletionCell value={value} /> },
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
          <div className="business-report-month-label">当前统计月份</div>
          <div className="business-report-month-value">{formatReportMonth(reportMonth)}</div>
        </div>
        <div className="business-report-month-meta">
          {loading ? "正在刷新统计数据" : `最近同步：${lastSyncedAt ? formatDateTime(lastSyncedAt) : "暂无"}`}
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
          {lastSyncedAt ? `最近同步：${formatDateTime(lastSyncedAt)}` : "当前月份暂无同步记录"}
        </div>
      </div>

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" onFinish={handleSearch}>
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-4">
            <Form.Item label="统计月份" name="month" className="mb-0">
              <DatePicker picker="month" className="w-full" placeholder="选择月份" allowClear={false} onChange={handleReportMonthChange} />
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
            <Button key={item.key} type={monthShortcut === item.key ? "primary" : "default"} onClick={() => handleMonthShortcut(item.key)}>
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
          expandable={{ expandedRowRender: (record) => <div className="business-report-expand"><DataTable<BusinessReportTeacherItem> rowKey="key" columns={teacherColumns} dataSource={record.teachers} pagination={false} scroll={{ x: 1220 }} /></div> }}
          scroll={{ x: 1500 }}
        />
      </div>

      <Modal
        title="设置统计工种"
        open={workTypeModalOpen}
        okText="保存"
        cancelText="取消"
        confirmLoading={savingWorkTypes}
        width={760}
        onOk={handleSaveWorkTypes}
        onCancel={() => setWorkTypeModalOpen(false)}
      >
        <div className="mb-3">
          <div className="mb-2 text-sm font-medium text-slate-700">过滤工种</div>
          <Select
            showSearch
            allowClear
            value={pendingWorkTypeName}
            placeholder="搜索全部工种并选择"
            optionFilterProp="label"
            options={selectableWorkTypeOptions}
            onChange={(value) => setPendingWorkTypeName(value as string | undefined)}
            onSelect={(value) => {
              handleAddWorkType(String(value));
              setPendingWorkTypeName(undefined);
            }}
            className="w-full"
          />
        </div>
        <div className="rounded-md border border-dashed border-slate-200 bg-slate-50 p-3">
          <div className="mb-2 text-sm font-medium text-slate-700">已添加工种</div>
          <div className="flex flex-wrap gap-2">
            {selectedWorkTypeNames.length ? (
              selectedWorkTypeNames.map((name) => (
                <Tag key={name} closable onClose={() => handleRemoveWorkType(name)} className="business-report-work-type-tag">
                  {name}
                </Tag>
              ))
            ) : (
              <span className="text-sm text-slate-400">暂无已添加工种</span>
            )}
          </div>
        </div>
        <div className="business-report-work-type-tip">默认已配置：中级消防设施操作员、高级消防设施操作员、电工。</div>
      </Modal>
    </div>
  );
}

export default BusinessReportPage;
