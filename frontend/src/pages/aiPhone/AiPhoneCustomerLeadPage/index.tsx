import { useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import dayjs, { type Dayjs } from "dayjs";
import {
  Button,
  DatePicker,
  Dropdown,
  Form,
  Input,
  Modal,
  Spin,
  Tabs,
  Tag,
  message,
} from "antd";
import type { MenuProps, TableColumnsType } from "antd";
import { useNavigate } from "react-router-dom";
import {
  Edit,
  Eye,
  History,
  Inbox,
  ListChecks,
  MoreHorizontal,
  Plus,
  RefreshCcw,
  RotateCcw,
  Search,
  Send,
  Trash2,
  UploadCloud,
  UserCheck,
  UserRound,
} from "lucide-react";
import { fetchUsers, type UserListItem } from "@/api/auth";
import {
  confirmCDeal,
  fetchAiPhoneCustomerLeadOwnerOptions,
  fetchCFieldOptions,
  createCCustomer,
  fetchCCrmMetaOptions,
  type CConfirmDealPayload,
  type COrderItem,
  type CCustomerFormPayload,
  type CCustomerItem,
  type FieldOptionGroups,
  fetchSystemTagOptions,
  type SystemTagOptionGroup,
  type CCrmMetaOptions,
} from "@/api/crm";
import {
  assignAiPhoneCustomerLeads,
  claimAiPhoneCustomerLeads,
  checkAiPhoneCustomerLeadConsistency,
  createAiPhonePendingCustomer,
  deleteAiPhoneCustomerLeads,
  fetchAiPhoneCustomerDetail,
  fetchAiPhoneCustomerLeadDepartments,
  fetchAiPhoneCustomerLeads,
  fetchAiPhoneCustomerChannels,
  fetchAiPhoneCustomerSyncLogs,
  fetchAiPhonePendingCustomerFormOptions,
  fetchAiPhonePendingCustomerImportHistories,
  importAiPhonePendingCustomers,
  recycleAiPhoneCustomerLeads,
  syncAiPhoneAllCustomersForLeads,
  syncAiPhoneAllCustomersFullRepair,
  syncAiPhoneCustomerDetail,
  syncAiPhoneCustomerDetailsForLeads,
  updateAiPhoneCustomerLead,
  type AiPhoneCustomerDetail,
  type AiPhoneCustomerLeadItem,
  type AiPhoneCustomerChannelItem,
  type AiPhoneCustomerSyncLogItem,
  type AiPhoneDepartmentItem,
  type AiPhonePendingCustomerFormOptions,
  type AiPhonePendingCustomerImportHistoryItem,
  type AiPhonePendingCustomerImportRecordItem,
} from "@/api/aiPhone";
import type { FileAsset } from "@/api/storage";
import DataTable from "@/components/DataTable";
import FileUploader from "@/components/FileUploader";
import MaskedCopyText from "@/components/MaskedCopyText";
import PageHeader from "@/components/PageHeader";
import PrototypeTabs from "@/components/PrototypeTabs";
import Select from "@/components/Select";
import PermissionControl from "@/components/auth/PermissionControl";
import useAuth from "@/components/auth/useAuth";
import { hasPermission } from "@/components/auth/permission";
import MetricCard from "@/components/crm/MetricCard";
import UserProfilePopover from "@/components/UserProfilePopover";
import { buildSearchText } from "@/components/Select/search";
import { formatDateTime } from "@/utils/date";
import { ConfirmDealModal } from "@/pages/crm/cCrmShared";
import { CustomerFormModal } from "@/pages/crm/cCrmShared";
import ChinaumsPaymentModal from "@/pages/crm/components/ChinaumsPaymentModal";
import { orderForAutoOnlinePayment } from "@/pages/crm/cOrderActions";
import { showCOrderHeadTeacherWechatModal } from "@/pages/crm/cOrderEffectiveNotice";
import AiCustomerDetailView from "../components/AiCustomerDetailView";
import "@/styles/common.css";

const { RangePicker } = DatePicker;

type LeadView = "pending" | "assigned" | "pool";
type ActionMode = "assign" | "recycle";
type DateRangeValue = [Dayjs, Dayjs] | null;

const CREATED_RANGE_OPTIONS = [
  { key: "today", label: "今日" },
  { key: "week", label: "本周" },
  { key: "month", label: "本月" },
  { key: "quarter", label: "本季度" },
  { key: "year", label: "今年" },
] as const;
type CreatedRangeShortcutKey = (typeof CREATED_RANGE_OPTIONS)[number]["key"];
type CreatedRangeKey = "all" | CreatedRangeShortcutKey | undefined;

const STATUS_LABELS: Record<string, string> = {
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

const SYNC_TYPE_LABELS: Record<string, string> = {
  INCREMENTAL: "增量同步",
  CONSISTENCY_CHECK: "数量校验同步",
  HISTORY_REPAIR: "历史补齐",
  DETAIL_REPAIR: "详情补齐",
};

const SYNC_STATUS_LABELS: Record<string, { text: string; color: string }> = {
  SUCCESS: { text: "成功", color: "green" },
  PARTIAL: { text: "部分成功", color: "orange" },
  FAILED: { text: "失败", color: "red" },
};

function displayText(value?: string | number | null) {
  return value === undefined || value === null || value === "" ? "-" : String(value);
}

function statusLabel(value?: string | null) {
  if (!value) return "未跟进";
  return STATUS_LABELS[value] || value;
}

function sourceLabel(value?: string | null) {
  if (!value) return "-";
  return SOURCE_LABELS[value] || value;
}

function optionText(value?: string | number | null) {
  return value === undefined || value === null ? "" : String(value).trim();
}

function optionFieldText(source: Record<string, unknown>, keys: string[]) {
  for (const key of keys) {
    const value = source[key];
    if (typeof value === "string" || typeof value === "number") {
      const text = optionText(value);
      if (text) return text;
    }
  }
  return "";
}

function normalizeInterestOption(item: unknown) {
  if (typeof item === "string" || typeof item === "number") {
    const text = optionText(item);
    return text ? { value: text, label: text, searchText: buildSearchText(text, text) } : null;
  }

  if (!item || typeof item !== "object") {
    return null;
  }

  const source = item as Record<string, unknown>;
  const label = optionFieldText(source, [
    "label",
    "name",
    "text",
    "title",
    "optionName",
    "itemName",
    "dictLabel",
    "projectName",
    "value",
    "id",
    "autoId",
  ]);
  const value = optionFieldText(source, [
    "value",
    "id",
    "autoId",
    "optionValue",
    "code",
    "key",
    "optionName",
    "name",
    "label",
  ]) || label;

  if (!value || !label) return null;

  const searchText = buildSearchText(
    [
      label,
      value,
      optionFieldText(source, ["pinyin", "py", "shortName", "projectCode", "code"]),
    ].filter(Boolean).join(" "),
    value,
  );
  return { value, label, searchText };
}

function preferReadableStatusValue(currentValue: string, nextValue: string, label: string) {
  if (nextValue === label && currentValue !== label) return nextValue;
  if (/^[\u4e00-\u9fa5]+$/.test(nextValue) && !/^[\u4e00-\u9fa5]+$/.test(currentValue)) return nextValue;
  return currentValue;
}

function createdRangeFor(key: CreatedRangeShortcutKey): DateRangeValue {
  const now = dayjs();
  if (key === "today") return [now.startOf("day"), now.endOf("day")];
  if (key === "week") {
    const start = now.startOf("day").subtract((now.day() + 6) % 7, "day");
    return [start, start.add(6, "day").endOf("day")];
  }
  if (key === "month") return [now.startOf("month"), now.endOf("month")];
  if (key === "quarter") {
    const quarterStartMonth = Math.floor(now.month() / 3) * 3;
    const start = now.month(quarterStartMonth).startOf("month");
    return [start, start.add(2, "month").endOf("month")];
  }
  return [now.startOf("year"), now.endOf("year")];
}

function compactTags(values?: string[] | null, color?: string) {
  if (!values?.length) {
    return <span className="text-slate-400">-</span>;
  }
  return (
    <div className="flex flex-wrap gap-1">
      {values.slice(0, 2).map((value) => (
        <Tag key={value} color={color}>
          {value}
        </Tag>
      ))}
      {values.length > 2 ? <Tag>+{values.length - 2}</Tag> : null}
    </div>
  );
}

function pendingStatsCards(stats: Record<string, number>, total: number) {
  return [
    ["客户总数", stats.total || total || 0, "text-slate-900"],
    ["待分配客户", stats.pending || 0, "text-amber-600"],
    ["已分配客户", stats.assigned || 0, "text-blue-600"],
    ["公海池", stats.pool || 0, "text-emerald-600"],
  ] as const;
}

function PendingImportHistoryTable({
  loading,
  items,
  page,
  pageSize,
  total,
  onPageChange,
  onViewDetail,
}: {
  loading: boolean;
  items: AiPhonePendingCustomerImportHistoryItem[];
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (nextPage: number, nextPageSize: number) => void;
  onViewDetail: (task: AiPhonePendingCustomerImportHistoryItem) => void;
}) {
  const columns: TableColumnsType<AiPhonePendingCustomerImportHistoryItem> = [
    { title: "导入时间", dataIndex: "startAt", width: 170, render: formatDateTime },
    { title: "导入类型", dataIndex: "typeText", width: 120, render: displayText },
    {
      title: "导入状态",
      dataIndex: "statusText",
      width: 120,
      render: (value, record) => {
        const statusText = String(value || record.status || "-");
        const isFailed = (record.failNum || 0) > 0;
        return <Tag color={isFailed ? "orange" : "blue"}>{statusText}</Tag>;
      },
    },
    { title: "成功数", dataIndex: "successNum", width: 90, render: displayText },
    { title: "失败数", dataIndex: "failNum", width: 90, render: displayText },
    { title: "备注", dataIndex: "remark", width: 220, render: displayText },
    {
      title: "操作",
      key: "actions",
      width: 120,
      render: (_value, record) =>
        (record.failNum || 0) > 0 ? (
          <Button size="small" color="default" variant="filled" onClick={() => onViewDetail(record)}>
            失败详情
          </Button>
        ) : (
          "-"
        ),
    },
  ];

  return (
    <DataTable<AiPhonePendingCustomerImportHistoryItem>
      rowKey={(record) => String(record.importTaskId || record.startAt || Math.random())}
      columns={columns}
      dataSource={items}
      loading={loading}
      pagination={{
        current: page,
        pageSize,
        total,
        showSizeChanger: true,
        onChange: onPageChange,
      }}
    />
  );
}

export default function AiPhoneCustomerLeadPage({
  defaultView = "pending",
}: {
  defaultView?: LeadView;
}) {
  const navigate = useNavigate();
  const [messageApi, contextHolder] = message.useMessage();
  const { user } = useAuth();
  const [createForm] = Form.useForm();
  const [editForm] = Form.useForm();
  const [view, setView] = useState<LeadView>(defaultView);
  const [items, setItems] = useState<AiPhoneCustomerLeadItem[]>([]);
  const [departments, setDepartments] = useState<AiPhoneDepartmentItem[]>([]);
  const [users, setUsers] = useState<UserListItem[]>([]);
  const [customerUsers, setCustomerUsers] = useState<CCrmMetaOptions["customerUsers"]>([]);
  const [customerCurrentUser, setCustomerCurrentUser] = useState<CCrmMetaOptions["currentUser"] | null>(null);
  const [customerOwnerScopeType, setCustomerOwnerScopeType] = useState("SELF");
  const [selectedRowKeys, setSelectedRowKeys] = useState<React.Key[]>([]);
  const [detail, setDetail] = useState<AiPhoneCustomerDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailSyncing, setDetailSyncing] = useState(false);
  const [loading, setLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [consistencyChecking, setConsistencyChecking] = useState(false);
  const [repairSyncing, setRepairSyncing] = useState(false);
  const [detailRepairSyncing, setDetailRepairSyncing] = useState(false);
  const [syncLogOpen, setSyncLogOpen] = useState(false);
  const [syncLogLoading, setSyncLogLoading] = useState(false);
  const [syncLogItems, setSyncLogItems] = useState<AiPhoneCustomerSyncLogItem[]>([]);
  const [syncLogPage, setSyncLogPage] = useState(1);
  const [syncLogPageSize, setSyncLogPageSize] = useState(10);
  const [syncLogTotal, setSyncLogTotal] = useState(0);
  const [actionMode, setActionMode] = useState<ActionMode | null>(null);
  const [actionRecord, setActionRecord] = useState<AiPhoneCustomerLeadItem | null>(null);
  const [ownerId, setOwnerId] = useState<number>();
  const [keyword, setKeyword] = useState("");
  const [departmentExternalId, setDepartmentExternalId] = useState<string>();
  const [customerStatus, setCustomerStatus] = useState<string>();
  const [channelSources, setChannelSources] = useState<string[]>([]);
  const [selectedTag, setSelectedTag] = useState<string>();
  const [selectedInterest, setSelectedInterest] = useState<string>();
  const [ownerEmployeeId, setOwnerEmployeeId] = useState<string>();
  const [createdRangeKey, setCreatedRangeKey] = useState<CreatedRangeKey>("all");
  const [dateRange, setDateRange] = useState<DateRangeValue>(null);
  const [recycledRange, setRecycledRange] = useState<DateRangeValue>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [queryKey, setQueryKey] = useState(0);
  const [total, setTotal] = useState(0);
  const [stats, setStats] = useState<Record<string, number>>({});
  const [formOptions, setFormOptions] = useState<AiPhonePendingCustomerFormOptions>({
    channels: [],
    tags: [],
    followStatuses: [],
    interestFields: [],
  });
  const [customerChannels, setCustomerChannels] = useState<AiPhoneCustomerChannelItem[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [createSubmitting, setCreateSubmitting] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [importTab, setImportTab] = useState<"upload" | "history">("upload");
  const [importFile, setImportFile] = useState<FileAsset[] | undefined>([]);
  const [importSubmitting, setImportSubmitting] = useState(false);
  const [importHistoryLoading, setImportHistoryLoading] = useState(false);
  const [importHistories, setImportHistories] = useState<AiPhonePendingCustomerImportHistoryItem[]>([]);
  const [importHistoryPage, setImportHistoryPage] = useState(1);
  const [importHistoryPageSize, setImportHistoryPageSize] = useState(10);
  const [importHistoryTotal, setImportHistoryTotal] = useState(0);
  const [importDetailOpen, setImportDetailOpen] = useState(false);
  const [importDetailLoading, setImportDetailLoading] = useState(false);
  const [importDetailItems, setImportDetailItems] = useState<AiPhonePendingCustomerImportRecordItem[]>([]);
  const [importDetailPage, setImportDetailPage] = useState(1);
  const [importDetailPageSize, setImportDetailPageSize] = useState(10);
  const [importDetailTotal, setImportDetailTotal] = useState(0);
  const [importDetailTaskId, setImportDetailTaskId] = useState<string>();
  const [editOpen, setEditOpen] = useState(false);
  const [editRecord, setEditRecord] = useState<AiPhoneCustomerLeadItem | null>(null);
  const [editSubmitting, setEditSubmitting] = useState(false);
  const [deleteLoading, setDeleteLoading] = useState(false);
  const [ownerEmployeeItems, setOwnerEmployeeItems] = useState<
    Array<{
      employeeId?: string | number;
      employeeName?: string;
      appNickName?: string;
      appAccount?: string;
      mobile?: string;
      department?: string;
    }>
  >([]);
  const [dealOpen, setDealOpen] = useState(false);
  const [dealRecord, setDealRecord] = useState<AiPhoneCustomerLeadItem | null>(null);
  const [paymentOrder, setPaymentOrder] = useState<COrderItem | null>(null);
  const [dealSubmitting, setDealSubmitting] = useState(false);
  const [dealFieldOptions, setDealFieldOptions] = useState<FieldOptionGroups>({});
  const [customerTagGroups, setCustomerTagGroups] = useState<SystemTagOptionGroup[]>([]);
  const [convertOpen, setConvertOpen] = useState(false);
  const [convertSubmitting, setConvertSubmitting] = useState(false);
  const [convertRecord, setConvertRecord] = useState<AiPhoneCustomerLeadItem | null>(null);
  const consistencyCheckedRef = useRef(false);
  const can = (permission: string) => hasPermission(user, permission);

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

  const userOptions = useMemo(
    () =>
      users
        .filter((item) => item.status !== "DISABLED")
        .map((item) => ({
          value: item.id,
          label: item.realName || item.username,
        })),
    [users],
  );

  const channelOptions = useMemo(
    () =>
      formOptions.channels.map((item) => ({
        value: item.id,
        label: item.channelName || item.channelCode || item.externalId || String(item.id),
      })),
    [formOptions.channels],
  );

  const channelSourceOptions = useMemo(
    () =>
      customerChannels.map((item) => {
        const value = item.name || "";
        const label = item.code ? `${item.name} / ${item.code}` : item.name || "-";
        return {
          value,
          label,
          searchText: buildSearchText([item.name, item.code, value].filter(Boolean).join(" "), value),
        };
      }),
    [customerChannels],
  );

  const tagOptions = useMemo(
    () =>
      formOptions.tags.map((item) => ({
        value: item.id,
        label: item.tagName || item.externalId || String(item.id),
      })),
    [formOptions.tags],
  );

  const tagFilterOptions = useMemo(
    () =>
      formOptions.tags
        .map((item) => item.tagName || item.externalId || "")
        .filter(Boolean)
        .map((value) => ({ value, label: value })),
    [formOptions.tags],
  );

  const customerStatusOptions = useMemo(() => {
    const optionMap = new Map<string, { value: string; label: string; searchText: string }>();
    Object.entries(STATUS_LABELS).forEach(([rawValue, rawLabel]) => {
      const value = optionText(rawValue);
      const label = optionText(rawLabel || rawValue);
      if (!value || !label) return;

      const existing = optionMap.get(label);
      const resolvedValue = existing
        ? preferReadableStatusValue(existing.value, value, label)
        : value;
      optionMap.set(label, {
        value: resolvedValue,
        label,
        searchText: buildSearchText([label, value].filter(Boolean).join(" "), resolvedValue),
      });
    });
    return Array.from(optionMap.values());
  }, []);

  const followStatusOptions = useMemo(
    () => {
      const seen = new Set<string>();
      return formOptions.followStatuses
        .map((item) => {
          const value = item.id;
          const valueKey = optionText(value);
          const name = optionText(item.name);
          const groupName = optionText(item.groupName);
          return {
            value,
            label: name || valueKey,
            searchText: buildSearchText([name, groupName, valueKey].filter(Boolean).join(" "), valueKey),
          };
        })
        .filter((item) => {
          const key = optionText(item.value);
          if (!key || seen.has(key)) {
            return false;
          }
          seen.add(key);
          return true;
        });
    },
    [formOptions.followStatuses],
  );

  const interestField = formOptions.interestFields[0];
  const interestOptions = useMemo(
    () => {
      const seen = new Set<string>();
      return (interestField?.options || [])
        .map(normalizeInterestOption)
        .filter((item): item is { value: string; label: string; searchText: string } => {
          if (!item) return false;
          if (!item.value || seen.has(item.value)) {
            return false;
          }
          seen.add(item.value);
          return true;
        });
    },
    [interestField],
  );
  const interestFilterOptions = useMemo(
    () => {
      const seen = new Set<string>();
      return interestOptions
        .map((item) => {
          const value = item.label || item.value;
          return {
            ...item,
            value,
            searchText: buildSearchText([item.label, item.value].filter(Boolean).join(" "), value),
          };
        })
        .filter((item) => {
          if (!item.value || seen.has(item.value)) {
            return false;
          }
          seen.add(item.value);
          return true;
        });
    },
    [interestOptions],
  );

  const ownerEmployeeOptions = useMemo(
    () => {
      const seen = new Set<string>();
      return ownerEmployeeItems
        .filter((item) => item.employeeId !== undefined && item.employeeId !== null)
        .map((item) => {
          const value = String(item.employeeId);
          const name = item.employeeName || item.appNickName || item.appAccount || value;
          const mobile = item.mobile ? ` / ${item.mobile}` : "";
          const department = item.department ? ` / ${item.department}` : "";
          return { value, label: `${name}${mobile}${department}` };
        })
        .filter((item) => {
          if (seen.has(item.value)) {
            return false;
          }
          seen.add(item.value);
          return true;
        });
    },
    [ownerEmployeeItems],
  );

  async function loadAiPhoneEmployeeOptions() {
    const pageSizeForOptions = 100;
    const firstPage = await fetchAiPhoneCustomerLeadOwnerOptions({ page: 1, pageSize: pageSizeForOptions });
    const mergedItems = [...(firstPage.items || [])];
    const totalPages = Math.ceil((firstPage.total || mergedItems.length) / pageSizeForOptions);
    for (let nextPage = 2; nextPage <= totalPages; nextPage += 1) {
      const response = await fetchAiPhoneCustomerLeadOwnerOptions({
        page: nextPage,
        pageSize: pageSizeForOptions,
      });
      mergedItems.push(...(response.items || []));
    }
    setOwnerEmployeeItems(mergedItems);
  }

  async function loadData(nextPage = page, nextPageSize = pageSize) {
    setLoading(true);
    try {
      const response = await fetchAiPhoneCustomerLeads({
        view,
        keyword,
        departmentExternalId,
        customerStatus,
        sources: channelSources,
        tag: selectedTag,
        interestItem: selectedInterest,
        ownerEmployeeId,
        startTime: dateRange?.[0]?.startOf("day").toISOString(),
        endTime: dateRange?.[1]?.endOf("day").toISOString(),
        recycledStartTime: recycledRange?.[0]?.startOf("day").toISOString(),
        recycledEndTime: recycledRange?.[1]?.endOf("day").toISOString(),
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(response.items || []);
      setTotal(response.total || 0);
      setStats(response.stats || {});
      setSelectedRowKeys([]);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载AI手机客户列表失败");
    } finally {
      setLoading(false);
    }
  }

  async function loadPendingFormOptions() {
    try {
      const response = await fetchAiPhonePendingCustomerFormOptions();
      setFormOptions(response);
    } catch {
      setFormOptions({ channels: [], tags: [], followStatuses: [], interestFields: [] });
    }
  }

  async function loadCustomerChannels() {
    const pageSizeForOptions = 100;
    try {
      const firstPage = await fetchAiPhoneCustomerChannels({ page: 1, pageSize: pageSizeForOptions });
      const mergedItems = [...(firstPage.items || [])];
      const totalPages = Math.ceil((firstPage.total || mergedItems.length) / pageSizeForOptions);
      for (let nextPage = 2; nextPage <= totalPages; nextPage += 1) {
        const response = await fetchAiPhoneCustomerChannels({
          page: nextPage,
          pageSize: pageSizeForOptions,
        });
        mergedItems.push(...(response.items || []));
      }
      setCustomerChannels(mergedItems);
    } catch {
      setCustomerChannels([]);
    }
  }

  async function openDetail(record: AiPhoneCustomerLeadItem) {
    if (detailLoading) return;
    setDetailLoading(true);
    try {
      setDetail(await fetchAiPhoneCustomerDetail(record.id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载客户详情失败");
    } finally {
      setDetailLoading(false);
    }
  }

  async function syncCurrentCustomerDetail() {
    if (!detail?.customer?.id || detailSyncing) return;
    const customerId = detail.customer.id;
    setDetailSyncing(true);
    try {
      const result = await syncAiPhoneCustomerDetail(customerId);
      messageApi.success(
        `同步完成：基础资料${result.basicSynced ? "成功" : "失败"}，跟进记录${result.followSynced ? "成功" : "失败"}，新增${result.followCreatedCount || 0}条，更新${result.followUpdatedCount || 0}条`,
      );
      setDetail(await fetchAiPhoneCustomerDetail(customerId));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "同步客户详情失败");
    } finally {
      setDetailSyncing(false);
    }
  }

  function selectedCustomerIds() {
    return selectedRowKeys.map((key) => Number(key)).filter(Boolean);
  }

  function openAction(mode: ActionMode, record?: AiPhoneCustomerLeadItem) {
    setActionMode(mode);
    setActionRecord(record || null);
    setOwnerId(undefined);
  }

  function openEdit(record: AiPhoneCustomerLeadItem) {
    setEditRecord(record);
    setEditOpen(true);
  }

  function openDeal(record: AiPhoneCustomerLeadItem) {
    setDealRecord(record);
    setDealOpen(true);
  }

  function openConvertCustomer(record: AiPhoneCustomerLeadItem) {
    setConvertRecord(record);
    setConvertOpen(true);
  }

  function buildCustomerInitialValues(record: AiPhoneCustomerLeadItem): CCustomerItem {
    return {
      id: record.id,
      customerName: record.customerName || "",
      phone: record.customerPhone || undefined,
      customerType: undefined,
      ownerId: record.ownerId || undefined,
      ownerName: record.ownerName || undefined,
      sex: undefined,
      age: undefined,
      wechat: undefined,
      city: undefined,
      address: undefined,
      email: undefined,
      companyName: undefined,
      education: undefined,
      lifecycleStage: undefined,
      sourceCode: record.source || undefined,
      status: "ACTIVE",
      tags: [],
      lastFollowTime: record.lastFollowAt || undefined,
      nextFollowTime: undefined,
      remark: record.remark || undefined,
      createdAt: record.thirdCreatedAt || undefined,
      updatedAt: record.lastSyncedAt || undefined,
    };
  }

  async function submitAction() {
    if (!actionMode) return;
    const customerIds = actionRecord ? [actionRecord.id] : selectedCustomerIds();
    if (!customerIds.length) {
      messageApi.warning("请先选择客户");
      return;
    }
    setActionLoading(true);
    try {
      if (actionMode === "assign") {
        if (!ownerId) {
          messageApi.warning("请选择负责人");
          return;
        }
        const result = await assignAiPhoneCustomerLeads({ customerIds, ownerId, view });
        messageApi.success(`分配成功 ${result.assignedCount || 0} 条`);
      } else {
        const result = await recycleAiPhoneCustomerLeads({ customerIds, view });
        messageApi.success(`回收成功 ${result.recycledCount || 0} 条`);
      }
      setActionMode(null);
      setPage(1);
      void loadData(1, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "操作失败");
    } finally {
      setActionLoading(false);
    }
  }

  async function claimSelected(record?: AiPhoneCustomerLeadItem) {
    const customerIds = record ? [record.id] : selectedCustomerIds();
    if (!customerIds.length) {
      messageApi.warning("请先选择客户");
      return;
    }
    setActionLoading(true);
    try {
      const result = await claimAiPhoneCustomerLeads({ customerIds });
      const failedText = result.failedCount ? `，失败 ${result.failedCount} 条` : "";
      messageApi.success(`领取成功 ${result.claimedCount || 0} 条${failedText}`);
      setPage(1);
      void loadData(1, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "领取失败");
    } finally {
      setActionLoading(false);
    }
  }

  async function submitEditCustomer() {
    if (!editRecord) return;
    try {
      const values = await editForm.validateFields();
      setEditSubmitting(true);
      await updateAiPhoneCustomerLead(editRecord.id, {
        view,
        customerName: values.customerName,
        channelId: values.channelId,
        tagIds: values.tagIds || [],
        interestValues: values.interestValues || [],
        followStatusId: values.followStatusId,
        remark: values.remark,
      });
      messageApi.success("编辑成功，已同步AI后台");
      setEditOpen(false);
      setEditRecord(null);
      editForm.resetFields();
      void loadData(page, pageSize);
    } catch (error) {
      if ((error as { errorFields?: unknown[] })?.errorFields) {
        return;
      }
      messageApi.error(error instanceof Error ? error.message : "编辑客户失败");
    } finally {
      setEditSubmitting(false);
    }
  }

  function deleteCustomers(record?: AiPhoneCustomerLeadItem) {
    const customerIds = record ? [record.id] : selectedCustomerIds();
    if (!customerIds.length) {
      messageApi.warning("请先选择客户");
      return;
    }
    if (view === "assigned") {
      messageApi.warning("已分配客户暂不支持删除，请先回收至公海");
      return;
    }
    Modal.confirm({
      title: "删除AI手机客户",
      content: `确认删除选中的 ${customerIds.length} 条客户吗？删除会同步到AI后台。`,
      okText: "删除",
      okButtonProps: { danger: true },
      cancelText: "取消",
      onOk: async () => {
        setDeleteLoading(true);
        try {
          const result = await deleteAiPhoneCustomerLeads({ customerIds, view });
          messageApi.success(`删除成功 ${result.deletedCount || 0} 条`);
          setPage(1);
          void loadData(1, pageSize);
        } catch (error) {
          messageApi.error(error instanceof Error ? error.message : "删除客户失败");
        } finally {
          setDeleteLoading(false);
        }
      },
    });
  }

  function openPendingAssignSelected() {
    const customerIds = selectedCustomerIds();
    if (!customerIds.length) {
      messageApi.warning("请先选择待分配客户");
      return;
    }
    openAction("assign");
  }

  async function syncAllCustomers() {
    setSyncing(true);
    try {
      const result = await syncAiPhoneAllCustomersForLeads({
        view,
        pageSize: 100,
        maxPages: 200,
        pageConcurrency: 5,
        basicDetailLimit: 0,
        followDetailLimit: 0,
      });
      const viewLabel = view === "assigned" ? "已分配客户" : view === "pool" ? "公海池客户" : "待分配客户";
      messageApi.success(
        `${viewLabel}同步完成：三方${result.thirdPartyTotal || 0}条，本地${result.localTotalAfter || 0}条，新增${result.createdCount || 0}条，更新${result.updatedCount || 0}条`,
      );
      setPage(1);
      void loadData(1, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "同步客户失败");
    } finally {
      setSyncing(false);
    }
  }

  async function checkCustomerMenuConsistency() {
    if (consistencyCheckedRef.current || !can("crm:ai-customer-lead:sync")) {
      return;
    }
    consistencyCheckedRef.current = true;
    setConsistencyChecking(true);
    try {
      const result = await checkAiPhoneCustomerLeadConsistency({
        views: ["pending", "assigned", "pool"],
        pageSize: 100,
        maxPages: 200,
        pageConcurrency: 5,
        detailConcurrency: 3,
      });
      if (result.syncedCount > 0) {
        const syncedLabels = result.items
          .filter((item) => item.synced)
          .map((item) => (item.view === "assigned" ? "已分配客户" : item.view === "pool" ? "公海池" : "待分配客户"));
        messageApi.success(`客户数量不一致，已同步：${syncedLabels.join("、")}`);
        setPage(1);
        void loadData(1, pageSize);
      }
    } catch (error) {
      consistencyCheckedRef.current = false;
      messageApi.error(error instanceof Error ? error.message : "校验客户数量失败");
    } finally {
      setConsistencyChecking(false);
    }
  }

  async function repairAllCustomers() {
    Modal.confirm({
      title: "历史补齐",
      content: "将从三方重新分页拉取当前列表客户并更新本地缓存。",
      okText: "开始补齐",
      cancelText: "取消",
      onOk: async () => {
        setRepairSyncing(true);
        try {
          const result = await syncAiPhoneAllCustomersFullRepair({
            pageSize: 100,
            maxPages: 200,
            pageConcurrency: 5,
            basicDetailLimit: 0,
            followDetailLimit: 0,
          });
          messageApi.success(
            `历史补齐完成：三方${result.thirdPartyTotal || 0}条，本地${result.localTotalAfter || 0}条，新增${result.createdCount || 0}条，更新${result.updatedCount || 0}条`,
          );
          setPage(1);
          void loadData(1, pageSize);
          if (syncLogOpen) {
            void loadSyncLogs(1, syncLogPageSize);
          }
        } catch (error) {
          messageApi.error(error instanceof Error ? error.message : "历史补齐失败");
        } finally {
          setRepairSyncing(false);
        }
      },
    });
  }

  async function repairCustomerDetails() {
    Modal.confirm({
      title: "详情补齐",
      content: "将分批补齐当前列表客户的基础详情和跟进详情，本次默认处理50个客户。",
      okText: "开始补齐",
      cancelText: "取消",
      onOk: async () => {
        setDetailRepairSyncing(true);
        try {
          const result = await syncAiPhoneCustomerDetailsForLeads({
            limit: 50,
            detailConcurrency: 3,
            detailTtlHours: 24,
          });
          messageApi.success(
            `详情补齐完成：基础详情成功${result.basicDetailSyncedCount || 0}条，跟进详情成功${result.followDetailSyncedCount || 0}条，失败${result.failedCount || 0}条`,
          );
          void loadData(page, pageSize);
        } catch (error) {
          messageApi.error(error instanceof Error ? error.message : "详情补齐失败");
        } finally {
          setDetailRepairSyncing(false);
        }
      },
    });
  }

  async function loadSyncLogs(nextPage = syncLogPage, nextPageSize = syncLogPageSize) {
    setSyncLogLoading(true);
    try {
      const response = await fetchAiPhoneCustomerSyncLogs({
        page: nextPage,
        pageSize: nextPageSize,
      });
      setSyncLogItems(response.items || []);
      setSyncLogTotal(response.total || 0);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载同步日志失败");
    } finally {
      setSyncLogLoading(false);
    }
  }

  function openSyncLogs() {
    setSyncLogOpen(true);
    setSyncLogPage(1);
    void loadSyncLogs(1, syncLogPageSize);
  }

  async function loadImportHistories(nextPage = importHistoryPage, nextPageSize = importHistoryPageSize) {
    setImportHistoryLoading(true);
    try {
      const response = await fetchAiPhonePendingCustomerImportHistories({
        page: nextPage,
        pageSize: nextPageSize,
      });
      setImportHistories(response.items || []);
      setImportHistoryTotal(response.total || 0);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载导入历史失败");
    } finally {
      setImportHistoryLoading(false);
    }
  }

  async function openImportDetail(record: AiPhonePendingCustomerImportHistoryItem, nextPage = 1, nextPageSize = importDetailPageSize) {
    const taskId = String(record.importTaskId || "");
    if (!taskId) return;
    setImportDetailTaskId(taskId);
    setImportDetailOpen(true);
    setImportDetailLoading(true);
    try {
      const response = await fetchAiPhonePendingCustomerImportHistories({
        page: importHistoryPage,
        pageSize: importHistoryPageSize,
        detailPage: nextPage,
        detailPageSize: nextPageSize,
        importTaskId: taskId,
      });
      setImportDetailItems(response.detail?.items || []);
      setImportDetailTotal(response.detail?.total || 0);
      setImportDetailPage(nextPage);
      setImportDetailPageSize(nextPageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载失败详情失败");
    } finally {
      setImportDetailLoading(false);
    }
  }

  function resetFilters() {
    setKeyword("");
    setDepartmentExternalId(undefined);
    setCustomerStatus(undefined);
    setChannelSources([]);
    setSelectedTag(undefined);
    setSelectedInterest(undefined);
    setOwnerEmployeeId(undefined);
    setCreatedRangeKey("all");
    setDateRange(null);
    setRecycledRange(null);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  }

  function search() {
    setPage(1);
    setQueryKey((previous) => previous + 1);
  }

  function applyCreatedRangeShortcut(key: CreatedRangeShortcutKey) {
    setCreatedRangeKey(key);
    setDateRange(createdRangeFor(key));
    setPage(1);
    setQueryKey((previous) => previous + 1);
  }

  function applyCreatedRangeAll() {
    setCreatedRangeKey("all");
    setDateRange(null);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  }

  async function submitCreateCustomer() {
    try {
      const values = await createForm.validateFields();
      setCreateSubmitting(true);
      const result = await createAiPhonePendingCustomer({
        customerName: values.customerName,
        customerPhone: values.customerPhone,
        channelId: values.channelId,
        tagIds: values.tagIds || [],
        interestValues: values.interestValues || [],
      });
      messageApi.success(
        result.createdCustomer?.customerName
          ? `创建成功：${result.createdCustomer.customerName}`
          : "创建成功",
      );
      setCreateOpen(false);
      createForm.resetFields();
      setPage(1);
      void loadData(1, pageSize);
    } catch (error) {
      if ((error as { errorFields?: unknown[] })?.errorFields) {
        return;
      }
      messageApi.error(error instanceof Error ? error.message : "创建客户失败");
    } finally {
      setCreateSubmitting(false);
    }
  }

  async function submitImportCustomers() {
    const fileUrl = importFile?.[0]?.url;
    if (!fileUrl) {
      messageApi.warning("请先上传导入文件");
      return;
    }
    setImportSubmitting(true);
    try {
      const result = await importAiPhonePendingCustomers({ fileUrl });
      messageApi.success(result.message || "导入任务已提交");
      setImportFile([]);
      setImportTab("history");
      void loadImportHistories(1, importHistoryPageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "批量导入失败");
    } finally {
      setImportSubmitting(false);
    }
  }

  async function submitDeal(payload: CConfirmDealPayload) {
    setDealSubmitting(true);
    try {
      const result = await confirmCDeal(payload);
      const autoPaymentOrder = can("crm:c-deal:pay")
        ? orderForAutoOnlinePayment(result.order, payload, result.requiresApproval)
        : null;
      showCOrderHeadTeacherWechatModal(result.order);
      messageApi.success(result.requiresApproval ? "成交已添加，合同待审批" : autoPaymentOrder ? "成交已添加，已进入在线支付" : "成交已添加，电子合同已生成");
      setDealOpen(false);
      setDealRecord(null);
      if (autoPaymentOrder) {
        setPaymentOrder(autoPaymentOrder);
      } else {
        navigate("/crm/deals", {
          state: { openOrder: result.order },
        });
      }
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "发起成交失败");
    } finally {
      setDealSubmitting(false);
    }
  }

  async function submitConvertCustomer(payload: CCustomerFormPayload) {
    setConvertSubmitting(true);
    try {
      const result = await createCCustomer(payload);
      messageApi.success(result.customerName ? `已转客户：${result.customerName}` : "已转客户");
      setConvertOpen(false);
      setConvertRecord(null);
      void loadData(page, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "转客户失败");
    } finally {
      setConvertSubmitting(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, [view, page, pageSize, queryKey]);

  useEffect(() => {
    void checkCustomerMenuConsistency();
  }, [user]);

  useEffect(() => {
    fetchAiPhoneCustomerLeadDepartments().then(setDepartments).catch(() => setDepartments([]));
    loadAiPhoneEmployeeOptions().catch(() => setOwnerEmployeeItems([]));
    fetchUsers().then((response) => setUsers(response.items || [])).catch(() => setUsers([]));
    fetchCFieldOptions().then(setDealFieldOptions).catch(() => setDealFieldOptions({}));
    fetchCCrmMetaOptions()
      .then((meta) => {
        setCustomerUsers(meta.customerUsers || []);
        setCustomerCurrentUser(meta.currentUser || null);
        setCustomerOwnerScopeType(meta.customerOwnerScopeType || "SELF");
      })
      .catch(() => {
        setCustomerUsers([]);
        setCustomerCurrentUser(null);
        setCustomerOwnerScopeType("SELF");
      });
    fetchSystemTagOptions("CUSTOMER").then(setCustomerTagGroups).catch(() => setCustomerTagGroups([]));
    void loadPendingFormOptions();
    void loadCustomerChannels();
  }, []);

  useEffect(() => {
    if (importOpen && importTab === "history") {
      void loadImportHistories(1, importHistoryPageSize);
    }
  }, [importOpen, importTab]);

  useEffect(() => {
    if (!editOpen || !editRecord) {
      return;
    }
    editForm.setFieldsValue({
      customerName: editRecord.customerName || "",
      channelId: editRecord.channelId ?? undefined,
      followStatusId: editRecord.followStatusId ?? undefined,
      interestValues: editRecord.interestItems || [],
      tagIds: editRecord.tagIds || [],
      remark: editRecord.remark || "",
    });
  }, [editForm, editOpen, editRecord]);

  const actionColumnWidth = view === "assigned" ? 260 : view === "pool" ? 360 : 430;
  const tableScrollX = 1770 + actionColumnWidth;

  const columns: TableColumnsType<AiPhoneCustomerLeadItem> = [
    {
      title: "客户姓名",
      dataIndex: "customerName",
      width: 180,
      render: (_value, record) => {
        return (
          <div className="flex min-w-[150px] items-center gap-2">
            <div className="flex size-8 shrink-0 items-center justify-center rounded-md bg-blue-50 text-blue-600">
              <UserRound size={16} />
            </div>
            <div className="min-w-0">
              <button
                type="button"
                className="max-w-full truncate font-medium text-blue-600 hover:text-blue-700 hover:underline disabled:cursor-wait disabled:text-blue-400"
                disabled={detailLoading}
                onClick={() => void openDetail(record)}
              >
                <span className="truncate">{displayText(record.customerName)}</span>
              </button>
              <div className="truncate text-xs text-slate-500">{displayText(record.leadNo)}</div>
            </div>
          </div>
        );
      },
    },
    {
      title: "联系方式",
      dataIndex: "customerPhone",
      width: 140,
      render: (value?: string) => (
        <MaskedCopyText
          value={value}
          masked
          maskType="phone"
          tooltipTitle="点击复制联系方式"
          copySuccessMessage="联系方式已复制"
          copyErrorMessage="复制联系方式失败"
        />
      ),
    },
    {
      title: "负责人",
      dataIndex: "ownerName",
      width: 140,
      render: (_value, record) => (
        <UserProfilePopover
          userId={record.ownerId || undefined}
          name={record.ownerName || record.employeeName || undefined}
          compact
        />
      ),
    },
    { title: "渠道来源", dataIndex: "source", width: 120, render: (value) => sourceLabel(value) },
    { title: "所属部门", dataIndex: "departmentName", width: 180, render: displayText },
    { title: "跟进状态", dataIndex: "customerStatus", width: 110, render: (value) => <Tag color="blue">{statusLabel(value)}</Tag> },
    { title: "客户标签", dataIndex: "tags", width: 200, render: (values) => compactTags(values) },
    { title: "意向项目", dataIndex: "interestItems", width: 220, render: (values) => compactTags(values, "green") },
    { title: "最后跟进人", dataIndex: "lastFollowUserName", width: 140, render: displayText },
    { title: "创建时间", dataIndex: "thirdCreatedAt", width: 170, render: formatDateTime },
    ...(view === "pool"
      ? [{ title: "回收时间", dataIndex: "recycledAt", width: 170, render: formatDateTime }]
      : [{ title: "分配时间", dataIndex: "businessAssignedAt", width: 170, render: formatDateTime }]),
    {
      title: "操作",
      key: "actions",
      width: actionColumnWidth,
      render: (_value, record) => {
        const moreItems: MenuProps["items"] = [];
        if (can("crm:c-customer:create")) {
          moreItems.push({ key: "convert-customer", label: "转客户", icon: <UserCheck size={14} /> });
        }
        if (view === "assigned" && can("crm:ai-customer-lead:update")) {
          moreItems.push({ key: "edit", label: "编辑", icon: <Edit size={14} /> });
        }
        if (view === "assigned" && can("crm:ai-customer-lead:assign")) {
          moreItems.push({ key: "assign", label: "分配", icon: <Send size={14} /> });
        }
        if (view === "assigned" && can("crm:ai-customer-lead:recycle")) {
          moreItems.push({ key: "recycle", label: "回收", icon: <RotateCcw size={14} /> });
        }
        const onMoreClick: MenuProps["onClick"] = ({ key }) => {
          if (key === "convert-customer") openConvertCustomer(record);
          if (key === "edit") openEdit(record);
          if (key === "assign") openAction("assign", record);
          if (key === "recycle") openAction("recycle", record);
        };

        return (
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
            {view !== "assigned" ? (
              <PermissionControl permission="crm:ai-customer-lead:update">
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  icon={<Edit size={14} />}
                  onClick={() => openEdit(record)}
                >
                  编辑
                </Button>
              </PermissionControl>
            ) : null}
            {view === "pool" ? (
              <PermissionControl permission="crm:ai-customer-lead:claim">
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  icon={<Inbox size={14} />}
                  loading={actionLoading}
                  onClick={() => void claimSelected(record)}
                >
                  领取
                </Button>
              </PermissionControl>
            ) : null}
            {view === "pending" ? (
              <>
                <PermissionControl permission="crm:ai-customer-lead:assign">
                  <Button
                    size="small"
                    color="default"
                    variant="filled"
                    icon={<Send size={14} />}
                    onClick={() => openAction("assign", record)}
                  >
                    分配
                  </Button>
                </PermissionControl>
                <PermissionControl permission="crm:ai-customer-lead:recycle">
                  <Button
                    size="small"
                    color="danger"
                    variant="filled"
                    icon={<RotateCcw size={14} />}
                    onClick={() => openAction("recycle", record)}
                  >
                    回收
                  </Button>
                </PermissionControl>
              </>
            ) : null}
            {view === "assigned" ? (
              <PermissionControl permission="crm:c-deal:create">
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  icon={<Plus size={14} />}
                  onClick={() => openDeal(record)}
                >
                  发起成交
                </Button>
              </PermissionControl>
            ) : null}
            {moreItems.length ? (
              <Dropdown menu={{ items: moreItems, onClick: onMoreClick }} trigger={["hover"]}>
                <Button
                  aria-label="更多操作"
                  title="更多操作"
                  size="small"
                  color="default"
                  variant="filled"
                  icon={<MoreHorizontal size={14} />}
                >
                  <span className="sr-only">更多操作</span>
                </Button>
              </Dropdown>
            ) : null}
            {view !== "assigned" ? (
              <PermissionControl permission="crm:ai-customer-lead:delete">
                <Button
                  size="small"
                  color="danger"
                  variant="filled"
                  icon={<Trash2 size={14} />}
                  loading={deleteLoading}
                  onClick={() => deleteCustomers(record)}
                >
                  删除
                </Button>
              </PermissionControl>
            ) : null}
          </div>
        );
      },
    },
  ];

  const syncLogColumns: TableColumnsType<AiPhoneCustomerSyncLogItem> = [
    { title: "同步类型", dataIndex: "syncType", width: 120, render: (value) => SYNC_TYPE_LABELS[value] || displayText(value) },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value) => {
        const option = SYNC_STATUS_LABELS[value] || { text: displayText(value), color: "default" };
        return <Tag color={option.color}>{option.text}</Tag>;
      },
    },
    { title: "操作人", dataIndex: "operatorName", width: 120, render: displayText },
    { title: "开始时间", dataIndex: "startedAt", width: 170, render: formatDateTime },
    { title: "耗时", dataIndex: "durationMs", width: 100, render: (value) => (value ? `${Math.round(Number(value) / 1000)}秒` : "-") },
    { title: "三方总数", dataIndex: "thirdPartyTotal", width: 100, render: displayText },
    { title: "本地总数", dataIndex: "localTotalAfter", width: 100, render: displayText },
    { title: "差异", dataIndex: "remainingDiffCount", width: 90, render: displayText },
    { title: "新增", dataIndex: "createdCount", width: 80, render: displayText },
    { title: "更新", dataIndex: "updatedCount", width: 80, render: displayText },
    { title: "失败", dataIndex: "failedCount", width: 80, render: displayText },
    { title: "分页", key: "pages", width: 130, render: (_value, record) => `${record.pageFetchSuccessCount}/${record.pageFetchRequestedCount} 成功` },
    { title: "窗口开始", dataIndex: "windowStart", width: 170, render: formatDateTime },
    { title: "窗口结束", dataIndex: "windowEnd", width: 170, render: formatDateTime },
    { title: "校验说明", dataIndex: "totalCheckMessage", width: 360, render: displayText },
  ];

  const importDetailColumns: TableColumnsType<AiPhonePendingCustomerImportRecordItem> = [
    { title: "Excel行号", dataIndex: "rowNum", width: 100, render: (value) => `第${value}行` },
    { title: "姓名", key: "name", width: 120, render: (_value, record) => displayText(record.importData?.name as string | undefined) },
    {
      title: "手机号",
      key: "mobile",
      width: 140,
      render: (_value, record) => (
        <MaskedCopyText
          value={record.importData?.mobile as string | undefined}
          masked
          maskType="phone"
          tooltipTitle="点击复制手机号"
          copySuccessMessage="手机号已复制"
          copyErrorMessage="复制手机号失败"
        />
      ),
    },
    { title: "失败原因", dataIndex: "failReason", width: 220, render: displayText },
    { title: "处理时间", dataIndex: "createdAt", width: 170, render: formatDateTime },
  ];

  function renderUnifiedActionBar(): ReactNode {
    const showPendingCreateActions = view === "pending";
    const hasSelectedRows = selectedRowKeys.length > 0;
    return (
      <div className="mb-4 rounded-lg bg-white px-4 py-3 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
        <div className="flex flex-wrap items-center gap-2">
          <PermissionControl permission="crm:ai-customer-lead:sync">
            <Button type="primary" icon={<UploadCloud size={16} />} loading={syncing || consistencyChecking} onClick={() => void syncAllCustomers()}>
              同步客户
            </Button>
          </PermissionControl>
          <PermissionControl permission="crm:ai-customer-lead:sync-repair">
            <Button icon={<History size={16} />} loading={repairSyncing} onClick={() => void repairAllCustomers()}>
              历史补齐
            </Button>
          </PermissionControl>
          <PermissionControl permission="crm:ai-customer-lead:sync-detail">
            <Button icon={<RefreshCcw size={16} />} loading={detailRepairSyncing} onClick={() => void repairCustomerDetails()}>
              详情补齐
            </Button>
          </PermissionControl>
          <PermissionControl permission="crm:ai-customer-lead:sync-log">
            <Button icon={<ListChecks size={16} />} onClick={openSyncLogs}>
              同步日志
            </Button>
          </PermissionControl>
          {showPendingCreateActions ? (
            <>
              <PermissionControl permission="crm:ai-customer-lead:create">
                <Button icon={<Plus size={16} />} onClick={() => setCreateOpen(true)}>
                  单个创建
                </Button>
              </PermissionControl>
              <PermissionControl permission="crm:ai-customer-lead:import">
                <Button icon={<UploadCloud size={16} />} onClick={() => setImportOpen(true)}>
                  批量导入
                </Button>
              </PermissionControl>
              <PermissionControl permission="crm:ai-customer-lead:import-history">
                <Button icon={<History size={16} />} onClick={() => { setImportOpen(true); setImportTab("history"); }}>
                  导入历史
                </Button>
              </PermissionControl>
              {hasSelectedRows ? (
                <PermissionControl permission="crm:ai-customer-lead:assign">
                  <Button icon={<UserCheck size={16} />} onClick={openPendingAssignSelected}>
                    批量分配
                  </Button>
                </PermissionControl>
              ) : null}
            </>
          ) : null}
          {view === "assigned" && hasSelectedRows ? (
            <PermissionControl permission="crm:ai-customer-lead:assign">
              <Button icon={<UserCheck size={16} />} onClick={() => openAction("assign")}>
                批量分配
              </Button>
            </PermissionControl>
          ) : null}
          {view !== "pool" && hasSelectedRows ? (
            <PermissionControl permission="crm:ai-customer-lead:recycle">
              <Button danger icon={<RotateCcw size={16} />} onClick={() => openAction("recycle")}>
                回收至公海
              </Button>
            </PermissionControl>
          ) : null}
          {view === "pool" && hasSelectedRows ? (
            <PermissionControl permission="crm:ai-customer-lead:claim">
              <Button icon={<Inbox size={16} />} loading={actionLoading} onClick={() => void claimSelected()}>
                批量领取
              </Button>
            </PermissionControl>
          ) : null}
          {view !== "assigned" && hasSelectedRows ? (
            <PermissionControl permission="crm:ai-customer-lead:delete">
              <Button danger icon={<Trash2 size={16} />} loading={deleteLoading} onClick={() => deleteCustomers()}>
                批量删除
              </Button>
            </PermissionControl>
          ) : null}
          <div className="ml-auto text-sm text-slate-500">当前已选择 {selectedRowKeys.length} 条</div>
        </div>
      </div>
    );
  }

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      {detailLoading ? (
        <div className="fixed inset-0 z-[2000] flex items-center justify-center bg-slate-900/35 backdrop-blur-[1px]">
          <div className="rounded-md bg-white px-6 py-5 text-center shadow-lg">
            <Spin size="large" />
            <div className="mt-3 text-sm font-medium text-slate-700">正在加载客户详情</div>
          </div>
        </div>
      ) : null}
      <PageHeader title="AI客户线索" />
      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        {pendingStatsCards(stats, total).map(([label, value, accent]) => (
          <MetricCard key={label} value={`${value}`} label={label} accent={accent} />
        ))}
      </div>
      <PrototypeTabs
        activeKey={view}
        onChange={(key) => {
          setView(key as LeadView);
          setPage(1);
        }}
        items={[
          { key: "pending", label: "待分配客户", count: stats.pending || 0, countColor: "#f59e0b" },
          { key: "assigned", label: "已分配客户", count: stats.assigned || 0, countColor: "#2563eb" },
          { key: "pool", label: "公海池", count: stats.pool || 0, countColor: "#16a34a" },
        ]}
      />
      {renderUnifiedActionBar()}
      <div className="prototype-filter-card" onKeyDown={(event) => {
        if (event.key === "Enter") {
          search();
        }
      }}>
        <div className="flex flex-wrap items-end gap-4">
            <div className="min-w-[176px] flex-[1_1_176px]">
              <label className="prototype-filter-label">关键词</label>
              <Input
                allowClear
                prefix={<Search size={15} />}
                placeholder="姓名 / 手机号"
                value={keyword}
                onChange={(event) => setKeyword(event.target.value)}
              />
            </div>
            <div className="min-w-[176px] flex-[1_1_176px]">
              <label className="prototype-filter-label">所属部门</label>
              <Select
                allowClear
                showSearch
                placeholder="全部部门"
                value={departmentExternalId}
                optionFilterProp="label"
                onChange={setDepartmentExternalId}
                options={departmentOptions}
              />
            </div>
            <div className="min-w-[176px] flex-[1_1_176px]">
              <label className="prototype-filter-label">跟进状态</label>
              <Select
                allowClear
                placeholder="全部状态"
                value={customerStatus}
                onChange={setCustomerStatus}
                options={customerStatusOptions}
              />
            </div>
            <div className="min-w-[176px] flex-[1_1_176px]">
              <label className="prototype-filter-label">渠道来源</label>
              <Select
                allowClear
                showSearch
                mode="multiple"
                maxTagCount="responsive"
                placeholder="全部渠道"
                value={channelSources}
                optionFilterProp="searchText"
                onChange={setChannelSources}
                options={channelSourceOptions}
              />
            </div>
            <div className="min-w-[176px] flex-[1_1_176px]">
              <label className="prototype-filter-label">客户标签</label>
              <Select
                allowClear
                showSearch
                placeholder="全部标签"
                value={selectedTag}
                optionFilterProp="label"
                onChange={setSelectedTag}
                options={tagFilterOptions}
              />
            </div>
            <div className="min-w-[176px] flex-[1_1_176px]">
              <label className="prototype-filter-label">意向项目</label>
              <Select
                allowClear
                showSearch
                placeholder="全部意向项目"
                value={selectedInterest}
                optionFilterProp="label"
                onChange={setSelectedInterest}
                options={interestFilterOptions}
              />
            </div>
            <div className="min-w-[176px] flex-[1_1_176px]">
              <label className="prototype-filter-label">负责人</label>
              <Select
                allowClear
                showSearch
                placeholder="全部负责人"
                value={ownerEmployeeId}
                optionFilterProp="label"
                onChange={setOwnerEmployeeId}
                options={ownerEmployeeOptions}
              />
            </div>
            {view === "pool" ? (
            <div className="min-w-[300px] flex-[1_1_300px]">
              <label className="prototype-filter-label">回收时间</label>
              <RangePicker
                value={recycledRange}
                onChange={(value) => setRecycledRange(value as DateRangeValue)}
                placeholder={["回收开始", "回收结束"]}
              />
            </div>
            ) : null}
        </div>
      </div>
      <div className="crm-created-shortcut-bar">
        <div className="flex flex-wrap gap-2">
          <Button
            size="small"
            type={createdRangeKey === "all" ? "primary" : "default"}
            onClick={applyCreatedRangeAll}
          >
            全部
          </Button>
          {CREATED_RANGE_OPTIONS.map((option) => (
            <Button
              key={option.key}
              size="small"
              type={createdRangeKey === option.key ? "primary" : "default"}
              onClick={() => applyCreatedRangeShortcut(option.key)}
            >
              {option.label}
            </Button>
          ))}
        </div>
        <DatePicker.RangePicker
          className="crm-created-range-picker"
          value={dateRange}
          onChange={(value) => {
            setCreatedRangeKey(value ? undefined : "all");
            setDateRange(value as DateRangeValue);
          }}
          placeholder={["创建开始", "创建结束"]}
        />
        <div className="crm-created-shortcut-actions">
          <Button type="primary" icon={<Search size={16} />} onClick={search}>
            查询
          </Button>
          <Button icon={<RefreshCcw size={16} />} onClick={resetFilters}>
            重置
          </Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<AiPhoneCustomerLeadItem>
          rowKey={(record) => String(record.id)}
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          rowSelection={{
            selectedRowKeys,
            onChange: setSelectedRowKeys,
          }}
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
          scroll={{ x: tableScrollX }}
        />
      </div>

      <CustomerFormModal
        open={convertOpen}
        loading={convertSubmitting}
        initialValues={convertRecord ? buildCustomerInitialValues(convertRecord) : null}
        title="转客户"
        users={customerUsers}
        currentUser={customerCurrentUser}
        ownerScopeType={customerOwnerScopeType}
        fieldOptions={dealFieldOptions}
        tagOptionGroups={customerTagGroups}
        onCancel={() => {
          setConvertOpen(false);
          setConvertRecord(null);
        }}
        onSubmit={submitConvertCustomer}
      />

      <Modal
        open={Boolean(actionMode)}
        title={actionMode === "assign" ? "分配AI手机客户" : "回收至公海池"}
        confirmLoading={actionLoading}
        onCancel={() => setActionMode(null)}
        onOk={() => void submitAction()}
        okText="确定"
        cancelText="取消"
      >
        <div className="space-y-3 pt-2">
          {actionMode === "assign" ? (
            <Select
              showSearch
              className="w-full"
              placeholder="请选择负责人"
              value={ownerId}
              optionFilterProp="label"
              onChange={setOwnerId}
              options={userOptions}
            />
          ) : null}
        </div>
      </Modal>

      <Modal
        open={createOpen}
        title="单个创建客户"
        confirmLoading={createSubmitting}
        onCancel={() => setCreateOpen(false)}
        onOk={() => void submitCreateCustomer()}
        okText="创建"
        cancelText="取消"
        destroyOnClose
      >
        <Form form={createForm} layout="vertical" preserve={false} className="pt-3">
          <Form.Item
            label="客户姓名"
            name="customerName"
            rules={[
              { required: true, message: "请输入客户姓名" },
              { max: 50, message: "客户姓名不能超过50个字符" },
            ]}
          >
            <Input maxLength={50} placeholder="请输入客户姓名" />
          </Form.Item>
          <Form.Item
            label="手机号"
            name="customerPhone"
            rules={[
              { required: true, message: "请输入手机号" },
              { pattern: /^1\d{10}$/, message: "请输入正确的11位手机号" },
            ]}
          >
            <Input maxLength={11} placeholder="请输入手机号" />
          </Form.Item>
          <Form.Item label="来源渠道" name="channelId" rules={[{ required: true, message: "请选择来源渠道" }]}>
            <Select showSearch optionFilterProp="label" options={channelOptions} placeholder="请选择来源渠道" />
          </Form.Item>
          <Form.Item
            label={interestField?.fieldName || "意向项目"}
            name="interestValues"
            rules={interestField?.isRequired ? [{ required: true, message: "请选择意向项目" }] : undefined}
          >
            <Select
              mode="multiple"
              showSearch
              optionFilterProp="label"
              options={interestOptions}
              placeholder="请选择意向项目"
            />
          </Form.Item>
          <Form.Item label="客户标签" name="tagIds">
            <Select
              mode="multiple"
              showSearch
              optionFilterProp="label"
              options={tagOptions}
              placeholder="请选择客户标签"
            />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        open={editOpen}
        title="编辑AI手机客户"
        confirmLoading={editSubmitting}
        onCancel={() => {
          setEditOpen(false);
          setEditRecord(null);
          editForm.resetFields();
        }}
        onOk={() => void submitEditCustomer()}
        okText="保存"
        cancelText="取消"
        destroyOnClose
        forceRender
      >
        <Form form={editForm} layout="vertical" preserve={false} className="pt-3">
          <Form.Item
            label="客户姓名"
            name="customerName"
            rules={[
              { required: true, message: "请输入客户姓名" },
              { max: 50, message: "客户姓名不能超过50个字符" },
            ]}
          >
            <Input maxLength={50} placeholder="请输入客户姓名" />
          </Form.Item>
          <Form.Item label="来源渠道" name="channelId" rules={[{ required: true, message: "请选择来源渠道" }]}>
            <Select allowClear showSearch optionFilterProp="label" options={channelOptions} placeholder="请选择来源渠道" />
          </Form.Item>
          <Form.Item label="跟进状态" name="followStatusId" rules={[{ required: true, message: "请选择跟进状态" }]}>
            <Select allowClear showSearch optionFilterProp="label" options={followStatusOptions} placeholder="请选择跟进状态" />
          </Form.Item>
          <Form.Item label={interestField?.fieldName || "意向项目"} name="interestValues">
            <Select
              mode="multiple"
              allowClear
              showSearch
              optionFilterProp="label"
              options={interestOptions}
              placeholder="请选择意向项目"
            />
          </Form.Item>
          <Form.Item label="客户标签" name="tagIds">
            <Select
              mode="multiple"
              allowClear
              showSearch
              optionFilterProp="label"
              options={tagOptions}
              placeholder="请选择客户标签"
            />
          </Form.Item>
          <Form.Item label="备注" name="remark" rules={[{ max: 500, message: "备注不能超过500个字符" }]}>
            <Input.TextArea rows={3} maxLength={500} showCount placeholder="请输入备注信息" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        open={importOpen}
        width="92vw"
        title="批量导入客户"
        footer={null}
        onCancel={() => setImportOpen(false)}
        destroyOnClose
      >
        <Tabs
          activeKey={importTab}
          onChange={(key) => setImportTab(key as "upload" | "history")}
          items={[
            {
              key: "upload",
              label: "文件上传",
              children: (
                <div className="space-y-4 pt-3">
                  <div className="flex justify-end">
                    <Button
                      icon={<UploadCloud size={16} />}
                      onClick={() =>
                        window.open("https://img.qiaoxuesi.com/files/20260110142744116_导入客资模版.xls", "_blank")
                      }
                    >
                      下载导入模板
                    </Button>
                  </div>
                  <div className="rounded-md border border-dashed border-slate-300 bg-slate-50 p-4">
                    <FileUploader
                      bizType="crm/ai-phone-customer-import"
                      buttonText="上传Excel文件"
                      maxCount={1}
                      accept=".xls,.xlsx"
                      visibility="PUBLIC"
                      value={importFile}
                      onChange={setImportFile}
                    />
                  </div>
                  <div className="flex justify-end">
                    <PermissionControl permission="crm:ai-customer-lead:import">
                      <Button type="primary" loading={importSubmitting} onClick={() => void submitImportCustomers()}>
                        开始导入
                      </Button>
                    </PermissionControl>
                  </div>
                </div>
              ),
            },
            {
              key: "history",
              label: "导入历史",
              children: (
                <div className="pt-3">
                  <PendingImportHistoryTable
                    loading={importHistoryLoading}
                    items={importHistories}
                    page={importHistoryPage}
                    pageSize={importHistoryPageSize}
                    total={importHistoryTotal}
                    onPageChange={(nextPage, nextPageSize) => {
                      setImportHistoryPage(nextPage);
                      setImportHistoryPageSize(nextPageSize);
                      void loadImportHistories(nextPage, nextPageSize);
                    }}
                    onViewDetail={(task) => void openImportDetail(task)}
                  />
                </div>
              ),
            },
          ]}
        />
      </Modal>

      <Modal
        open={importDetailOpen}
        width="88vw"
        title="导入失败详情"
        footer={null}
        onCancel={() => setImportDetailOpen(false)}
      >
        <DataTable<AiPhonePendingCustomerImportRecordItem>
          rowKey={(record) => String(record.autoId || record.rowNum || Math.random())}
          columns={importDetailColumns}
          dataSource={importDetailItems}
          loading={importDetailLoading}
          pagination={{
            current: importDetailPage,
            pageSize: importDetailPageSize,
            total: importDetailTotal,
            showSizeChanger: true,
            onChange: (nextPage, nextPageSize) => {
              if (!importDetailTaskId) return;
              setImportDetailPage(nextPage);
              setImportDetailPageSize(nextPageSize);
              void openImportDetail({ importTaskId: importDetailTaskId }, nextPage, nextPageSize);
            },
          }}
        />
      </Modal>

      <Modal
        open={Boolean(detail)}
        width="70vw"
        title={null}
        footer={null}
        centered
        destroyOnClose
        styles={{ body: { padding: 0, maxHeight: "86vh", overflow: "auto" }, header: { display: "none" } }}
        onCancel={() => setDetail(null)}
      >
        {detail ? (
          <AiCustomerDetailView
            detail={detail}
            syncAction={
              <PermissionControl permission="crm:ai-customer-lead:sync-detail">
                <Button block icon={<RefreshCcw size={15} />} loading={detailSyncing} onClick={() => void syncCurrentCustomerDetail()}>
                  同步单个详情和跟进记录
                </Button>
              </PermissionControl>
            }
          />
        ) : null}
      </Modal>

      <Modal
        open={syncLogOpen}
        width="92vw"
        title="AI手机客户同步日志"
        footer={null}
        onCancel={() => setSyncLogOpen(false)}
      >
        <DataTable<AiPhoneCustomerSyncLogItem>
          rowKey={(record) => String(record.id)}
          columns={syncLogColumns}
          dataSource={syncLogItems}
          loading={syncLogLoading}
          expandable={{
            expandedRowRender: (record) => (
              <div className="space-y-2 text-sm">
                <div className="text-slate-600">{record.totalCheckMessage || "-"}</div>
                {record.errorMessage ? <div className="text-red-600">{record.errorMessage}</div> : null}
                <pre className="max-h-72 overflow-auto rounded bg-slate-50 p-3 text-xs text-slate-700">
                  {JSON.stringify(
                    {
                      requestPayload: record.requestPayload,
                      responseSummary: record.responseSummary,
                      responseSnapshot: record.responseSnapshot,
                    },
                    null,
                    2,
                  )}
                </pre>
              </div>
            ),
          }}
          pagination={{
            current: syncLogPage,
            pageSize: syncLogPageSize,
            total: syncLogTotal,
            showSizeChanger: true,
            onChange: (nextPage, nextPageSize) => {
              setSyncLogPage(nextPage);
              setSyncLogPageSize(nextPageSize);
              void loadSyncLogs(nextPage, nextPageSize);
            },
          }}
        />
      </Modal>
      {dealRecord ? (
        <ConfirmDealModal
          open={dealOpen}
          loading={dealSubmitting}
          title="发起成交"
          sourceType="manual"
          fieldOptions={dealFieldOptions}
          initialValues={{
            customerName: dealRecord.customerName || undefined,
            phone: dealRecord.customerPhone || undefined,
            remark: dealRecord.leadNo ? `AI手机客户线索：${dealRecord.leadNo}` : "AI手机客户线索",
          }}
          onCancel={() => {
            setDealOpen(false);
            setDealRecord(null);
          }}
          onSubmit={submitDeal}
        />
      ) : null}
      <ChinaumsPaymentModal
        open={Boolean(paymentOrder)}
        order={paymentOrder}
        paymentAmount={
          paymentOrder
            ? Number(paymentOrder.paidAmount || 0) > 0 && Number(paymentOrder.unpaidAmount || 0) > 0
              ? Number(paymentOrder.unpaidAmount || 0)
              : paymentOrder.depositEnabled && Number(paymentOrder.paidAmount || 0) <= 0
                ? paymentOrder.depositAmount || undefined
                : undefined
            : undefined
        }
        paymentTitle={
          paymentOrder
            ? Number(paymentOrder.paidAmount || 0) > 0 && Number(paymentOrder.unpaidAmount || 0) > 0
              ? "尾款支付"
              : paymentOrder.depositEnabled && Number(paymentOrder.paidAmount || 0) <= 0
                ? "定金支付"
                : undefined
            : undefined
        }
        onClose={() => setPaymentOrder(null)}
        onPaid={() => {
          setPaymentOrder(null);
          messageApi.success("订单支付成功");
        }}
      />
    </div>
  );
}
