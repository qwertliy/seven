import { useCallback, useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  DatePicker,
  Form,
  Input,
  InputNumber,
  Modal,
  message,
  type TableColumnsType,
} from "antd";
import dayjs, { type Dayjs } from "dayjs";
import {
  createCPayment,
  fetchCPayments,
  refundCPayment,
  type CPaymentRecordItem,
  type CPaymentRecordPayload,
} from "@/api/crm";
import PermissionControl from "@/components/auth/PermissionControl";
import MetricCard from "@/components/crm/MetricCard";
import { formatCurrency } from "@/components/crm/crmShared";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import UserProfilePopover from "@/components/UserProfilePopover";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";
import {
  cPaymentStatusOptions,
  dateTimeOrDash,
  enumLabel,
  payMethodOptions,
  textOrDash,
} from "../cCrmShared";

type CPaymentFormValues = Omit<CPaymentRecordPayload, "paidAt"> & {
  paidAt?: Dayjs;
};

type RefundFormValues = {
  refundAmount: number;
  refundReason?: string;
  remark?: string;
};

type DateRangeValue = [Dayjs | null, Dayjs | null] | null;

const PAID_RANGE_OPTIONS = [
  { key: "today", label: "今日" },
  { key: "week", label: "本周" },
  { key: "month", label: "本月" },
  { key: "quarter", label: "本季度" },
  { key: "year", label: "今年" },
] as const;
type PaidRangeShortcutKey = (typeof PAID_RANGE_OPTIONS)[number]["key"];
type PaidRangeKey = "all" | PaidRangeShortcutKey | undefined;

function paidRangeFor(key: PaidRangeShortcutKey): DateRangeValue {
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

/**
 * Render C-end payment records page.
 */
function CPaymentListPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<CPaymentRecordItem[]>([]);
  const [stats, setStats] = useState({ total: 0, totalAmount: 0 });
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string>();
  const [paidRangeKey, setPaidRangeKey] = useState<PaidRangeKey>("all");
  const [paidRange, setPaidRange] = useState<DateRangeValue>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [modalOpen, setModalOpen] = useState(false);
  const [refundRecord, setRefundRecord] = useState<CPaymentRecordItem | null>(null);
  const [form] = Form.useForm<CPaymentFormValues>();
  const [refundForm] = Form.useForm<RefundFormValues>();

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const response = await fetchCPayments({
        keyword: keyword || undefined,
        status,
        paidFrom: paidRange?.[0]?.startOf("day").toISOString(),
        paidTo: paidRange?.[1]?.endOf("day").toISOString(),
        page,
        pageSize,
      });
      setItems(response.items);
      setStats(response.stats);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载收款记录失败"
      );
    } finally {
      setLoading(false);
    }
  }, [keyword, status, paidRange, page, pageSize, messageApi]);

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const columns: TableColumnsType<CPaymentRecordItem> = useMemo(
    () => [
      { title: "收款编号", dataIndex: "paymentNo", fixed: "left", width: 150 },
      {
        title: "订单编号",
        dataIndex: "orderNo",
        width: 150,
        render: textOrDash,
      },
      {
        title: "客户姓名",
        dataIndex: "customerName",
        width: 130,
        render: textOrDash,
      },
      {
        title: "收款金额",
        dataIndex: "amount",
        width: 130,
        render: (value?: number) => (
          <span className="font-semibold text-emerald-600">
            {formatCurrency(value)}
          </span>
        ),
      },
      {
        title: "支付方式",
        dataIndex: "payMethod",
        width: 120,
        render: (value?: string) => enumLabel({}, "PAY_METHOD", value),
      },
      {
        title: "交易流水",
        dataIndex: "transactionNo",
        width: 180,
        render: textOrDash,
      },
      {
        title: "收款状态",
        dataIndex: "status",
        width: 120,
        render: (value?: string) => (
          <StatusTag
            variant="success"
            label={enumLabel({}, "C_PAYMENT_STATUS", value)}
          />
        ),
      },
      {
        title: "学苑同步",
        dataIndex: "hanlianAcademySyncStatus",
        width: 140,
        render: (_, record) => {
          if (!record.paymentOrderId) return textOrDash(record.hanlianAcademySyncStatus);
          if (record.hanlianAcademyStudentSyncSuccess && record.hanlianAcademyProductSyncSuccess) {
            return <StatusTag variant="success" label="已同步" />;
          }
          if (record.hanlianAcademySyncStatus === "FAILED") {
            return <StatusTag variant="danger" label="同步失败" />;
          }
          if (record.hanlianAcademySyncStatus === "SUCCESS") {
            return <StatusTag variant="success" label="已同步" />;
          }
          return <StatusTag variant="warning" label="待同步" />;
        },
      },
      {
        title: "收款时间",
        dataIndex: "paidAt",
        width: 180,
        render: dateTimeOrDash,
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
        title: "操作",
        key: "actions",
        width: 110,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            {record.payMethod === "CHINAUMS_BILLS_QR" && record.paymentOrderId ? (
              <PermissionControl permission="crm:c-payment:refund">
                <Button
                  size="small"
                  color="danger"
                  variant="filled"
                  onClick={() => {
                    setRefundRecord(record);
                    refundForm.setFieldsValue({
                      refundAmount: record.amount,
                      refundReason: undefined,
                      remark: undefined,
                    });
                  }}
                >
                  退款
                </Button>
              </PermissionControl>
            ) : null}
          </div>
        ),
      },
    ],
    [refundForm]
  );

  const search = () => {
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const applyPaidRangeAll = () => {
    setPaidRangeKey("all");
    setPaidRange(null);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const applyPaidRangeShortcut = (key: PaidRangeShortcutKey) => {
    setPaidRangeKey(key);
    setPaidRange(paidRangeFor(key));
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const resetSearch = () => {
    setKeyword("");
    setStatus(undefined);
    setPaidRangeKey("all");
    setPaidRange(null);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const submitPayment = async () => {
    const values = await form.validateFields();
    setSubmitting(true);
    try {
      await createCPayment({ ...values, paidAt: values.paidAt?.toISOString() });
      messageApi.success("收款已登记");
      setModalOpen(false);
      form.resetFields();
      search();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "登记收款失败");
    } finally {
      setSubmitting(false);
    }
  };

  const submitRefund = async () => {
    if (!refundRecord) return;
    const values = await refundForm.validateFields();
    setSubmitting(true);
    try {
      await refundCPayment(refundRecord.id, {
        refundAmountCent: Math.round(Number(values.refundAmount) * 100),
        refundReason: values.refundReason,
        remark: values.remark,
      });
      messageApi.success("退款已发起");
      setRefundRecord(null);
      refundForm.resetFields();
      search();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "发起退款失败");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="收款记录"
        actions={
          <div className="flex flex-wrap gap-2">
            <PermissionControl permission="crm:c-payment:export">
              <Button icon={<i className="bi bi-download" />}>导出</Button>
            </PermissionControl>
            <PermissionControl permission="crm:c-payment:create">
              <Button
                type="primary"
                icon={<i className="bi bi-plus-lg" />}
                onClick={() => setModalOpen(true)}
              >
                登记收款
              </Button>
            </PermissionControl>
          </div>
        }
      />
      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2">
        <MetricCard value={`${stats.total}`} label="收款笔数" />
        <MetricCard
          value={formatCurrency(stats.totalAmount)}
          label="收款总额"
          accent="text-emerald-600"
        />
      </div>
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="收款编号 / 订单号 / 姓名"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
          </div>
          <div>
            <label className="prototype-filter-label">收款状态</label>
            <Select
              allowClear
              searchMode="off"
              placeholder="全部状态"
              value={status}
              onChange={setStatus}
              options={cPaymentStatusOptions()}
            />
          </div>
        </div>
      </div>
      <div className="crm-created-shortcut-bar">
        <div className="flex flex-wrap gap-2">
          <Button
            size="small"
            type={paidRangeKey === "all" ? "primary" : "default"}
            onClick={applyPaidRangeAll}
          >
            全部
          </Button>
          {PAID_RANGE_OPTIONS.map((option) => (
            <Button
              key={option.key}
              size="small"
              type={paidRangeKey === option.key ? "primary" : "default"}
              onClick={() => applyPaidRangeShortcut(option.key)}
            >
              {option.label}
            </Button>
          ))}
        </div>
        <DatePicker.RangePicker
          className="crm-created-range-picker"
          value={paidRange}
          onChange={(value) => {
            setPaidRangeKey(value ? undefined : "all");
            setPaidRange(value as DateRangeValue);
          }}
          placeholder={["收款开始", "收款结束"]}
        />
        <div className="crm-created-shortcut-actions">
          <Button type="primary" onClick={search}>
            查询
          </Button>
          <Button onClick={resetSearch}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<CPaymentRecordItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1590 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <Modal
        destroyOnHidden
        open={modalOpen}
        title="登记收款"
        confirmLoading={submitting}
        onCancel={() => setModalOpen(false)}
        onOk={submitPayment}
      >
        <Form
          form={form}
          layout="vertical"
          onKeyDown={submitOnEnter(submitPayment)}
        >
          <Form.Item
            label="订单ID"
            name="orderId"
            rules={[{ required: true, message: "请输入订单ID" }]}
          >
            <InputNumber min={1} className="w-full" />
          </Form.Item>
          <Form.Item
            label="收款金额"
            name="amount"
            rules={[{ required: true, message: "请输入收款金额" }]}
          >
            <InputNumber min={0.01} precision={2} className="w-full" />
          </Form.Item>
          <Form.Item label="支付方式" name="payMethod">
            <Select
              allowClear
              searchMode="off"
              options={payMethodOptions()}
              placeholder="请选择支付方式"
            />
          </Form.Item>
          <Form.Item label="收款时间" name="paidAt">
            <DatePicker
              showTime
              className="w-full"
              placeholder="不选则使用当前时间"
            />
          </Form.Item>
          <Form.Item
            label="交易流水"
            name="transactionNo"
            rules={[{ max: 128, message: "交易流水不能超过 128 个字符" }]}
          >
            <Input placeholder="请输入第三方流水号" />
          </Form.Item>
          <Form.Item
            label="备注"
            name="remark"
            rules={[{ max: 1000, message: "备注不能超过 1000 个字符" }]}
          >
            <Input.TextArea rows={3} />
          </Form.Item>
        </Form>
      </Modal>
      <Modal
        destroyOnHidden
        open={Boolean(refundRecord)}
        title="发起退款"
        confirmLoading={submitting}
        okText="提交退款"
        okButtonProps={{ danger: true }}
        onCancel={() => setRefundRecord(null)}
        onOk={submitRefund}
      >
        <div className="mb-3 rounded-[8px] bg-slate-50 p-3 text-sm text-slate-700">
          <div>收款编号：{textOrDash(refundRecord?.paymentNo)}</div>
          <div>订单编号：{textOrDash(refundRecord?.orderNo)}</div>
          <div>可退金额：{formatCurrency(refundRecord?.amount)}</div>
        </div>
        <Form
          form={refundForm}
          layout="vertical"
          onKeyDown={submitOnEnter(submitRefund)}
        >
          <Form.Item
            label="退款金额"
            name="refundAmount"
            rules={[
              { required: true, message: "请输入退款金额" },
              {
                validator: (_, value) => {
                  if (value === undefined || value === null) return Promise.resolve();
                  if (Number(value) <= 0) return Promise.reject(new Error("退款金额必须大于 0"));
                  if (refundRecord && Number(value) > Number(refundRecord.amount)) {
                    return Promise.reject(new Error("退款金额不能超过收款金额"));
                  }
                  return Promise.resolve();
                },
              },
            ]}
          >
            <InputNumber min={0.01} precision={2} className="w-full" />
          </Form.Item>
          <Form.Item
            label="退款原因"
            name="refundReason"
            rules={[{ max: 255, message: "退款原因不能超过 255 个字符" }]}
          >
            <Input.TextArea rows={3} placeholder="请输入退款原因" />
          </Form.Item>
          <Form.Item
            label="备注"
            name="remark"
            rules={[{ max: 1000, message: "备注不能超过 1000 个字符" }]}
          >
            <Input.TextArea rows={2} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

export default CPaymentListPage;
