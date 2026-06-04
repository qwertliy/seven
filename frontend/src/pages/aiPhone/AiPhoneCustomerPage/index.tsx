import { useEffect, useMemo, useState, type ReactNode } from "react";
import type { Dayjs } from "dayjs";
import {
  Button,
  DatePicker,
  Drawer,
  Input,
  Select,
  Space,
  Tag,
  message,
} from "antd";
import {
  BarChart3,
  CircleDot,
  Eye,
  Phone,
  RefreshCcw,
  Search,
  UploadCloud,
  UserRound,
} from "lucide-react";
import PermissionControl from "@/components/auth/PermissionControl";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import UserProfilePopover from "@/components/UserProfilePopover";
import {
  fetchAiPhoneCustomerDepartments,
  fetchAiPhoneCustomerDetail,
  fetchAiPhoneCustomers,
  syncAiPhoneCustomersToCrm,
  type AiPhoneCustomerDetail,
  type AiPhoneCustomerItem,
  type AiPhoneDepartmentItem,
} from "@/api/aiPhone";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

const { RangePicker } = DatePicker;

const CUSTOMER_STATUS_LABELS: Record<string, string> = {
  NEW: "新客户",
  FOLLOWING: "跟进中",
  DEAL: "已成交",
  INVALID: "无效",
  LOST: "流失",
  PUBLIC: "公海",
  ASSIGNED: "已分配",
  UNASSIGNED: "待分配",
  "0": "待分配",
  "1": "已分配",
  "2": "跟进中",
  "3": "已成交",
  未跟进: "未跟进",
  已跟进: "已跟进",
  已加微信: "已加微信",
  已成交: "已成交",
};

const SOURCE_LABELS: Record<string, string> = {
  PHONE: "电话",
  MANUAL: "手动录入",
  IMPORT: "导入",
  AI_PHONE: "AI手机",
  WECHAT: "微信",
};

function displayText(value?: string | number | null) {
  return value === undefined || value === null || value === ""
    ? "-"
    : String(value);
}

function statusLabel(value?: string | null) {
  if (!value) return "未跟进";
  return CUSTOMER_STATUS_LABELS[value] || value;
}

function sourceLabel(value?: string | null) {
  if (!value) return "-";
  return SOURCE_LABELS[value] || value;
}

function formatDurationClock(value?: number | null) {
  const seconds = Math.max(0, Number(value || 0));
  const minutes = Math.floor(seconds / 60);
  const restSeconds = seconds % 60;
  return `${minutes}:${String(restSeconds).padStart(2, "0")}`;
}

function tagList(values?: string[] | null, color?: string) {
  if (!values?.length) return <span className="text-slate-400">暂无标签</span>;
  return (
    <Space size={4} wrap>
      {values.map((value) => (
        <Tag key={value} color={color}>
          {value}
        </Tag>
      ))}
    </Space>
  );
}

function customerAvatarSeed(value?: string | null) {
  return encodeURIComponent(value || "AI客户");
}

function rawText(source: Record<string, unknown> | undefined, key: string) {
  const value = source?.[key];
  if (value === undefined || value === null || value === "") return undefined;
  return String(value);
}

function rawNumber(source: Record<string, unknown> | undefined, key: string) {
  const value = source?.[key];
  if (value === undefined || value === null || value === "") return undefined;
  const numberValue = Number(value);
  return Number.isFinite(numberValue) ? numberValue : undefined;
}

function normalizeDurationSeconds(value?: number) {
  if (!value) return 0;
  return value > 10_000 ? Math.round(value / 1000) : value;
}

function followVisual(typeCode?: string | null) {
  const map: Record<
    string,
    { text: string; badge: string; color: string; bg: string }
  > = {
    "1": {
      text: "电",
      badge: "电话沟通",
      color: "text-blue-600",
      bg: "bg-blue-600",
    },
    "4": {
      text: "改",
      badge: "编辑资料",
      color: "text-cyan-600",
      bg: "bg-cyan-500",
    },
    "20": {
      text: "组",
      badge: "客户分组",
      color: "text-teal-600",
      bg: "bg-teal-500",
    },
    "21": {
      text: "标",
      badge: "客户标签",
      color: "text-emerald-600",
      bg: "bg-emerald-500",
    },
    "22": {
      text: "跟",
      badge: "跟进记录",
      color: "text-green-600",
      bg: "bg-green-600",
    },
    "24": {
      text: "改",
      badge: "编辑资料",
      color: "text-sky-600",
      bg: "bg-sky-500",
    },
    "29": {
      text: "分",
      badge: "客户分配",
      color: "text-purple-600",
      bg: "bg-purple-500",
    },
    "42": {
      text: "绑",
      badge: "绑定电话",
      color: "text-orange-600",
      bg: "bg-orange-500",
    },
  };
  return (
    map[typeCode || ""] || {
      text: "跟",
      badge: "跟进记录",
      color: "text-slate-600",
      bg: "bg-slate-500",
    }
  );
}

function InfoTile({
  label,
  value,
  className = "",
}: {
  label: string;
  value: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`rounded-md border border-slate-200 bg-slate-50 px-4 py-3 ${className}`}
    >
      <div className="mb-2 text-xs text-slate-500">{label}</div>
      <div className="min-h-5 text-sm font-medium text-slate-900">{value}</div>
    </div>
  );
}

function SectionTitle({ icon, title }: { icon: ReactNode; title: string }) {
  return (
    <div className="mb-4 flex items-center gap-2">
      <div className="flex size-6 items-center justify-center rounded-md bg-blue-600 text-white">
        {icon}
      </div>
      <div className="text-lg font-semibold text-slate-900">{title}</div>
    </div>
  );
}

function CustomerProfilePanel({
  detail,
  profile,
  customer,
  customerName,
  customerPhone,
  status,
  tags,
  source,
}: {
  detail: AiPhoneCustomerDetail;
  profile: NonNullable<AiPhoneCustomerDetail["profile"]>;
  customer: AiPhoneCustomerItem;
  customerName?: string | null;
  customerPhone?: string | null;
  status?: string | null;
  tags?: string[];
  source?: string | null;
}) {
  return (
    <>
      <SectionTitle icon={<CircleDot size={14} />} title="基本信息" />
      <div className="grid grid-cols-2 gap-4">
        <InfoTile label="客户姓名" value={displayText(customerName)} />
        <InfoTile label="手机号" value={displayText(customerPhone)} />
        <InfoTile label="微信号" value={displayText(profile.wechat)} />
        <InfoTile label="来源渠道" value={sourceLabel(source)} />
        <InfoTile label="渠道类型" value={displayText(profile.channelType)} />
        <InfoTile label="创建方式" value={displayText(profile.createType)} />
        <InfoTile label="客户状态" value={statusLabel(status)} />
        <InfoTile label="备注" value={displayText(profile.remark)} />
        <InfoTile
          label="所属员工"
          value={
            <UserProfilePopover
              userId={customer.localUserId || undefined}
              name={customer.employeeName || undefined}
              compact
            />
          }
        />
        <InfoTile
          label="所属部门"
          value={displayText(customer.departmentName)}
        />
        <InfoTile
          label="意向项目"
          value={tagList(profile.interestItems || [], "green")}
          className="col-span-2"
        />
      </div>

      <div className="mt-7">
        <SectionTitle icon={<CircleDot size={14} />} title="跟进信息" />
        <div className="space-y-3">
          <InfoTile
            label="跟进状态"
            value={
              <div className="flex items-center justify-between">
                <span>{statusLabel(status)}</span>
                <Tag color="blue">{statusLabel(status)}</Tag>
              </div>
            }
          />
          <InfoTile
            label="创建时间"
            value={formatDateTime(profile.createdAt || customer.thirdCreatedAt)}
          />
          <InfoTile label="客户标签" value={tagList(tags || [])} />
          <InfoTile
            label="最近跟进"
            value={formatDateTime(detail.interaction.lastFollowAt)}
          />
        </div>
      </div>
    </>
  );
}

function FollowRecordTimeline({
  records,
}: {
  records: AiPhoneCustomerDetail["followRecords"];
}) {
  if (!records.length) {
    return (
      <div className="rounded-md border border-dashed border-slate-200 py-16 text-center text-sm text-slate-400">
        暂无跟进记录
      </div>
    );
  }

  return (
    <div className="relative ml-5 border-l border-slate-200 pl-6">
      {records.map((record) => {
        const visual = followVisual(record.followTypeCode);
        const data = record.rawData || {};
        const detail = record.rawDetail || {};
        const duration = normalizeDurationSeconds(
          rawNumber(data, "duration") ?? rawNumber(detail, "duration"),
        );
        const voiceUrl =
          rawText(data, "voice_url") || rawText(detail, "voice_url");
        const myPhone =
          rawText(data, "my_phone") || rawText(detail, "my_phone");
        const otherPhone =
          rawText(data, "other_phone") || rawText(detail, "other_phone");
        const recordId =
          rawText(data, "record_id") || rawText(detail, "record_id");
        return (
          <div key={record.id || record.externalId} className="relative pb-4">
            <div
              className={`absolute -left-[34px] top-5 flex size-5 items-center justify-center rounded-full ${visual.bg} text-[11px] font-semibold text-white`}
            >
              {visual.text}
            </div>
            <div className="rounded-md border border-slate-200 bg-white p-4 shadow-sm">
              <div className="mb-3 flex items-start justify-between gap-4">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-slate-900">
                      {displayText(record.title || record.followType)}
                    </span>
                    <Tag
                      color={
                        record.followTypeCode === "1"
                          ? "blue"
                          : record.followTypeCode === "42"
                            ? "orange"
                            : "green"
                      }
                    >
                      {visual.badge}
                    </Tag>
                  </div>
                  <div className="mt-2 text-sm text-slate-500">
                    {formatDateTime(record.followAt)}
                  </div>
                </div>
                <Tag className="m-0" color="default">
                  操作人：{displayText(record.followDepartmentName)} |{" "}
                  {displayText(record.followUserName)}
                </Tag>
              </div>

              <div className="rounded-md bg-slate-50 p-3">
                <div className="mb-2 text-xs text-slate-500">操作内容</div>
                <div className="whitespace-pre-wrap text-sm leading-6 text-slate-800">
                  {displayText(record.followContent)}
                </div>

                {record.followTypeCode === "1" ? (
                  <div className="mt-3 border-t border-slate-200 pt-3 text-sm text-slate-700">
                    <div className="grid grid-cols-2 gap-x-8 gap-y-2">
                      <div>我的号码：{displayText(myPhone)}</div>
                      <div>对方号码：{displayText(otherPhone)}</div>
                      <div>
                        通话时长：
                        {duration ? formatDurationClock(duration) : "-"}
                      </div>
                    </div>
                    <div className="mt-2">通话录音：</div>
                    {voiceUrl ? (
                      <div className="mt-2 rounded-md border border-blue-200 bg-blue-50 p-3">
                        <audio className="w-full" controls src={voiceUrl} />
                        <div className="mt-2 text-xs text-slate-500">
                          录音ID：{displayText(recordId)}　原始时长：
                          {duration ? formatDurationClock(duration) : "-"}
                        </div>
                      </div>
                    ) : (
                      <div className="mt-2 rounded-md border border-slate-200 bg-white px-3 py-2 text-xs text-slate-400">
                        暂无录音文件
                      </div>
                    )}
                  </div>
                ) : null}

                {record.addedTags?.length || record.removedTags?.length ? (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {record.addedTags?.map((tag) => (
                      <Tag key={`add-${record.id}-${tag}`} color="green">
                        新增标签：{tag}
                      </Tag>
                    ))}
                    {record.removedTags?.map((tag) => (
                      <Tag key={`remove-${record.id}-${tag}`} color="red">
                        移除标签：{tag}
                      </Tag>
                    ))}
                  </div>
                ) : null}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function AiCustomerDetailView({ detail }: { detail: AiPhoneCustomerDetail }) {
  const [activeTab, setActiveTab] = useState<"profile" | "follows">("profile");
  const profile = detail.profile || {};
  const customer = detail.customer;
  const callStats = detail.interaction.callStats || {};
  const primaryUser = detail.interaction.primaryUser;
  const groups = profile.groups?.length
    ? profile.groups
    : customer.interestItems;
  const tags = profile.tags?.length ? profile.tags : customer.tags;
  const source = profile.source || customer.source;
  const customerName = profile.customerName || customer.customerName;
  const customerPhone = profile.customerPhone || customer.customerPhone;
  const status = profile.customerStatus || customer.customerStatus;

  const callRows = [
    ["已接通", callStats.connectedCalls || 0],
    ["未接通", callStats.unconnectedCalls || 0],
    ["呼打次数", callStats.outgoingCalls || 0],
    ["接听次数", callStats.incomingCalls || 0],
    ["有效通话数", callStats.effectiveCalls || 0],
  ];

  return (
    <div className="-m-6 min-h-[720px] bg-white">
      <div className="grid min-h-[720px] grid-cols-[304px_minmax(620px,1fr)_390px]">
        <aside className="space-y-5 bg-slate-50 p-4">
          <div className="rounded-lg bg-white p-5 shadow-sm">
            <div className="flex items-center gap-3">
              <img
                alt="客户头像"
                className="size-12 rounded-full border object-cover"
                src={`https://api.dicebear.com/7.x/initials/svg?seed=${customerAvatarSeed(customerName)}`}
              />
              <div className="min-w-0">
                <div className="truncate text-lg font-semibold text-slate-900">
                  {displayText(customerName)}
                </div>
                <div className="mt-1 text-sm text-slate-600">
                  {displayText(customerPhone)}
                </div>
                <div className="mt-1 text-xs text-slate-500">
                  微信昵称：
                  <span className="text-emerald-600">
                    {displayText(profile.wechat)}
                  </span>
                </div>
                <div className="mt-1 text-xs text-slate-500">
                  微信号：
                  <span className="text-blue-600">
                    {displayText(profile.wechat)}
                  </span>
                </div>
              </div>
            </div>
            <Tag className="mt-4" color="blue">
              {statusLabel(status)}
            </Tag>
          </div>

          <div className="rounded-lg bg-white p-4 shadow-sm">
            <div className="mb-4 flex items-center gap-2 text-sm font-semibold text-slate-900">
              <span className="size-2 rounded-full bg-blue-500" />
              客户分组
            </div>
            {tagList(groups || [], "blue")}
          </div>

          <div className="rounded-lg bg-white p-4 shadow-sm">
            <div className="mb-4 flex items-center gap-2 text-sm font-semibold text-slate-900">
              <span className="size-2 rounded-full bg-emerald-500" />
              客户标签
            </div>
            {tagList(tags || [], "green")}
          </div>

          <div className="rounded-lg bg-white p-4 shadow-sm">
            <div className="mb-4 flex items-center gap-2 text-sm font-semibold text-slate-900">
              <span className="size-2 rounded-full bg-violet-500" />
              来源渠道
            </div>
            <div className="space-y-3 text-sm">
              <div className="flex items-center justify-between gap-3">
                <span className="text-slate-500">渠道名称</span>
                <Tag>{sourceLabel(source)}</Tag>
              </div>
              <div className="flex items-center justify-between gap-3">
                <span className="text-slate-500">创建方式</span>
                <Tag>{displayText(profile.createType)}</Tag>
              </div>
            </div>
          </div>
        </aside>

        <main className="border-x border-slate-100 p-6">
          <div className="mb-5 border-b border-slate-200">
            <div className="flex gap-8">
              <button
                className={`px-4 py-3 text-sm font-medium ${activeTab === "profile" ? "border-b-2 border-indigo-600 bg-indigo-600 text-white" : "text-slate-500"}`}
                type="button"
                onClick={() => setActiveTab("profile")}
              >
                客户资料
              </button>
              <button
                className={`px-4 py-3 text-sm font-medium ${activeTab === "follows" ? "border-b-2 border-indigo-600 bg-indigo-600 text-white" : "text-slate-500"}`}
                type="button"
                onClick={() => setActiveTab("follows")}
              >
                跟进记录
              </button>
            </div>
          </div>

          {activeTab === "profile" ? (
            <CustomerProfilePanel
              detail={detail}
              profile={profile}
              customer={customer}
              customerName={customerName}
              customerPhone={customerPhone}
              status={status}
              tags={tags}
              source={source}
            />
          ) : (
            <FollowRecordTimeline records={detail.followRecords} />
          )}
        </main>

        <aside className="bg-slate-50 p-5">
          <div className="rounded-lg bg-white p-4 shadow-sm">
            <div className="mb-4 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <div className="flex size-8 items-center justify-center rounded-lg bg-violet-600 text-white">
                  <BarChart3 size={16} />
                </div>
                <span className="font-semibold text-slate-900">数据互动</span>
              </div>
              <Tag color="purple">
                跟进销售{" "}
                {detail.interaction.followCount || detail.followRecords.length}
              </Tag>
            </div>
          </div>

          <div className="mt-4 rounded-md border-2 border-blue-500 bg-white p-5 text-center shadow-sm">
            <div className="mx-auto flex size-10 items-center justify-center rounded-full bg-blue-600 text-white">
              <UserRound size={18} />
            </div>
            <div className="mt-2 font-medium text-slate-900">
              {displayText(primaryUser?.userName || customer.employeeName)}
            </div>
            <div className="mt-1 text-xs text-slate-500">
              {displayText(primaryUser?.employeeTypeName || "主跟进人")}
            </div>
          </div>

          <div className="mt-4 rounded-lg bg-white p-4 shadow-sm">
            <div className="mb-4 flex items-center gap-2 text-sm font-semibold text-slate-900">
              <div className="flex size-6 items-center justify-center rounded-full bg-blue-600 text-white">
                <Phone size={13} />
              </div>
              {displayText(primaryUser?.userName || customer.employeeName)}{" "}
              的通话数据
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-md border border-blue-200 bg-blue-50 p-3">
                <div className="text-2xl font-semibold text-blue-700">
                  {callStats.totalCalls || detail.interaction.callCount || 0}
                </div>
                <div className="mt-1 text-xs text-blue-700">总通话数</div>
              </div>
              <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3">
                <div className="text-2xl font-semibold text-emerald-600">
                  {formatDurationClock(
                    callStats.totalDuration ||
                      detail.interaction.callDurationSeconds,
                  )}
                </div>
                <div className="mt-1 text-xs text-emerald-700">总通话时长</div>
              </div>
            </div>
            <div className="mt-4 space-y-2">
              {callRows.map(([label, value], index) => (
                <div
                  key={label}
                  className={`flex items-center justify-between rounded-md px-3 py-2 text-sm ${index === callRows.length - 1 ? "border border-orange-200 bg-orange-50 text-orange-600" : "bg-slate-50 text-slate-600"}`}
                >
                  <span>{label}</span>
                  <span className="font-semibold">{value}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="mt-4 rounded-lg bg-white p-4 text-sm text-slate-600 shadow-sm">
            <div className="mb-3 font-semibold text-slate-900">同步状态</div>
            <div className="space-y-2">
              <div>
                基础资料：{formatDateTime(customer.basicDetailSyncedAt)}
              </div>
              <div>
                跟进详情：{formatDateTime(customer.followDetailSyncedAt)}
              </div>
              <div>列表同步：{formatDateTime(customer.lastSyncedAt)}</div>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}

export default function AiPhoneCustomerPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<AiPhoneCustomerItem[]>([]);
  const [departments, setDepartments] = useState<AiPhoneDepartmentItem[]>([]);
  const [detail, setDetail] = useState<AiPhoneCustomerDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [syncingCrm, setSyncingCrm] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [departmentExternalId, setDepartmentExternalId] = useState<string>();
  const [customerStatus, setCustomerStatus] = useState<string>();
  const [tagKeyword, setTagKeyword] = useState("");
  const [ownerKeyword, setOwnerKeyword] = useState("");
  const [creatorKeyword, setCreatorKeyword] = useState("");
  const [dateRange, setDateRange] = useState<[Dayjs, Dayjs] | null>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [stats, setStats] = useState<Record<string, number>>({});

  const departmentOptions = useMemo(
    () =>
      departments
        .filter((item) => item.externalId)
        .map((item) => ({
          value: item.externalId!,
          label: item.departmentPath || item.departmentName || item.externalId!,
        })),
    [departments],
  );

  type CustomerQueryState = {
    keyword?: string;
    departmentExternalId?: string;
    customerStatus?: string;
    tagKeyword?: string;
    ownerKeyword?: string;
    creatorKeyword?: string;
    dateRange?: [Dayjs, Dayjs] | null;
    page?: number;
    pageSize?: number;
  };

  function hasOverride<K extends keyof CustomerQueryState>(
    overrides: CustomerQueryState,
    key: K,
  ) {
    return Object.prototype.hasOwnProperty.call(overrides, key);
  }

  async function loadData(overrides: CustomerQueryState = {}) {
    const nextKeyword = hasOverride(overrides, "keyword")
      ? overrides.keyword
      : keyword;
    const nextDepartmentExternalId = hasOverride(
      overrides,
      "departmentExternalId",
    )
      ? overrides.departmentExternalId
      : departmentExternalId;
    const nextCustomerStatus = hasOverride(overrides, "customerStatus")
      ? overrides.customerStatus
      : customerStatus;
    const nextTagKeyword = hasOverride(overrides, "tagKeyword")
      ? overrides.tagKeyword
      : tagKeyword;
    const nextOwnerKeyword = hasOverride(overrides, "ownerKeyword")
      ? overrides.ownerKeyword
      : ownerKeyword;
    const nextCreatorKeyword = hasOverride(overrides, "creatorKeyword")
      ? overrides.creatorKeyword
      : creatorKeyword;
    const nextDateRange = hasOverride(overrides, "dateRange")
      ? overrides.dateRange || null
      : dateRange;
    const nextPage = overrides.page ?? page;
    const nextPageSize = overrides.pageSize ?? pageSize;
    setLoading(true);
    try {
      const response = await fetchAiPhoneCustomers({
        keyword: nextKeyword,
        departmentExternalId: nextDepartmentExternalId,
        customerStatus: nextCustomerStatus,
        tag: nextTagKeyword,
        ownerKeyword: nextOwnerKeyword,
        creatorKeyword: nextCreatorKeyword,
        startTime: nextDateRange?.[0]?.startOf("day").toISOString(),
        endTime: nextDateRange?.[1]?.endOf("day").toISOString(),
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(response.items || []);
      setTotal(response.total || 0);
      setStats(response.stats || {});
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载AI客户失败",
      );
    } finally {
      setLoading(false);
    }
  }

  async function openDetail(record: AiPhoneCustomerItem) {
    if (!record.id) return;
    setDetailLoading(true);
    try {
      setDetail(await fetchAiPhoneCustomerDetail(record.id));
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载AI客户详情失败",
      );
    } finally {
      setDetailLoading(false);
    }
  }

  async function syncToCrm(record?: AiPhoneCustomerItem) {
    setSyncingCrm(true);
    try {
      const result = await syncAiPhoneCustomersToCrm(
        record ? { customerIds: [record.id] } : undefined,
      );
      messageApi.success(
        `同步完成：新增客户${result.customerCreatedCount || 0}个，补字段${result.customerFilledCount || 0}个，新增跟进${result.followCreatedCount || 0}条，跳过${result.followSkippedCount || 0}条`,
      );
      void loadData();
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "同步到CRM失败",
      );
    } finally {
      setSyncingCrm(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, [page, pageSize]);

  useEffect(() => {
    fetchAiPhoneCustomerDepartments()
      .then(setDepartments)
      .catch(() => setDepartments([]));
  }, []);

  const columns = [
    {
      title: "客户",
      dataIndex: "customerName",
      width: 180,
      render: (_: unknown, record: AiPhoneCustomerItem) => (
        <div className="flex min-w-[150px] items-center gap-2">
          <div className="flex size-8 shrink-0 items-center justify-center rounded-md bg-blue-50 text-blue-600">
            <UserRound size={16} />
          </div>
          <div className="min-w-0">
            <div className="truncate font-medium text-slate-900">
              {displayText(record.customerName)}
            </div>
            <div className="truncate text-xs text-slate-500">
              {displayText(record.customerPhone)}
            </div>
          </div>
        </div>
      ),
    },
    {
      title: "状态",
      dataIndex: "customerStatus",
      width: 110,
      render: (value: string | null) => (
        <Tag color="blue">{statusLabel(value)}</Tag>
      ),
    },
    {
      title: "来源",
      dataIndex: "source",
      width: 120,
      render: (value: string | null) => sourceLabel(value),
    },
    {
      title: "所属员工",
      dataIndex: "employeeName",
      width: 140,
      render: (_: unknown, record: AiPhoneCustomerItem) => (
        <UserProfilePopover
          userId={record.localUserId || undefined}
          name={record.employeeName || undefined}
          compact
        />
      ),
    },
    {
      title: "所属部门",
      dataIndex: "departmentName",
      width: 180,
      render: displayText,
    },
    {
      title: "标签",
      dataIndex: "tags",
      width: 220,
      render: (tags?: string[]) => (
        <Space size={4} wrap>
          {(tags || []).slice(0, 3).map((tag) => (
            <Tag key={tag}>{tag}</Tag>
          ))}
          {tags && tags.length > 3 ? <Tag>+{tags.length - 3}</Tag> : null}
        </Space>
      ),
    },
    {
      title: "意向项目",
      dataIndex: "interestItems",
      width: 220,
      render: (items?: string[]) => (
        <Space size={4} wrap>
          {(items || []).slice(0, 3).map((item) => (
            <Tag key={item} color="green">
              {item}
            </Tag>
          ))}
          {items && items.length > 3 ? <Tag>+{items.length - 3}</Tag> : null}
        </Space>
      ),
    },
    {
      title: "创建人",
      dataIndex: "creatorName",
      width: 140,
      render: (_: unknown, record: AiPhoneCustomerItem) => (
        <UserProfilePopover
          userId={record.creatorLocalUserId || undefined}
          name={record.creatorName || undefined}
          compact
        />
      ),
    },
    {
      title: "创建时间",
      dataIndex: "thirdCreatedAt",
      width: 170,
      render: formatDateTime,
    },
    {
      title: "分配时间",
      dataIndex: "assignedAt",
      width: 170,
      render: formatDateTime,
    },
    {
      title: "详情同步",
      dataIndex: "basicDetailSyncedAt",
      width: 170,
      render: (_: unknown, record: AiPhoneCustomerItem) => (
        <div className="text-xs leading-5 text-slate-600">
          <div>资料：{formatDateTime(record.basicDetailSyncedAt)}</div>
          <div>跟进：{formatDateTime(record.followDetailSyncedAt)}</div>
        </div>
      ),
    },
    {
      title: "操作",
      key: "actions",
      width: 190,
      render: (_: unknown, record: AiPhoneCustomerItem) => (
        <div className="prototype-table-actions">
          <Button
            size="small"
            color="default"
            variant="filled"
            icon={<Eye size={14} />}
            onClick={() => void openDetail(record)}
          >
            详情
          </Button>
          <PermissionControl permission="ai-phone:customer:sync-crm">
            <Button
              size="small"
              color="default"
              variant="filled"
              icon={<UploadCloud size={14} />}
              loading={syncingCrm}
              onClick={() => void syncToCrm(record)}
            >
              同步CRM
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      {contextHolder}
      <PageHeader
        title="AI客户管理"
        actions={
          <PermissionControl permission="ai-phone:customer:sync-crm">
            <Button
              type="primary"
              icon={<UploadCloud size={16} />}
              loading={syncingCrm}
              onClick={() => void syncToCrm()}
            >
              同步到CRM
            </Button>
          </PermissionControl>
        }
      />
      <div className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-3">
          {[
            ["客户总数", stats.totalCount || total || 0],
            ["资料待补齐", stats.missingBasicDetailCount || 0],
            ["跟进待补齐", stats.missingFollowDetailCount || 0],
          ].map(([label, value], index) => (
            <div
              key={label}
              className={`rounded-md border px-4 py-3 ${index === 0 ? "border-blue-100 bg-blue-50" : index === 1 ? "border-amber-100 bg-amber-50" : "border-emerald-100 bg-emerald-50"}`}
            >
              <div className="text-xs text-slate-500">{label}</div>
              <div className="mt-1 text-xl font-semibold text-slate-900">
                {value}
              </div>
            </div>
          ))}
        </div>
        <div className="rounded-md border border-slate-200 bg-white p-4">
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <Input
              allowClear
              className="w-[240px]"
              prefix={<Search size={15} />}
              placeholder="搜索客户/手机号/员工"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              onPressEnter={() => {
                setPage(1);
                void loadData({ page: 1 });
              }}
            />
            <Input
              allowClear
              className="w-[180px]"
              placeholder="标签/意向项目"
              value={tagKeyword}
              onChange={(event) => setTagKeyword(event.target.value)}
              onPressEnter={() => {
                setPage(1);
                void loadData({ page: 1 });
              }}
            />
            <Input
              allowClear
              className="w-[160px]"
              placeholder="所属人"
              value={ownerKeyword}
              onChange={(event) => setOwnerKeyword(event.target.value)}
              onPressEnter={() => {
                setPage(1);
                void loadData({ page: 1 });
              }}
            />
            <Input
              allowClear
              className="w-[160px]"
              placeholder="创建人"
              value={creatorKeyword}
              onChange={(event) => setCreatorKeyword(event.target.value)}
              onPressEnter={() => {
                setPage(1);
                void loadData({ page: 1 });
              }}
            />
            <Select
              allowClear
              showSearch
              className="w-[220px]"
              placeholder="搜索组织架构"
              value={departmentExternalId}
              optionFilterProp="label"
              onChange={(value) => {
                setDepartmentExternalId(value);
                setPage(1);
              }}
              options={departmentOptions}
            />
            <Select
              allowClear
              className="w-[150px]"
              placeholder="客户状态"
              value={customerStatus}
              onChange={(value) => {
                setCustomerStatus(value);
                setPage(1);
              }}
              options={Object.entries(CUSTOMER_STATUS_LABELS).map(
                ([value, label]) => ({ value, label }),
              )}
            />
            <RangePicker
              value={dateRange}
              onChange={(value) => setDateRange(value as [Dayjs, Dayjs] | null)}
            />
            <Button
              type="primary"
              icon={<Search size={16} />}
              onClick={() => {
                setPage(1);
                void loadData({ page: 1 });
              }}
            >
              查询
            </Button>
            <Button
              icon={<RefreshCcw size={16} />}
              onClick={() => {
                setKeyword("");
                setDepartmentExternalId(undefined);
                setCustomerStatus(undefined);
                setTagKeyword("");
                setOwnerKeyword("");
                setCreatorKeyword("");
                setDateRange(null);
                setPage(1);
                void loadData({
                  keyword: "",
                  departmentExternalId: undefined,
                  customerStatus: undefined,
                  tagKeyword: "",
                  ownerKeyword: "",
                  creatorKeyword: "",
                  dateRange: null,
                  page: 1,
                });
              }}
            >
              重置
            </Button>
          </div>
          <DataTable<AiPhoneCustomerItem>
            rowKey={(record) => String(record.id)}
            columns={columns}
            dataSource={items}
            loading={loading}
            pagination={{
              current: page,
              pageSize,
              total,
              showSizeChanger: true,
              onChange: (nextPage, nextPageSize) => {
                setPage(nextPage);
                setPageSize(nextPageSize);
              },
            }}
          />
        </div>
      </div>
      <Drawer
        open={Boolean(detail)}
        width="94vw"
        title={null}
        loading={detailLoading}
        styles={{ body: { padding: 0 }, header: { display: "none" } }}
        onClose={() => setDetail(null)}
      >
        {detail ? <AiCustomerDetailView detail={detail} /> : null}
      </Drawer>
    </div>
  );
}
