import { useEffect, useMemo, useState } from "react";
import dayjs, { type Dayjs } from "dayjs";
import {
  Button,
  DatePicker,
  Descriptions,
  Drawer,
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
} from "antd";
import { Plus, RefreshCcw, Search } from "lucide-react";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import { formatDateTime } from "@/utils/date";
import {
  createAiPhoneSyncJob,
  fetchAiPhoneCallRecordDetail,
  fetchAiPhoneCallRecords,
  fetchAiPhoneSmsRecords,
  fetchAiPhoneSyncJobDetail,
  fetchAiPhoneSyncJobRunLogs,
  fetchAiPhoneSyncJobRuns,
  fetchAiPhoneSyncJobs,
  fetchAiPhoneVisitRecords,
  fetchAiPhoneWechatCallRecords,
  runAiPhoneSyncJob,
  updateAiPhoneSyncJob,
  type AiPhoneCallRecordItem,
  type AiPhoneSmsRecordItem,
  type AiPhoneSyncJobItem,
  type AiPhoneSyncRunItem,
  type AiPhoneSyncRunLogItem,
  type AiPhoneVisitRecordItem,
  type AiPhoneWechatCallRecordItem,
} from "@/api/aiPhone";
import "@/styles/common.css";

type Mode = "calls" | "sms" | "wechat-calls" | "visits" | "sync-jobs";

type JobFormValues = {
  jobCode: string;
  jobName: string;
  syncType: string;
  handlerKey?: string;
  intervalMinutes: number;
  lookbackMinutes: number;
  enabled: boolean;
  settings?: string;
};

const { RangePicker } = DatePicker;

function displayText(value?: string | number | null) {
  return value === undefined || value === null || value === "" ? "-" : String(value);
}

function AiMessageManagementPage({ mode }: { mode: Mode }) {
  const [messageApi, contextHolder] = message.useMessage();
  const [keyword, setKeyword] = useState("");
  const [range, setRange] = useState<[Dayjs, Dayjs] | null>([dayjs().subtract(7, "day"), dayjs()]);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [items, setItems] = useState<Array<
    | AiPhoneCallRecordItem
    | AiPhoneSmsRecordItem
    | AiPhoneWechatCallRecordItem
    | AiPhoneVisitRecordItem
    | AiPhoneSyncJobItem
  >>([]);
  const [loading, setLoading] = useState(false);
  const [callDetail, setCallDetail] = useState<AiPhoneCallRecordItem | null>(null);
  const [jobDrawerOpen, setJobDrawerOpen] = useState(false);
  const [jobDetailDrawerOpen, setJobDetailDrawerOpen] = useState(false);
  const [editingJob, setEditingJob] = useState<AiPhoneSyncJobItem | null>(null);
  const [selectedJob, setSelectedJob] = useState<AiPhoneSyncJobItem | null>(null);
  const [runHistory, setRunHistory] = useState<AiPhoneSyncRunItem[]>([]);
  const [runHistoryLoading, setRunHistoryLoading] = useState(false);
  const [runHistoryPage, setRunHistoryPage] = useState(1);
  const [runHistoryPageSize, setRunHistoryPageSize] = useState(10);
  const [runHistoryTotal, setRunHistoryTotal] = useState(0);
  const [runLogs, setRunLogs] = useState<AiPhoneSyncRunLogItem[]>([]);
  const [runLogDrawerOpen, setRunLogDrawerOpen] = useState(false);
  const [selectedRun, setSelectedRun] = useState<AiPhoneSyncRunItem | null>(null);
  const [form] = Form.useForm<JobFormValues>();

  const titleMap: Record<Mode, string> = {
    calls: "手机通话记录",
    sms: "手机短信记录",
    "wechat-calls": "微信语音记录",
    visits: "面谈拜访记录",
    "sync-jobs": "定时任务管理",
  };

  const syncTypeOptions = [
    { label: "全量同步", value: "ALL" },
    { label: "组织架构同步", value: "DEPARTMENT" },
    { label: "手机通话记录", value: "CALL" },
    { label: "手机短信记录", value: "SMS" },
    { label: "微信语音记录", value: "WECHAT_CALL" },
    { label: "面谈拜访记录", value: "VISIT" },
  ];

  function parseSettings(raw?: string) {
    if (!raw) return {};
    const text = raw.trim();
    if (!text) return {};
    return JSON.parse(text) as Record<string, unknown>;
  }

  async function loadData() {
    setLoading(true);
    try {
      const params = {
        keyword: keyword.trim() || undefined,
        startTime: range?.[0]?.format("YYYY-MM-DD HH:mm:ss"),
        endTime: range?.[1]?.format("YYYY-MM-DD HH:mm:ss"),
        page,
        pageSize,
      };
      if (mode === "calls") {
        const response = await fetchAiPhoneCallRecords(params);
        setItems(response.items);
        setTotal(response.total);
        return;
      }
      if (mode === "sms") {
        const response = await fetchAiPhoneSmsRecords(params);
        setItems(response.items);
        setTotal(response.total);
        return;
      }
      if (mode === "wechat-calls") {
        const response = await fetchAiPhoneWechatCallRecords(params);
        setItems(response.items);
        setTotal(response.total);
        return;
      }
      if (mode === "visits") {
        const response = await fetchAiPhoneVisitRecords(params);
        setItems(response.items);
        setTotal(response.total);
        return;
      }
      const response = await fetchAiPhoneSyncJobs();
      setItems(response);
      setTotal(response.length);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载失败");
      setItems([]);
      setTotal(0);
    } finally {
      setLoading(false);
    }
  }

  async function loadRunHistory(jobId: number, nextPage = runHistoryPage, nextPageSize = runHistoryPageSize) {
    setRunHistoryLoading(true);
    try {
      const response = await fetchAiPhoneSyncJobRuns(jobId, { page: nextPage, pageSize: nextPageSize });
      setRunHistory(response.items);
      setRunHistoryTotal(response.total);
      setRunHistoryPage(response.page);
      setRunHistoryPageSize(response.pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载执行记录失败");
      setRunHistory([]);
      setRunHistoryTotal(0);
    } finally {
      setRunHistoryLoading(false);
    }
  }

  async function openJobDetailDrawer(job: AiPhoneSyncJobItem) {
    if (!job.id) return;
    setJobDetailDrawerOpen(true);
    setSelectedJob(null);
    setRunHistory([]);
    setRunHistoryTotal(0);
    const detail = await fetchAiPhoneSyncJobDetail(job.id);
    setSelectedJob(detail);
    await loadRunHistory(job.id, 1, runHistoryPageSize);
  }

  async function openJobDrawer(job?: AiPhoneSyncJobItem) {
    if (job?.id) {
      const detail = await fetchAiPhoneSyncJobDetail(job.id);
      setEditingJob(detail);
      form.setFieldsValue({
        jobCode: detail.jobCode || "",
        jobName: detail.jobName || "",
        syncType: detail.syncType || "ALL",
        handlerKey: detail.handlerKey || "ai_phone_message_sync",
        intervalMinutes: detail.intervalMinutes || 30,
        lookbackMinutes: detail.lookbackMinutes || 35,
        enabled: detail.enabled ?? true,
        settings: detail.settings ? JSON.stringify(detail.settings, null, 2) : "",
      });
    } else {
      setEditingJob(null);
      form.resetFields();
      form.setFieldsValue({
        jobCode: "",
        jobName: "",
        syncType: "ALL",
        handlerKey: "ai_phone_message_sync",
        intervalMinutes: 30,
        lookbackMinutes: 35,
        enabled: true,
        settings: "",
      });
    }
    setJobDrawerOpen(true);
  }

  async function saveJob() {
    const values = await form.validateFields();
    const payload = {
      ...values,
      settings: parseSettings(values.settings),
    };
    if (editingJob?.id) {
      await updateAiPhoneSyncJob(editingJob.id, payload);
      messageApi.success("已更新任务");
    } else {
      await createAiPhoneSyncJob(payload);
      messageApi.success("已新增任务");
    }
    setJobDrawerOpen(false);
    await loadData();
  }

  async function toggleJobEnabled(job: AiPhoneSyncJobItem) {
    if (!job.id) return;
    await updateAiPhoneSyncJob(job.id, { enabled: !job.enabled });
    messageApi.success(job.enabled ? "已停用任务" : "已启用任务");
    await loadData();
  }

  useEffect(() => {
    void loadData();
  }, [mode, page, pageSize]);

  const columns = useMemo(() => {
    if (mode === "calls") {
      return [
        { title: "员工姓名", dataIndex: "employeeName", width: 140, render: displayText },
        { title: "所属部门", dataIndex: "departmentName", width: 140, render: displayText },
        { title: "客户姓名", dataIndex: "customerName", width: 140, render: displayText },
        { title: "我方号码", dataIndex: "selfNumber", width: 140, render: displayText },
        { title: "对方号码", dataIndex: "peerNumber", width: 140, render: displayText },
        { title: "通话类型", dataIndex: "callType", width: 120, render: displayText },
        { title: "通话时长", dataIndex: "durationSeconds", width: 110, render: (value: number) => (value ? `${value}秒` : "-") },
        { title: "通话时间", dataIndex: "startedAt", width: 170, render: (value?: string) => formatDateTime(value) },
        { title: "录音地址", dataIndex: "recordingUrl", width: 220, render: displayText },
        {
          title: "操作",
          key: "actions",
          width: 100,
          render: (_: unknown, record: AiPhoneCallRecordItem) => (
            <Button
              size="small"
              onClick={async () => {
                if (!record.id) return;
                setLoading(true);
                try {
                  setCallDetail(await fetchAiPhoneCallRecordDetail(record.id));
                } finally {
                  setLoading(false);
                }
              }}
            >
              详情
            </Button>
          ),
        },
      ];
    }
    if (mode === "sms") {
      return [
        { title: "员工姓名", dataIndex: "employeeName", width: 140, render: displayText },
        { title: "所属部门", dataIndex: "departmentName", width: 140, render: displayText },
        { title: "发送号码", dataIndex: "senderNumber", width: 140, render: displayText },
        { title: "接收号码", dataIndex: "receiverNumber", width: 140, render: displayText },
        { title: "短信内容", dataIndex: "content", width: 320, render: displayText },
        { title: "收发方向", dataIndex: "direction", width: 120, render: displayText },
        { title: "发送时间", dataIndex: "sentAt", width: 170, render: (value?: string) => formatDateTime(value) },
      ];
    }
    if (mode === "wechat-calls") {
      return [
        { title: "员工姓名", dataIndex: "employeeName", width: 140, render: displayText },
        { title: "所属部门", dataIndex: "departmentName", width: 140, render: displayText },
        { title: "微信昵称", dataIndex: "wechatNickname", width: 160, render: displayText },
        { title: "通话时长", dataIndex: "durationSeconds", width: 110, render: (value: number) => (value ? `${value}秒` : "-") },
        { title: "拨打/接听时间", dataIndex: "startedAt", width: 170, render: (value?: string) => formatDateTime(value) },
        { title: "录音地址", dataIndex: "recordingUrl", width: 220, render: displayText },
      ];
    }
    if (mode === "visits") {
      return [
        { title: "员工姓名", dataIndex: "employeeName", width: 140, render: displayText },
        { title: "所属部门", dataIndex: "departmentName", width: 140, render: displayText },
        { title: "打卡状态", dataIndex: "checkinStatus", width: 120, render: displayText },
        { title: "绑定状态", dataIndex: "bindStatus", width: 120, render: displayText },
        { title: "客户姓名", dataIndex: "customerName", width: 140, render: displayText },
        { title: "客户手机", dataIndex: "customerPhone", width: 140, render: displayText },
        { title: "开始时间", dataIndex: "startedAt", width: 170, render: (value?: string) => formatDateTime(value) },
        { title: "开始地点", dataIndex: "startLocation", width: 220, render: displayText },
        { title: "结束时间", dataIndex: "endedAt", width: 170, render: (value?: string) => formatDateTime(value) },
        { title: "结束地点", dataIndex: "endLocation", width: 220, render: displayText },
      ];
    }
    return [
      { title: "任务编码", dataIndex: "jobCode", width: 180, render: displayText },
      { title: "任务名称", dataIndex: "jobName", width: 180, render: displayText },
      { title: "同步类型", dataIndex: "syncTypeLabel", width: 140, render: displayText },
      { title: "处理器", dataIndex: "handlerLabel", width: 140, render: displayText },
      { title: "间隔(分)", dataIndex: "intervalMinutes", width: 100, render: displayText },
      { title: "回看(分)", dataIndex: "lookbackMinutes", width: 100, render: displayText },
      {
        title: "启用",
        dataIndex: "enabled",
        width: 80,
        render: (value: boolean) => (value ? <Tag color="green">启用</Tag> : <Tag>停用</Tag>),
      },
      { title: "最近执行", dataIndex: "lastRunAt", width: 170, render: (value?: string) => formatDateTime(value) },
      { title: "下次执行", dataIndex: "nextRunAt", width: 170, render: (value?: string) => formatDateTime(value) },
      { title: "最近成功", dataIndex: "lastSuccessAt", width: 170, render: (value?: string) => formatDateTime(value) },
      { title: "最近错误", dataIndex: "lastError", width: 220, render: displayText },
      {
        title: "操作",
        key: "actions",
        width: 320,
        render: (_: unknown, record: AiPhoneSyncJobItem) => (
          <Space className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => void openJobDetailDrawer(record)}>
              详情
            </Button>
            <Button size="small" onClick={() => void openJobDrawer(record)}>
              编辑
            </Button>
            <Popconfirm
              title={record.enabled ? "确认停用该任务？" : "确认启用该任务？"}
              description={record.enabled ? "停用后定时调度不会自动执行该任务。" : "启用后任务会按配置参与定时调度。"}
              okText="确认"
              cancelText="取消"
              onConfirm={() => void toggleJobEnabled(record)}
            >
              <Button size="small" color={record.enabled ? "danger" : "default"} variant="filled">
                {record.enabled ? "停用" : "启用"}
              </Button>
            </Popconfirm>
            <Button
              size="small"
              icon={<RefreshCcw size={14} />}
              onClick={async () => {
                if (!record.id) return;
                await runAiPhoneSyncJob(record.id);
                messageApi.success("已执行");
                await loadData();
              }}
            >
              执行
            </Button>
          </Space>
        ),
      },
    ];
  }, [mode, loadData, openJobDrawer, openJobDetailDrawer, runAiPhoneSyncJob, toggleJobEnabled, messageApi]);

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title={titleMap[mode]} />
      <Space className="mb-3" wrap>
        {mode !== "sync-jobs" ? (
          <>
            <Input
              allowClear
              placeholder="关键词"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              style={{ width: 240 }}
            />
            <RangePicker
              value={range}
              onChange={(value) => setRange((value as [Dayjs, Dayjs] | null) ?? null)}
            />
          </>
        ) : null}
        <Button icon={<Search size={16} />} onClick={() => void loadData()}>
          查询
        </Button>
        {mode === "sync-jobs" ? (
          <Button type="primary" icon={<Plus size={16} />} onClick={() => void openJobDrawer()}>
            新增任务
          </Button>
        ) : null}
      </Space>
      <DataTable
        rowKey={(record: any) => String(record.id ?? record.externalId ?? record.jobCode ?? "")}
        columns={columns as never}
        dataSource={items as never}
        loading={loading}
        pagination={
          mode === "sync-jobs"
            ? false
            : {
                current: page,
                pageSize,
                total,
                showSizeChanger: true,
                onChange: (nextPage, nextPageSize) => {
                  setPage(nextPage);
                  setPageSize(nextPageSize);
                },
              }
        }
      />
      <Modal
        open={Boolean(callDetail)}
        onCancel={() => setCallDetail(null)}
        footer={<Button onClick={() => setCallDetail(null)}>关闭</Button>}
        width={900}
        title="通话详情"
      >
        <div className="space-y-3">
          <div>通话文本：{callDetail?.detail?.transcriptText || "-"}</div>
          <div>AI洞察：{callDetail?.detail?.aiInsight || "-"}</div>
        </div>
      </Modal>
      <Drawer
        open={jobDrawerOpen}
        onClose={() => setJobDrawerOpen(false)}
        width={820}
        title={editingJob?.id ? "编辑任务" : "新增任务"}
        extra={<Button type="primary" onClick={() => void saveJob()}>保存</Button>}
      >
        <Form form={form} layout="vertical">
          <div className="grid grid-cols-2 gap-4">
            <Form.Item
              name="jobCode"
              label="任务编码"
              rules={[{ required: true, message: "请输入任务编码" }, { max: 64, message: "不能超过64个字符" }]}
            >
              <Input />
            </Form.Item>
            <Form.Item
              name="jobName"
              label="任务名称"
              rules={[{ required: true, message: "请输入任务名称" }, { max: 128, message: "不能超过128个字符" }]}
            >
              <Input />
            </Form.Item>
            <Form.Item name="syncType" label="同步类型" rules={[{ required: true, message: "请选择同步类型" }]}>
              <Select options={syncTypeOptions} />
            </Form.Item>
            <Form.Item name="handlerKey" label="处理器">
              <Input />
            </Form.Item>
            <Form.Item
              name="intervalMinutes"
              label="执行间隔(分钟)"
              rules={[{ required: true, message: "请输入执行间隔" }]}
            >
              <InputNumber min={1} max={1440} className="w-full" />
            </Form.Item>
            <Form.Item
              name="lookbackMinutes"
              label="回看窗口(分钟)"
              rules={[{ required: true, message: "请输入回看窗口" }]}
            >
              <InputNumber min={1} max={1440} className="w-full" />
            </Form.Item>
            <Form.Item name="enabled" label="是否启用" valuePropName="checked">
              <Switch />
            </Form.Item>
          </div>
          <Form.Item name="settings" label="扩展配置(JSON)">
            <Input.TextArea
              rows={8}
              placeholder='{"pageSize":100}'
            />
          </Form.Item>
        </Form>
      </Drawer>
      <Drawer
        open={jobDetailDrawerOpen}
        onClose={() => setJobDetailDrawerOpen(false)}
        width={980}
        title="定时任务详情"
      >
        <Descriptions bordered size="small" column={2} className="mb-4">
          <Descriptions.Item label="任务编码">{displayText(selectedJob?.jobCode)}</Descriptions.Item>
          <Descriptions.Item label="任务名称">{displayText(selectedJob?.jobName)}</Descriptions.Item>
          <Descriptions.Item label="同步类型">{displayText(selectedJob?.syncTypeLabel || selectedJob?.syncType)}</Descriptions.Item>
          <Descriptions.Item label="处理器">{displayText(selectedJob?.handlerLabel || selectedJob?.handlerKey)}</Descriptions.Item>
          <Descriptions.Item label="执行间隔">{selectedJob?.intervalMinutes ? `${selectedJob.intervalMinutes} 分钟` : "-"}</Descriptions.Item>
          <Descriptions.Item label="回看窗口">{selectedJob?.lookbackMinutes ? `${selectedJob.lookbackMinutes} 分钟` : "-"}</Descriptions.Item>
          <Descriptions.Item label="启用状态">
            {selectedJob?.enabled ? <Tag color="green">启用</Tag> : <Tag>停用</Tag>}
          </Descriptions.Item>
          <Descriptions.Item label="任务状态">{displayText(selectedJob?.status)}</Descriptions.Item>
          <Descriptions.Item label="最近执行">{formatDateTime(selectedJob?.lastRunAt)}</Descriptions.Item>
          <Descriptions.Item label="下次执行">{formatDateTime(selectedJob?.nextRunAt)}</Descriptions.Item>
          <Descriptions.Item label="最近成功">{formatDateTime(selectedJob?.lastSuccessAt)}</Descriptions.Item>
          <Descriptions.Item label="最近错误">{displayText(selectedJob?.lastError)}</Descriptions.Item>
          <Descriptions.Item label="扩展配置" span={2}>
            <pre className="m-0 max-h-40 overflow-auto rounded bg-slate-50 p-3 text-xs">
              {selectedJob?.settings ? JSON.stringify(selectedJob.settings, null, 2) : "{}"}
            </pre>
          </Descriptions.Item>
        </Descriptions>
        <div className="mb-3 text-base font-medium">执行记录</div>
        <DataTable<AiPhoneSyncRunItem>
          rowKey={(record) => String(record.id ?? "")}
          loading={runHistoryLoading}
          dataSource={runHistory}
          pagination={{
            current: runHistoryPage,
            pageSize: runHistoryPageSize,
            total: runHistoryTotal,
            showSizeChanger: true,
            onChange: (nextPage, nextPageSize) => {
              if (!selectedJob?.id) return;
              void loadRunHistory(selectedJob.id, nextPage, nextPageSize);
            },
          }}
          columns={[
            { title: "开始时间", dataIndex: "startedAt", width: 170, render: (value?: string) => formatDateTime(value) },
            { title: "结束时间", dataIndex: "finishedAt", width: 170, render: (value?: string) => formatDateTime(value) },
            { title: "状态", dataIndex: "status", width: 110, render: displayText },
            { title: "拉取", dataIndex: "fetchedCount", width: 90, render: displayText },
            { title: "新增", dataIndex: "createdCount", width: 90, render: displayText },
            { title: "更新", dataIndex: "updatedCount", width: 90, render: displayText },
            { title: "失败", dataIndex: "failedCount", width: 90, render: displayText },
            { title: "错误", dataIndex: "errorMessage", width: 220, render: displayText },
            {
              title: "日志",
              key: "log",
              width: 90,
              render: (_: unknown, record: AiPhoneSyncRunItem) => (
                <Button
                  size="small"
                  onClick={async () => {
                    if (!record.id) return;
                    const response = await fetchAiPhoneSyncJobRunLogs(record.id);
                    setSelectedRun(record);
                    setRunLogs(response.items);
                    setRunLogDrawerOpen(true);
                  }}
                >
                  查看
                </Button>
              ),
            },
          ] as never}
        />
      </Drawer>
      <Drawer
        open={runLogDrawerOpen}
        onClose={() => setRunLogDrawerOpen(false)}
        width={720}
        title={`执行日志${selectedRun?.id ? ` #${selectedRun.id}` : ""}`}
      >
        <DataTable<AiPhoneSyncRunLogItem>
          rowKey={(record) => String(record.id ?? "")}
          dataSource={runLogs}
          columns={[
            { title: "阶段", dataIndex: "stage", width: 120, render: displayText },
            { title: "级别", dataIndex: "level", width: 100, render: displayText },
            { title: "消息", dataIndex: "message", width: 260, render: displayText },
            { title: "时间", dataIndex: "createdAt", width: 170, render: (value?: string) => formatDateTime(value) },
          ] as never}
        />
      </Drawer>
    </div>
  );
}

export default AiMessageManagementPage;
