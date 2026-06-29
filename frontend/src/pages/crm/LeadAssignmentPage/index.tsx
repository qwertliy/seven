import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  DatePicker,
  Form,
  Input,
  Modal,
  message,
  type TableColumnsType,
} from "antd";
import dayjs from "dayjs";
import type { Dayjs } from "dayjs";
import { Link, useNavigate } from "react-router-dom";
import {
  batchAssignCLeads,
  fetchCCrmMetaOptions,
  fetchCFieldOptions,
  fetchCLeadPool,
  fetchCLeads,
  fetchCrmLeadRule,
  type CLeadItem,
  type CrmLeadRule,
  type FieldOptionGroups,
  type OptionItem,
} from "@/api/crm";
import PermissionControl from "@/components/auth/PermissionControl";
import MetricCard from "@/components/crm/MetricCard";
import { formatCurrency } from "@/components/crm/crmShared";
import MaskedCopyText from "@/components/MaskedCopyText";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import UserProfilePopover from "@/components/UserProfilePopover";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";
import {
  dateTimeOrDash,
  enumLabel,
  optionItems,
  textOrDash,
  userOptions,
} from "../cCrmShared";

type AssignFormValues = { ownerId: number; reason?: string };

const ASSIGN_STATUS_OPTIONS = [
  { label: "待分配", value: "pending" },
  { label: "已分配", value: "assigned" },
  { label: "分配失败", value: "failed" },
];

function assignStatusOf(record: CLeadItem) {
  if (record.ownerId && !record.inPublicPool) {
    return "assigned";
  }
  if (record.assignStatus === "failed") {
    return "failed";
  }
  return "pending";
}

function SalesCard({ user, leads }: { user: OptionItem; leads: CLeadItem[] }) {
  const assignedCount = leads.filter((item) => item.ownerId === user.id).length;
  return (
    <div className="rounded-[8px] bg-slate-50 p-4 text-center">
      <div className="mx-auto mb-2 flex h-12 w-12 items-center justify-center rounded-full bg-[#4A90E2] text-lg font-semibold text-white">
        {user.name.slice(0, 1)}
      </div>
      <div className="text-sm font-medium text-slate-900">{user.name}</div>
      <div className="mt-1 text-xs text-slate-500">
        当前负责 {assignedCount} 条
      </div>
      <div className="mt-2 text-[11px] text-emerald-600">在线</div>
    </div>
  );
}

function LeadAssignmentPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const navigate = useNavigate();
  const [assignForm] = Form.useForm<AssignFormValues>();
  const [items, setItems] = useState<CLeadItem[]>([]);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [fieldOptions, setFieldOptions] = useState<FieldOptionGroups>({});
  const [rule, setRule] = useState<CrmLeadRule | null>(null);
  const [ownerScopeType, setOwnerScopeType] = useState("SELF");
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [channel, setChannel] = useState<string>();
  const [assignStatus, setAssignStatus] = useState("pending");
  const [createdDate, setCreatedDate] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [selectedLeadIds, setSelectedLeadIds] = useState<number[]>([]);
  const [assignOpen, setAssignOpen] = useState(false);

  const loadMeta = async () => {
    try {
      const [meta, options, leadRule] = await Promise.all([
        fetchCCrmMetaOptions(),
        fetchCFieldOptions(),
        fetchCrmLeadRule(),
      ]);
      setUsers(meta.leadUsers);
      setOwnerScopeType(meta.leadOwnerScopeType);
      setFieldOptions(options);
      setRule(leadRule);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载分配配置失败"
      );
    }
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const params = {
        keyword: keyword || undefined,
        channel,
        createdFrom: createdDate,
        createdTo: createdDate,
        page,
        pageSize,
      };
      const response =
        assignStatus === "pending"
          ? await fetchCLeadPool(params)
          : await fetchCLeads({ ...params, assignStatus, ownerId: undefined });
      setItems(response.items);
      setTotal(response.total);
      setSelectedLeadIds((previous) =>
        previous.filter((id) => response.items.some((item) => item.id === id))
      );
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载待分配线索失败"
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
  }, [page, pageSize, queryKey]);

  const stats = useMemo(() => {
    const pendingCount =
      assignStatus === "pending"
        ? total
        : items.filter((item) => assignStatusOf(item) === "pending").length;
    const assignedCount = items.filter(
      (item) => assignStatusOf(item) === "assigned"
    ).length;
    return {
      pendingCount,
      assignedCount,
      onlineSales: users.length,
      responseTime: rule?.notifyBeforeMinutes
        ? `平均${rule.notifyBeforeMinutes}分钟`
        : "平均2分钟",
    };
  }, [items, rule, users.length]);

  const openAssign = (leadIds?: number[]) => {
    const targetIds = leadIds?.length ? leadIds : selectedLeadIds;
    if (!targetIds.length) {
      messageApi.warning("请先选择要分配的线索");
      return;
    }
    setSelectedLeadIds(targetIds);
    assignForm.resetFields();
    setAssignOpen(true);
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
    setChannel(undefined);
    setAssignStatus("pending");
    setCreatedDate(undefined);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const columns: TableColumnsType<CLeadItem> = [
    {
      title: "线索ID",
      dataIndex: "id",
      fixed: "left",
      width: 130,
      render: (value: number) => `L${String(value).padStart(8, "0")}`,
    },
    {
      title: "客户姓名",
      dataIndex: "leadName",
      width: 140,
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
      title: "来源渠道",
      width: 130,
      render: (_, record) =>
        enumLabel(
          fieldOptions,
          "CLUE_CHANNEL",
          record.channel || record.sourceCode
        ),
    },
    {
      title: "意向证书",
      dataIndex: "profession",
      width: 150,
      render: textOrDash,
    },
    { title: "意向班型", width: 130, render: () => "-" },
    { title: "预计金额", width: 120, render: () => formatCurrency(null) },
    {
      title: "创建时间",
      dataIndex: "createdAt",
      width: 180,
      render: dateTimeOrDash,
    },
    {
      title: "分配状态",
      width: 120,
      render: (_, record) => {
        const status = assignStatusOf(record);
        return (
          <StatusTag
            variant={
              status === "assigned"
                ? "success"
                : status === "failed"
                ? "danger"
                : "warning"
            }
            label={
              ASSIGN_STATUS_OPTIONS.find((item) => item.value === status)
                ?.label ?? status
            }
          />
        );
      },
    },
    {
      title: "分配给",
      dataIndex: "ownerName",
      width: 150,
      render: (_, record) => (
        <UserProfilePopover userId={record.ownerId} name={record.ownerName} />
      ),
    },
    {
      title: "操作",
      key: "actions",
      fixed: "right",
      width: 170,
      render: (_, record) => (
        <div className="prototype-table-actions">
          {assignStatusOf(record) === "assigned" ? (
            <Link to={`/crm/leads/${record.id}`}>
              <Button size="small" color="default" variant="filled">
                详情
              </Button>
            </Link>
          ) : (
            <PermissionControl permission="crm:c-lead:assign">
              <Button
                size="small"
                type="primary"
                onClick={() => openAssign([record.id])}
              >
                {assignStatusOf(record) === "failed" ? "重新分配" : "分配"}
              </Button>
            </PermissionControl>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="线索分配管理"
        actions={
          <div className="flex flex-wrap gap-2">
            <PermissionControl permission="settings:crm-lead-rule">
              <Button
                icon={<i className="bi bi-gear" />}
                onClick={() => navigate("/settings?tab=lead-rule")}
              >
                分配规则设置
              </Button>
            </PermissionControl>
            <PermissionControl permission="crm:c-lead:assign">
              <Button
                type="primary"
                icon={<i className="bi bi-diagram-3" />}
                onClick={() => openAssign()}
              >
                批量分配
              </Button>
            </PermissionControl>
          </div>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard value={`${stats.pendingCount}`} label="待分配线索" />
        <MetricCard
          value={`${stats.assignedCount}`}
          label="今日已分配"
          accent="text-emerald-600"
        />
        <MetricCard
          value={`${stats.onlineSales}`}
          label="在线销售"
          accent="text-blue-600"
        />
        <MetricCard
          value={stats.responseTime}
          label="响应时间"
          accent="text-amber-600"
        />
      </div>

      <div className="mb-4 rounded-[8px] bg-white p-5 shadow-sm">
        <div className="mb-4 flex items-center gap-2 text-[15px] font-semibold text-slate-900">
          <i className="bi bi-sliders text-[#4A90E2]" />
          当前分配规则
        </div>
        <div className="space-y-2">
          <div className="flex items-center rounded-[6px] bg-slate-50 px-4 py-3 text-sm">
            <div className="w-40 shrink-0 text-slate-500">分配方式</div>
            <div className="min-w-0 flex-1">
              轮询分配（
              {rule?.autoAssignEnabled ? "自动分配已开启" : "自动分配未开启"}）
            </div>
            <PermissionControl permission="settings:crm-lead-rule">
              <Button
                size="small"
                onClick={() => navigate("/settings?tab=lead-rule")}
              >
                修改
              </Button>
            </PermissionControl>
          </div>
          <div className="flex items-center rounded-[6px] bg-slate-50 px-4 py-3 text-sm">
            <div className="w-40 shrink-0 text-slate-500">单日上限</div>
            <div className="min-w-0 flex-1">
              每人每日最多领取 {rule?.maxClaimPerDay ?? 0} 条线索，最多持有{" "}
              {rule?.maxOwnedLeads ?? 0} 条
            </div>
            <PermissionControl permission="settings:crm-lead-rule">
              <Button
                size="small"
                onClick={() => navigate("/settings?tab=lead-rule")}
              >
                修改
              </Button>
            </PermissionControl>
          </div>
          <div className="flex items-center rounded-[6px] bg-slate-50 px-4 py-3 text-sm">
            <div className="w-40 shrink-0 text-slate-500">回收规则</div>
            <div className="min-w-0 flex-1">
              {rule?.noFollowRecycleDays ?? 0} 天内未跟进自动回收到公海
            </div>
            <PermissionControl permission="settings:crm-lead-rule">
              <Button
                size="small"
                onClick={() => navigate("/settings?tab=lead-rule")}
              >
                修改
              </Button>
            </PermissionControl>
          </div>
        </div>
      </div>

      <div className="mb-4 rounded-[8px] bg-white p-5 shadow-sm">
        <div className="mb-4 flex items-center gap-2 text-[15px] font-semibold text-slate-900">
          <i className="bi bi-people text-[#4A90E2]" />
          销售承接概览
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {users.slice(0, 8).map((user) => (
            <SalesCard key={user.id} user={user} leads={items} />
          ))}
        </div>
      </div>

      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              placeholder="线索ID / 姓名 / 电话"
            />
          </div>
          <div>
            <label className="prototype-filter-label">来源渠道</label>
            <Select
              allowClear
              value={channel}
              onChange={setChannel}
              options={optionItems(fieldOptions, "CLUE_CHANNEL")}
              placeholder="全部渠道"
            />
          </div>
          <div>
            <label className="prototype-filter-label">分配状态</label>
            <Select
              searchMode="off"
              value={assignStatus}
              onChange={(value) => setAssignStatus(value || "pending")}
              options={ASSIGN_STATUS_OPTIONS}
              placeholder="全部状态"
            />
          </div>
          <div>
            <label className="prototype-filter-label">创建时间</label>
            <DatePicker
              className="w-full"
              value={createdDate ? dayjs(createdDate) : null}
              onChange={(value: Dayjs | null) =>
                setCreatedDate(value?.format("YYYY-MM-DD"))
              }
              placeholder="请选择日期"
            />
          </div>
          <div className="flex items-end gap-3">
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
            getCheckboxProps: (record) => ({
              disabled: assignStatusOf(record) === "assigned",
            }),
          }}
          scroll={{ x: 1520 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 20);
          }}
        />
      </div>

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
            <Select
              options={userOptions(users)}
              placeholder="请选择接收销售"
              disabled={ownerScopeType === "NONE"}
            />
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

export default LeadAssignmentPage;
