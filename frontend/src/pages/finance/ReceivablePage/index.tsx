import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Button, DatePicker, Drawer, Form, Input, InputNumber, Modal, Space, message, type TableColumnsType } from "antd";
import dayjs, { type Dayjs } from "dayjs";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import FundLedgerDetailDrawer from "@/components/finance/FundLedgerDetailDrawer";
import StatusTag from "@/components/StatusTag";
import Select from "@/components/Select";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import PermissionControl from "@/components/auth/PermissionControl";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash, enumLabel } from "@/pages/crm/cCrmShared";
import { submitOnEnter } from "@/utils/form";
import {
  confirmFinanceReceivableIncome,
  fetchFinanceRefundApplicationDetail,
  fetchFinanceReceivableDetail,
  fetchFinanceReceivables,
  fetchReceivableMatchLedgers,
  type COrderItem,
  type FinanceFundLedgerItem,
  type FinanceReceivableItem,
  type FinanceRefundApplicationItem,
} from "@/api/crm";
import { confirmSupplierRefundReceivable } from "@/api/finance";
import COrderDetailDrawer from "@/pages/crm/components/COrderDetailDrawer";
import "@/styles/common.css";

const receivableTypeOptions = [
  { label: "B端合同应收", value: "B_CONTRACT" },
  { label: "订单应收", value: "C_ORDER" },
  { label: "鉴定费预收", value: "APPRAISAL_ADVANCE" },
  { label: "其他应收", value: "OTHER" },
];

type DateRangeValue = [Dayjs | null, Dayjs | null] | null;

const CREATED_RANGE_OPTIONS = [
  { key: "today", label: "今日" },
  { key: "week", label: "本周" },
  { key: "month", label: "本月" },
  { key: "quarter", label: "本季度" },
  { key: "year", label: "今年" },
] as const;
type CreatedRangeShortcutKey = (typeof CREATED_RANGE_OPTIONS)[number]["key"];
type CreatedRangeKey = "all" | CreatedRangeShortcutKey | undefined;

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

function isServiceFirstReceivable(record?: FinanceReceivableItem | null) {
  const snapshot = record?.sourceSnapshot || {};
  return (
    record?.receivableType === "C_ORDER" &&
    record?.sourceTable === "c_orders" &&
    (Boolean(record?.approvalInstanceId) || Boolean(snapshot.serviceFirstApprovalInstanceId) || Boolean(snapshot.serviceFirstReason))
  );
}

function receivableSourceLabel(record?: FinanceReceivableItem | null) {
  if (isServiceFirstReceivable(record)) {
    return "先服务后收费";
  }
  return record?.receivableTypeLabel || enumLabel({}, "RECEIVABLE_TYPE", record?.receivableType);
}

function receivablePaymentMethodLabel(record?: FinanceReceivableItem | null) {
  if (isServiceFirstReceivable(record) && !record?.paymentMethod) {
    return "先服务后收费";
  }
  return record?.paymentMethodLabel || enumLabel({}, "DEAL_PAY_METHOD", record?.paymentMethod);
}

const sourceSnapshotLabels: Record<string, string> = {
  applicationNo: "退费申请单号",
  orderNo: "订单号",
  rebateApplicationNo: "返费申请单号",
  rebateRecoveryReceivableNo: "追回应收单号",
  rebateRecoveryReceivableStatus: "追回应收状态",
  rebateAmount: "返费金额",
  refundAmount: "退费金额",
  reason: "说明",
  sourceNo: "来源单号",
  receivableNo: "应收单号",
  supplierName: "供应商",
  payerName: "付款方",
  paymentMethod: "支付方式",
  studentName: "学员",
  phone: "手机号",
  productName: "报名项目",
  amount: "订单金额",
  paidAmount: "已收金额",
  dealPayMethod: "付款方式",
  serviceFirstReason: "申请原因",
};

const sourceSnapshotDisplayKeys = [
  "orderNo",
  "studentName",
  "phone",
  "productName",
  "amount",
  "paidAmount",
  "dealPayMethod",
  "serviceFirstReason",
  "applicationNo",
  "rebateApplicationNo",
  "rebateRecoveryReceivableNo",
  "rebateRecoveryReceivableStatus",
  "rebateAmount",
  "refundAmount",
  "reason",
  "sourceNo",
  "receivableNo",
  "supplierName",
  "payerName",
  "paymentMethod",
];

const serviceFirstSnapshotDisplayKeys = [
  "orderNo",
  "studentName",
  "productName",
  "amount",
  "paidAmount",
  "dealPayMethod",
  "serviceFirstReason",
];

const sourceSnapshotCurrencyKeys = new Set(["amount", "paidAmount", "rebateAmount", "refundAmount"]);

function toFiniteNumber(value: unknown) {
  if (typeof value === "number") {
    return Number.isFinite(value) ? value : undefined;
  }
  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : undefined;
  }
  return undefined;
}

function isPlainRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === "object" && !Array.isArray(value));
}

function formatSnapshotValue(key: string, value: unknown) {
  if (value === null || value === undefined || value === "") {
    if (key === "dealPayMethod") {
      return "先服务后收费";
    }
    return "-";
  }
  if (/Amount$/.test(key) || sourceSnapshotCurrencyKeys.has(key)) {
    const amount = toFiniteNumber(value);
    if (amount !== undefined) {
      return formatCurrency(amount);
    }
  }
  if (/At$/.test(key) && typeof value === "string") {
    return dateTimeOrDash(value);
  }
  if (typeof value === "boolean") {
    return value ? "是" : "否";
  }
  if (typeof value === "number") {
    return String(value);
  }
  if (typeof value === "string") {
    if (key === "paymentMethod" || key === "dealPayMethod") {
      return enumLabel({}, "DEAL_PAY_METHOD", value) || value;
    }
    if (/Status$/.test(key)) {
      return enumLabel({}, "RECEIVABLE_STATUS", value) || enumLabel({}, "REFUND_STATUS", value) || value;
    }
    return value;
  }
  if (Array.isArray(value)) {
    return value.length ? `${value.length} 项` : "-";
  }
  return "已记录";
}

function buildSourceSnapshotItems(snapshot?: Record<string, unknown>, serviceFirst = false) {
  if (!snapshot) {
    return [];
  }
  if (serviceFirst) {
    return serviceFirstSnapshotDisplayKeys
      .filter((key) => key in snapshot)
      .map((key) => ({
        key,
        label: sourceSnapshotLabels[key],
        value: formatSnapshotValue(key, snapshot[key]),
      }));
  }
  const keys = [
    ...sourceSnapshotDisplayKeys.filter((key) => key in snapshot && !(key === "phone" && snapshot.studentName)),
    ...Object.keys(snapshot).filter(
      (key) => sourceSnapshotLabels[key] && !sourceSnapshotDisplayKeys.includes(key) && !/Id$/.test(key) && !isPlainRecord(snapshot[key]) && !Array.isArray(snapshot[key]),
    ),
  ];
  return keys.map((key) => ({
    key,
    label: sourceSnapshotLabels[key],
    value: formatSnapshotValue(key, snapshot[key]),
  }));
}

function refundMethodLabel(record: { refundBizType?: string | null; refundMethod?: string | null }) {
  return record.refundBizType === "PRODUCT_CHANGE" && record.refundMethod === "PARTIAL" ? "产品变更" : enumLabel({}, "REFUND_METHOD", record.refundMethod);
}

function ReceivablePage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<FinanceReceivableItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [receivableType, setReceivableType] = useState<string>();
  const [status, setStatus] = useState<string>();
  const [createdRangeKey, setCreatedRangeKey] = useState<CreatedRangeKey>("all");
  const [createdRange, setCreatedRange] = useState<DateRangeValue>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [detail, setDetail] = useState<FinanceReceivableItem | null>(null);
  const [confirmTarget, setConfirmTarget] = useState<FinanceReceivableItem | null>(null);
  const [supplierRefundTarget, setSupplierRefundTarget] = useState<FinanceReceivableItem | null>(null);
  const [ledgerItems, setLedgerItems] = useState<FinanceFundLedgerItem[]>([]);
  const [ledgerLoading, setLedgerLoading] = useState(false);
  const [ledgerKeyword, setLedgerKeyword] = useState("");
  const [selectedLedger, setSelectedLedger] = useState<FinanceFundLedgerItem | null>(null);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();
  const [ledgerDetailId, setLedgerDetailId] = useState<number>();
  const [refundDetail, setRefundDetail] = useState<FinanceRefundApplicationItem | null>(null);
  const [orderDetail, setOrderDetail] = useState<COrderItem | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [supplierRefundConfirming, setSupplierRefundConfirming] = useState(false);
  const [form] = Form.useForm<{ settledAmount?: number; remark?: string }>();
  const [supplierRefundForm] = Form.useForm<{ actualRefundAmount?: number; remark?: string }>();

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchFinanceReceivables({
        keyword: keyword || undefined,
        receivableType,
        status,
        createdAtStart: createdRange?.[0]?.format("YYYY-MM-DD"),
        createdAtEnd: createdRange?.[1]?.format("YYYY-MM-DD"),
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载应收账款失败");
    } finally {
      setLoading(false);
    }
  };

  const loadMatchLedgers = async (record: FinanceReceivableItem, nextKeyword = ledgerKeyword) => {
    setLedgerLoading(true);
    try {
      const response = await fetchReceivableMatchLedgers(record.id, {
        keyword: nextKeyword || undefined,
        page: 1,
        pageSize: 10,
      });
      setLedgerItems(response.items);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载可匹配流水失败");
    } finally {
      setLedgerLoading(false);
    }
  };

  const openConfirmIncome = (record: FinanceReceivableItem) => {
    setConfirmTarget(record);
    setLedgerKeyword("");
    setSelectedLedger(null);
    setLedgerItems([]);
    form.setFieldsValue({ settledAmount: Number(record.outstandingAmount || 0), remark: undefined });
    void loadMatchLedgers(record, "");
  };

  const openSupplierRefundConfirm = (record: FinanceReceivableItem) => {
    setSupplierRefundTarget(record);
    supplierRefundForm.setFieldsValue({
      actualRefundAmount: Number(record.outstandingAmount || record.totalAmount || 0),
      remark: undefined,
    });
  };

  const submitConfirmIncome = async () => {
    if (!confirmTarget || !selectedLedger) {
      messageApi.warning("请选择要匹配的收入流水");
      return;
    }
    const values = await form.validateFields();
    setConfirming(true);
    try {
      await confirmFinanceReceivableIncome(confirmTarget.id, {
        fundLedgerId: selectedLedger.id,
        settledAmount: Number(values.settledAmount || 0),
        remark: values.remark,
      });
      messageApi.success("收入确认成功");
      setConfirmTarget(null);
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "确认收入失败");
    } finally {
      setConfirming(false);
    }
  };

  const submitSupplierRefundConfirm = async () => {
    if (!supplierRefundTarget) {
      return;
    }
    const values = await supplierRefundForm.validateFields();
    setSupplierRefundConfirming(true);
    try {
      await confirmSupplierRefundReceivable(supplierRefundTarget.id, {
        actualRefundAmount: Number(values.actualRefundAmount || 0),
        remark: values.remark,
      });
      messageApi.success("供应商退款已确认");
      setSupplierRefundTarget(null);
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "确认供应商退款失败");
    } finally {
      setSupplierRefundConfirming(false);
    }
  };

  const openDetail = async (record: FinanceReceivableItem) => {
    setDetail(record);
    try {
      setDetail(await fetchFinanceReceivableDetail(record.id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载应收账款详情失败");
    }
  };

  const openReceivableDetailById = async (id: number) => {
    try {
      setDetail(await fetchFinanceReceivableDetail(id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载应收账款详情失败");
    }
  };

  const openSourceOrderDetail = (record: FinanceReceivableItem) => {
    const orderId = record.orderId || (record.sourceTable === "c_orders" ? record.sourceId : undefined);
    if (!orderId) return;
    setOrderDetail({
      id: orderId,
      orderNo: record.sourceNo || String(orderId),
    } as COrderItem);
  };

  const openSourceRefundDetail = async (sourceId: number) => {
    try {
      setRefundDetail(await fetchFinanceRefundApplicationDetail(sourceId));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载退费申请详情失败");
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const columns: TableColumnsType<FinanceReceivableItem> = useMemo(
    () => [
      { title: "应收单号", dataIndex: "receivableNo", fixed: "left", width: 180 },
      { title: "来源", dataIndex: "receivableType", width: 140, render: (_value?: string, record?: FinanceReceivableItem) => receivableSourceLabel(record) },
      { title: "付款方", dataIndex: "payerName", width: 180 },
      { title: "来源单号", dataIndex: "sourceNo", width: 170 },
      { title: "应收金额", dataIndex: "totalAmount", width: 120, render: (value?: number) => formatCurrency(value) },
      { title: "已收金额", dataIndex: "receivedAmount", width: 120, render: (value?: number) => formatCurrency(value) },
      { title: "未收金额", dataIndex: "outstandingAmount", width: 120, render: (value?: number) => formatCurrency(value) },
      { title: "支付方式", dataIndex: "paymentMethod", width: 120, render: (_value: string | undefined, record) => receivablePaymentMethodLabel(record) },
      { title: "到期日", dataIndex: "dueDate", width: 120, render: dateTimeOrDash },
      {
        title: "状态",
        dataIndex: "status",
        width: 120,
        render: (value?: string) => <StatusTag variant={value === "SETTLED" ? "success" : value === "OVERDUE" ? "danger" : "warning"} label={enumLabel({}, "RECEIVABLE_STATUS", value)} />,
      },
      { title: "负责人", dataIndex: "ownerName", width: 130, render: (_: unknown, record) => <UserProfilePopover userId={record.ownerId} name={record.ownerName} compact /> },
      { title: "申请时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
      {
        title: "操作",
        key: "actions",
        width: 180,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record)}>详情</Button>
            {record.receivableType === "SUPPLIER_REFUND" && record.status !== "SETTLED" ? (
              <PermissionControl permission="finance:supplier-refund-receivable:confirm">
                <Button size="small" type="primary" onClick={() => openSupplierRefundConfirm(record)}>确认供应商退款</Button>
              </PermissionControl>
            ) : null}
            {record.receivableType !== "SUPPLIER_REFUND" && record.paymentMethod === "BANK_TRANSFER" && record.status !== "SETTLED" && record.approvalInstanceId ? (
              <PermissionControl permission="finance:receivable:confirm-income">
                <Button size="small" type="primary" onClick={() => openConfirmIncome(record)}>确认收入</Button>
              </PermissionControl>
            ) : null}
          </div>
        ),
      },
    ],
    [],
  );

  const search = () => {
    setPage(1);
    setQueryKey((value) => value + 1);
  };

  const sourceSnapshotItems = useMemo(
    () => buildSourceSnapshotItems(detail?.sourceSnapshot, isServiceFirstReceivable(detail)),
    [detail],
  );

  const resetSearch = () => {
    setKeyword("");
    setReceivableType(undefined);
    setStatus(undefined);
    setCreatedRangeKey("all");
    setCreatedRange(null);
    setPage(1);
    setQueryKey((value) => value + 1);
  };

  const applyCreatedRangeAll = () => {
    setCreatedRangeKey("all");
    setCreatedRange(null);
    setPage(1);
    setQueryKey((value) => value + 1);
  };

  const applyCreatedRangeShortcut = (key: CreatedRangeShortcutKey) => {
    setCreatedRangeKey(key);
    setCreatedRange(createdRangeFor(key));
    setPage(1);
    setQueryKey((value) => value + 1);
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="应收账款" />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input allowClear placeholder="应收单号 / 付款方 / 来源单号" value={keyword} onChange={(event) => setKeyword(event.target.value)} />
          </div>
          <div>
            <label className="prototype-filter-label">应收类型</label>
            <Select allowClear searchMode="off" placeholder="全部类型" value={receivableType} onChange={setReceivableType} options={receivableTypeOptions} />
          </div>
          <div>
            <label className="prototype-filter-label">状态</label>
            <Select allowClear searchMode="off" placeholder="全部状态" value={status} onChange={setStatus} options={[{ label: "待收", value: "PENDING" }, { label: "部分收款", value: "PARTIAL_RECEIVED" }, { label: "已逾期", value: "OVERDUE" }, { label: "已结清", value: "SETTLED" }, { label: "已关闭", value: "CLOSED" }]} />
          </div>
        </div>
      </div>
      <div className="crm-created-shortcut-bar">
        <div className="flex flex-wrap gap-2">
          <Button size="small" type={createdRangeKey === "all" ? "primary" : "default"} onClick={applyCreatedRangeAll}>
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
          placeholder={["申请开始", "申请结束"]}
        />
        <div className="crm-created-shortcut-actions">
          <Button type="primary" onClick={search}>查询</Button>
          <Button onClick={resetSearch}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<FinanceReceivableItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1650 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <Drawer open={Boolean(detail)} width={640} title="应收账款详情" onClose={() => setDetail(null)}>
        {detail ? (
          <div className="space-y-5 text-sm">
            <div>
              <div className="mb-3 flex items-center justify-between">
                <span className="font-medium text-slate-800">基础信息</span>
                <StatusTag
                  variant={detail.status === "SETTLED" ? "success" : detail.status === "OVERDUE" ? "danger" : "warning"}
                  label={enumLabel({}, "RECEIVABLE_STATUS", detail.status)}
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <Info label="应收单号" value={detail.receivableNo} />
                <Info label="应收类型" value={receivableSourceLabel(detail)} />
                <Info label="来源单号" value={detail.sourceNo} />
                <Info label="付款方" value={detail.payerName} />
                {detail.supplierNameSnapshot ? <Info label="供应商" value={detail.supplierNameSnapshot} /> : null}
                <Info label="应收金额" value={formatCurrency(detail.totalAmount)} />
                <Info label="已收金额" value={formatCurrency(detail.receivedAmount)} />
                <Info label="未收金额" value={formatCurrency(detail.outstandingAmount)} />
                <Info label="支付方式" value={receivablePaymentMethodLabel(detail)} />
                <Info label="到期日" value={dateTimeOrDash(detail.dueDate)} />
                <Info label="最近收款时间" value={dateTimeOrDash(detail.lastReceivedAt)} />
                <Info label="负责人" value={<UserProfilePopover userId={detail.ownerId} name={detail.ownerName} compact />} />
              </div>
            </div>
            <div>
              <div className="mb-3 font-medium text-slate-800">关联对象</div>
              <div className="grid grid-cols-2 gap-4">
                <Info label="来源业务" value={enumLabel({}, "FUND_SOURCE_TABLE", detail.sourceTable) || detail.sourceTable} />
                <Info
                  label="来源单号"
                  value={detail.sourceNo}
                  action={
                    detail.sourceTable === "finance_refund_applications" && detail.sourceId ? (
                      <Button type="link" size="small" className="h-auto px-0" onClick={() => void openSourceRefundDetail(detail.sourceId!)}>
                        查看退费申请
                      </Button>
                    ) : detail.sourceTable === "c_orders" && (detail.orderId || detail.sourceId) ? (
                      <Button type="link" size="small" className="h-auto px-0" onClick={() => openSourceOrderDetail(detail)}>
                        查看订单
                      </Button>
                    ) : null
                  }
                />
                <Info
                  label="审批流程"
                  value={detail.approvalInstanceId ? "已关联审批" : "-"}
                  action={
                    detail.approvalInstanceId ? (
                      <Button type="link" size="small" className="h-auto px-0" onClick={() => setApprovalInstanceId(detail.approvalInstanceId)}>
                        查看审批
                      </Button>
                    ) : null
                  }
                />
                <Info
                  label="关联流水"
                  value={detail.ledgerNo}
                  action={
                    detail.fundLedgerId ? (
                      <Button type="link" size="small" className="h-auto px-0" onClick={() => setLedgerDetailId(detail.fundLedgerId)}>
                        查看流水
                      </Button>
                    ) : null
                  }
                />
                {detail.supplierRefundReceivableId ? (
                  <Info
                    label="供应商退款应收"
                    value="已关联"
                    action={
                      <Button type="link" size="small" className="h-auto px-0" onClick={() => void openReceivableDetailById(detail.supplierRefundReceivableId!)}>
                        查看应收
                      </Button>
                    }
                  />
                ) : null}
                {detail.supplierExpenseId ? <Info label="供应商支出" value="已关联支出记录" /> : null}
                {detail.supplierRefundConfirmedAt ? <Info label="供应商退款确认时间" value={dateTimeOrDash(detail.supplierRefundConfirmedAt)} /> : null}
              </div>
            </div>
            <div>
              <div className="mb-3 font-medium text-slate-800">来源说明</div>
              {sourceSnapshotItems.length ? (
                <div className="grid grid-cols-2 gap-4 rounded-[8px] border border-slate-100 bg-slate-50 p-3">
                  {sourceSnapshotItems.map((item) => (
                    <Info
                      key={item.key}
                      label={item.label}
                      value={
                        item.key === "studentName" ? (
                          <StudentProfilePopover
                            studentId={typeof detail.sourceSnapshot?.studentId === "number" ? detail.sourceSnapshot.studentId : undefined}
                            name={String(detail.sourceSnapshot?.studentName || "")}
                            phone={typeof detail.sourceSnapshot?.phone === "string" ? detail.sourceSnapshot.phone : undefined}
                          />
                        ) : (
                          item.value
                        )
                      }
                    />
                  ))}
                </div>
              ) : (
                <div className="rounded-[8px] border border-slate-100 bg-slate-50 p-3 text-slate-500">暂无来源说明</div>
              )}
            </div>
          </div>
        ) : null}
      </Drawer>
      <Modal
        open={Boolean(confirmTarget)}
        width={820}
        title="确认应收收入"
        confirmLoading={confirming}
        onCancel={() => setConfirmTarget(null)}
        onOk={submitConfirmIncome}
      >
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 rounded-[8px] border border-slate-100 bg-slate-50 p-3 text-sm md:grid-cols-3">
            <Info label="应收单号" value={confirmTarget?.receivableNo} />
            <Info label="付款方" value={confirmTarget?.payerName} />
            <Info label="未收金额" value={formatCurrency(confirmTarget?.outstandingAmount)} />
          </div>
          <Space.Compact className="w-full">
            <Input
              allowClear
              placeholder="搜索流水号 / 来源单号 / 对方户名 / 交易号"
              value={ledgerKeyword}
              onChange={(event) => setLedgerKeyword(event.target.value)}
              onPressEnter={() => confirmTarget && void loadMatchLedgers(confirmTarget)}
            />
            <Button onClick={() => confirmTarget && void loadMatchLedgers(confirmTarget)}>搜索</Button>
          </Space.Compact>
          <DataTable<FinanceFundLedgerItem>
            rowKey="id"
            size="small"
            className="prototype-ant-table"
            loading={ledgerLoading}
            columns={[
              { title: "流水号", dataIndex: "ledgerNo", width: 160 },
              { title: "来源单号", dataIndex: "sourceNo", width: 150, render: (value?: string) => value || "-" },
              { title: "对方户名", dataIndex: "counterpartyName", width: 140, render: (value?: string) => value || "-" },
              { title: "流水金额", dataIndex: "amount", width: 110, render: (value?: number) => formatCurrency(value) },
              { title: "未匹配金额", dataIndex: "unsettledAmount", width: 120, render: (value?: number) => formatCurrency(value) },
              { title: "发生时间", dataIndex: "occurredAt", width: 170, render: dateTimeOrDash },
            ]}
            dataSource={ledgerItems}
            pagination={false}
            scroll={{ x: 850 }}
            rowSelection={{
              type: "radio",
              selectedRowKeys: selectedLedger ? [selectedLedger.id] : [],
              onChange: (_, rows) => {
                const ledger = rows[0];
                setSelectedLedger(ledger || null);
                if (ledger && confirmTarget) {
                  form.setFieldValue("settledAmount", Math.min(Number(confirmTarget.outstandingAmount || 0), Number(ledger.unsettledAmount || 0)));
                }
              },
            }}
          />
          <Form form={form} layout="vertical">
            <Form.Item
              label="确认金额"
              name="settledAmount"
              rules={[{ required: true, message: "请输入确认金额" }]}
            >
              <InputNumber min={0.01} precision={2} className="w-full" placeholder="请输入确认金额" />
            </Form.Item>
            <Form.Item label="备注" name="remark" rules={[{ max: 500, message: "备注不能超过 500 个字符" }]}>
              <Input.TextArea rows={3} placeholder="请输入备注" />
            </Form.Item>
          </Form>
        </div>
      </Modal>
      <Modal
        open={Boolean(supplierRefundTarget)}
        width={640}
        title="确认供应商退款"
        confirmLoading={supplierRefundConfirming}
        onCancel={() => setSupplierRefundTarget(null)}
        onOk={submitSupplierRefundConfirm}
      >
        <div className="mb-3 grid grid-cols-2 gap-3 rounded-[8px] border border-slate-100 bg-slate-50 p-3 text-sm">
          <Info label="应收单号" value={supplierRefundTarget?.receivableNo} />
          <Info label="供应商" value={supplierRefundTarget?.supplierNameSnapshot || supplierRefundTarget?.payerName} />
          <Info label="默认应收" value={formatCurrency(supplierRefundTarget?.totalAmount)} />
          <Info label="未收金额" value={formatCurrency(supplierRefundTarget?.outstandingAmount)} />
        </div>
        <Form form={supplierRefundForm} layout="vertical">
          <Form.Item label="供应商实际退款金额" name="actualRefundAmount" rules={[{ required: true, message: "请输入供应商实际退款金额" }]}>
            <InputNumber min={0} precision={2} className="w-full" />
          </Form.Item>
          <Form.Item label="备注" name="remark" rules={[{ max: 500, message: "备注不能超过 500 个字符" }]}>
            <Input.TextArea rows={3} placeholder="如金额大于默认应收，请填写原因" />
          </Form.Item>
        </Form>
      </Modal>
      <ApprovalDetailDrawer
        open={Boolean(approvalInstanceId)}
        approvalInstanceId={approvalInstanceId}
        onClose={() => setApprovalInstanceId(undefined)}
      />
      <FundLedgerDetailDrawer
        open={Boolean(ledgerDetailId)}
        ledgerId={ledgerDetailId}
        onClose={() => setLedgerDetailId(undefined)}
      />
      <Drawer
        open={Boolean(refundDetail)}
        width={640}
        title="退费申请详情"
        onClose={() => setRefundDetail(null)}
      >
        {refundDetail ? (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-4">
              <Info label="申请单号" value={refundDetail.applicationNo} />
              <Info label="退费方式" value={refundMethodLabel(refundDetail)} />
              <Info label="退费金额" value={formatCurrency(refundDetail.refundAmount)} />
              <Info label="状态" value={enumLabel({}, "REFUND_STATUS", refundDetail.refundStatus)} />
              <Info label="学员" value={<StudentProfilePopover studentId={refundDetail.studentId} name={refundDetail.studentName} phone={refundDetail.phone} />} />
              <Info label="负责人" value={<UserProfilePopover userId={refundDetail.ownerId} name={refundDetail.ownerName} compact />} />
            </div>
            <div>
              <div className="mb-2 font-medium text-slate-700">来源快照</div>
              <pre className="max-h-72 overflow-auto rounded border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
                {JSON.stringify(refundDetail.sourceSnapshot ?? {}, null, 2)}
              </pre>
            </div>
          </div>
        ) : null}
      </Drawer>
      <COrderDetailDrawer
        open={Boolean(orderDetail)}
        order={orderDetail}
        onClose={() => setOrderDetail(null)}
      />
    </div>
  );
}

function Info({
  label,
  value,
  action,
}: {
  label: string;
  value?: string | number | ReactNode | null;
  action?: ReactNode;
}) {
  return (
    <div>
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-1 flex items-center gap-2 font-medium text-slate-800">
        <span>{value || "-"}</span>
        {action}
      </div>
    </div>
  );
}

export default ReceivablePage;
