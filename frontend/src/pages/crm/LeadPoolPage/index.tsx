import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import { Button, DatePicker, Input, Modal, Tooltip, message, type TableColumnsType } from "antd";
import dayjs, { type Dayjs } from "dayjs";
import { Link } from "react-router-dom";
import {
  batchClaimCLeads,
  claimCLead,
  fetchCFieldOptions,
  fetchCLeadPool,
  fetchSystemTagOptions,
  updateCLead,
  type CLeadFormPayload,
  type CLeadItem,
  type FieldOptionGroups,
  type SystemTagOptionGroup,
} from "@/api/crm";
import {
  fetchCertificateOptions,
  type CertificateOptionItem,
} from "@/api/certificates";
import CertificateDimensionCascader, {
  type CertificateDimensionPath,
} from "@/components/CertificateDimensionCascader";
import CityCascader from "@/components/CityCascader";
import MetricCard from "@/components/crm/MetricCard";
import MaskedCopyText from "@/components/MaskedCopyText";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import PrototypeTabs from "@/components/PrototypeTabs";
import StatusTag from "@/components/StatusTag";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";
import { formatRegion, type RegionCodePath } from "@/utils/region";
import "@/styles/common.css";
import "../LeadListPage/index.css";
import {
  ClueLevelBadge,
  TagChecklistPicker,
  buildTagSnapshots,
  dateTimeOrDash,
  enumLabel,
  optionItems,
  renderCrmTags,
  textOrDash,
} from "../cCrmShared";

const EMPTY_CHANNEL_STATS = {
  todayNew: 0,
  weekNew: 0,
  pending: 0,
  assigned: 0,
  conversionRate: 0,
};

const CHANNEL_COUNT_COLORS = [
  "#2563eb",
  "#16a34a",
  "#f59e0b",
  "#dc2626",
  "#7c3aed",
  "#0891b2",
  "#db2777",
  "#475569",
];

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

function certificateDimensionParams(value?: CertificateDimensionPath) {
  const params: {
    workTypeId?: number;
    workLevelId?: number;
    workDirectionId?: number;
  } = {};
  value?.forEach((item) => {
    const [type, id] = item.split(":");
    const numericId = Number(id);
    if (!Number.isFinite(numericId)) return;
    if (type === "type") params.workTypeId = numericId;
    if (type === "level") params.workLevelId = numericId;
    if (type === "direction") params.workDirectionId = numericId;
  });
  return params;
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

function leadCertificateIds(record: CLeadItem) {
  return record.certificateIds?.length
    ? record.certificateIds
    : record.certificateId
      ? [record.certificateId]
      : [];
}

function LeadPoolPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<CLeadItem[]>([]);
  const [fieldOptions, setFieldOptions] = useState<FieldOptionGroups>({});
  const [tagOptionGroups, setTagOptionGroups] = useState<SystemTagOptionGroup[]>([]);
  const [certificateOptions, setCertificateOptions] = useState<
    CertificateOptionItem[]
  >([]);
  const [stats, setStats] = useState({
    total: 0,
    todayNew: 0,
    pendingFollow: 0,
    poolCount: 0,
  });
  const [channelSummary, setChannelSummary] = useState<
    Array<{ channel: string; count: number }>
  >([]);
  const [channelStats, setChannelStats] = useState(EMPTY_CHANNEL_STATS);
  const [loading, setLoading] = useState(false);
  const [metaLoaded, setMetaLoaded] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [activeChannel, setActiveChannel] = useState<string>();
  const [searchChannel, setSearchChannel] = useState<string>();
  const [stage, setStage] = useState<string>();
  const [followStatus, setFollowStatus] = useState<string>();
  const [tagIds, setTagIds] = useState<number[]>([]);
  const [createdRangeKey, setCreatedRangeKey] = useState<CreatedRangeKey>("all");
  const [createdRange, setCreatedRange] = useState<DateRangeValue>(null);
  const [city, setCity] = useState<RegionCodePath>();
  const [certificateDimension, setCertificateDimension] =
    useState<CertificateDimensionPath>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [selectedLeadIds, setSelectedLeadIds] = useState<number[]>([]);

  const loadMeta = async () => {
    try {
      const [options, tagGroups, certificates] = await Promise.all([
        fetchCFieldOptions(),
        fetchSystemTagOptions("LEAD"),
        fetchCertificateOptions(),
      ]);
      setFieldOptions(options);
      setTagOptionGroups(tagGroups);
      setCertificateOptions(certificates);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载基础选项失败");
    } finally {
      setMetaLoaded(true);
    }
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchCLeadPool({
        keyword: keyword || undefined,
        channel: activeChannel || searchChannel,
        stage,
        followStatus,
        city: city?.at(-1),
        createdFrom: createdRange?.[0]?.startOf("day").toISOString(),
        createdTo: createdRange?.[1]?.endOf("day").toISOString(),
        tagIds: tagIds.length ? tagIds.join(",") : undefined,
        ...certificateDimensionParams(certificateDimension),
        page,
        pageSize,
      });
      setItems(response.items);
      setSelectedLeadIds((previous) =>
        previous.filter((id) => response.items.some((item) => item.id === id))
      );
      setStats(response.stats);
      setChannelSummary(response.stats.channelSummary ?? []);
      setChannelStats(response.stats.channelStats ?? EMPTY_CHANNEL_STATS);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载公海池失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadMeta();
  }, []);

  useEffect(() => {
    if (!metaLoaded) return;
    void loadData();
  }, [metaLoaded, page, pageSize, queryKey]);

  const buildLeadPayload = (
    record: CLeadItem,
    overrides: Partial<CLeadFormPayload> = {}
  ): CLeadFormPayload => ({
    leadName: record.leadName,
    phone: record.phone,
    sex: record.sex,
    age: record.age,
    education: record.education,
    wechat: record.wechat,
    customerType: record.customerType,
    city: record.city,
    address: record.address,
    sourceCode: record.sourceCode,
    channel: record.channel,
    channelDetail: record.channelDetail,
    stage: record.stage,
    ownerId: record.ownerId,
    clueLevel: record.clueLevel,
    mediaSource: record.mediaSource,
    certificateId: record.certificateId,
    certificateIds: record.certificateIds,
    profession: record.profession,
    tags: record.tags,
    remark: record.remark,
    ...overrides,
  });

  const updateLeadTags = async (record: CLeadItem, nextTagIds: number[]) => {
    try {
      await updateCLead(
        record.id,
        buildLeadPayload(record, {
          tags: buildTagSnapshots(nextTagIds, tagOptionGroups),
        })
      );
      messageApi.success("线索标签已更新");
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "更新标签失败");
    }
  };

  const updateLeadCertificates = async (
    record: CLeadItem,
    certificateIds: number[]
  ) => {
    try {
      const certificateNames = certificateIds
        .map((certificateId) =>
          certificateOptions.find((item) => item.id === certificateId)
            ?.certificateName
        )
        .filter((item): item is string => Boolean(item));
      await updateCLead(
        record.id,
        buildLeadPayload(record, {
          certificateId: certificateIds[0],
          certificateIds,
          profession: certificateNames.join("、"),
        })
      );
      messageApi.success("意向证书已更新");
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "更新意向证书失败"
      );
    }
  };

  const columns: TableColumnsType<CLeadItem> = [
    {
      title: "线索ID",
      dataIndex: "id",
      fixed: "left",
      width: 100,
      render: (value: number) => `X${String(value).padStart(6, "0")}`,
    },
    {
      title: "客户姓名",
      dataIndex: "leadName",
      fixed: "left",
      width: 140,
      render: (value: string, record) => (
        <Link className="prototype-link" to={`/crm/leads/${record.id}`}>
          {value}
        </Link>
      ),
    },
    {
      title: "联系电话",
      dataIndex: "phone",
      fixed: "left",
      width: 140,
      render: (value?: string) => (
        <MaskedCopyText
          value={value}
          masked
          maskType="phone"
          tooltipTitle="点击复制联系电话"
          copySuccessMessage="联系电话已复制"
          copyErrorMessage="复制联系电话失败"
        />
      ),
    },
    {
      title: "最新跟进",
      width: 260,
      render: (_, record) => {
        const followContent = record.latestFollowRecord?.content || "暂无跟进记录";
        const followTime = dateTimeOrDash(
          record.latestFollowRecord?.createdAt || record.lastFollowTime
        );
        return (
          <Tooltip
            title={
              <div>
                <div>{followContent}</div>
                <div className="mt-1 opacity-75">{followTime}</div>
              </div>
            }
          >
            <div className="min-w-0 cursor-default">
              <div className="truncate text-xs text-slate-700">{followContent}</div>
              <div className="mt-0.5 text-[11px] text-slate-400">{followTime}</div>
            </div>
          </Tooltip>
        );
      },
    },
    {
      title: "意向证书",
      dataIndex: "certificateName",
      width: 220,
      render: (_, record) => {
        const selectedIds = leadCertificateIds(record);
        const selectedNames =
          record.certificateNames?.length
            ? record.certificateNames
            : record.profession
              ? record.profession.split("、").filter(Boolean)
              : record.certificateName
                ? [record.certificateName]
                : [];
        const tooltipText = selectedNames.length
          ? selectedNames.join("、")
          : textOrDash(record.certificateName);
        return (
          <Tooltip title={tooltipText}>
            <div className="crm-inline-select-wrap">
              <Select<number[]>
                mode="multiple"
                size="small"
                className="crm-inline-select"
                value={selectedIds}
                options={certificateOptions.map((item) => ({
                  label: item.certificateName,
                  value: item.id,
                }))}
                placeholder="请选择意向证书"
                maxTagCount={1}
                maxTagPlaceholder={() => (
                  <span className="crm-inline-select-more">...</span>
                )}
                tagRender={({ label }) => (
                  <span className="crm-inline-select-text">{label}</span>
                )}
                onChange={(nextCertificateIds) =>
                  void updateLeadCertificates(record, nextCertificateIds)
                }
                suffixIcon={<i className="bi bi-chevron-down text-[10px]" />}
              />
            </div>
          </Tooltip>
        );
      },
    },
    {
      title: "跟进状态",
      width: 130,
      render: (_, record) => (
        <StatusTag
          variant={record.followStatus === "in_progress" ? "success" : "warning"}
          label={enumLabel(
            fieldOptions,
            "FOLLOW_STATUS",
            record.followStatus || "pending"
          )}
        />
      ),
    },
    {
      title: "来源渠道",
      width: 130,
      render: (_, record) => (
        <StatusTag
          variant="info"
          label={enumLabel(
            fieldOptions,
            "CLUE_CHANNEL",
            record.channel || record.sourceCode
          )}
        />
      ),
    },
    {
      title: "阶段",
      width: 140,
      render: (_, record) => (
        <StatusTag
          variant="info"
          label={enumLabel(fieldOptions, "CLUE_STAGE", record.stage)}
        />
      ),
    },
    {
      title: "线索标签",
      dataIndex: "tags",
      width: 240,
      render: (_, record) => (
        <div className="flex items-start gap-2">
          <div className="min-w-0 flex-1">{renderCrmTags(record.tags)}</div>
          <PermissionControl permission="crm:c-lead:update">
            <Tooltip title="编辑标签">
              <span>
                <TagChecklistPicker
                  compact
                  value={record.tags?.map((item) => item.tagId) ?? []}
                  groups={tagOptionGroups}
                  title="编辑线索标签"
                  placeholder="请选择线索标签"
                  onChange={(nextValue) => void updateLeadTags(record, nextValue)}
                />
              </span>
            </Tooltip>
          </PermissionControl>
        </div>
      ),
    },
    {
      title: "入池方式",
      width: 140,
      render: (_, record) => (
        <StatusTag
          variant="warning"
          label={
            enumLabel(fieldOptions, "ENTRY_POOL_WAY", record.poolMethod) === "-"
              ? "公海"
              : enumLabel(fieldOptions, "ENTRY_POOL_WAY", record.poolMethod)
          }
        />
      ),
    },
    {
      title: "入池时间",
      dataIndex: "lastPoolTime",
      width: 180,
      render: dateTimeOrDash,
    },
    {
      title: "所在城市",
      dataIndex: "city",
      width: 180,
      render: formatRegion,
    },
    {
      title: "意向度",
      width: 120,
      render: (_, record) => {
        const label = record.clueLevel
          ? enumLabel(fieldOptions, "CLUE_LEVEL", record.clueLevel)
          : textOrDash(record.intentionLevel);
        if (label === "-") return "-";
        return <ClueLevelBadge value={record.clueLevel} label={String(label)} />;
      },
    },
    {
      title: "退回原因",
      dataIndex: "returnReason",
      width: 220,
      render: textOrDash,
    },
    { title: "领取次数", dataIndex: "receiveCount", width: 100 },
    {
      title: "创建时间",
      dataIndex: "createdAt",
      width: 180,
      render: dateTimeOrDash,
    },
    {
      title: "操作",
      key: "actions",
      width: 140,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <Link to={`/crm/leads/${record.id}`}>
            <Button size="small" color="default" variant="filled">
              详情
            </Button>
          </Link>
          <PermissionControl permission="crm:c-lead:claim">
            <Button
              size="small"
              type="primary"
              onClick={async () => {
                await claimCLead(record.id);
                messageApi.success("领取成功");
                setSelectedLeadIds((previous) =>
                  previous.filter((item) => item !== record.id)
                );
                setQueryKey((previous) => previous + 1);
              }}
            >
              领取
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  const channelTabs = useMemo(
    () => [
      { key: "all", label: "全部", countColor: CHANNEL_COUNT_COLORS[0] },
      ...optionItems(fieldOptions, "CLUE_CHANNEL").map((option, index) => {
        const summary = channelSummary.find(
          (item) => String(item.channel) === String(option.value)
        );
        return {
          key: String(option.value),
          label: option.label,
          count: summary?.count || undefined,
          countColor: CHANNEL_COUNT_COLORS[(index + 1) % CHANNEL_COUNT_COLORS.length],
        };
      }),
    ],
    [channelSummary, fieldOptions]
  );

  const search = () => {
    setPage(1);
    setSelectedLeadIds([]);
    setQueryKey((previous) => previous + 1);
  };

  const applyCreatedRangeShortcut = (key: CreatedRangeShortcutKey) => {
    setCreatedRangeKey(key);
    setCreatedRange(createdRangeFor(key));
    setPage(1);
    setSelectedLeadIds([]);
    setQueryKey((previous) => previous + 1);
  };

  const applyCreatedRangeAll = () => {
    setCreatedRangeKey("all");
    setCreatedRange(null);
    setPage(1);
    setSelectedLeadIds([]);
    setQueryKey((previous) => previous + 1);
  };

  const batchClaim = async () => {
    if (!selectedLeadIds.length) {
      messageApi.warning("请先选择要领取的线索");
      return;
    }
    try {
      const result = await batchClaimCLeads(selectedLeadIds);
      if (result.failedCount > 0) {
        Modal.warning({
          title: "批量领取结果",
          width: 560,
          content: (
            <div className="space-y-3">
              <p>
                成功领取 {result.claimedCount} 条，失败 {result.failedCount} 条。
              </p>
              <div className="max-h-64 overflow-y-auto rounded-[8px] border border-slate-100 bg-slate-50 p-3 text-sm">
                {result.failedItems.map((item) => (
                  <div key={item.id} className="mb-2 last:mb-0">
                    <span className="font-medium text-slate-700">
                      {item.name || `线索${item.id}`}
                    </span>
                    <span className="ml-2 text-slate-500">{item.reason}</span>
                  </div>
                ))}
              </div>
            </div>
          ),
        });
      } else {
        messageApi.success(`已领取 ${result.claimedCount} 条线索`);
      }
      setSelectedLeadIds([]);
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "批量领取失败");
    }
  };

  const resetSearch = () => {
    setKeyword("");
    setSearchChannel(undefined);
    setStage(undefined);
    setFollowStatus(undefined);
    setTagIds([]);
    setCreatedRangeKey("all");
    setCreatedRange(null);
    setCity(undefined);
    setCertificateDimension(undefined);
    setPage(1);
    setSelectedLeadIds([]);
    setQueryKey((previous) => previous + 1);
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="公海池"
        actions={
          selectedLeadIds.length ? (
            <PermissionControl permission="crm:c-lead:claim">
              <Button
                type="primary"
                icon={<i className="bi bi-person-check" />}
                onClick={batchClaim}
              >
                批量领取
              </Button>
            </PermissionControl>
          ) : null
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard value={`${stats.total}`} label="全部公海线索" />
        <MetricCard
          value={`${stats.todayNew}`}
          label="今日新增"
          accent="text-emerald-600"
        />
        <MetricCard
          value={`${stats.pendingFollow}`}
          label="待跟进"
          accent="text-amber-600"
        />
        <MetricCard
          value={`${stats.poolCount}`}
          label="公海池"
          accent="text-blue-600"
        />
      </div>

      <PrototypeTabs
        activeKey={activeChannel || "all"}
        items={channelTabs}
        onChange={(key) => {
          if ((activeChannel || "all") === key) return;
          setActiveChannel(key === "all" ? undefined : key);
          setPage(1);
          setQueryKey((previous) => previous + 1);
        }}
      />

      {activeChannel ? (
        <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
          <MetricCard
            value={`${channelStats.todayNew}`}
            label="今日新增"
            className="border-l-[3px] border-l-[#4A90E2]"
          />
          <MetricCard
            value={`${channelStats.weekNew}`}
            label="本周新增"
            accent="text-indigo-600"
            className="border-l-[3px] border-l-[#7B68EE]"
          />
          <MetricCard
            value={`${channelStats.pending}`}
            label="待分配"
            accent="text-amber-600"
            className="border-l-[3px] border-l-[#F5A623]"
          />
          <MetricCard
            value={`${channelStats.assigned}`}
            label="已分配"
            accent="text-emerald-600"
            className="border-l-[3px] border-l-[#50C878]"
          />
          <MetricCard
            value={`${channelStats.conversionRate}%`}
            label="转化率"
            accent="text-rose-600"
            className="border-l-[3px] border-l-[#E74C3C]"
          />
        </div>
      ) : null}

      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 items-end gap-4 md:grid-cols-2 xl:grid-cols-6">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              allowClear
              placeholder="姓名 / 电话 / 线索ID"
            />
          </div>
          {!activeChannel ? (
            <div>
              <label className="prototype-filter-label">渠道</label>
              <Select
                allowClear
                options={optionItems(fieldOptions, "CLUE_CHANNEL")}
                value={searchChannel}
                onChange={setSearchChannel}
                placeholder="全部渠道"
              />
            </div>
          ) : null}
          <div>
            <label className="prototype-filter-label">阶段</label>
            <Select
              allowClear
              options={optionItems(fieldOptions, "CLUE_STAGE")}
              value={stage}
              onChange={setStage}
              placeholder="全部阶段"
            />
          </div>
          <div>
            <label className="prototype-filter-label">意向证书</label>
            <CertificateDimensionCascader
              value={certificateDimension}
              onChange={setCertificateDimension}
            />
          </div>
          <div>
            <label className="prototype-filter-label">所在城市</label>
            <CityCascader
              placeholder="全部城市"
              value={city}
              onChange={setCity}
            />
          </div>
          <div>
            <label className="prototype-filter-label">跟进状态</label>
            <Select
              allowClear
              options={optionItems(fieldOptions, "FOLLOW_STATUS")}
              value={followStatus}
              onChange={setFollowStatus}
              placeholder="全部状态"
            />
          </div>
          <div>
            <label className="prototype-filter-label">线索标签</label>
            <TagChecklistPicker
              value={tagIds}
              onChange={setTagIds}
              groups={tagOptionGroups}
              title="筛选线索标签"
              placeholder="全部标签"
            />
          </div>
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
          value={createdRange}
          onChange={(value) => {
            setCreatedRangeKey(value ? undefined : "all");
            setCreatedRange(value as DateRangeValue);
          }}
        />
        <div className="crm-created-shortcut-actions">
          <Button type="primary" onClick={search}>
            查询
          </Button>
          <Button onClick={resetSearch}>重置</Button>
        </div>
      </div>

      <div className="prototype-table-card">
        <DataTable<CLeadItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          rowSelection={{
            selectedRowKeys: selectedLeadIds,
            onChange: (keys) =>
              setSelectedLeadIds(keys.map((key) => Number(key))),
          }}
          scroll={{ x: 2250 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
    </div>
  );
}

export default LeadPoolPage;
