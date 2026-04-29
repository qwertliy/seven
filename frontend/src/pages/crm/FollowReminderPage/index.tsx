import { useEffect, useState } from "react";
import { Button, Table, message, type TableColumnsType } from "antd";
import {
  fetchCFollowReminders,
  type FollowReminderItem,
} from "@/api/crm";
import MetricCard from "@/components/crm/MetricCard";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";
import { dateTimeOrDash, textOrDash } from "../cCrmShared";

const reminderTypeLabelMap: Record<string, string> = {
  overdue: "已逾期",
  today: "今日跟进",
  future: "未来跟进",
};

function FollowReminderPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<FollowReminderItem[]>([]);
  const [stats, setStats] = useState({ total: 0, overdue: 0, today: 0, future: 0 });
  const [loading, setLoading] = useState(false);
  const [reminderType, setReminderType] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchCFollowReminders({ reminderType, page, pageSize });
      setItems(response.items);
      setStats(response.stats);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载跟进提醒失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const columns: TableColumnsType<FollowReminderItem> = [
    { title: "对象", dataIndex: "bizName", fixed: "left", width: 160 },
    { title: "类型", dataIndex: "bizType", width: 100, render: (value: string) => (value === "lead" ? "线索" : "客户") },
    { title: "手机号", dataIndex: "phone", width: 140, render: textOrDash },
    { title: "负责人", dataIndex: "ownerName", width: 120, render: textOrDash },
    { title: "下次跟进时间", dataIndex: "nextFollowTime", width: 180, render: dateTimeOrDash },
    {
      title: "提醒状态",
      dataIndex: "reminderType",
      width: 120,
      render: (value: string) => (
        <StatusTag variant={value === "overdue" ? "danger" : value === "today" ? "warning" : "info"} label={reminderTypeLabelMap[value] || value || "-"} />
      ),
    },
  ];
  const search = () => {
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };
  const resetSearch = () => {
    setReminderType(undefined);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="跟进提醒" />
      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-4">
        <MetricCard value={`${stats.total}`} label="全部提醒" />
        <MetricCard value={`${stats.overdue}`} label="已逾期" accent="text-rose-600" />
        <MetricCard value={`${stats.today}`} label="今日跟进" accent="text-amber-600" />
        <MetricCard value={`${stats.future}`} label="未来跟进" accent="text-blue-600" />
      </div>
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">提醒状态</label>
            <Select
              allowClear
              value={reminderType}
              onChange={setReminderType}
              options={[
                { label: "已逾期", value: "overdue" },
                { label: "今日跟进", value: "today" },
                { label: "未来跟进", value: "future" },
              ]}
              placeholder="全部状态"
            />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={search}>查询</Button>
          <Button onClick={resetSearch}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <Table<FollowReminderItem>
          rowKey={(record) => `${record.bizType}-${record.bizId}`}
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 920 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
    </div>
  );
}

export default FollowReminderPage;
