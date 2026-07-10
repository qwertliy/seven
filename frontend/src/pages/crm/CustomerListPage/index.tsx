import { useCallback, useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  DatePicker,
  Input,
  Modal,
  Space,
  message,
  type TableColumnsType,
} from "antd";
import dayjs, { type Dayjs } from "dayjs";
import { Link, useNavigate } from "react-router-dom";
import {
  confirmCDeal,
  createCCustomer,
  createCCustomerFollowRecord,
  exportCCustomers,
  fetchCCustomerDetail,
  fetchCCrmMetaOptions,
  fetchCCustomers,
  fetchCFieldOptions,
  fetchSystemTagOptions,
  syncCCustomersToAiPhone,
  updateCCustomer,
  type CConfirmDealPayload,
  type COrderItem,
  type CCustomerFormPayload,
  type CCustomerDetailResponse,
  type CCustomerItem,
  type FieldOptionGroups,
  type OptionItem,
  type SystemTagOptionGroup,
} from "@/api/crm";
import MaskedCopyText from "@/components/MaskedCopyText";
import useAuth from "@/components/auth/useAuth";
import PermissionControl from "@/components/auth/PermissionControl";
import { hasPermission } from "@/components/auth/permission";
import CityCascader from "@/components/CityCascader";
import FollowRecordModal from "@/components/crm/FollowRecordModal";
import MetricCard from "@/components/crm/MetricCard";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import UserProfilePopover from "@/components/UserProfilePopover";
import ChinaumsPaymentModal from "@/pages/crm/components/ChinaumsPaymentModal";
import { submitOnEnter } from "@/utils/form";
import { type RegionCodePath } from "@/utils/region";
import "@/styles/common.css";
import {
  ConfirmDealModal,
  CustomerFormModal,
  TagChecklistPicker,
  dateTimeOrDash,
  enumLabel,
  renderCrmTags,
  regionOrDash,
  userOptions,
} from "../cCrmShared";
import { orderForAutoOnlinePayment } from "../cOrderActions";
import { showCOrderHeadTeacherWechatModal } from "../cOrderEffectiveNotice";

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

function maskWechat(value: string) {
  if (value.length <= 3) return "***";
  if (value.length <= 6) return `${value.slice(0, 1)}***${value.slice(-1)}`;
  return `${value.slice(0, 3)}***${value.slice(-2)}`;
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

function CustomerListPage() {
  const navigate = useNavigate();
  const [messageApi, contextHolder] = message.useMessage();
  const { permissionCodes, user } = useAuth();
  const canSyncAiPhone = permissionCodes.includes("crm:c-customer:sync-ai-phone");
  const [items, setItems] = useState<CCustomerItem[]>([]);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [currentUser, setCurrentUser] = useState<OptionItem | null>(null);
  const [ownerScopeType, setOwnerScopeType] = useState("SELF");
  const [fieldOptions, setFieldOptions] = useState<FieldOptionGroups>({});
  const [tagOptionGroups, setTagOptionGroups] = useState<SystemTagOptionGroup[]>([]);
  const [stats, setStats] = useState({
    total: 0,
    activeCount: 0,
    pendingFollow: 0,
  });
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string>();
  const [ownerId, setOwnerId] = useState<number>();
  const [city, setCity] = useState<RegionCodePath>();
  const [tagIds, setTagIds] = useState<number[]>([]);
  const [createdRangeKey, setCreatedRangeKey] = useState<CreatedRangeKey>("all");
  const [createdRange, setCreatedRange] = useState<DateRangeValue>(null);
  const [editingItem, setEditingItem] = useState<CCustomerItem | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [followCustomer, setFollowCustomer] = useState<CCustomerItem | null>(
    null
  );
  const [dealCustomer, setDealCustomer] = useState<CCustomerItem | null>(null);
  const [dealCustomerDetail, setDealCustomerDetail] =
    useState<CCustomerDetailResponse | null>(null);
  const [dealPreparingCustomerId, setDealPreparingCustomerId] = useState<number>();
  const [paymentOrder, setPaymentOrder] = useState<COrderItem | null>(null);
  const [selectedCustomerIds, setSelectedCustomerIds] = useState<number[]>([]);

  const loadMeta = async () => {
    try {
      const [meta, options, tagGroups] = await Promise.all([
        fetchCCrmMetaOptions(),
        fetchCFieldOptions(),
        fetchSystemTagOptions("CUSTOMER"),
      ]);
      setUsers(meta.customerUsers);
      setCurrentUser(meta.currentUser);
      setOwnerScopeType(meta.customerOwnerScopeType);
      setFieldOptions(options);
      setTagOptionGroups(tagGroups);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载基础选项失败"
      );
    }
  };

  const buildQueryParams = () => ({
    keyword: keyword || undefined,
    status,
    ownerId: ownerScopeType === "SELF" ? undefined : ownerId,
    city: city?.at(-1),
    tagIds: tagIds.length ? tagIds.join(",") : undefined,
    createdFrom: createdRange?.[0]?.startOf("day").toISOString(),
    createdTo: createdRange?.[1]?.endOf("day").toISOString(),
  });

  const downloadBlob = (blob: Blob, filename: string) => {
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchCCustomers({
        ...buildQueryParams(),
        page,
        pageSize,
      });
      setItems(response.items);
      setStats(response.stats);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载客户失败");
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

  const openDealModal = useCallback(async (record: CCustomerItem) => {
    setDealPreparingCustomerId(record.id);
    setDealCustomer(null);
    setDealCustomerDetail(null);
    try {
      const detail = await fetchCCustomerDetail(record.id);
      setDealCustomerDetail(detail);
      setDealCustomer(detail.customer || record);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载客户成交信息失败");
    } finally {
      setDealPreparingCustomerId(undefined);
    }
  }, [messageApi]);

  const columns: TableColumnsType<CCustomerItem> = useMemo(
    () => [
      {
        title: "客户姓名",
        dataIndex: "customerName",
        fixed: "left",
        width: 150,
        render: (_, record) => (
          <Link className="prototype-link" to={`/crm/customers/${record.id}`}>
            {record.customerName}
          </Link>
        ),
      },
      {
        title: "手机号",
        dataIndex: "phone",
        width: 140,
        render: (value?: string) => (
          <MaskedCopyText
            value={value}
            masked
            maskType="phone"
            tooltipTitle="点击复制手机号"
            copySuccessMessage="手机号已复制"
            copyErrorMessage="复制手机号失败"
          />
        ),
      },
      {
        title: "身份证号",
        dataIndex: "idCardNo",
        width: 190,
        render: (value?: string) => (
          <MaskedCopyText
            value={value}
            masked
            maskType="idCard"
            tooltipTitle="点击复制身份证号"
            copySuccessMessage="身份证号已复制"
            copyErrorMessage="复制身份证号失败"
          />
        ),
      },
      {
        title: "微信",
        dataIndex: "wechat",
        width: 140,
        render: (value?: string) => (
          <MaskedCopyText
            value={value}
            masked
            maskText={maskWechat}
            tooltipTitle="点击复制微信"
            copySuccessMessage="微信已复制"
            copyErrorMessage="复制微信失败"
          />
        ),
      },
      {
        title: "学历",
        dataIndex: "education",
        width: 120,
        render: (value?: string) => enumLabel(fieldOptions, "EDUCATION", value),
      },
      { title: "城市", dataIndex: "city", width: 180, render: regionOrDash },
      {
        title: "客户状态",
        dataIndex: "status",
        width: 120,
        render: (value?: string) =>
          enumLabel(fieldOptions, "CUSTOMER_STATUS", value),
      },
      {
        title: "客户标签",
        dataIndex: "tags",
        width: 220,
        render: (_, record) => renderCrmTags(record.tags),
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
        title: "最近跟进",
        dataIndex: "lastFollowTime",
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
        width: 300,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <PermissionControl permission="crm:c-customer:follow">
              <Button
                size="small"
                type="primary"
                onClick={() => setFollowCustomer(record)}
              >
                跟进
              </Button>
            </PermissionControl>
            <Link to={`/crm/customers/${record.id}`}>
              <Button size="small" color="default" variant="filled">
                详情
              </Button>
            </Link>
            <PermissionControl permission="crm:c-customer:update">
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
            <PermissionControl permission="crm:c-deal:create">
              <Button
                size="small"
                color="default"
                variant="filled"
                loading={dealPreparingCustomerId === record.id}
                onClick={() => void openDealModal(record)}
              >
                发起成交
              </Button>
            </PermissionControl>
          </div>
        ),
      },
    ],
    [dealPreparingCustomerId, fieldOptions, openDealModal]
  );

  const latestStudentOrder =
    dealCustomerDetail?.dealOrders?.find((order) => order.studentId) ?? null;
  const dealCustomerSnapshot = dealCustomerDetail?.customer ?? dealCustomer;

  const dealInitialValues = useMemo<Partial<CConfirmDealPayload>>(
    () => {
      if (!dealCustomerSnapshot) return {};
      if (latestStudentOrder?.studentId) {
        return {
          studentDealMode: "EXISTING",
          studentId: latestStudentOrder.studentId,
          customerName: latestStudentOrder.customerName || dealCustomerSnapshot.customerName,
          phone: latestStudentOrder.phone || dealCustomerSnapshot.phone,
          idCardNo: dealCustomerSnapshot.idCardNo,
          sex: dealCustomerSnapshot.sex,
          wechat: dealCustomerSnapshot.wechat,
          education: dealCustomerSnapshot.education,
          city: dealCustomerSnapshot.city,
          address: dealCustomerSnapshot.address,
        };
      }
      return {
        customerName: dealCustomerSnapshot.customerName,
        phone: dealCustomerSnapshot.phone,
        idCardNo: dealCustomerSnapshot.idCardNo,
        sex: dealCustomerSnapshot.sex,
        wechat: dealCustomerSnapshot.wechat,
        education: dealCustomerSnapshot.education,
        city: dealCustomerSnapshot.city,
        address: dealCustomerSnapshot.address,
      };
    },
    [dealCustomerSnapshot, latestStudentOrder]
  );

  const submitForm = async (payload: CCustomerFormPayload) => {
    setSubmitting(true);
    try {
      if (editingItem) {
        await updateCCustomer(editingItem.id, payload);
        messageApi.success("客户已更新");
      } else {
        await createCCustomer(payload);
        messageApi.success("客户已创建");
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
  const search = () => {
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };
  const applyCreatedRangeShortcut = (key: CreatedRangeShortcutKey) => {
    setCreatedRangeKey(key);
    setCreatedRange(createdRangeFor(key));
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };
  const applyCreatedRangeAll = () => {
    setCreatedRangeKey("all");
    setCreatedRange(null);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };
  const resetSearch = () => {
    setKeyword("");
    setStatus(undefined);
    setOwnerId(undefined);
    setCity(undefined);
    setTagIds([]);
    setCreatedRangeKey("all");
    setCreatedRange(null);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };
  const exportData = async () => {
    setExporting(true);
    try {
      const blob = await exportCCustomers(buildQueryParams());
      downloadBlob(blob, `客户列表-${new Date().toISOString().slice(0, 10)}.csv`);
      messageApi.success("客户列表已导出");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "导出客户列表失败");
    } finally {
      setExporting(false);
    }
  };
  const handleSyncAiPhone = () => {
    if (!selectedCustomerIds.length) {
      messageApi.warning("请先选择要同步的客户");
      return;
    }
    Modal.confirm({
      title: "同步AI手机",
      content: `确定将选中的 ${selectedCustomerIds.length} 条客户同步到AI手机后台吗？已绑定AI手机员工的负责人会直接作为分配员工。`,
      okText: "确认同步",
      cancelText: "取消",
      centered: true,
      onOk: async () => {
        const result = await syncCCustomersToAiPhone(selectedCustomerIds);
        messageApi.success(
          `已提交${result.submittedCount}条，成功分配${result.assignedCount}条，跳过${result.skippedCount}条`
        );
        setSelectedCustomerIds([]);
      },
    });
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="客户列表"
        actions={
          <Space wrap>
            <PermissionControl permission="crm:c-customer:export">
              <Button icon={<i className="bi bi-download" />} loading={exporting} onClick={exportData}>
                导出
              </Button>
            </PermissionControl>
            <PermissionControl permission="crm:c-customer:create">
              <Button
                type="primary"
                icon={<i className="bi bi-plus-lg" />}
                onClick={() => {
                  setEditingItem(null);
                  setModalOpen(true);
                }}
              >
                新增客户
              </Button>
            </PermissionControl>
            {selectedCustomerIds.length ? (
              <PermissionControl permission="crm:c-customer:sync-ai-phone">
                <Button
                  icon={<i className="bi bi-phone" />}
                  onClick={handleSyncAiPhone}
                >
                  同步AI手机
                </Button>
              </PermissionControl>
            ) : null}
          </Space>
        }
      />
      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-3">
        <MetricCard value={`${stats.total}`} label="客户总数" />
        <MetricCard
          value={`${stats.activeCount}`}
          label="待成交客户"
          accent="text-emerald-600"
        />
        <MetricCard
          value={`${stats.pendingFollow}`}
          label="待跟进客户"
          accent="text-amber-600"
        />
      </div>
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="姓名 / 手机号"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
          </div>
          <div>
            <label className="prototype-filter-label">客户状态</label>
            <Select
              allowClear
              value={status}
              onChange={setStatus}
              placeholder="全部客户状态"
              options={[
                { label: "待成交", value: "ACTIVE" },
                { label: "已成交", value: "DEAL" },
              ]}
            />
          </div>
          <div>
            <label className="prototype-filter-label">客户标签</label>
            <TagChecklistPicker
              value={tagIds}
              onChange={setTagIds}
              groups={tagOptionGroups}
              title="筛选客户标签"
              placeholder="全部标签"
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
          <div>
            <label className="prototype-filter-label">所在城市</label>
            <CityCascader
              placeholder="全部城市"
              value={city}
              onChange={setCity}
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
        <DataTable<CCustomerItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          rowSelection={
            canSyncAiPhone
              ? {
                  selectedRowKeys: selectedCustomerIds,
                  onChange: (keys) =>
                    setSelectedCustomerIds(keys.map((key) => Number(key))),
                }
              : undefined
          }
          scroll={{ x: 1360 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <CustomerFormModal
        open={modalOpen}
        loading={submitting}
        initialValues={editingItem}
        users={users}
        currentUser={currentUser}
        ownerScopeType={ownerScopeType}
        fieldOptions={fieldOptions}
        tagOptionGroups={tagOptionGroups}
        onCancel={() => {
          setModalOpen(false);
          setEditingItem(null);
        }}
        onSubmit={submitForm}
      />
      <FollowRecordModal
        open={Boolean(followCustomer)}
        loading={submitting}
        onCancel={() => setFollowCustomer(null)}
        onSubmit={async (payload) => {
          if (!followCustomer) return;
          setSubmitting(true);
          try {
            await createCCustomerFollowRecord(followCustomer.id, payload);
            messageApi.success("跟进已记录");
            setFollowCustomer(null);
            setQueryKey((previous) => previous + 1);
          } finally {
            setSubmitting(false);
          }
        }}
      />
      {dealCustomer ? (
        <ConfirmDealModal
          open={Boolean(dealCustomer)}
          loading={submitting}
          title="发起成交"
          sourceType="customer"
          sourceId={dealCustomer.id}
          fieldOptions={fieldOptions}
          lockStudentBinding={Boolean(latestStudentOrder?.studentId)}
          initialValues={dealInitialValues}
          onCancel={() => {
            setDealCustomer(null);
            setDealCustomerDetail(null);
          }}
          onSubmit={async (payload) => {
            setSubmitting(true);
            try {
              const result = await confirmCDeal(payload);
              const autoPaymentOrder = hasPermission(user, "crm:c-deal:pay")
                ? orderForAutoOnlinePayment(result.order, payload, result.requiresApproval)
                : null;
              showCOrderHeadTeacherWechatModal(result.order);
              messageApi.success(result.requiresApproval ? "成交已发起，待审批" : autoPaymentOrder ? "成交已发起，已进入在线支付" : "成交已发起");
              setDealCustomer(null);
              setDealCustomerDetail(null);
              if (autoPaymentOrder) {
                setPaymentOrder(autoPaymentOrder);
                setQueryKey((previous) => previous + 1);
              } else {
                navigate("/crm/deals", {
                  state: { openOrder: result.order },
                });
              }
            } catch (error) {
              messageApi.error(error instanceof Error ? error.message : "发起成交失败");
            } finally {
              setSubmitting(false);
            }
          }}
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
          setQueryKey((previous) => previous + 1);
          messageApi.success("订单支付成功");
        }}
      />
    </div>
  );
}

export default CustomerListPage;
