import dayjs, { type Dayjs } from "dayjs";
import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import { Link } from "react-router-dom";
import {
  Button,
  DatePicker,
  Drawer,
  Input,
  Tooltip,
  message,
  type TableColumnsType,
} from "antd";
import {
  fetchCCrmMetaOptions,
  fetchCFieldOptions,
  fetchCFollowRecords,
  type FieldOptionGroups,
  type FollowRecordItem,
  type OptionItem,
} from "@/api/crm";
import MetricCard from "@/components/crm/MetricCard";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import UserProfilePopover from "@/components/UserProfilePopover";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";
import {
  dateTimeOrDash,
  enumLabel,
  followWayOptions,
  textOrDash,
  userOptions,
} from "../cCrmShared";

type FollowRecordStats = {
  monthCount: number;
  todayCount: number;
  avgCustomerFollowCount: number;
  phoneRate: number;
};

type DateRangeValue = [Dayjs | null, Dayjs | null] | null;

const FOLLOW_DATE_RANGE_OPTIONS = [
  { key: "today", label: "今日" },
  { key: "week", label: "本周" },
  { key: "month", label: "本月" },
  { key: "quarter", label: "本季度" },
  { key: "year", label: "今年" },
] as const;
type FollowDateRangeShortcutKey = (typeof FOLLOW_DATE_RANGE_OPTIONS)[number]["key"];
type FollowDateRangeKey = "all" | FollowDateRangeShortcutKey | undefined;

const recordTypeOptions = [
  { label: "普通跟进", value: "normal" },
  { label: "AI手机跟进", value: "ai_phone" },
  { label: "历史拜访", value: "legacy_visit" },
  { label: "历史通话", value: "legacy_call" },
  { label: "历史跟进", value: "legacy_latest" },
];

const bizTypeOptions = [
  { label: "线索", value: "lead" },
  { label: "客户", value: "customer" },
];

function followDateRangeFor(key: FollowDateRangeShortcutKey): DateRangeValue {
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

function followResultVariant(value?: string) {
  if (value === "normal") return "success";
  if (value === "ai_phone") return "info";
  if (value === "legacy_call") return "info";
  if (value === "legacy_visit") return "warning";
  return "warning";
}

function followIconClass(value?: string) {
  if (value === "wechat") return "bi bi-wechat text-success";
  if (value === "visit" || value === "legacy_visit")
    return "bi bi-people text-warning";
  if (value === "online") return "bi bi-chat-dots text-info";
  if (value === "system" || value === "ai_phone")
    return "bi bi-phone text-info";
  return "bi bi-telephone text-primary";
}

/**
 * Render C-end follow record list according to the CRM follow-list prototype.
 */
function FollowRecordListPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<FollowRecordItem[]>([]);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [fieldOptions, setFieldOptions] = useState<FieldOptionGroups>({});
  const [ownerScopeType, setOwnerScopeType] = useState("SELF");
  const [stats, setStats] = useState<FollowRecordStats>({
    monthCount: 0,
    todayCount: 0,
    avgCustomerFollowCount: 0,
    phoneRate: 0,
  });
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [bizType, setBizType] = useState<string>();
  const [followWay, setFollowWay] = useState<string>();
  const [resultStatus, setResultStatus] = useState<string>();
  const [followDateRangeKey, setFollowDateRangeKey] =
    useState<FollowDateRangeKey>("all");
  const [followDateRange, setFollowDateRange] = useState<DateRangeValue>(null);
  const [ownerId, setOwnerId] = useState<number>();
  const [detailRecord, setDetailRecord] = useState<FollowRecordItem | null>(
    null
  );
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);

  const loadMeta = async () => {
    try {
      const [meta, options] = await Promise.all([
        fetchCCrmMetaOptions(),
        fetchCFieldOptions(),
      ]);
      setUsers(meta.customerUsers);
      setOwnerScopeType(meta.customerOwnerScopeType);
      setFieldOptions(options);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载基础选项失败"
      );
    }
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchCFollowRecords({
        keyword: keyword || undefined,
        bizType,
        followWay,
        resultStatus,
        followDateFrom: followDateRange?.[0]?.startOf("day").toISOString(),
        followDateTo: followDateRange?.[1]?.endOf("day").toISOString(),
        ownerId: ownerScopeType === "SELF" ? undefined : ownerId,
        page,
        pageSize,
      });
      setItems(response.items);
      setStats(response.stats);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载跟进记录失败"
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadMeta();
  }, []);

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey, ownerScopeType]);

  const columns: TableColumnsType<FollowRecordItem> = useMemo(
    () => [
      {
        title: "记录ID",
        dataIndex: "id",
        fixed: "left",
        width: 110,
        render: (value: number) => `F${String(value).padStart(8, "0")}`,
      },
      {
        title: "客户姓名",
        dataIndex: "bizName",
        width: 150,
        render: (value: string | undefined, record) =>
          record.bizId ? (
            <Link
              className="prototype-link"
              to={
                record.bizType === "lead"
                  ? `/crm/leads/${record.bizId}`
                  : `/crm/customers/${record.bizId}`
              }
            >
              {textOrDash(value)}
            </Link>
          ) : (
            textOrDash(value)
          ),
      },
      { title: "联系电话", dataIndex: "phone", width: 140, render: textOrDash },
      {
        title: "跟进方式",
        dataIndex: "followWay",
        width: 140,
        render: (value: string | undefined, record) => {
          const code = value || record.recordType;
          return (
            <span className="inline-flex items-center gap-1">
              <i className={followIconClass(code)} />
              {enumLabel({}, "FOLLOW_WAY", code)}
            </span>
          );
        },
      },
      {
        title: "跟进内容",
        dataIndex: "content",
        width: 320,
        render: (value?: string) => (
          <Tooltip title={value}>
            <span className="block max-w-[300px] truncate">
              {textOrDash(value)}
            </span>
          </Tooltip>
        ),
      },
      {
        title: "跟进结果",
        dataIndex: "recordType",
        width: 130,
        render: (value?: string) => (
          <StatusTag
            variant={followResultVariant(value)}
            label={
              recordTypeOptions.find((item) => item.value === value)?.label ||
              String(textOrDash(value))
            }
          />
        ),
      },
      {
        title: "下次跟进",
        dataIndex: "nextFollowTime",
        width: 180,
        render: dateTimeOrDash,
      },
      {
        title: "跟进人",
        dataIndex: "creatorName",
        width: 150,
        render: (_, record) => (
          <UserProfilePopover
            userId={record.createdBy}
            name={record.creatorName}
            avatar={record.creatorAvatar}
          />
        ),
      },
      {
        title: "跟进时间",
        dataIndex: "createdAt",
        width: 180,
        render: dateTimeOrDash,
      },
      {
        title: "操作",
        key: "actions",
        fixed: "right",
        width: 96,
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button size="small" onClick={() => setDetailRecord(record)}>
              详情
            </Button>
          </div>
        ),
      },
    ],
    []
  );

  const search = () => {
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const applyFollowDateRangeAll = () => {
    setFollowDateRangeKey("all");
    setFollowDateRange(null);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const applyFollowDateRangeShortcut = (key: FollowDateRangeShortcutKey) => {
    setFollowDateRangeKey(key);
    setFollowDateRange(followDateRangeFor(key));
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const resetSearch = () => {
    setKeyword("");
    setBizType(undefined);
    setFollowWay(undefined);
    setResultStatus(undefined);
    setFollowDateRangeKey("all");
    setFollowDateRange(null);
    setOwnerId(undefined);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="跟进记录"
        actions={<Button icon={<i className="bi bi-download" />}>导出</Button>}
      />
      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard value={`${stats.monthCount}`} label="本月跟进次数" />
        <MetricCard
          value={`${stats.todayCount}`}
          label="今日跟进"
          accent="text-blue-600"
        />
        <MetricCard
          value={`平均${stats.avgCustomerFollowCount}次`}
          label="客户跟进频次"
          accent="text-emerald-600"
        />
        <MetricCard
          value={`${stats.phoneRate}%`}
          label="电话跟进占比"
          accent="text-amber-600"
        />
      </div>
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              placeholder="客户姓名 / 电话 / 内容"
            />
          </div>
          <div>
            <label className="prototype-filter-label">跟进方式</label>
            <Select
              allowClear
              value={followWay}
              onChange={setFollowWay}
              options={followWayOptions()}
              placeholder="全部方式"
            />
          </div>
          <div>
            <label className="prototype-filter-label">跟进结果</label>
            <Select
              allowClear
              searchMode="off"
              value={resultStatus}
              onChange={setResultStatus}
              options={recordTypeOptions}
              placeholder="全部结果"
            />
          </div>
          {ownerScopeType !== "SELF" ? (
            <div>
              <label className="prototype-filter-label">跟进人</label>
              <Select
                allowClear
                value={ownerId}
                onChange={setOwnerId}
                options={userOptions(users)}
                placeholder="全部人员"
              />
            </div>
          ) : null}
          <div>
            <label className="prototype-filter-label">对象类型</label>
            <Select
              allowClear
              searchMode="off"
              value={bizType}
              onChange={setBizType}
              options={bizTypeOptions}
              placeholder="全部类型"
            />
          </div>
        </div>
      </div>
      <div className="crm-created-shortcut-bar">
        <div className="flex flex-wrap gap-2">
          <Button
            size="small"
            type={followDateRangeKey === "all" ? "primary" : "default"}
            onClick={applyFollowDateRangeAll}
          >
            全部
          </Button>
          {FOLLOW_DATE_RANGE_OPTIONS.map((option) => (
            <Button
              key={option.key}
              size="small"
              type={followDateRangeKey === option.key ? "primary" : "default"}
              onClick={() => applyFollowDateRangeShortcut(option.key)}
            >
              {option.label}
            </Button>
          ))}
        </div>
        <DatePicker.RangePicker
          className="crm-created-range-picker"
          value={followDateRange}
          onChange={(value) => {
            setFollowDateRangeKey(value ? undefined : "all");
            setFollowDateRange(value as DateRangeValue);
          }}
          placeholder={["跟进开始", "跟进结束"]}
        />
        <div className="crm-created-shortcut-actions">
          <Button
            type="primary"
            icon={<i className="bi bi-search" />}
            onClick={search}
          >
            查询
          </Button>
          <Button onClick={resetSearch}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<FollowRecordItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1580 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <Drawer
        open={Boolean(detailRecord)}
        width={520}
        title="跟进详情"
        onClose={() => setDetailRecord(null)}
      >
        {detailRecord ? (
          <div className="space-y-4 text-sm">
            <div>
              <div className="text-xs text-slate-500">客户姓名</div>
              <div className="mt-1 font-medium">
                {textOrDash(detailRecord.bizName)}
              </div>
            </div>
            <div>
              <div className="text-xs text-slate-500">联系电话</div>
              <div className="mt-1">{textOrDash(detailRecord.phone)}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">跟进方式</div>
              <div className="mt-1">
                {enumLabel(
                  {},
                  "FOLLOW_WAY",
                  detailRecord.followWay || detailRecord.recordType
                )}
              </div>
            </div>
            <div>
              <div className="text-xs text-slate-500">客户状态</div>
              <div className="mt-1">
                {enumLabel(
                  fieldOptions,
                  detailRecord.bizType === "lead"
                    ? "FOLLOW_STATUS"
                    : "CUSTOMER_STATUS",
                  detailRecord.customerStatus
                )}
              </div>
            </div>
            <div>
              <div className="text-xs text-slate-500">跟进内容</div>
              <div className="mt-1 whitespace-pre-wrap leading-6">
                {textOrDash(detailRecord.content)}
              </div>
            </div>
            <div>
              <div className="text-xs text-slate-500">下一步动作</div>
              <div className="mt-1 whitespace-pre-wrap leading-6">
                {textOrDash(detailRecord.nextAction)}
              </div>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <div className="text-xs text-slate-500">下次跟进</div>
                <div className="mt-1">
                  {dateTimeOrDash(detailRecord.nextFollowTime)}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-500">跟进时间</div>
                <div className="mt-1">
                  {dateTimeOrDash(detailRecord.createdAt)}
                </div>
              </div>
            </div>
            <div>
              <div className="text-xs text-slate-500">跟进人</div>
              <div className="mt-1">{textOrDash(detailRecord.creatorName)}</div>
            </div>
          </div>
        ) : null}
      </Drawer>
    </div>
  );
}

export default FollowRecordListPage;
