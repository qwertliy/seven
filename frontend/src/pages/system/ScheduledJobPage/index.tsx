import { useEffect, useMemo, useState } from "react";
import {
  Button,
  Descriptions,
  Drawer,
  Form,
  Input,
  InputNumber,
  Popconfirm,
  Space,
  Switch,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import { Pause, Play, Plus, RefreshCcw, Search } from "lucide-react";
import DataTable from "@/components/DataTable";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import {
  createScheduledJob,
  disableScheduledJob,
  enableScheduledJob,
  fetchScheduledJobDetail,
  fetchScheduledJobRunLogs,
  fetchScheduledJobRuns,
  fetchScheduledJobs,
  runScheduledJob,
  updateScheduledJob,
  type ScheduledJobItem,
  type ScheduledJobRunItem,
  type ScheduledJobRunLogItem,
  type ScheduledJobPayload,
} from "@/api/scheduledJobs";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

type JobFormValues = {
  jobCode: string;
  jobName: string;
  category: string;
  handlerKey: string;
  intervalMinutes: number;
  lookbackMinutes: number;
  enabled: boolean;
  maxConcurrency: number;
  batchSize: number;
  retryCount: number;
  timeoutSeconds: number;
  settings?: string;
  remark?: string;
};

const categoryOptions = [
  { label: "AI手机", value: "AI_PHONE" },
  { label: "教务管理", value: "EDUCATION" },
  { label: "财务管理", value: "PAYMENT" },
  { label: "系统管理", value: "SYSTEM" },
];

const handlerOptions = [
  { label: "AI消息同步", value: "ai_phone_message_sync" },
  { label: "AI手机员工同步", value: "ai_phone_employee_sync" },
  { label: "鉴定站同步", value: "fire_operator_station_sync" },
  { label: "开票补偿", value: "baiwang_invoice_compensation" },
];

function runStatusNode(value?: string) {
  if (value === "RUNNING") return <StatusTag variant="info" label="运行中" />;
  return <StatusTag variant="success" label="空闲" />;
}

function lastRunStatusNode(value?: string | null) {
  if (value === "SUCCESS") return <StatusTag variant="success" label="成功" />;
  if (value === "PARTIAL_SUCCESS") return <StatusTag variant="warning" label="部分成功" />;
  if (value === "SKIPPED") return <StatusTag variant="info" label="无数据" />;
  if (value === "FAILED") return <StatusTag variant="danger" label="失败" />;
  return <StatusTag variant="warning" label="未执行" />;
}

function triggerTypeLabel(value?: string | null) {
  const labels: Record<string, string> = {
    MANUAL: "手动",
    AUTO: "自动",
  };
  return labels[String(value || "").toUpperCase()] || value || "-";
}

function runStatusLabel(value?: string | null) {
  const labels: Record<string, string> = {
    RUNNING: "运行中",
    SUCCESS: "成功",
    FAILED: "失败",
    CANCELED: "已取消",
    IDLE: "空闲",
  };
  return labels[String(value || "").toUpperCase()] || value || "-";
}

function jsonPreview(value: unknown) {
  if (value === undefined || value === null || value === "") return "-";
  return JSON.stringify(value, null, 2);
}

function parseSettings(text?: string) {
  if (!text?.trim()) return {};
  try {
    return JSON.parse(text);
  } catch {
    throw new Error("扩展配置不是合法 JSON");
  }
}

function toFormValues(job?: ScheduledJobItem): Partial<JobFormValues> {
  if (!job) {
    return {
      category: "EDUCATION",
      handlerKey: "fire_operator_station_sync",
      intervalMinutes: 1440,
      lookbackMinutes: 43200,
      enabled: false,
      maxConcurrency: 1,
      batchSize: 20,
      retryCount: 3,
      timeoutSeconds: 120,
      settings: JSON.stringify(
        {
          defaultStationPassword: "Gg123456*",
          workerIntervalSeconds: 5,
          saveFullSnapshot: true,
        },
        null,
        2
      ),
    };
  }
  return {
    jobCode: job.jobCode,
    jobName: job.jobName,
    category: job.category,
    handlerKey: job.handlerKey,
    intervalMinutes: job.intervalMinutes,
    lookbackMinutes: job.lookbackMinutes,
    enabled: job.enabled,
    maxConcurrency: job.maxConcurrency,
    batchSize: job.batchSize,
    retryCount: job.retryCount,
    timeoutSeconds: job.timeoutSeconds,
    settings: JSON.stringify(job.settings || {}, null, 2),
    remark: job.remark || undefined,
  };
}

function ScheduledJobPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [form] = Form.useForm<JobFormValues>();
  const [items, setItems] = useState<ScheduledJobItem[]>([]);
  const [keyword, setKeyword] = useState("");
  const [category, setCategory] = useState<string>();
  const [loading, setLoading] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editingJob, setEditingJob] = useState<ScheduledJobItem | null>(null);
  const [detail, setDetail] = useState<ScheduledJobItem | null>(null);
  const [runs, setRuns] = useState<ScheduledJobRunItem[]>([]);
  const [runLogs, setRunLogs] = useState<ScheduledJobRunLogItem[]>([]);
  const [detailOpen, setDetailOpen] = useState(false);
  const [runLogOpen, setRunLogOpen] = useState(false);
  const [selectedRun, setSelectedRun] = useState<ScheduledJobRunItem | null>(null);
  const [saving, setSaving] = useState(false);
  const [runningJobIds, setRunningJobIds] = useState<Set<number>>(() => new Set());

  async function loadData() {
    setLoading(true);
    try {
      const response = await fetchScheduledJobs({ keyword: keyword.trim() || undefined, category });
      setItems(response.items);
      setRunningJobIds(new Set(response.items.filter((item) => item.runningStatus === "RUNNING").map((item) => item.id)));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载定时任务失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  async function openEdit(job?: ScheduledJobItem) {
    const nextJob = job ? await fetchScheduledJobDetail(job.id) : undefined;
    setEditingJob(nextJob || null);
    form.setFieldsValue(toFormValues(nextJob));
    setDrawerOpen(true);
  }

  async function openDetail(job: ScheduledJobItem) {
    try {
      const [nextDetail, nextRuns] = await Promise.all([
        fetchScheduledJobDetail(job.id),
        fetchScheduledJobRuns(job.id, { page: 1, pageSize: 10 }),
      ]);
      setDetail(nextDetail);
      setRuns(nextRuns.items);
      setDetailOpen(true);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载任务详情失败");
    }
  }

  async function openRunLogs(run: ScheduledJobRunItem) {
    try {
      const response = await fetchScheduledJobRunLogs(run.id);
      setSelectedRun(run);
      setRunLogs(response.items);
      setRunLogOpen(true);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载运行日志失败");
    }
  }

  async function submit() {
    setSaving(true);
    try {
      const values = await form.validateFields();
      const settings = parseSettings(values.settings);
      const payload: ScheduledJobPayload = {
        jobName: values.jobName,
        category: values.category,
        handlerKey: values.handlerKey,
        scheduleType: "INTERVAL",
        intervalMinutes: values.intervalMinutes,
        lookbackMinutes: values.lookbackMinutes,
        enabled: values.enabled,
        maxConcurrency: values.maxConcurrency,
        batchSize: values.batchSize,
        retryCount: values.retryCount,
        timeoutSeconds: values.timeoutSeconds,
        settings,
        remark: values.remark || null,
      };
      if (editingJob) {
        await updateScheduledJob(editingJob.id, payload);
        messageApi.success("定时任务已更新");
      } else {
        await createScheduledJob({ ...payload, jobCode: values.jobCode });
        messageApi.success("定时任务已创建");
      }
      setDrawerOpen(false);
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存定时任务失败");
    } finally {
      setSaving(false);
    }
  }

  async function toggleJob(job: ScheduledJobItem) {
    try {
      if (job.enabled) {
        await disableScheduledJob(job.id);
        messageApi.success("定时任务已停用");
      } else {
        await enableScheduledJob(job.id);
        messageApi.success("定时任务已启用");
      }
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "更新任务状态失败");
    }
  }

  async function runJob(job: ScheduledJobItem) {
    if (job.runningStatus === "RUNNING" || runningJobIds.has(job.id)) {
      messageApi.warning("定时任务正在执行中，请勿重复执行");
      return;
    }
    setRunningJobIds((prev) => new Set(prev).add(job.id));
    setItems((prev) => prev.map((item) => (item.id === job.id ? { ...item, runningStatus: "RUNNING" } : item)));
    try {
      await runScheduledJob(job.id);
      messageApi.success("定时任务已执行");
      await loadData();
    } catch (error) {
      setRunningJobIds((prev) => {
        const next = new Set(prev);
        next.delete(job.id);
        return next;
      });
      await loadData();
      messageApi.error(error instanceof Error ? error.message : "执行定时任务失败");
    }
  }

  const columns: TableColumnsType<ScheduledJobItem> = useMemo(
    () => [
      { title: "任务编码", dataIndex: "jobCode", width: 230 },
      { title: "任务名称", dataIndex: "jobName", width: 220 },
      { title: "分类", dataIndex: "categoryName", width: 120, render: (_value, record) => record.categoryName || record.category },
      { title: "处理器", dataIndex: "handlerLabel", width: 150, render: (_value, record) => record.handlerLabel || record.handlerKey },
      { title: "间隔", dataIndex: "intervalMinutes", width: 100, render: (value: number) => `${value}分钟` },
      { title: "启用", dataIndex: "enabled", width: 90, render: (value: boolean) => (value ? <Tag color="green">启用</Tag> : <Tag>停用</Tag>) },
      { title: "运行状态", dataIndex: "runningStatus", width: 110, render: (value: string) => runStatusNode(value) },
      { title: "最近结果", dataIndex: "lastRunStatus", width: 110, render: (value?: string | null) => lastRunStatusNode(value) },
      { title: "最近执行", dataIndex: "lastRunAt", width: 170, render: (value?: string | null) => formatDateTime(value || undefined) },
      { title: "下次执行", dataIndex: "nextRunAt", width: 170, render: (value?: string | null) => formatDateTime(value || undefined) },
      {
        title: "操作",
        key: "actions",
        width: 260,
        render: (_, record) => {
          const isRunning = record.runningStatus === "RUNNING" || runningJobIds.has(record.id);
          return (
          <Space className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record)}>
              详情
            </Button>
            <PermissionControl permission="system:scheduled-job:update">
              <Button size="small" color="default" variant="filled" onClick={() => void openEdit(record)}>
                编辑
              </Button>
            </PermissionControl>
            <PermissionControl permission="system:scheduled-job:update">
              <Popconfirm title={`确认${record.enabled ? "停用" : "启用"}该任务？`} onConfirm={() => void toggleJob(record)}>
                <Button size="small" color="default" variant="filled" icon={record.enabled ? <Pause size={14} /> : <Play size={14} />}>
                  {record.enabled ? "停用" : "启用"}
                </Button>
              </Popconfirm>
            </PermissionControl>
            <PermissionControl permission="system:scheduled-job:run">
              <Popconfirm title="确认立即执行该任务？" onConfirm={() => void runJob(record)}>
                <Button size="small" color="default" variant="filled" icon={<RefreshCcw size={14} />} disabled={isRunning}>
                  {isRunning ? "执行中" : "执行"}
                </Button>
              </Popconfirm>
            </PermissionControl>
          </Space>
          );
        },
      },
    ],
    [items, runningJobIds]
  );

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="定时任务管理"
        actions={
          <Space>
            <Button icon={<RefreshCcw size={16} />} onClick={() => void loadData()}>
              刷新
            </Button>
            <PermissionControl permission="system:scheduled-job:create">
              <Button type="primary" icon={<Plus size={16} />} onClick={() => void openEdit()}>
                新增任务
              </Button>
            </PermissionControl>
          </Space>
        }
      />
      <div className="text-slate-400 text-xs -mt-2.5 mb-4">
        统一管理系统自动任务、鉴定站同步与 AI 消息同步
      </div>

      <div className="prototype-filter-bar">
        <Input
          allowClear
          className="max-w-[280px]"
          placeholder="搜索任务名称/编码"
          prefix={<Search size={16} />}
          value={keyword}
          onChange={(event) => setKeyword(event.target.value)}
          onPressEnter={() => void loadData()}
        />
        <Select
          allowClear
          className="min-w-[180px]"
          placeholder="任务分类"
          options={categoryOptions}
          value={category}
          onChange={(value) => setCategory(value)}
        />
        <Button type="primary" onClick={() => void loadData()}>
          查询
        </Button>
      </div>

      <DataTable<ScheduledJobItem>
        rowKey="id"
        loading={loading}
        columns={columns}
        dataSource={items}
        pagination={false}
      />

      <Drawer
        title={editingJob ? "编辑定时任务" : "新增定时任务"}
        width={620}
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        extra={
          <Space>
            <Button onClick={() => setDrawerOpen(false)}>取消</Button>
            <PermissionControl permission={editingJob ? "system:scheduled-job:update" : "system:scheduled-job:create"}>
              <Button type="primary" loading={saving} onClick={() => void submit()}>
                保存
              </Button>
            </PermissionControl>
          </Space>
        }
      >
        <Form form={form} layout="vertical">
          <Form.Item name="jobCode" label="任务编码" rules={[{ required: true, message: "请输入任务编码" }]}>
            <Input disabled={Boolean(editingJob)} maxLength={64} />
          </Form.Item>
          <Form.Item name="jobName" label="任务名称" rules={[{ required: true, message: "请输入任务名称" }]}>
            <Input maxLength={128} />
          </Form.Item>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <Form.Item name="category" label="任务分类" rules={[{ required: true, message: "请选择任务分类" }]}>
              <Select options={categoryOptions} showSearch />
            </Form.Item>
            <Form.Item name="handlerKey" label="处理器" rules={[{ required: true, message: "请选择处理器" }]}>
              <Select options={handlerOptions} showSearch />
            </Form.Item>
            <Form.Item name="intervalMinutes" label="执行间隔分钟" rules={[{ required: true, message: "请输入执行间隔" }]}>
              <InputNumber className="w-full" min={1} max={1440} />
            </Form.Item>
            <Form.Item name="lookbackMinutes" label="回看分钟" rules={[{ required: true, message: "请输入回看分钟" }]}>
              <InputNumber className="w-full" min={1} max={10080} />
            </Form.Item>
            <Form.Item name="maxConcurrency" label="最大并发" rules={[{ required: true, message: "请输入最大并发" }]}>
              <InputNumber className="w-full" min={1} max={20} />
            </Form.Item>
            <Form.Item name="batchSize" label="批量数量" rules={[{ required: true, message: "请输入批量数量" }]}>
              <InputNumber className="w-full" min={1} max={500} />
            </Form.Item>
            <Form.Item name="retryCount" label="重试次数" rules={[{ required: true, message: "请输入重试次数" }]}>
              <InputNumber className="w-full" min={0} max={20} />
            </Form.Item>
            <Form.Item name="timeoutSeconds" label="超时时间秒" rules={[{ required: true, message: "请输入超时时间" }]}>
              <InputNumber className="w-full" min={1} />
            </Form.Item>
          </div>
          <Form.Item name="enabled" label="启用状态" valuePropName="checked">
            <Switch checkedChildren="启用" unCheckedChildren="停用" />
          </Form.Item>
          <Form.Item name="settings" label="扩展配置 JSON">
            <Input.TextArea rows={10} />
          </Form.Item>
          <Form.Item name="remark" label="备注">
            <Input.TextArea rows={3} maxLength={500} />
          </Form.Item>
        </Form>
      </Drawer>

      <Drawer title="定时任务详情" width={720} open={detailOpen} onClose={() => setDetailOpen(false)}>
        {detail ? (
          <Space direction="vertical" size={16} className="w-full">
            <Descriptions bordered column={2} size="small">
              <Descriptions.Item label="任务名称">{detail.jobName}</Descriptions.Item>
              <Descriptions.Item label="任务编码">{detail.jobCode}</Descriptions.Item>
              <Descriptions.Item label="分类">{detail.categoryName || detail.category}</Descriptions.Item>
              <Descriptions.Item label="处理器">{detail.handlerLabel || detail.handlerKey}</Descriptions.Item>
              <Descriptions.Item label="启用状态">{detail.enabled ? "启用" : "停用"}</Descriptions.Item>
              <Descriptions.Item label="运行状态">{runStatusLabel(detail.runningStatus)}</Descriptions.Item>
              <Descriptions.Item label="最近执行">{formatDateTime(detail.lastRunAt || undefined)}</Descriptions.Item>
              <Descriptions.Item label="下次执行">{formatDateTime(detail.nextRunAt || undefined)}</Descriptions.Item>
              <Descriptions.Item label="最近错误" span={2}>{detail.lastError || "-"}</Descriptions.Item>
            </Descriptions>
            <div>
              <div className="mb-2 text-sm font-medium text-slate-700">最近执行摘要</div>
              <pre className="max-h-[260px] overflow-auto rounded-md bg-slate-950 p-3 text-xs text-slate-100">
                {jsonPreview(detail.lastRunSummary)}
              </pre>
            </div>
            <div>
              <div className="mb-2 text-sm font-medium text-slate-700">最近运行记录</div>
              <DataTable<ScheduledJobRunItem>
                rowKey="id"
                size="small"
                pagination={false}
                dataSource={runs}
                columns={[
                  { title: "触发方式", dataIndex: "triggerType", width: 100, render: (value: string) => triggerTypeLabel(value) },
                  { title: "状态", dataIndex: "status", width: 90, render: (value: string) => runStatusLabel(value) },
                  { title: "开始时间", dataIndex: "startedAt", width: 170, render: (value?: string | null) => formatDateTime(value || undefined) },
                  { title: "结束时间", dataIndex: "finishedAt", width: 170, render: (value?: string | null) => formatDateTime(value || undefined) },
                  { title: "耗时", dataIndex: "durationMs", width: 90, render: (value?: number) => (value !== undefined && value !== null ? `${value}ms` : "-") },
                  { title: "扫描", dataIndex: "scannedCount", width: 80, render: (value?: number) => value ?? 0 },
                  { title: "成功", dataIndex: "successCount", width: 80, render: (value?: number) => value ?? 0 },
                  { title: "失败", dataIndex: "failedCount", width: 80, render: (value?: number) => value ?? 0 },
                  {
                    title: "操作",
                    width: 90,
                    fixed: "right",
                    render: (_value, record) => (
                      <PermissionControl permission="system:scheduled-job:log">
                        <Button size="small" color="default" variant="filled" onClick={() => void openRunLogs(record)}>
                          日志
                        </Button>
                      </PermissionControl>
                    ),
                  },
                ]}
              />
            </div>
          </Space>
        ) : null}
      </Drawer>

      <Drawer title="运行日志" width={720} open={runLogOpen} onClose={() => setRunLogOpen(false)}>
        <Space direction="vertical" size={16} className="w-full">
          <Descriptions bordered column={2} size="small">
            <Descriptions.Item label="任务名称">{selectedRun?.jobName || "-"}</Descriptions.Item>
            <Descriptions.Item label="触发方式">{triggerTypeLabel(selectedRun?.triggerType)}</Descriptions.Item>
            <Descriptions.Item label="状态">{runStatusLabel(selectedRun?.status)}</Descriptions.Item>
            <Descriptions.Item label="开始时间">{formatDateTime(selectedRun?.startedAt || undefined)}</Descriptions.Item>
          </Descriptions>
          <DataTable<ScheduledJobRunLogItem>
            rowKey="id"
            size="small"
            pagination={false}
            dataSource={runLogs}
            columns={[
              { title: "阶段", dataIndex: "stage", width: 150, render: (value: string) => value || "-" },
              { title: "级别", dataIndex: "level", width: 90, render: (value: string) => value || "-" },
              { title: "消息", dataIndex: "message", width: 240, render: (value: string) => value || "-" },
              {
                title: "详情",
                dataIndex: "detail",
                width: 320,
                render: (value?: ScheduledJobRunLogItem["detail"]) => (
                  <pre className="max-h-40 overflow-auto whitespace-pre-wrap break-all text-xs text-slate-700">
                    {jsonPreview(value)}
                  </pre>
                ),
              },
              { title: "时间", dataIndex: "createdAt", width: 170, render: (value?: string) => formatDateTime(value) },
            ]}
          />
        </Space>
      </Drawer>
    </div>
  );
}

export default ScheduledJobPage;
