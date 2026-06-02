import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  Form,
  Input,
  Modal,
  Space,
  Tooltip,
  message,
  type TableColumnsType,
} from "antd";
import { Link } from "react-router-dom";
import {
  batchAssignCLeads,
  createCLead,
  createCLeadFollowRecord,
  fetchCFieldOptions,
  fetchCLeads,
  fetchCCrmMetaOptions,
  releaseCLead,
  syncCLeadsToAiPhone,
  updateCLead,
  updateCLeadStage,
  type CLeadFormPayload,
  type CLeadItem,
  type FieldOptionGroups,
  type OptionItem,
} from "@/api/crm";
import useAuth from "@/components/auth/useAuth";
import PermissionControl from "@/components/auth/PermissionControl";
import CertificateDimensionCascader, {
  type CertificateDimensionPath,
} from "@/components/CertificateDimensionCascader";
import FollowRecordModal from "@/components/crm/FollowRecordModal";
import MetricCard from "@/components/crm/MetricCard";
import CityCascader from "@/components/CityCascader";
import PageHeader from "@/components/PageHeader";
import PrototypeTabs from "@/components/PrototypeTabs";
import StatusTag from "@/components/StatusTag";
import UserProfilePopover from "@/components/UserProfilePopover";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";
import { formatRegion, type RegionCodePath } from "@/utils/region";
import "@/styles/common.css";
import {
  ClueLevelBadge,
  LeadFormModal,
  dateTimeOrDash,
  enumLabel,
  optionMeta,
  optionItems,
  textOrDash,
  userOptions,
} from "../cCrmShared";
import "./index.css";

const EMPTY_CHANNEL_STATS = {
  todayNew: 0,
  weekNew: 0,
  pending: 0,
  assigned: 0,
  conversionRate: 0,
};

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

function LeadListPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const { permissionCodes } = useAuth();
  const canAssign = permissionCodes.includes("crm:c-lead:assign");
  const canSyncAiPhone = permissionCodes.includes("crm:c-lead:sync-ai-phone");
  const [assignForm] = Form.useForm<{ ownerId: number; reason?: string }>();
  const [items, setItems] = useState<CLeadItem[]>([]);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [currentUser, setCurrentUser] = useState<OptionItem | null>(null);
  const [ownerScopeType, setOwnerScopeType] = useState("SELF");
  const [fieldOptions, setFieldOptions] = useState<FieldOptionGroups>({});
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
  const [metaLoaded, setMetaLoaded] = useState(false);
  const [loading, setLoading] = useState(false);
  const [tableLoading, setTableLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [keyword, setKeyword] = useState("");
  const [activeChannel, setActiveChannel] = useState<string>();
  const [searchChannel, setSearchChannel] = useState<string>();
  const [stage, setStage] = useState<string>();
  const [followStatus, setFollowStatus] = useState<string>();
  const [ownerId, setOwnerId] = useState<number>();
  const [city, setCity] = useState<RegionCodePath>();
  const [certificateDimension, setCertificateDimension] =
    useState<CertificateDimensionPath>();
  const [editingItem, setEditingItem] = useState<CLeadItem | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [followLead, setFollowLead] = useState<CLeadItem | null>(null);
  const [assignOpen, setAssignOpen] = useState(false);
  const [selectedLeadIds, setSelectedLeadIds] = useState<number[]>([]);

  const loadMeta = async () => {
    try {
      const [meta, options] = await Promise.all([
        fetchCCrmMetaOptions(),
        fetchCFieldOptions(),
      ]);
      setUsers(meta.leadUsers);
      setCurrentUser(meta.currentUser);
      setOwnerScopeType(meta.leadOwnerScopeType);
      setFieldOptions(options);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载基础选项失败"
      );
    } finally {
      setMetaLoaded(true);
    }
  };

  const loadData = async () => {
    if (items.length === 0) {
      setLoading(true);
    }
    setTableLoading(true);
    try {
      const response = await fetchCLeads({
        keyword: keyword || undefined,
        channel: activeChannel || searchChannel,
        stage,
        followStatus,
        ownerId: ownerScopeType === "SELF" ? undefined : ownerId,
        city: city?.at(-1),
        ...certificateDimensionParams(certificateDimension),
        page,
        pageSize,
      });
      setItems(response.items);
      setStats(response.stats);
      setChannelSummary(response.stats.channelSummary ?? []);
      setChannelStats(response.stats.channelStats ?? EMPTY_CHANNEL_STATS);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载线索失败");
    } finally {
      setLoading(false);
      setTableLoading(false);
    }
  };

  useEffect(() => {
    void loadMeta();
  }, []);

  useEffect(() => {
    if (!metaLoaded) return;
    void loadData();
  }, [metaLoaded, page, pageSize, queryKey, ownerScopeType]);

  const columns: TableColumnsType<CLeadItem> = useMemo(
    () => [
      {
        title: "线索ID",
        dataIndex: "id",
        width: 100,
        fixed: "left",
        render: (value: number) => `X${String(value).padStart(6, "0")}`,
      },
      {
        title: "客户姓名",
        dataIndex: "leadName",
        width: 140,
        fixed: "left",
        render: (_, record) => (
          <Link className="prototype-link" to={`/crm/leads/${record.id}`}>
            {record.leadName}
          </Link>
        ),
      },
      {
        title: "联系电话",
        dataIndex: "phone",
        width: 140,
        fixed: "left",
        render: textOrDash,
      },
      {
        title: "最新跟进",
        width: 260,
        render: (_, record) => {
          const followContent =
            record.latestFollowRecord?.content || "暂无跟进记录";
          const followTime = dateTimeOrDash(
            record.latestFollowRecord?.createdAt || record.lastFollowTime
          );
          return (
            <div className="flex items-start gap-2">
              <Tooltip
                title={
                  <div>
                    <div>{followContent}</div>
                    <div className="mt-1 opacity-75">{followTime}</div>
                  </div>
                }
              >
                <div className="min-w-0 flex-1 cursor-default">
                  <div className="truncate text-xs text-slate-700">
                    {followContent}
                  </div>
                  <div className="mt-0.5 text-[11px] text-slate-400">
                    {followTime}
                  </div>
                </div>
              </Tooltip>
              <PermissionControl permission="crm:c-lead:follow">
                <Tooltip title="新增跟进">
                  <Button
                    size="small"
                    shape="circle"
                    icon={<i className="bi bi-plus" />}
                    onClick={() => setFollowLead(record)}
                  />
                </Tooltip>
              </PermissionControl>
            </div>
          );
        },
      },
      {
        title: "意向证书",
        dataIndex: "certificateName",
        width: 180,
        render: (value?: string) => (
          <Tooltip title={textOrDash(value)}>
            <span className="block truncate whitespace-nowrap">
              {textOrDash(value)}
            </span>
          </Tooltip>
        ),
      },
      { title: "城市", dataIndex: "city", width: 180, render: formatRegion },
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
        width: 160,
        render: (_, record) => {
          return (
            <PermissionControl
              permission="crm:c-lead:update"
              fallback={
                <StatusTag
                  variant="info"
                  label={enumLabel(fieldOptions, "CLUE_STAGE", record.stage)}
                />
              }
            >
              <Select
                size="small"
                className="min-w-[128px] [&_.ant-select-selector]:!border-0 [&_.ant-select-selector]:!bg-transparent [&_.ant-select-selector]:!shadow-none"
                searchMode="off"
                value={record.stage}
                options={optionItems(fieldOptions, "CLUE_STAGE").map((item) => ({
                  ...item,
                  label: (
                    <span className="inline-flex items-center gap-2">
                      <span
                        className="inline-block h-2 w-2 rounded-full"
                        style={{ background: optionMeta(fieldOptions, "CLUE_STAGE", item.value)?.color || "#94a3b8" }}
                      />
                      {item.label}
                    </span>
                  ),
                }))}
                onChange={async (nextStage) => {
                  await updateCLeadStage(record.id, nextStage);
                  messageApi.success("阶段已更新");
                  setQueryKey((previous) => previous + 1);
                }}
                suffixIcon={<i className="bi bi-chevron-down text-[10px]" />}
              />
            </PermissionControl>
          );
        },
      },
      {
        title: "意向度",
        width: 120,
        render: (_, record) => {
          const label = record.clueLevel
            ? enumLabel(fieldOptions, "CLUE_LEVEL", record.clueLevel)
            : textOrDash(record.intentionLevel);
          if (label === "-") return "-";
          return (
            <ClueLevelBadge value={record.clueLevel} label={String(label)} />
          );
        },
      },
      {
        title: "跟进状态",
        width: 130,
        render: (_, record) => (
          <StatusTag
            variant={
              record.followStatus === "in_progress" ? "success" : "warning"
            }
            label={enumLabel(
              fieldOptions,
              "FOLLOW_STATUS",
              record.followStatus || "pending"
            )}
          />
        ),
      },
      {
        title: "负责人",
        dataIndex: "ownerName",
        width: 150,
        render: (_, record) => (
          <UserProfilePopover userId={record.ownerId} name={record.ownerName} />
        ),
      },
      {
        title: "创建时间",
        dataIndex: "createdAt",
        width: 180,
        render: dateTimeOrDash,
      },
      {
        title: "分配时间",
        dataIndex: "assignTime",
        width: 180,
        render: dateTimeOrDash,
      },
      {
        title: "下次跟进",
        dataIndex: "nextFollowTime",
        width: 180,
        render: dateTimeOrDash,
      },
      {
        title: "操作",
        key: "actions",
        width: 260,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Link to={`/crm/leads/${record.id}`}>
              <Button size="small" color="default" variant="filled">
                详情
              </Button>
            </Link>
            <PermissionControl permission="crm:c-lead:update">
              <Button
                size="small"
                color="default"
                variant="filled"
                onClick={() => {
                  setEditingItem(record);
                  setModalOpen(true);
                }}
              >
                编辑
              </Button>
            </PermissionControl>
            <PermissionControl permission="crm:c-lead:assign">
              <Button
                size="small"
                color="default"
                variant="filled"
                onClick={() => {
                  setSelectedLeadIds([record.id]);
                  assignForm.setFieldsValue({
                    ownerId: record.ownerId,
                    reason: "",
                  });
                  setAssignOpen(true);
                }}
              >
                分配
              </Button>
            </PermissionControl>
            <PermissionControl permission="crm:c-lead:release">
              <Button
                size="small"
                danger
                onClick={async () => {
                  await releaseCLead(record.id, {
                    reason: "手动退回公海",
                    poolMethod: "returned",
                  });
                  messageApi.success("已退回公海");
                  setQueryKey((previous) => previous + 1);
                }}
              >
                退回
              </Button>
            </PermissionControl>
          </div>
        ),
      },
    ],
    [assignForm, fieldOptions, messageApi]
  );

  const channelTabs = useMemo(
    () => [
      { key: "all", label: "全部" },
      ...optionItems(fieldOptions, "CLUE_CHANNEL").map((option) => {
        const summary = channelSummary.find(
          (item) => String(item.channel) === String(option.value)
        );
        return {
          key: String(option.value),
          label: option.label,
          count: summary?.count || undefined,
        };
      }),
    ],
    [channelSummary, fieldOptions]
  );

  const submitForm = async (payload: CLeadFormPayload) => {
    setSubmitting(true);
    try {
      const submitPayload = editingItem
        ? payload
        : { ...payload, channel: payload.channel || activeChannel };
      if (editingItem) {
        await updateCLead(editingItem.id, submitPayload);
        messageApi.success("线索已更新");
      } else {
        await createCLead(submitPayload);
        messageApi.success("线索已创建");
      }
      setModalOpen(false);
      setEditingItem(null);
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "提交失败");
    } finally {
      setSubmitting(false);
    }
  };
  const openBatchAssign = () => {
    if (!selectedLeadIds.length) {
      messageApi.warning("请先选择要分配的线索");
      return;
    }
    assignForm.resetFields();
    setAssignOpen(true);
  };
  const handleSyncAiPhone = () => {
    if (!selectedLeadIds.length) {
      messageApi.warning("请先选择要同步的线索");
      return;
    }
    Modal.confirm({
      title: "同步AI手机",
      content: `确定将选中的 ${selectedLeadIds.length} 条线索同步到AI手机后台吗？已绑定AI手机员工的负责人会直接作为分配员工。`,
      okText: "确认同步",
      cancelText: "取消",
      centered: true,
      onOk: async () => {
        const result = await syncCLeadsToAiPhone(selectedLeadIds);
        messageApi.success(
          `已提交${result.submittedCount}条，成功分配${result.assignedCount}条，跳过${result.skippedCount}条`
        );
        setSelectedLeadIds([]);
      },
    });
  };
  const submitAssign = async () => {
    const values = await assignForm.validateFields();
    setSubmitting(true);
    try {
      const result = await batchAssignCLeads({
        leadIds: selectedLeadIds,
        ownerId: values.ownerId,
        reason: values.reason,
      });
      messageApi.success(`已分配 ${result.assignedCount} 条线索`);
      setAssignOpen(false);
      setSelectedLeadIds([]);
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "分配失败");
    } finally {
      setSubmitting(false);
    }
  };
  const search = () => {
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };
  const resetSearch = () => {
    setKeyword("");
    setSearchChannel(undefined);
    setStage(undefined);
    setFollowStatus(undefined);
    setOwnerId(undefined);
    setCity(undefined);
    setCertificateDimension(undefined);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="线索列表"
        actions={
          <Space wrap>
            <PermissionControl permission="crm:c-lead:export">
              <Button icon={<i className="bi bi-download" />}>导出</Button>
            </PermissionControl>
            <PermissionControl permission="crm:c-lead:create">
              <Button
                type="primary"
                icon={<i className="bi bi-plus-lg" />}
                onClick={() => {
                  setEditingItem(null);
                  setModalOpen(true);
                }}
              >
                新增线索
              </Button>
            </PermissionControl>
            {selectedLeadIds.length ? (
              <>
                <PermissionControl permission="crm:c-lead:sync-ai-phone">
                  <Button
                    icon={<i className="bi bi-phone" />}
                    onClick={handleSyncAiPhone}
                  >
                    同步AI手机
                  </Button>
                </PermissionControl>
                <PermissionControl permission="crm:c-lead:assign">
                  <Button
                    icon={<i className="bi bi-person-check" />}
                    onClick={openBatchAssign}
                  >
                    批量分配
                  </Button>
                </PermissionControl>
              </>
            ) : null}
          </Space>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard value={`${stats.total}`} label="全部线索" />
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
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="姓名 / 电话 / 线索ID"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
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
          {ownerScopeType !== "SELF" ? (
            <div>
              <label className="prototype-filter-label">负责人</label>
              <Select
                allowClear
                options={userOptions(users)}
                value={ownerId}
                onChange={setOwnerId}
                placeholder="全部负责人"
              />
            </div>
          ) : null}
        </div>
        <div className="mt-4 flex gap-3">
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
          loading={tableLoading || loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          rowSelection={
            canAssign || canSyncAiPhone
              ? {
                  selectedRowKeys: selectedLeadIds,
                  onChange: (keys) =>
                    setSelectedLeadIds(keys.map((key) => Number(key))),
                }
              : undefined
          }
          scroll={{ x: 2140 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>

      <LeadFormModal
        open={modalOpen}
        loading={submitting}
        initialValues={editingItem}
        defaultChannel={activeChannel}
        users={users}
        currentUser={currentUser}
        ownerScopeType={ownerScopeType}
        fieldOptions={fieldOptions}
        onCancel={() => {
          setModalOpen(false);
          setEditingItem(null);
        }}
        onSubmit={submitForm}
      />

      <FollowRecordModal
        open={Boolean(followLead)}
        loading={submitting}
        onCancel={() => setFollowLead(null)}
        onSubmit={async (payload) => {
          if (!followLead) return;
          setSubmitting(true);
          try {
            await createCLeadFollowRecord(followLead.id, payload);
            messageApi.success("跟进已记录");
            setFollowLead(null);
            setQueryKey((previous) => previous + 1);
          } finally {
            setSubmitting(false);
          }
        }}
      />

      <Modal
        destroyOnHidden
        open={assignOpen}
        title={
          selectedLeadIds.length > 1
            ? `批量分配 ${selectedLeadIds.length} 条线索`
            : "分配线索"
        }
        confirmLoading={submitting}
        onCancel={() => setAssignOpen(false)}
        onOk={submitAssign}
      >
        <Form
          form={assignForm}
          layout="vertical"
          onKeyDown={submitOnEnter(submitAssign)}
        >
          <Form.Item
            label="接收销售"
            name="ownerId"
            rules={[{ required: true, message: "请选择接收销售" }]}
          >
            <Select options={userOptions(users)} placeholder="请选择接收销售" />
          </Form.Item>
          <Form.Item
            label="分配说明"
            name="reason"
            rules={[{ max: 500, message: "分配说明不能超过 500 个字符" }]}
          >
            <Input.TextArea rows={3} placeholder="请输入分配说明" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

export default LeadListPage;
