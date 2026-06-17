import { useCallback, useEffect, useMemo, useState } from "react";
import dayjs, { type Dayjs } from "dayjs";
import { Button, DatePicker, Form, Input, InputNumber, Select, Space, Tag, message, type TableColumnsType } from "antd";
import { ReloadOutlined, SaveOutlined, SearchOutlined } from "@ant-design/icons";
import {
  fetchRecruitmentTargets,
  saveRecruitmentTargets,
  type RecruitmentTargetItem,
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
  departmentId?: number;
  keyword?: string;
};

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

function RecruitmentTargetPage() {
  const [form] = Form.useForm<FilterValues>();
  const watchedDepartmentId = Form.useWatch("departmentId", form);
  const watchedKeyword = Form.useWatch("keyword", form);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [items, setItems] = useState<RecruitmentTargetItem[]>([]);
  const [reportMonth, setReportMonth] = useState(getDefaultMonth().format("YYYY-MM"));
  const [updatedAt, setUpdatedAt] = useState<string | undefined>();

  const departmentOptions = useMemo(() => {
    const map = new Map<string, { label: string; value: number }>();
    items.forEach((item) => {
      if (item.departmentId && item.departmentName) {
        map.set(String(item.departmentId), { label: item.departmentName, value: item.departmentId });
      }
    });
    return Array.from(map.values());
  }, [items]);

  const filteredItems = useMemo(() => {
    const keyword = watchedKeyword?.trim();
    return items.filter((item) => {
      if (watchedDepartmentId && item.departmentId !== watchedDepartmentId) {
        return false;
      }
      if (keyword && !item.userName.includes(keyword)) {
        return false;
      }
      return true;
    });
  }, [items, watchedDepartmentId, watchedKeyword]);

  const userTargetAmount = useMemo(
    () => items.reduce((total, item) => total + Number(item.targetAmount || 0), 0),
    [items],
  );
  const configuredUserCount = useMemo(
    () => items.filter((item) => Number(item.targetAmount || 0) > 0).length,
    [items],
  );
  const unconfiguredUserCount = Math.max(items.length - configuredUserCount, 0);
  const marketDepartmentSummary = useMemo(() => {
    const map = new Map<string, { departmentName: string; targetAmount: number; userCount: number; configuredUserCount: number }>();
    items.forEach((item) => {
      const key = String(item.departmentId || item.departmentName || "未分组");
      const summary = map.get(key) ?? {
        departmentId: item.departmentId,
        departmentName: item.departmentName || "未分组",
        targetAmount: 0,
        userCount: 0,
        configuredUserCount: 0,
      };
      const targetAmount = Number(item.targetAmount || 0);
      summary.targetAmount += targetAmount;
      summary.userCount += 1;
      if (targetAmount > 0) {
        summary.configuredUserCount += 1;
      }
      map.set(key, summary);
    });
    return Array.from(map.values()).sort((a, b) => b.targetAmount - a.targetAmount)[0] ?? {
      departmentName: "市场部",
      targetAmount: 0,
      userCount: 0,
      configuredUserCount: 0,
    };
  }, [items]);

  const loadTargets = useCallback(
    async (values?: FilterValues) => {
      const currentValues = values ?? form.getFieldsValue();
      const { year, month } = getYearMonth(currentValues.month);
      setLoading(true);
      try {
        const data = await fetchRecruitmentTargets({ year, month });
        setReportMonth(data.month);
        setItems(data.items);
        setUpdatedAt(data.updatedAt);
      } finally {
        setLoading(false);
      }
    },
    [form],
  );

  useEffect(() => {
    const month = getDefaultMonth();
    form.setFieldsValue({ month });
    void loadTargets({ month });
  }, [form, loadTargets]);

  const handleSearch = (values: FilterValues) => {
    void loadTargets(values);
  };

  const handleReset = () => {
    const month = getDefaultMonth();
    const values = { month, departmentId: undefined, keyword: undefined };
    form.setFieldsValue(values);
    void loadTargets(values);
  };

  const handleTargetChange = (userId: number, value: number | null) => {
    setItems((prev) =>
      prev.map((item) =>
        item.userId === userId ? { ...item, targetAmount: Number(value ?? 0) } : item,
      ),
    );
  };

  const handleRemarkChange = (userId: number, value: string) => {
    setItems((prev) =>
      prev.map((item) => (item.userId === userId ? { ...item, remark: value } : item)),
    );
  };

  const handleSave = async () => {
    const values = form.getFieldsValue();
    const { year, month } = getYearMonth(values.month);
    setSaving(true);
    try {
      const data = await saveRecruitmentTargets({
        year,
        month,
        items: items.map((item) => ({
          userId: item.userId,
          targetAmount: Number(item.targetAmount || 0),
          remark: item.remark,
        })),
      });
      setReportMonth(data.month);
      setItems(data.items);
      setUpdatedAt(data.updatedAt);
      message.success("招生指标已保存");
    } finally {
      setSaving(false);
    }
  };

  const columns: TableColumnsType<RecruitmentTargetItem> = [
    {
      title: "部门",
      dataIndex: "departmentName",
      width: 150,
      fixed: "left",
      render: (value?: string) => <span className="recruitment-target-main-text">{value || "未分组"}</span>,
    },
    {
      title: "小组",
      dataIndex: "groupName",
      width: 150,
      render: (value?: string) => value || "-",
    },
    {
      title: "人员",
      dataIndex: "userName",
      width: 140,
      render: (value: string) => <span className="recruitment-target-main-text">{value}</span>,
    },
    {
      title: "每月招生目标金额",
      dataIndex: "targetAmount",
      width: 220,
      align: "right",
      sorter: (a, b) => Number(a.targetAmount || 0) - Number(b.targetAmount || 0),
      render: (_, record) => (
        <InputNumber
          min={0}
          precision={2}
          className="recruitment-target-money-input"
          value={record.targetAmount}
          addonAfter="元"
          onChange={(value) => handleTargetChange(record.userId, value)}
        />
      ),
    },
    {
      title: "备注",
      dataIndex: "remark",
      width: 240,
      render: (_, record) => (
        <Input
          allowClear
          value={record.remark}
          placeholder="填写备注"
          maxLength={100}
          onChange={(event) => handleRemarkChange(record.userId, event.target.value)}
        />
      ),
    },
  ];

  return (
    <div className="prototype-page-shell recruitment-target-page">
      <PageHeader title="招生指标" />

      <div className="recruitment-target-overview">
        <MetricCard value={formatCurrency(userTargetAmount)} label={`${reportMonth} 市场部目标`} accent="text-blue-600" />
        <MetricCard value={`${items.length}人`} label="市场部人员" accent="text-slate-900" />
        <MetricCard value={`${configuredUserCount}人`} label="已设置目标人员" accent="text-indigo-600" />
        <MetricCard value={`${unconfiguredUserCount}人`} label="未设置目标人员" accent="text-red-600" />
      </div>

      <div className="recruitment-target-summary-strip">
        <div>
          <div className="recruitment-target-section-title">{marketDepartmentSummary.departmentName || "市场部"}目标汇总</div>
          <div className="recruitment-target-section-subtitle">部门目标由市场部人员目标自动汇总，暂不支持手动设置部门总目标。</div>
        </div>
        <div className="recruitment-target-summary-values">
          <span>目标合计：{formatCurrency(marketDepartmentSummary.targetAmount)}</span>
          <span>人员：{marketDepartmentSummary.userCount}人</span>
          <span>已设置：{marketDepartmentSummary.configuredUserCount}人</span>
        </div>
      </div>

      <div className="recruitment-target-toolbar">
        <div className="recruitment-target-toolbar-main">
          <PermissionControl permission="crm:recruitment-target:save">
            <Button type="primary" icon={<SaveOutlined />} loading={saving} onClick={handleSave}>
              保存招生指标
            </Button>
          </PermissionControl>
        </div>
        <div className="recruitment-target-toolbar-meta">
          {updatedAt ? `最近更新：${formatDateTime(updatedAt)}` : "当前月份暂无目标配置"}
        </div>
      </div>

      <div className="recruitment-target-timebar">
        <Form form={form} layout="inline" onFinish={handleSearch}>
          <Form.Item label="目标月份" name="month" className="mb-0">
            <DatePicker picker="month" placeholder="选择月份" allowClear={false} />
          </Form.Item>
          <Form.Item label="部门" name="departmentId" className="mb-0">
            <Select
              allowClear
              showSearch
              className="recruitment-target-filter-select"
              placeholder="全部部门"
              optionFilterProp="label"
              options={departmentOptions}
              onChange={() => form.submit()}
            />
          </Form.Item>
          <Form.Item label="人员名称" name="keyword" className="mb-0">
            <Input allowClear className="recruitment-target-filter-input" placeholder="搜索人员名称" />
          </Form.Item>
        </Form>
        <div className="recruitment-target-timebar-actions">
          <Space wrap>
            <Button type="primary" icon={<SearchOutlined />} loading={loading} onClick={() => form.submit()}>
              查询
            </Button>
            <Button icon={<ReloadOutlined />} onClick={handleReset}>
              重置
            </Button>
          </Space>
        </div>
      </div>

      <div className="prototype-table-card recruitment-target-table-card">
        <div className="recruitment-target-section-header">
          <div>
            <div className="recruitment-target-section-title">市场部人员招生目标</div>
            <div className="recruitment-target-section-subtitle">按单月维护市场部人员招生目标金额，保存后招生看板统计会读取该目标。</div>
          </div>
          <Tag color={updatedAt ? "success" : "default"}>{updatedAt ? "已配置" : "未配置"}</Tag>
        </div>
        <DataTable<RecruitmentTargetItem>
          rowKey="userId"
          columns={columns}
          dataSource={filteredItems}
          loading={loading}
          pagination={{ pageSize: 10, showSizeChanger: true }}
          scroll={{ x: 980 }}
        />
      </div>
    </div>
  );
}

export default RecruitmentTargetPage;
