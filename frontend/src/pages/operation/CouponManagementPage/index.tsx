import { useCallback, useEffect, useMemo, useState, type Key } from "react";
import { Button, Input, Modal, Tag, message, type TableColumnsType } from "antd";
import { Ban, Eye, Pencil, Plus, Search } from "lucide-react";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import {
  createOperationCoupon,
  fetchOperationCoupons,
  updateOperationCoupon,
  type OperationCouponItem,
  type OperationCouponListResponse,
  type OperationCouponPayload,
  type OperationCouponStats,
  type OperationCouponStatus,
} from "@/api/operation";
import { formatPrintDate } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import CouponFormModal from "./CouponFormModal";

const couponTypeOptions = [
  { label: "满减券", value: "FULL_REDUCTION" },
  { label: "折扣券", value: "DISCOUNT" },
  { label: "代金券", value: "CASH" },
];

const couponStatusOptions = [
  { label: "进行中", value: "IN_PROGRESS" },
  { label: "已发放", value: "ISSUED" },
  { label: "已过期", value: "EXPIRED" },
];

const couponTypeLabelMap = Object.fromEntries(
  couponTypeOptions.map((item) => [item.value, item.label]),
);

const couponStatusLabelMap: Record<OperationCouponStatus, string> = {
  IN_PROGRESS: "进行中",
  ISSUED: "已发放",
  EXPIRED: "已过期",
  PAUSED: "已停用",
};

const emptyStats: OperationCouponStats = {
  total: 0,
  inProgress: 0,
  issued: 0,
  expired: 0,
};

type CouponFilters = {
  keyword: string;
  couponType?: string;
  status?: string;
};

function formatCouponAmount(record: OperationCouponItem) {
  if (record.discountType === "PERCENT") {
    return `${record.amountValue}折`;
  }
  return `¥${record.amountValue}`;
}

function formatCouponThreshold(record: OperationCouponItem) {
  if (record.thresholdType === "NO_THRESHOLD") {
    return "无门槛";
  }
  return `满¥${record.thresholdAmount ?? 0}可用`;
}

function formatValidRange(record: OperationCouponItem) {
  return `${formatPrintDate(record.validStart)} 至 ${formatPrintDate(record.validEnd)}`;
}

function getTypeTagClass(couponType: OperationCouponItem["couponType"]) {
  const classMap: Record<OperationCouponItem["couponType"], string> = {
    FULL_REDUCTION: "border-0 bg-blue-100 text-blue-600",
    DISCOUNT: "border-0 bg-amber-100 text-amber-600",
    CASH: "border-0 bg-emerald-100 text-emerald-600",
  };
  return classMap[couponType];
}

function getStatusTagClass(status: OperationCouponStatus) {
  const classMap: Record<OperationCouponStatus, string> = {
    IN_PROGRESS: "border-0 bg-emerald-100 text-emerald-600",
    ISSUED: "border-0 bg-blue-100 text-blue-600",
    EXPIRED: "border-0 bg-slate-100 text-slate-500",
    PAUSED: "border-0 bg-zinc-100 text-zinc-500",
  };
  return classMap[status];
}

/**
 * Render the coupon management page under operation management.
 */
function CouponManagementPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<OperationCouponItem[]>([]);
  const [stats, setStats] = useState<OperationCouponStats>(emptyStats);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [couponType, setCouponType] = useState<string>();
  const [status, setStatus] = useState<string>();
  const [filters, setFilters] = useState<CouponFilters>({
    keyword: "",
    couponType: undefined,
    status: undefined,
  });
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [selectedRowKeys, setSelectedRowKeys] = useState<Key[]>([]);
  const [previewRecord, setPreviewRecord] = useState<OperationCouponItem | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [editingRecord, setEditingRecord] = useState<OperationCouponItem | null>(null);
  const [formSubmitting, setFormSubmitting] = useState(false);
  const [pausedCouponIds, setPausedCouponIds] = useState<Set<number>>(() => new Set());

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const response: OperationCouponListResponse = await fetchOperationCoupons({
        keyword: filters.keyword || undefined,
        couponType: filters.couponType,
        status: filters.status,
        page,
        pageSize,
      });
      setItems(response.items);
      setStats(response.stats);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载优惠券列表失败");
    } finally {
      setLoading(false);
    }
  }, [filters, messageApi, page, pageSize]);

  useEffect(() => {
    void loadData();
  }, [loadData, queryKey]);

  const tableItems = useMemo(
    () =>
      items.map((item) =>
        pausedCouponIds.has(item.id) ? { ...item, status: "PAUSED" as const } : item,
      ),
    [items, pausedCouponIds],
  );

  const submitSearch = () => {
    setFilters({ keyword, couponType, status });
    if (page === 1) {
      setQueryKey((value) => value + 1);
      return;
    }
    setPage(1);
  };

  const resetSearch = () => {
    setKeyword("");
    setCouponType(undefined);
    setStatus(undefined);
    setFilters({ keyword: "", couponType: undefined, status: undefined });
    setPage(1);
    setQueryKey((value) => value + 1);
  };

  const openCreate = () => {
    setEditingRecord(null);
    setFormOpen(true);
  };

  const openEdit = useCallback((record: OperationCouponItem) => {
    setEditingRecord(record);
    setFormOpen(true);
  }, []);

  const closeForm = () => {
    if (formSubmitting) {
      return;
    }
    setFormOpen(false);
    setEditingRecord(null);
  };

  const submitCoupon = async (payload: OperationCouponPayload) => {
    setFormSubmitting(true);
    try {
      if (editingRecord) {
        await updateOperationCoupon(editingRecord.id, payload);
        messageApi.success("优惠券编辑成功");
      } else {
        await createOperationCoupon(payload);
        messageApi.success("优惠券新增成功");
      }
      setFormOpen(false);
      setEditingRecord(null);
      setPausedCouponIds((previous) => {
        if (!editingRecord) {
          return previous;
        }
        const next = new Set(previous);
        next.delete(editingRecord.id);
        return next;
      });
      if (!editingRecord && page !== 1) {
        setPage(1);
      } else {
        setQueryKey((value) => value + 1);
      }
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存优惠券失败");
    } finally {
      setFormSubmitting(false);
    }
  };

  const pauseCoupon = useCallback((record: OperationCouponItem) => {
    setPausedCouponIds((previous) => new Set(previous).add(record.id));
    messageApi.success(`已停用：${record.couponName}`);
  }, [messageApi]);

  const columns: TableColumnsType<OperationCouponItem> = useMemo(
    () => [
      {
        title: "优惠券名称",
        dataIndex: "couponName",
        width: 190,
        render: (value?: string) => value || "-",
      },
      {
        title: "优惠券类型",
        dataIndex: "couponType",
        width: 140,
        render: (value: OperationCouponItem["couponType"]) => (
          <Tag className={getTypeTagClass(value)}>
            {couponTypeLabelMap[value] || value || "-"}
          </Tag>
        ),
      },
      {
        title: "优惠金额",
        dataIndex: "amountValue",
        width: 130,
        render: (_value, record) => (
          <span className="font-medium text-red-500">{formatCouponAmount(record)}</span>
        ),
      },
      {
        title: "使用门槛",
        dataIndex: "thresholdAmount",
        width: 150,
        render: (_value, record) => formatCouponThreshold(record),
      },
      {
        title: "发放数量",
        dataIndex: "issuedQuantity",
        width: 120,
      },
      {
        title: "已使用",
        dataIndex: "usedQuantity",
        width: 110,
      },
      {
        title: "状态",
        dataIndex: "status",
        width: 120,
        render: (value: OperationCouponStatus) => (
          <Tag className={getStatusTagClass(value)}>
            {couponStatusLabelMap[value] || value || "-"}
          </Tag>
        ),
      },
      {
        title: "有效期",
        dataIndex: "validStart",
        width: 210,
        render: (_value, record) => (
          <span className="whitespace-normal leading-5">{formatValidRange(record)}</span>
        ),
      },
      {
        title: "操作",
        key: "actions",
        width: 150,
        fixed: "right",
        render: (_value, record) => (
          <div className="prototype-table-actions">
            {record.status === "EXPIRED" || record.status === "PAUSED" ? (
              <Button
                size="small"
                color="default"
                variant="filled"
                icon={<Eye size={14} />}
                onClick={() => setPreviewRecord(record)}
              >
                详情
              </Button>
            ) : (
              <>
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  icon={<Pencil size={14} />}
                  onClick={() => openEdit(record)}
                >
                  编辑
                </Button>
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  icon={<Ban size={14} />}
                  onClick={() => pauseCoupon(record)}
                >
                  停用
                </Button>
              </>
            )}
          </div>
        ),
      },
    ],
    [openEdit, pauseCoupon],
  );

  const statCards = [
    { label: "优惠券总数", value: stats.total },
    { label: "进行中", value: stats.inProgress },
    { label: "已发放", value: stats.issued },
    { label: "已过期", value: stats.expired },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="优惠券管理"
        actions={
          <Button type="primary" icon={<Plus size={16} />} onClick={openCreate}>
            新增优惠券
          </Button>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        {statCards.map((item) => (
          <div
            key={item.label}
            className="rounded-lg bg-white px-6 py-6 shadow-[0_2px_12px_rgba(15,23,42,0.04)]"
          >
            <div className="text-2xl font-semibold leading-none text-slate-950">{item.value}</div>
            <div className="mt-4 text-sm text-slate-600">{item.label}</div>
          </div>
        ))}
      </div>

      <div className="prototype-filter-card" onKeyDown={submitOnEnter(submitSearch)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3 xl:grid-cols-5">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="优惠券名称"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
          </div>
          <div>
            <label className="prototype-filter-label">优惠类型</label>
            <Select
              allowClear
              searchMode="off"
              placeholder="全部类型"
              value={couponType}
              options={couponTypeOptions}
              onChange={setCouponType}
            />
          </div>
          <div>
            <label className="prototype-filter-label">状态</label>
            <Select
              allowClear
              searchMode="off"
              placeholder="全部状态"
              value={status}
              options={couponStatusOptions}
              onChange={setStatus}
            />
          </div>
          <div className="flex items-end gap-2 xl:col-span-2">
            <Button type="primary" icon={<Search size={16} />} onClick={submitSearch}>
              查询
            </Button>
            <Button onClick={resetSearch}>重置</Button>
          </div>
        </div>
      </div>

      <div className="prototype-table-card">
        <DataTable<OperationCouponItem>
          rowKey="id"
          rowSelection={{
            selectedRowKeys,
            onChange: setSelectedRowKeys,
          }}
          columns={columns}
          dataSource={tableItems}
          loading={loading}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: false,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPage);
              setPageSize(nextPageSize);
            },
          }}
          scroll={{ x: 1260 }}
        />
      </div>

      <Modal
        open={Boolean(previewRecord)}
        title="优惠券详情"
        footer={<Button onClick={() => setPreviewRecord(null)}>关闭</Button>}
        onCancel={() => setPreviewRecord(null)}
      >
        {previewRecord ? (
          <div className="space-y-3 text-sm text-slate-700">
            <div className="flex justify-between gap-4">
              <span className="text-slate-500">优惠券名称</span>
              <span>{previewRecord.couponName}</span>
            </div>
            <div className="flex justify-between gap-4">
              <span className="text-slate-500">优惠券类型</span>
              <span>{couponTypeLabelMap[previewRecord.couponType]}</span>
            </div>
            <div className="flex justify-between gap-4">
              <span className="text-slate-500">优惠金额</span>
              <span>{formatCouponAmount(previewRecord)}</span>
            </div>
            <div className="flex justify-between gap-4">
              <span className="text-slate-500">使用门槛</span>
              <span>{formatCouponThreshold(previewRecord)}</span>
            </div>
            <div className="flex justify-between gap-4">
              <span className="text-slate-500">有效期</span>
              <span>{formatValidRange(previewRecord)}</span>
            </div>
          </div>
        ) : null}
      </Modal>

      <CouponFormModal
        open={formOpen}
        mode={editingRecord ? "edit" : "create"}
        record={editingRecord}
        submitting={formSubmitting}
        onCancel={closeForm}
        onSubmit={submitCoupon}
      />
    </div>
  );
}

export default CouponManagementPage;
