import { useEffect, useMemo, useState } from "react";
import dayjs, { type Dayjs } from "dayjs";
import { Button, DatePicker, Input, Modal, Space, Tag, message } from "antd";
import { RefreshCcw, Search } from "lucide-react";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import { formatDateTime } from "@/utils/date";
import {
  fetchAiPhoneCallRecordDetail,
  fetchAiPhoneCallRecords,
  fetchAiPhoneSmsRecords,
  fetchAiPhoneSyncJobs,
  fetchAiPhoneVisitRecords,
  fetchAiPhoneWechatCallRecords,
  runAiPhoneSyncJob,
  type AiPhoneCallRecordItem,
  type AiPhoneSmsRecordItem,
  type AiPhoneSyncJobItem,
  type AiPhoneVisitRecordItem,
  type AiPhoneWechatCallRecordItem,
} from "@/api/aiPhone";
import "@/styles/common.css";

type Mode = "calls" | "sms" | "wechat-calls" | "visits" | "sync-jobs";

type Props = { mode: Mode };

const { RangePicker } = DatePicker;

function text(value?: string | number | null) {
  return value === undefined || value === null || value === "" ? "-" : String(value);
}

function AiMessageManagementPage({ mode }: Props) {
  const [messageApi, contextHolder] = message.useMessage();
  const [keyword, setKeyword] = useState("");
  const [range, setRange] = useState<[Dayjs, Dayjs] | null>([dayjs().subtract(7, "day"), dayjs()]);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [items, setItems] = useState<Array<AiPhoneCallRecordItem | AiPhoneSmsRecordItem | AiPhoneWechatCallRecordItem | AiPhoneVisitRecordItem | AiPhoneSyncJobItem>>([]);
  const [loading, setLoading] = useState(false);
  const [detail, setDetail] = useState<AiPhoneCallRecordItem | null>(null);

  const titleMap: Record<Mode, string> = {
    calls: "手机通话记录",
    sms: "手机短信记录",
    "wechat-calls": "微信语音记录",
    visits: "面谈拜访记录",
    "sync-jobs": "定时任务管理",
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const common = {
        keyword: keyword.trim() || undefined,
        startTime: range?.[0]?.format("YYYY-MM-DD HH:mm:ss"),
        endTime: range?.[1]?.format("YYYY-MM-DD HH:mm:ss"),
        page,
        pageSize,
      };
      if (mode === "calls") {
        const response = await fetchAiPhoneCallRecords(common);
        setItems(response.items);
        setTotal(response.total);
        return;
      }
      if (mode === "sms") {
        const response = await fetchAiPhoneSmsRecords(common);
        setItems(response.items);
        setTotal(response.total);
        return;
      }
      if (mode === "wechat-calls") {
        const response = await fetchAiPhoneWechatCallRecords(common);
        setItems(response.items);
        setTotal(response.total);
        return;
      }
      if (mode === "visits") {
        const response = await fetchAiPhoneVisitRecords(common);
        setItems(response.items);
        setTotal(response.total);
        return;
      }
      const jobs = await fetchAiPhoneSyncJobs();
      setItems(jobs);
      setTotal(jobs.length);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载失败");
      setItems([]);
      setTotal(0);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [mode, page, pageSize]);

  const openCallDetail = async (record: AiPhoneCallRecordItem) => {
    if (!record.id) return;
    setLoading(true);
    try {
      setDetail(await fetchAiPhoneCallRecordDetail(record.id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载详情失败");
    } finally {
      setLoading(false);
    }
  };

  const columns = useMemo(() => {
    if (mode === "calls") {
      return [
        { title: "员工姓名", dataIndex: "employeeName", width: 140, render: text },
        { title: "所属部门", dataIndex: "departmentName", width: 140, render: text },
        { title: "客户姓名", dataIndex: "customerName", width: 140, render: text },
        { title: "我的号码", dataIndex: "selfNumber", width: 140, render: text },
        { title: "对方号码", dataIndex: "peerNumber", width: 140, render: text },
        { title: "通话类型", dataIndex: "callType", width: 120, render: text },
        { title: "通话时长", dataIndex: "durationSeconds", width: 110, render: (value: number) => (value ? `${value}秒` : "-") },
        { title: "通话时间", dataIndex: "startedAt", width: 170, render: (value?: string) => formatDateTime(value) },
        { title: "录音内容", dataIndex: "recordingUrl", width: 220, render: text },
        {
          title: "操作",
          key: "actions",
          width: 100,
          render: (_: unknown, record: AiPhoneCallRecordItem) => (
            <Button size="small" onClick={() => void openCallDetail(record)}>
              详情
            </Button>
          ),
        },
      ];
    }
    if (mode === "sms") {
      return [
        { title: "员工姓名", dataIndex: "employeeName", width: 140, render: text },
        { title: "所属部门", dataIndex: "departmentName", width: 140, render: text },
        { title: "发送号码", dataIndex: "senderNumber", width: 140, render: text },
        { title: "接收号码", dataIndex: "receiverNumber", width: 140, render: text },
        { title: "短信内容", dataIndex: "content", width: 300, render: text },
        { title: "收发方向", dataIndex: "direction", width: 120, render: text },
        { title: "发送时间", dataIndex: "sentAt", width: 170, render: (value?: string) => formatDateTime(value) },
      ];
    }
    if (mode === "wechat-calls") {
      return [
        { title: "员工姓名", dataIndex: "employeeName", width: 140, render: text },
        { title: "所属部门", dataIndex: "departmentName", width: 140, render: text },
        { title: "员工微信昵称", dataIndex: "wechatNickname", width: 160, render: text },
        { title: "通话时长", dataIndex: "durationSeconds", width: 110, render: (value: number) => (value ? `${value}秒` : "-") },
        { title: "拨打/接听时间", dataIndex: "startedAt", width: 170, render: (value?: string) => formatDateTime(value) },
        { title: "录音内容", dataIndex: "recordingUrl", width: 220, render: text },
      ];
    }
    if (mode === "visits") {
      return [
        { title: "员工姓名", dataIndex: "employeeName", width: 140, render: text },
        { title: "所属部门", dataIndex: "departmentName", width: 140, render: text },
        { title: "打卡状态", dataIndex: "checkinStatus", width: 120, render: text },
        { title: "绑定状态", dataIndex: "bindStatus", width: 120, render: text },
        { title: "客户姓名", dataIndex: "customerName", width: 140, render: text },
        { title: "客户手机号", dataIndex: "customerPhone", width: 140, render: text },
        { title: "开始拜访时间", dataIndex: "startedAt", width: 170, render: (value?: string) => formatDateTime(value) },
        { title: "开始拜访地点", dataIndex: "startLocation", width: 220, render: text },
        { title: "结束拜访时间", dataIndex: "endedAt", width: 170, render: (value?: string) => formatDateTime(value) },
        { title: "结束拜访地点", dataIndex: "endLocation", width: 220, render: text },
      ];
    }
    return [
      { title: "任务编码", dataIndex: "jobCode", width: 180, render: text },
      { title: "任务名称", dataIndex: "jobName", width: 180, render: text },
      { title: "同步类型", dataIndex: "syncType", width: 140, render: text },
      { title: "间隔分钟", dataIndex: "intervalMinutes", width: 100, render: text },
      { title: "回看分钟", dataIndex: "lookbackMinutes", width: 100, render: text },
      { title: "启用", dataIndex: "enabled", width: 80, render: (value: boolean) => (value ? <Tag color="green">启用</Tag> : <Tag>停用</Tag>) },
      { title: "最近执行", dataIndex: "lastRunAt", width: 170, render: (value?: string) => formatDateTime(value) },
      { title: "下次执行", dataIndex: "nextRunAt", width: 170, render: (value?: string) => formatDateTime(value) },
      { title: "最近成功", dataIndex: "lastSuccessAt", width: 170, render: (value?: string) => formatDateTime(value) },
      { title: "最近错误", dataIndex: "lastError", width: 220, render: text },
      {
        title: "操作",
        key: "actions",
        width: 120,
        render: (_: unknown, record: AiPhoneSyncJobItem) => (
          <Button
            size="small"
            icon={<RefreshCcw size={14} />}
            onClick={async () => {
              if (!record.id) return;
              await runAiPhoneSyncJob(record.id);
              messageApi.success("已提交执行");
              void loadData();
            }}
          >
            执行
          </Button>
        ),
      },
    ];
  }, [mode, keyword, range]);

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title={titleMap[mode]} />
      <Space className="mb-3" wrap>
        {mode !== "sync-jobs" ? (
          <>
            <Input
              allowClear
              placeholder="关键字搜索"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              style={{ width: 240 }}
            />
            <RangePicker value={range} onChange={(value) => setRange((value as [Dayjs, Dayjs] | null) ?? null)} />
          </>
        ) : null}
        <Button icon={<Search size={16} />} onClick={() => void loadData()}>
          查询
        </Button>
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
        open={Boolean(detail)}
        onCancel={() => setDetail(null)}
        footer={<Button onClick={() => setDetail(null)}>关闭</Button>}
        width={900}
        title="通话详情"
      >
        <div className="space-y-3">
          <div>通话文本：{detail?.detail?.transcriptText || "-"}</div>
          <div>AI洞察：{detail?.detail?.aiInsight || "-"}</div>
        </div>
      </Modal>
    </div>
  );
}

export default AiMessageManagementPage;
