import dayjs, { type Dayjs } from "dayjs";
import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  DatePicker,
  Descriptions,
  Drawer,
  Input,
  Space,
  message,
  type TableColumnsType,
} from "antd";
import { useNavigate } from "react-router-dom";
import {
  fetchOperationLogDetail,
  fetchOperationLogStats,
  fetchOperationLogs,
  type OperationLogItem,
  type OperationLogStats,
} from "@/api/operationLogs";
import MetricCard from "@/components/crm/MetricCard";
import OperationTypeTag, { getOperationTypeLabel, operationTypeLabels } from "@/components/OperationTypeTag";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

const moduleOptions = [
  { label: "系统管理", value: "auth" },
  { label: "系统设置", value: "system" },
  { label: "CRM管理", value: "crm" },
  { label: "审批中心", value: "approval" },
  { label: "教务管理", value: "education" },
  { label: "文件存储", value: "storage" },
];

const operationTypeOptions = Object.entries(operationTypeLabels).map(([value, label]) => ({ value, label }));

function typeLabel(value?: string) {
  return getOperationTypeLabel(value);
}

function resultNode(success?: boolean) {
  if (success === true) return <StatusTag variant="success" label="成功" />;
  if (success === false) return <StatusTag variant="danger" label="失败" />;
  return <StatusTag variant="warning" label="未知" />;
}

function jsonPreview(value: unknown) {
  if (value === undefined || value === null || value === "") return "-";
  if (typeof value === "string") return value;
  return JSON.stringify(value, null, 2);
}

function renderOperationContent(
  record: OperationLogItem,
  onNavigate: (targetLink: string) => void
) {
  const content = record.content || "-";
  const targetName = record.targetDisplay || record.targetName || "";
  if (!targetName || !content.includes(targetName)) {
    return <span>{content}</span>;
  }
  const [before, after] = content.split(targetName, 2);
  return (
    <span>
      {before}
      <button type="button" className="prototype-link" onClick={() => onNavigate(record.targetLink || "")}>
        {targetName}
      </button>
      {after}
    </span>
  );
}

function OperationLogPage() {
  const navigate = useNavigate();
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<OperationLogItem[]>([]);
  const [stats, setStats] = useState<OperationLogStats>({
    todayOperationCount: 0,
    loginCount: 0,
    sensitiveOperationCount: 0,
    failedOperationCount: 0,
  });
  const [keyword, setKeyword] = useState("");
  const [operationType, setOperationType] = useState<string>();
  const [module, setModule] = useState<string>();
  const [success, setSuccess] = useState<boolean>();
  const [isSensitive, setIsSensitive] = useState<boolean>();
  const [range, setRange] = useState<[Dayjs | null, Dayjs | null] | null>([
    dayjs().subtract(7, "day"),
    dayjs(),
  ]);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [queryKey, setQueryKey] = useState(0);
  const [detail, setDetail] = useState<OperationLogItem | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const loadStats = async () => {
    try {
      setStats(await fetchOperationLogStats());
    } catch {
      // Stats should not block the list.
    }
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchOperationLogs({
        keyword: keyword.trim() || undefined,
        operationType,
        module,
        success,
        isSensitive,
        createdFrom: range?.[0]?.format("YYYY-MM-DD"),
        createdTo: range?.[1]?.format("YYYY-MM-DD"),
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载操作日志失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadStats();
  }, []);

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const openDetail = async (id: number) => {
    setDetailLoading(true);
    try {
      setDetail(await fetchOperationLogDetail(id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载日志详情失败");
    } finally {
      setDetailLoading(false);
    }
  };

  const goTarget = (targetLink?: string) => {
    if (!targetLink) return;
    navigate(targetLink);
  };

  const columns: TableColumnsType<OperationLogItem> = useMemo(
    () => [
      {
        title: "日志ID",
        dataIndex: "id",
        width: 120,
        render: (value: number) => `L${String(value).padStart(8, "0")}`,
      },
      { title: "操作人", dataIndex: "operatorName", width: 130, render: (value: string | undefined) => value || "系统" },
      {
        title: "操作类型",
        dataIndex: "operationType",
        width: 120,
        render: (value: string | undefined) => <OperationTypeTag value={value} />,
      },
      { title: "操作模块", dataIndex: "moduleName", width: 130, render: (value: string | undefined, record) => value || record.module || "-" },
      {
        title: "操作内容",
        dataIndex: "content",
        width: 360,
        render: (_value: string | undefined, record) => renderOperationContent(record, goTarget),
      },
      { title: "IP地址", dataIndex: "ip", width: 140, render: (value: string | undefined) => value || "-" },
      {
        title: "浏览器",
        dataIndex: "browserInfo",
        width: 150,
        render: (value: string | undefined, record) => value || record.browserInfo || "-",
      },
      {
        title: "系统",
        dataIndex: "systemInfo",
        width: 130,
        render: (value: string | undefined, record) => value || record.systemInfo || "-",
      },
      {
        title: "结果",
        dataIndex: "success",
        width: 100,
        render: (value: boolean | undefined) => resultNode(value),
      },
      { title: "操作时间", dataIndex: "createdAt", width: 170, render: (value: string | undefined) => formatDateTime(value) },
      {
        title: "操作",
        key: "actions",
        width: 100,
        render: (_, record) => (
          <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record.id)}>
            详情
          </Button>
        ),
      },
    ],
    []
  );

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="操作日志"
        actions={
          <Button icon={<i className="bi bi-download" />} disabled>
            导出
          </Button>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="今日操作" value={stats.todayOperationCount.toLocaleString()} accent="text-blue-600" />
        <MetricCard label="登录次数" value={stats.loginCount.toLocaleString()} accent="text-emerald-600" />
        <MetricCard label="敏感操作" value={stats.sensitiveOperationCount.toLocaleString()} accent="text-amber-600" />
        <MetricCard label="异常操作" value={stats.failedOperationCount.toLocaleString()} accent="text-rose-600" />
      </div>

      <div className="prototype-filter-card">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3 xl:grid-cols-7">
          <Input value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="操作人/操作内容/对象" allowClear />
          <Select allowClear value={operationType} onChange={setOperationType} options={operationTypeOptions} placeholder="操作类型" />
          <Select allowClear value={module} onChange={setModule} options={moduleOptions} placeholder="操作模块" />
          <Select
            allowClear
            value={success}
            onChange={setSuccess}
            options={[{ label: "成功", value: true }, { label: "失败", value: false }]}
            placeholder="操作结果"
          />
          <Select
            allowClear
            value={isSensitive}
            onChange={setIsSensitive}
            options={[{ label: "敏感操作", value: true }, { label: "普通操作", value: false }]}
            placeholder="敏感类型"
          />
          <DatePicker.RangePicker value={range} onChange={setRange} className="xl:col-span-2" />
        </div>
        <div className="mt-3 flex justify-end gap-2">
          <Button
            onClick={() => {
              setKeyword("");
              setOperationType(undefined);
              setModule(undefined);
              setSuccess(undefined);
              setIsSensitive(undefined);
              setRange([dayjs().subtract(7, "day"), dayjs()]);
              setPage(1);
              setQueryKey((value) => value + 1);
            }}
          >
            重置
          </Button>
          <Button
            type="primary"
            icon={<i className="bi bi-search" />}
            onClick={() => {
              setPage(1);
              setQueryKey((value) => value + 1);
            }}
          >
            查询
          </Button>
        </div>
      </div>

      <DataTable<OperationLogItem>
        rowKey="id"
        loading={loading}
        columns={columns}
        dataSource={items}
        pagination={{ current: page, pageSize, total, showSizeChanger: true }}
        onChange={(pagination) => {
          setPage(pagination.current || 1);
          setPageSize(pagination.pageSize || 20);
        }}
      />

      <Drawer
        width="min(960px, 100vw)"
        title="日志详情"
        open={!!detail || detailLoading}
        loading={detailLoading}
        onClose={() => setDetail(null)}
      >
        {detail ? (
          <Space direction="vertical" size="large" className="w-full">
            <Descriptions
              bordered
              size="small"
              column={{ xs: 1, sm: 1, md: 2 }}
              labelStyle={{ minWidth: 88, whiteSpace: "nowrap" }}
            >
              <Descriptions.Item label="日志ID">L{String(detail.id).padStart(8, "0")}</Descriptions.Item>
              <Descriptions.Item label="操作时间">{formatDateTime(detail.createdAt)}</Descriptions.Item>
              <Descriptions.Item label="操作人">{detail.operatorName || "系统"}</Descriptions.Item>
              <Descriptions.Item label="操作类型">{typeLabel(detail.operationType)}</Descriptions.Item>
              <Descriptions.Item label="操作模块">{detail.moduleName || detail.module || "-"}</Descriptions.Item>
              <Descriptions.Item label="操作结果">{detail.success ? "成功" : "失败"}</Descriptions.Item>
              <Descriptions.Item label="业务对象">
                {detail.targetLink ? (
                  <button type="button" className="prototype-link" onClick={() => goTarget(detail.targetLink)}>
                    {detail.targetDisplay || "-"}
                  </button>
                ) : (
                  detail.targetDisplay || "-"
                )}
              </Descriptions.Item>
              <Descriptions.Item label="请求ID">{detail.requestId}</Descriptions.Item>
              <Descriptions.Item label="请求路径" span={2}>
                {detail.requestMethod} {detail.requestPath}
              </Descriptions.Item>
              <Descriptions.Item label="操作内容" span={2}>{detail.content || "-"}</Descriptions.Item>
              <Descriptions.Item label="结果信息" span={2}>{detail.resultMessage || "-"}</Descriptions.Item>
              <Descriptions.Item label="浏览器" span={2}>{detail.userAgent || "-"}</Descriptions.Item>
              <Descriptions.Item label="系统信息" span={2}>{detail.systemInfo || "-"}</Descriptions.Item>
            </Descriptions>
            <div>
              <div className="mb-2 font-medium text-slate-700">请求参数</div>
              <pre className="max-h-64 overflow-auto rounded bg-slate-950 p-3 text-xs text-slate-100">{jsonPreview(detail.requestParams)}</pre>
            </div>
            <div>
              <div className="mb-2 font-medium text-slate-700">变更摘要</div>
              <pre className="max-h-64 overflow-auto rounded bg-slate-950 p-3 text-xs text-slate-100">{jsonPreview(detail.diffData)}</pre>
            </div>
          </Space>
        ) : null}
      </Drawer>
    </div>
  );
}

export default OperationLogPage;
