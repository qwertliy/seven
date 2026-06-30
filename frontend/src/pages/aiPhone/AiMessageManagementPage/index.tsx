import { useEffect, useMemo, useRef, useState, type Key, type ReactNode } from "react";
import dayjs, { type Dayjs } from "dayjs";
import {
  Button,
  Collapse,
  DatePicker,
  Descriptions,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Slider,
  Select,
  Space,
  Switch,
  Tabs,
  Tag,
  message,
} from "antd";
import { CalendarDays, CheckCircle2, CloudDownload, Download, FileText, ImageOff, MapPin, Mic2, Pause, Play, Plus, RefreshCcw, RotateCcw, Search, Volume2, X } from "lucide-react";
import DataTable from "@/components/DataTable";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import { formatDateTime } from "@/utils/date";
import {
  createAiPhoneSyncJob,
  fetchAiPhoneCallRecordDetail,
  fetchAiPhoneCallRecords,
  fetchAiPhoneMessageDepartments,
  fetchAiPhoneSmsRecords,
  fetchAiPhoneSyncJobDetail,
  fetchAiPhoneSyncJobRunLogs,
  fetchAiPhoneSyncJobRuns,
  fetchAiPhoneSyncJobs,
  fetchAiPhoneVisitRecordDetail,
  fetchAiPhoneVisitRecords,
  fetchAiPhoneWechatCallRecords,
  runAiPhoneSyncJob,
  updateAiPhoneSyncJob,
  type AiPhoneCallRecordItem,
  type AiPhoneDepartmentItem,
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

type CallTranscriptSegment = {
  speakId?: number | string;
  speakText?: string;
  beginTime?: number | string;
  endTime?: number | string;
  speakRate?: number | string;
};

type MessageRecordItem =
  | AiPhoneCallRecordItem
  | AiPhoneSmsRecordItem
  | AiPhoneWechatCallRecordItem
  | AiPhoneVisitRecordItem;

const { RangePicker } = DatePicker;
const AUDIO_RATE_OPTIONS = [1, 1.25, 1.5, 2];

function displayText(value?: string | number | null) {
  return value === undefined || value === null || value === "" ? "-" : String(value);
}

function isMessageMode(mode: Mode) {
  return mode !== "sync-jobs";
}

function formatDuration(value?: number | null) {
  if (!value) return "-";
  const seconds = Math.max(0, Math.floor(value));
  if (seconds < 60) return `${seconds}秒`;
  const minutes = Math.floor(seconds / 60);
  const restSeconds = seconds % 60;
  if (minutes < 60) return restSeconds ? `${minutes}分${restSeconds}秒` : `${minutes}分`;
  const hours = Math.floor(minutes / 60);
  const restMinutes = minutes % 60;
  return restMinutes ? `${hours}小时${restMinutes}分` : `${hours}小时`;
}

function normalizeCallType(value?: string | null) {
  const text = String(value || "").toLowerCase();
  if (["1", "in", "inbound", "incoming", "answer", "呼入"].includes(text)) return "呼入";
  if (["0", "2", "out", "outbound", "call", "呼出"].includes(text)) return "呼出";
  return value || "-";
}

function normalizeSmsDirection(value?: string | null) {
  const text = String(value || "").trim().toLowerCase();
  if (["1", "in", "inbound", "receive", "received", "收信", "接收"].includes(text)) return "收信";
  if (["0", "2", "out", "outbound", "send", "sent", "发信", "发送"].includes(text)) return "发信";
  return value || "未知";
}

function getVisitAudio(record: AiPhoneVisitRecordItem) {
  const firstAudio = record.audioItems?.find((item) => item && typeof item === "object");
  return firstAudio as { mediaUrl?: string; url?: string; voiceUrl?: string; duration?: number; durationSeconds?: number } | undefined;
}

function getVisitAudioUrl(record: AiPhoneVisitRecordItem) {
  const audio = getVisitAudio(record);
  return audio?.mediaUrl || audio?.url || audio?.voiceUrl || null;
}

function getVisitAudioDuration(record: AiPhoneVisitRecordItem) {
  const audio = getVisitAudio(record);
  return audio?.durationSeconds ?? audio?.duration ?? null;
}

function formatAudioTime(value?: number) {
  const seconds = Math.max(0, Math.floor(value || 0));
  const minutes = Math.floor(seconds / 60);
  const restSeconds = seconds % 60;
  return `${String(minutes).padStart(2, "0")}:${String(restSeconds).padStart(2, "0")}`;
}

function AiMessageAudioPlayer({
  url,
  durationSeconds,
  downloadPermission,
}: {
  url?: string | null;
  durationSeconds?: number | null;
  downloadPermission: string;
}) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [duration, setDuration] = useState(durationSeconds || 0);
  const [currentTime, setCurrentTime] = useState(0);
  const [rateIndex, setRateIndex] = useState(0);

  useEffect(() => {
    setPlaying(false);
    setCurrentTime(0);
    setDuration(durationSeconds || 0);
    setRateIndex(0);
  }, [durationSeconds, url]);

  if (!url) return <>-</>;

  const rate = AUDIO_RATE_OPTIONS[rateIndex] || 1;

  function togglePlay() {
    const audio = audioRef.current;
    if (!audio) return;
    audio.playbackRate = rate;
    if (audio.paused) {
      void audio.play();
      setPlaying(true);
      return;
    }
    audio.pause();
    setPlaying(false);
  }

  function changeRate() {
    const nextIndex = (rateIndex + 1) % AUDIO_RATE_OPTIONS.length;
    const nextRate = AUDIO_RATE_OPTIONS[nextIndex];
    setRateIndex(nextIndex);
    if (audioRef.current) {
      audioRef.current.playbackRate = nextRate;
    }
  }

  function seek(value: number) {
    const audio = audioRef.current;
    if (!audio) return;
    audio.currentTime = value;
    setCurrentTime(value);
  }

  return (
    <div className="flex h-10 min-w-[340px] items-center gap-2 rounded-md border border-blue-100 bg-white px-2 shadow-sm">
      <audio
        ref={audioRef}
        src={url}
        preload="metadata"
        onLoadedMetadata={(event) => {
          const metadataDuration = Number.isFinite(event.currentTarget.duration) ? event.currentTarget.duration : 0;
          setDuration(metadataDuration || durationSeconds || 0);
        }}
        onTimeUpdate={(event) => setCurrentTime(event.currentTarget.currentTime || 0)}
        onEnded={() => setPlaying(false)}
      />
      <Button
        type="primary"
        shape="circle"
        size="small"
        icon={playing ? <Pause size={14} /> : <Play size={14} />}
        onClick={togglePlay}
      />
      <span className="w-[80px] shrink-0 font-mono text-xs text-slate-700">
        {formatAudioTime(currentTime)}/{formatAudioTime(duration)}
      </span>
      <Slider
        className="m-0 min-w-[110px] flex-1"
        min={0}
        max={duration || 0}
        step={1}
        tooltip={{ open: false }}
        value={Math.min(currentTime, duration || 0)}
        onChange={seek}
      />
      <Volume2 size={14} className="shrink-0 text-slate-500" />
      <Button type="text" size="small" className="px-1 text-xs" onClick={changeRate}>
        {rate}x
      </Button>
      <PermissionControl permission={downloadPermission}>
        <Button
          type="text"
          size="small"
          className="px-1"
          icon={<CloudDownload size={14} />}
          href={url}
          target="_blank"
        />
      </PermissionControl>
    </div>
  );
}

function renderAudioPlayer(url?: string | null, durationSeconds?: number | null, downloadPermission = "ai-phone:message:call:detail") {
  if (!url) return "-";
  return <AiMessageAudioPlayer url={url} durationSeconds={durationSeconds} downloadPermission={downloadPermission} />;
}

function renderFaceImage(url?: string | null, size = 56) {
  if (!url) {
    return (
      <div
        className="flex items-center justify-center rounded-md border border-slate-100 bg-slate-50 text-slate-300"
        style={{ width: size, height: size }}
      >
        <ImageOff size={18} />
      </div>
    );
  }
  return (
    <img
      src={url}
      alt="人脸照片"
      className="rounded-md border border-slate-100 object-cover"
      style={{ width: size, height: size }}
    />
  );
}

function renderVisitStatus(status?: string | null) {
  const normalized = String(status || "").trim().toLowerCase();
  const itemMap: Record<string, { text: string; color: string }> = {
    "0": { text: "未打卡", color: "default" },
    "1": { text: "已打卡", color: "blue" },
    "2": { text: "已结束", color: "green" },
    pending: { text: "未打卡", color: "default" },
    checked: { text: "已打卡", color: "blue" },
    checkin: { text: "已打卡", color: "blue" },
    checked_in: { text: "已打卡", color: "blue" },
    finished: { text: "已结束", color: "green" },
    completed: { text: "已结束", color: "green" },
    abnormal: { text: "异常", color: "orange" },
  };
  const item = itemMap[normalized];
  return <Tag color={item?.color || "default"}>{item?.text || displayText(status)}</Tag>;
}

function renderVisitBindStatus(status?: string | null) {
  const normalized = String(status || "").trim().toLowerCase();
  const itemMap: Record<string, { text: string; color: string }> = {
    binded: { text: "已绑定", color: "blue" },
    bound: { text: "已绑定", color: "blue" },
    "1": { text: "已绑定", color: "blue" },
    unbinded: { text: "未绑定", color: "orange" },
    unbound: { text: "未绑定", color: "orange" },
    "0": { text: "未绑定", color: "orange" },
  };
  const item = itemMap[normalized];
  return <Tag color={item?.color || "default"}>{item?.text || displayText(status)}</Tag>;
}

function renderCallBindStatus(status?: string | null, record?: AiPhoneCallRecordItem) {
  const normalized = String(status || "").toUpperCase();
  const itemMap: Record<string, { text: string; color: string }> = {
    UNMATCHED: { text: "未匹配", color: "default" },
    CUSTOMER_MATCHED: { text: "已绑定客户", color: "green" },
    LEAD_MATCHED: { text: "已绑定线索", color: "blue" },
    MULTI_MATCH: { text: "多匹配待确认", color: "orange" },
    AUTO_CREATED_LEAD: { text: "已自动创建线索", color: "purple" },
    EMPLOYEE_UNBOUND: { text: "员工未绑定无法建线索", color: "red" },
  };
  const item = itemMap[normalized];
  return <Tag color={item?.color}>{record?.bindStatusLabel || item?.text || displayText(status)}</Tag>;
}

function renderRunStatus(status?: string | null) {
  const normalized = String(status || "").toUpperCase();
  const itemMap: Record<string, { text: string; color: string }> = {
    RUNNING: { text: "运行中", color: "processing" },
    SUCCESS: { text: "成功", color: "success" },
    PARTIAL_SUCCESS: { text: "部分成功", color: "warning" },
    SKIPPED: { text: "无数据", color: "blue" },
    FAILED: { text: "失败", color: "error" },
    CANCELED: { text: "已取消", color: "default" },
  };
  const item = itemMap[normalized];
  return <Tag color={item?.color}>{item?.text || displayText(status)}</Tag>;
}

function renderCallMatches(matches?: AiPhoneCallRecordItem["matches"]) {
  if (!matches?.length) {
    return <div className="rounded-md bg-slate-50 p-3 text-sm text-slate-500">暂无客户或线索匹配</div>;
  }
  return (
    <div className="space-y-2">
      {matches.map((item) => (
        <div key={`${item.targetType}-${item.targetId}`} className="rounded-md border border-slate-100 bg-white px-3 py-2">
          <div className="flex items-center justify-between gap-2">
            <Space size={6} wrap>
              <Tag color={item.targetType === "CUSTOMER" ? "green" : "blue"}>
                {item.targetType === "CUSTOMER" ? "客户" : "线索"}
              </Tag>
              {item.isSelected ? <Tag color="purple">已选中</Tag> : null}
            </Space>
            <span className="text-xs text-slate-400">ID: {displayText(item.targetId)}</span>
          </div>
          <div className="mt-2 grid grid-cols-1 gap-2 text-sm text-slate-700 md:grid-cols-3">
            <span>名称：{displayText(item.targetName)}</span>
            <span>电话：{displayText(item.targetPhone)}</span>
            <span>负责人ID：{displayText(item.ownerId)}</span>
          </div>
        </div>
      ))}
    </div>
  );
}

function renderVisitTimelineCard(
  type: "start" | "end",
  time?: string | null,
  location?: string | null
) {
  const isStart = type === "start";
  return (
    <div
      className={`rounded-md border px-4 py-4 ${
        isStart ? "border-blue-200 bg-blue-50/80" : "border-emerald-200 bg-emerald-50/80"
      }`}
    >
      <div className={`mb-3 flex items-center gap-2 text-sm font-semibold ${isStart ? "text-blue-700" : "text-emerald-700"}`}>
        <CheckCircle2 size={16} />
        {isStart ? "开始拜访" : "结束拜访"}
      </div>
      <div className="space-y-2 text-sm text-slate-700">
        <div className="flex items-center gap-2">
          <CalendarDays size={15} className={isStart ? "text-blue-500" : "text-emerald-500"} />
          <span>{formatDateTime(time) || "-"}</span>
        </div>
        <div className="flex items-start gap-2">
          <MapPin size={15} className={`mt-0.5 shrink-0 ${isStart ? "text-violet-500" : "text-violet-500"}`} />
          <span className="leading-6">{location || "-"}</span>
        </div>
      </div>
    </div>
  );
}

function renderVisitAudioPanel(record?: AiPhoneVisitRecordItem | null) {
  if (!record) return null;
  const audioItems = (record.audioItems || []).filter((item) => item && typeof item === "object");
  if (audioItems.length === 0) {
    return (
      <div className="rounded-md border border-slate-200 bg-white px-4 py-4 text-sm text-slate-500">
        暂无音频
      </div>
    );
  }
  return (
    <Collapse
      defaultActiveKey={["audio"]}
      className="bg-white"
      items={[
        {
          key: "audio",
          label: (
            <span className="flex items-center gap-2 text-sm font-medium text-slate-700">
              <Mic2 size={16} className="text-emerald-500" />
              {audioItems.length} 段音频
            </span>
          ),
          children: (
            <div className="space-y-4">
              {audioItems.map((item, index) => {
                const audio = item as { mediaUrl?: string; url?: string; voiceUrl?: string; duration?: number; durationSeconds?: number };
                const url = audio.mediaUrl || audio.url || audio.voiceUrl;
                const duration = audio.durationSeconds ?? audio.duration;
                return (
                  <div key={`${url || "audio"}-${index}`} className="space-y-2">
                    <div className="flex items-center gap-2 text-sm font-medium text-slate-700">
                      <Mic2 size={15} className="text-emerald-500" />
                      音频
                    </div>
                    {renderAudioPlayer(url, duration, "ai-phone:message:visit:detail")}
                  </div>
                );
              })}
            </div>
          ),
        },
      ]}
    />
  );
}

function renderVisitDetail(record?: AiPhoneVisitRecordItem | null) {
  if (!record) return null;
  return (
    <div className="space-y-4">
      <div className="rounded-md border border-slate-200 bg-white px-4 py-4">
        <div className="mb-6 flex items-start justify-between gap-4">
          <div>{renderVisitStatus(record.checkinStatus)}</div>
          {renderFaceImage(record.faceImageUrl, 60)}
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <div className="text-xs text-slate-500">员工姓名</div>
            <div className="mt-1 text-sm font-medium text-slate-900">{displayText(record.employeeName)}</div>
          </div>
          <div>
            <div className="text-xs text-slate-500">所属部门</div>
            <div className="mt-1 text-sm font-medium text-slate-900">{displayText(record.departmentName)}</div>
          </div>
          <div>
            <div className="text-xs text-slate-500">客户姓名</div>
            <div className="mt-1 text-sm font-medium text-slate-900">{displayText(record.customerName)}</div>
          </div>
          <div>
            <div className="text-xs text-slate-500">客户手机</div>
            <div className="mt-1 text-sm font-medium text-slate-900">{displayText(record.customerPhone)}</div>
          </div>
        </div>
        <div className="mt-4 border-t border-slate-100 pt-4">
          <div className="text-xs text-slate-500">绑定状态</div>
          <div className="mt-1">{renderVisitBindStatus(record.bindStatus)}</div>
        </div>
      </div>
      {renderVisitTimelineCard("start", record.startedAt, record.startLocation)}
      {renderVisitTimelineCard("end", record.endedAt, record.endLocation)}
      {renderVisitAudioPanel(record)}
    </div>
  );
}

function downloadCsv(filename: string, rows: Array<Record<string, string | number | null | undefined>>) {
  if (rows.length === 0) return;
  const headers = Object.keys(rows[0]);
  const escapeCell = (value: string | number | null | undefined) => {
    const text = String(value ?? "");
    return `"${text.replace(/"/g, '""')}"`;
  };
  const content = [
    headers.join(","),
    ...rows.map((row) => headers.map((header) => escapeCell(row[header])).join(",")),
  ].join("\r\n");
  const blob = new Blob([`\uFEFF${content}`], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function formatInsight(detail?: AiPhoneCallRecordItem["detail"]) {
  if (!detail) return "-";
  const insightJson = detail.aiInsightJson as { aiInsight?: { result?: { llmContent?: unknown; llmMarkdownContent?: string } } } | undefined;
  const llmMarkdownContent = insightJson?.aiInsight?.result?.llmMarkdownContent;
  if (llmMarkdownContent) return llmMarkdownContent;
  const llmContent = insightJson?.aiInsight?.result?.llmContent;
  if (llmContent) return buildMarkdownFromValue(llmContent);
  return detail.aiInsight || "-";
}

function getInsightGeneratedAt(detail?: AiPhoneCallRecordItem["detail"]) {
  if (detail?.generatedAt) return detail.generatedAt;
  const insightJson = detail?.aiInsightJson as
    | { aiInsight?: { task?: { updatedAt?: string }; result?: { createdAt?: string; endTime?: string; updatedAt?: string } } }
    | undefined;
  return (
    insightJson?.aiInsight?.result?.createdAt ||
    insightJson?.aiInsight?.result?.endTime ||
    insightJson?.aiInsight?.result?.updatedAt ||
    insightJson?.aiInsight?.task?.updatedAt ||
    null
  );
}

function toNumber(value: unknown) {
  const numberValue = Number(value ?? 0);
  return Number.isFinite(numberValue) ? numberValue : 0;
}

function formatSegmentTime(value: unknown) {
  const raw = toNumber(value);
  const seconds = raw > 1000 ? Math.floor(raw / 1000) : Math.floor(raw);
  const minutes = Math.floor(seconds / 60);
  const restSeconds = seconds % 60;
  return `${String(minutes).padStart(2, "0")}:${String(restSeconds).padStart(2, "0")}`;
}

function normalizeTranscriptSegments(detail?: AiPhoneCallRecordItem["detail"]) {
  return (detail?.transcriptSegments || [])
    .map((item) => item as CallTranscriptSegment)
    .filter((item) => String(item.speakText || "").trim());
}

function buildMarkdownFromValue(value: unknown, level = 0): string {
  if (value === undefined || value === null || value === "") return "";
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  if (Array.isArray(value)) {
    return value
      .map((item) => {
        const text = buildMarkdownFromValue(item, level + 1).trim();
        return text ? `- ${text.replace(/\n/g, "\n  ")}` : "";
      })
      .filter(Boolean)
      .join("\n");
  }
  if (typeof value === "object") {
    return Object.entries(value as Record<string, unknown>)
      .map(([key, item]) => {
        if (typeof item === "object" && item !== null) {
          const headingLevel = Math.min(level + 2, 4);
          return `${"#".repeat(headingLevel)} ${key}\n\n${buildMarkdownFromValue(item, level + 1)}`;
        }
        return `- ${key}：${buildMarkdownFromValue(item, level + 1)}`;
      })
      .filter(Boolean)
      .join("\n\n");
  }
  return String(value);
}

function renderMarkdown(markdown: string) {
  const lines = markdown.split(/\r?\n/);
  const nodes: ReactNode[] = [];
  lines.forEach((line, index) => {
    const text = line.trim();
    if (!text) {
      nodes.push(<div key={index} className="h-2" />);
      return;
    }
    const heading = text.match(/^(#{1,4})\s+(.+)$/);
    if (heading) {
      const level = heading[1].length;
      nodes.push(
        <div key={index} className={`${level <= 2 ? "mt-4 text-base" : "mt-3 text-sm"} font-semibold text-slate-900 first:mt-0`}>
          {heading[2]}
        </div>
      );
      return;
    }
    if (/^[-*]\s+/.test(text)) {
      nodes.push(
        <div key={index} className="flex gap-2 text-sm leading-7 text-slate-700">
          <span className="pt-[1px] text-slate-400">•</span>
          <span>{text.replace(/^[-*]\s+/, "")}</span>
        </div>
      );
      return;
    }
    nodes.push(
      <p key={index} className="m-0 text-sm leading-7 text-slate-700">
        {text}
      </p>
    );
  });
  return nodes;
}

function renderTranscript(detail?: AiPhoneCallRecordItem["detail"], durationSeconds?: number) {
  const segments = normalizeTranscriptSegments(detail);
  if (segments.length === 0) {
    return (
      <pre className="m-0 max-h-[560px] whitespace-pre-wrap break-words rounded bg-slate-50 p-4 text-sm leading-6 text-slate-700">
        {detail?.transcriptText || "-"}
      </pre>
    );
  }
  return (
    <div className="max-h-[560px] overflow-auto rounded border border-slate-100 bg-white">
      <div className="sticky top-0 z-10 flex items-center justify-between border-b border-slate-100 bg-slate-50 px-3 py-2 text-xs text-slate-600">
        <span>当前播放 00:00，共 {segments.length} 句{durationSeconds ? `，总时长 ${formatDuration(durationSeconds)}` : ""}</span>
        <Tag color="green">已完成</Tag>
      </div>
      <div className="divide-y divide-slate-100">
        {segments.map((segment, index) => {
          const speakerId = String(segment.speakId || index + 1);
          const isPrimarySpeaker = speakerId === "1";
          return (
            <div
              key={`${speakerId}-${segment.beginTime ?? index}-${index}`}
              className={`px-3 py-3 ${index === 0 ? "border-l-2 border-blue-500 bg-blue-50/50" : "bg-white"}`}
            >
              <div className="mb-1 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
                <div className="flex items-center gap-2">
                  <Tag color={isPrimarySpeaker ? "purple" : "green"} className="m-0">
                    说话人{speakerId}
                  </Tag>
                  <span>
                    {formatSegmentTime(segment.beginTime)} - {formatSegmentTime(segment.endTime)}
                  </span>
                </div>
                <span>语速 {displayText(segment.speakRate)}</span>
              </div>
              <div className="whitespace-pre-wrap break-words text-sm leading-6 text-slate-900">
                {segment.speakText}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function renderAiInsight(detail?: AiPhoneCallRecordItem["detail"]) {
  const markdown = formatInsight(detail);
  return (
    <div className="max-h-[560px] overflow-auto rounded border border-slate-100 bg-white">
      <div className="sticky top-0 z-10 flex items-center justify-between border-b border-slate-100 bg-slate-50 px-3 py-2 text-xs text-slate-600">
        <span>生成时间：{formatDateTime(getInsightGeneratedAt(detail)) || "-"}</span>
        <Tag color="green">已完成</Tag>
      </div>
      <div className="px-4 py-4">{renderMarkdown(markdown)}</div>
    </div>
  );
}

function AiMessageManagementPage({ mode }: { mode: Mode }) {
  const [messageApi, contextHolder] = message.useMessage();
  const [keyword, setKeyword] = useState("");
  const [departmentExternalId, setDepartmentExternalId] = useState<string>();
  const [departments, setDepartments] = useState<AiPhoneDepartmentItem[]>([]);
  const [range, setRange] = useState<[Dayjs, Dayjs] | null>([dayjs().subtract(30, "day"), dayjs()]);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [summaryStats, setSummaryStats] = useState<{
    totalCount?: number;
    totalDurationSeconds?: number;
    averageDurationSeconds?: number;
    receiveCount?: number;
    sendCount?: number;
    unknownCount?: number;
    boundCount?: number;
    unboundCount?: number;
    deletedCount?: number;
  }>({});
  const [selectedRowKeys, setSelectedRowKeys] = useState<Key[]>([]);
  const [items, setItems] = useState<Array<
    | AiPhoneCallRecordItem
    | AiPhoneSmsRecordItem
    | AiPhoneWechatCallRecordItem
    | AiPhoneVisitRecordItem
    | AiPhoneSyncJobItem
  >>([]);
  const [loading, setLoading] = useState(false);
  const [callDetail, setCallDetail] = useState<AiPhoneCallRecordItem | null>(null);
  const [visitDetail, setVisitDetail] = useState<AiPhoneVisitRecordItem | null>(null);
  const [visitDetailOpen, setVisitDetailOpen] = useState(false);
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
  const [reloadKey, setReloadKey] = useState(0);
  const [form] = Form.useForm<JobFormValues>();

  const titleMap: Record<Mode, string> = {
    calls: "手机通话记录",
    sms: "手机短信记录",
    "wechat-calls": "微信语音记录",
    visits: "面谈拜访记录",
    "sync-jobs": "定时任务管理",
  };

  const syncTypeOptions = [
    { label: "手机通话记录", value: "CALL" },
    { label: "组织架构同步", value: "DEPARTMENT" },
    { label: "手机短信记录", value: "SMS" },
    { label: "微信语音记录", value: "WECHAT_CALL" },
    { label: "面谈拜访记录", value: "VISIT" },
    { label: "通话一致性补全", value: "VERIFY" },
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
        departmentExternalId,
        startTime: range?.[0]?.format("YYYY-MM-DD HH:mm:ss"),
        endTime: range?.[1]?.format("YYYY-MM-DD HH:mm:ss"),
        page,
        pageSize,
      };
      if (mode === "calls") {
        const response = await fetchAiPhoneCallRecords(params);
        setItems(response.items);
        setTotal(response.total);
        setSummaryStats(response.stats || {});
        return;
      }
      if (mode === "sms") {
        const response = await fetchAiPhoneSmsRecords(params);
        setItems(response.items);
        setTotal(response.total);
        setSummaryStats(response.stats || {});
        return;
      }
      if (mode === "wechat-calls") {
        const response = await fetchAiPhoneWechatCallRecords(params);
        setItems(response.items);
        setTotal(response.total);
        setSummaryStats(response.stats || {});
        return;
      }
      if (mode === "visits") {
        const response = await fetchAiPhoneVisitRecords(params);
        setItems(response.items);
        setTotal(response.total);
        setSummaryStats(response.stats || {});
        return;
      }
      const response = await fetchAiPhoneSyncJobs();
      setItems(response);
      setTotal(response.length);
      setSummaryStats({});
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载失败");
      setItems([]);
      setTotal(0);
      setSummaryStats({});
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

  async function loadDepartments() {
    try {
      setDepartments(await fetchAiPhoneMessageDepartments());
    } catch {
      setDepartments([]);
    }
  }

  function handleSearch() {
    setPage(1);
    setReloadKey((value) => value + 1);
  }

  function resetFilters() {
    setKeyword("");
    setDepartmentExternalId(undefined);
    setRange([dayjs().subtract(30, "day"), dayjs()]);
    setSelectedRowKeys([]);
    setPage(1);
    setReloadKey((value) => value + 1);
  }

  function exportSelectedRows() {
    if (!isMessageMode(mode)) return;
    const selectedSet = new Set(selectedRowKeys.map(String));
    const rows = (items as MessageRecordItem[]).filter((item) => selectedSet.has(String(item.id ?? item.externalId ?? "")));
    if (rows.length === 0) {
      messageApi.warning("请先选择需要导出的记录");
      return;
    }
    const baseColumns = ["员工姓名", "所属部门"];
    if (mode === "calls") {
      downloadCsv(
        "手机通话记录.csv",
        (rows as AiPhoneCallRecordItem[]).map((item) => ({
          [baseColumns[0]]: item.employeeName,
          [baseColumns[1]]: item.departmentName,
          客户姓名: item.customerName,
          我方号码: item.selfNumber,
          对方号码: item.peerNumber,
          通话类型: normalizeCallType(item.callType),
          绑定状态: item.bindStatusLabel || item.bindStatus,
          绑定原因: item.bindReason,
          通话时长: formatDuration(item.durationSeconds),
          通话时间: formatDateTime(item.startedAt),
          录音地址: item.recordingUrl,
        }))
      );
      return;
    }
    if (mode === "sms") {
      downloadCsv(
        "手机短信记录.csv",
        (rows as AiPhoneSmsRecordItem[]).map((item) => ({
          [baseColumns[0]]: item.employeeName,
          [baseColumns[1]]: item.departmentName,
          发送号码: item.senderNumber,
          接收号码: item.receiverNumber,
          短信内容: item.content,
          收发方向: normalizeSmsDirection(item.direction),
          发送时间: formatDateTime(item.sentAt),
        }))
      );
      return;
    }
    if (mode === "wechat-calls") {
      downloadCsv(
        "微信语音记录.csv",
        (rows as AiPhoneWechatCallRecordItem[]).map((item) => ({
          [baseColumns[0]]: item.employeeName,
          [baseColumns[1]]: item.departmentName,
          微信昵称: item.wechatNickname,
          通话时长: formatDuration(item.durationSeconds),
          拨打接听时间: formatDateTime(item.startedAt),
          录音地址: item.recordingUrl,
        }))
      );
      return;
    }
    downloadCsv(
      "面谈拜访记录.csv",
      (rows as AiPhoneVisitRecordItem[]).map((item) => ({
        [baseColumns[0]]: item.employeeName,
        [baseColumns[1]]: item.departmentName,
        打卡状态: item.checkinStatus,
        绑定状态: item.bindStatus,
        客户姓名: item.customerName,
        客户手机: item.customerPhone,
        开始时间: formatDateTime(item.startedAt),
        开始地点: item.startLocation,
        结束时间: formatDateTime(item.endedAt),
        结束地点: item.endLocation,
        录音地址: getVisitAudioUrl(item),
      }))
    );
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
        syncType: detail.syncType === "ALL" ? "CALL" : detail.syncType || "CALL",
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
        syncType: "CALL",
        handlerKey: "ai_phone_message_sync",
        intervalMinutes: 30,
        lookbackMinutes: 35,
        enabled: true,
        settings: JSON.stringify(
          {
            syncType: "CALL",
            mode: "INCREMENTAL",
            pageSize: 100,
            maxPages: 200,
            detailSyncEnabled: true,
            detailConcurrency: 5,
            detailLimit: 200,
          },
          null,
          2
        ),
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

  async function openVisitDetail(record: AiPhoneVisitRecordItem) {
    if (!record.id) return;
    setVisitDetailOpen(true);
    setVisitDetail(record);
    setLoading(true);
    try {
      setVisitDetail(await fetchAiPhoneVisitRecordDetail(record.id));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, [mode, page, pageSize, reloadKey]);

  useEffect(() => {
    if (isMessageMode(mode)) {
      void loadDepartments();
    }
  }, [mode]);

  useEffect(() => {
    setSelectedRowKeys([]);
  }, [mode, page, pageSize, keyword, departmentExternalId, range]);

  const departmentOptions = useMemo(
    () =>
      departments.map((department) => ({
        label: department.departmentName || department.externalId || "-",
        value: department.externalId || "",
      })).filter((item) => item.value),
    [departments]
  );

  const stats = useMemo(() => {
    if (mode === "calls" || mode === "wechat-calls") {
      const duration = summaryStats.totalDurationSeconds ?? 0;
      return [
        { label: mode === "calls" ? "总通话数" : "总语音数", value: `${summaryStats.totalCount ?? total} 次` },
        { label: mode === "calls" ? "总通话时长" : "总语音时长", value: formatDuration(duration) },
        { label: "平均通话时长", value: formatDuration(summaryStats.averageDurationSeconds || 0) },
      ];
    }
    if (mode === "sms") {
      return [
        { label: "短信总数", value: `${summaryStats.totalCount ?? total} 条` },
        { label: "收短信条数", value: `${summaryStats.receiveCount ?? 0} 条` },
        { label: "发短信条数", value: `${summaryStats.sendCount ?? 0} 条` },
      ];
    }
    if (mode === "visits") {
      return [
        { label: "面谈拜访总数", value: summaryStats.totalCount ?? total, color: "text-slate-700" },
        { label: "已绑定面谈拜访数", value: summaryStats.boundCount ?? 0, color: "text-emerald-500" },
        { label: "未绑定面谈拜访数", value: summaryStats.unboundCount ?? 0, color: "text-blue-500" },
        { label: "已删除面谈拜访数", value: summaryStats.deletedCount ?? 0, color: "text-red-500" },
      ];
    }
    return [];
  }, [mode, summaryStats, total]);

  const columns = useMemo(() => {
    if (mode === "calls") {
      return [
        { title: "员工姓名", dataIndex: "employeeName", width: 140, render: displayText },
        { title: "所属部门", dataIndex: "departmentName", width: 140, render: displayText },
        { title: "客户姓名", dataIndex: "customerName", width: 140, render: displayText },
        { title: "我方号码", dataIndex: "selfNumber", width: 140, render: displayText },
        { title: "对方号码", dataIndex: "peerNumber", width: 140, render: displayText },
        { title: "通话类型", dataIndex: "callType", width: 120, render: normalizeCallType },
        { title: "绑定状态", dataIndex: "bindStatus", width: 160, render: (value?: string, record?: AiPhoneCallRecordItem) => renderCallBindStatus(value, record) },
        { title: "绑定原因", dataIndex: "bindReason", width: 220, render: displayText },
        { title: "通话时长", dataIndex: "durationSeconds", width: 110, render: formatDuration },
        { title: "通话时间", dataIndex: "startedAt", width: 170, render: (value?: string) => formatDateTime(value) },
        { title: "录音内容", dataIndex: "recordingUrl", width: 340, render: (value: string | undefined, record: AiPhoneCallRecordItem) => renderAudioPlayer(value, record.durationSeconds) },
        {
          title: "操作",
          key: "actions",
          width: 100,
          render: (_: unknown, record: AiPhoneCallRecordItem) => (
            <PermissionControl permission="ai-phone:message:call:detail">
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
            </PermissionControl>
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
        { title: "收发方向", dataIndex: "direction", width: 120, render: (value?: string) => <Tag color={normalizeSmsDirection(value) === "收信" ? "blue" : "green"}>{normalizeSmsDirection(value)}</Tag> },
        { title: "发送时间", dataIndex: "sentAt", width: 170, render: (value?: string) => formatDateTime(value) },
      ];
    }
    if (mode === "wechat-calls") {
      return [
        { title: "员工姓名", dataIndex: "employeeName", width: 140, render: displayText },
        { title: "所属部门", dataIndex: "departmentName", width: 140, render: displayText },
        { title: "微信昵称", dataIndex: "wechatNickname", width: 160, render: displayText },
        { title: "通话时长", dataIndex: "durationSeconds", width: 110, render: formatDuration },
        { title: "拨打/接听时间", dataIndex: "startedAt", width: 170, render: (value?: string) => formatDateTime(value) },
        { title: "录音内容", dataIndex: "recordingUrl", width: 340, render: (value: string | undefined, record: AiPhoneWechatCallRecordItem) => renderAudioPlayer(value, record.durationSeconds) },
      ];
    }
    if (mode === "visits") {
      return [
        { title: "人脸照片", dataIndex: "faceImageUrl", width: 100, render: (value?: string) => renderFaceImage(value, 44) },
        { title: "员工姓名", dataIndex: "employeeName", width: 140, render: displayText },
        { title: "所属部门", dataIndex: "departmentName", width: 140, render: displayText },
        { title: "打卡状态", dataIndex: "checkinStatus", width: 120, render: renderVisitStatus },
        { title: "绑定状态", dataIndex: "bindStatus", width: 120, render: renderVisitBindStatus },
        { title: "客户姓名", dataIndex: "customerName", width: 140, render: displayText },
        { title: "客户手机", dataIndex: "customerPhone", width: 140, render: displayText },
        { title: "开始时间", dataIndex: "startedAt", width: 170, render: (value?: string) => formatDateTime(value) },
        { title: "开始地点", dataIndex: "startLocation", width: 220, render: displayText },
        { title: "结束时间", dataIndex: "endedAt", width: 170, render: (value?: string) => formatDateTime(value) },
        { title: "结束地点", dataIndex: "endLocation", width: 220, render: displayText },
        { title: "录音内容", key: "audioItems", width: 340, render: (_: unknown, record: AiPhoneVisitRecordItem) => renderAudioPlayer(getVisitAudioUrl(record), getVisitAudioDuration(record), "ai-phone:message:visit:detail") },
        {
          title: "操作",
          key: "actions",
          width: 100,
          render: (_: unknown, record: AiPhoneVisitRecordItem) => (
            <PermissionControl permission="ai-phone:message:visit:detail">
              <Button size="small" color="default" variant="filled" onClick={() => void openVisitDetail(record)}>
                详情
              </Button>
            </PermissionControl>
          ),
        },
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
            <PermissionControl permission="ai-phone:message:sync-job:update">
              <Button size="small" onClick={() => void openJobDrawer(record)}>
                编辑
              </Button>
            </PermissionControl>
            <PermissionControl permission="ai-phone:message:sync-job:update">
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
            </PermissionControl>
            <PermissionControl permission="ai-phone:message:sync-job:run">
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
            </PermissionControl>
          </Space>
        ),
      },
    ];
  }, [mode, loadData, openJobDrawer, openJobDetailDrawer, runAiPhoneSyncJob, toggleJobEnabled, messageApi]);

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title={titleMap[mode]} />
      <div className="mb-3 flex flex-col gap-3 rounded-md border border-slate-100 bg-white px-3 py-3 shadow-sm lg:flex-row lg:items-center lg:justify-between">
        <Space size={8} wrap>
          {mode !== "sync-jobs" ? (
            <>
            <Input
              allowClear
              placeholder="关键词"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              style={{ width: 200 }}
            />
            <Select
              allowClear
              showSearch
              placeholder="选择部门"
              value={departmentExternalId}
              options={departmentOptions}
              optionFilterProp="label"
              onChange={setDepartmentExternalId}
              style={{ width: 180 }}
            />
            <RangePicker
              value={range}
              onChange={(value) => setRange((value as [Dayjs, Dayjs] | null) ?? null)}
            />
            </>
          ) : null}
        </Space>
        <Space size={8} wrap>
          <Button type="primary" icon={<Search size={16} />} onClick={handleSearch}>
            查询
          </Button>
          {mode !== "sync-jobs" ? (
            <>
              <Button color="default" variant="filled" icon={<RotateCcw size={16} />} onClick={resetFilters}>
                重置筛选
              </Button>
              <PermissionControl permission="ai-phone:message:export">
                <Button color="primary" variant="filled" icon={<Download size={16} />} disabled={selectedRowKeys.length === 0} onClick={exportSelectedRows}>
                  批量导出
                </Button>
              </PermissionControl>
            </>
          ) : null}
          {mode === "sync-jobs" ? (
            <PermissionControl permission="ai-phone:message:sync-job:create">
              <Button type="primary" icon={<Plus size={16} />} onClick={() => void openJobDrawer()}>
                新增任务
              </Button>
            </PermissionControl>
          ) : null}
        </Space>
      </div>
      {mode !== "sync-jobs" && stats.length > 0 ? (
        <div className={`mb-3 grid grid-cols-1 gap-3 ${mode === "visits" ? "rounded-sm bg-slate-50/80 py-3 md:grid-cols-4" : "md:grid-cols-3"}`}>
          {stats.map((item, index) => (
            mode === "visits" ? (
              <div key={item.label} className="px-4 py-1 text-center">
                <div className="text-xs font-medium text-slate-500">{item.label}</div>
                <div className={`mt-2 text-xl font-semibold ${item.color || "text-slate-700"}`}>
                  {item.value}
                  <span className="ml-1 text-sm font-normal text-slate-500">次</span>
                </div>
              </div>
            ) : (
              <div
                key={item.label}
                className={`rounded-md border px-4 py-3 text-center shadow-sm ${
                  index === 0
                    ? "border-blue-100 bg-blue-50/70"
                    : index === 1
                    ? "border-emerald-100 bg-emerald-50/70"
                    : "border-amber-100 bg-amber-50/70"
                }`}
              >
                <div className="text-xs font-medium text-slate-500">{item.label}</div>
                <div className={`mt-1 text-xl font-semibold ${index === 0 ? "text-blue-700" : index === 1 ? "text-emerald-700" : "text-amber-700"}`}>
                  {item.value}
                </div>
              </div>
            )
          ))}
        </div>
      ) : null}
      <DataTable
        rowKey={(record: any) => String(record.id ?? record.externalId ?? record.jobCode ?? "")}
        columns={columns as never}
        dataSource={items as never}
        loading={loading}
        rowSelection={
          mode === "sync-jobs"
            ? undefined
            : {
                selectedRowKeys,
                onChange: setSelectedRowKeys,
              }
        }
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
        <Tabs
          defaultActiveKey="transcript"
          items={[
            {
              key: "transcript",
              label: "通话文本",
              children: renderTranscript(callDetail?.detail, callDetail?.durationSeconds),
            },
            {
              key: "insight",
              label: "AI洞察",
              children: renderAiInsight(callDetail?.detail),
            },
            {
              key: "matches",
              label: "客户线索匹配",
              children: (
                <div className="space-y-3">
                  <Descriptions bordered size="small" column={2}>
                    <Descriptions.Item label="绑定状态">
                      {renderCallBindStatus(callDetail?.bindStatus, callDetail || undefined)}
                    </Descriptions.Item>
                    <Descriptions.Item label="绑定原因">{displayText(callDetail?.bindReason)}</Descriptions.Item>
                    <Descriptions.Item label="匹配客户数">{callDetail?.matchedCustomerCount ?? 0}</Descriptions.Item>
                    <Descriptions.Item label="匹配线索数">{callDetail?.matchedLeadCount ?? 0}</Descriptions.Item>
                    <Descriptions.Item label="自动创建线索ID" span={2}>{displayText(callDetail?.autoCreatedLeadId)}</Descriptions.Item>
                  </Descriptions>
                  {renderCallMatches(callDetail?.matches)}
                </div>
              ),
            },
          ]}
        />
      </Modal>
      <Drawer
        open={visitDetailOpen}
        onClose={() => {
          setVisitDetailOpen(false);
          setVisitDetail(null);
        }}
        width={920}
        closeIcon={null}
        title={
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-blue-100 text-blue-600">
              <FileText size={18} />
            </div>
            <div>
              <div className="text-base font-semibold text-slate-950">面谈拜访详情</div>
              <div className="text-xs font-normal text-slate-500">查看完整的拜访记录信息</div>
            </div>
          </div>
        }
        extra={
          <Button
            type="text"
            icon={<X size={18} />}
            onClick={() => {
              setVisitDetailOpen(false);
              setVisitDetail(null);
            }}
          />
        }
        styles={{ body: { background: "#fff", padding: 18 } }}
      >
        {renderVisitDetail(visitDetail)}
      </Drawer>
      <Drawer
        open={jobDrawerOpen}
        onClose={() => setJobDrawerOpen(false)}
        width={820}
        title={editingJob?.id ? "编辑任务" : "新增任务"}
        extra={
          <PermissionControl permission={editingJob?.id ? "ai-phone:message:sync-job:update" : "ai-phone:message:sync-job:create"}>
            <Button type="primary" onClick={() => void saveJob()}>保存</Button>
          </PermissionControl>
        }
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
              <InputNumber min={1} max={10080} className="w-full" />
            </Form.Item>
            <Form.Item
              name="lookbackMinutes"
              label="回看窗口(分钟)"
              rules={[{ required: true, message: "请输入回看窗口" }]}
            >
              <InputNumber min={1} max={10080} className="w-full" />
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
            { title: "状态", dataIndex: "status", width: 110, render: renderRunStatus },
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
