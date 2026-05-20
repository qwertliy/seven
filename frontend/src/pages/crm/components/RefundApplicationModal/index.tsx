import { useEffect, useMemo, useState } from "react";
import {
  Alert,
  Checkbox,
  Form,
  Input,
  InputNumber,
  Modal,
  Radio,
  Spin,
  Table,
  message,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import {
  batchCreateCOrderRefundApplications,
  createCOrderRefundApplication,
  fetchCOrderRefundable,
  type COrderItem,
  type COrderRefundSkuItem,
  type COrderRefundable,
} from "@/api/crm";
import { formatCurrency } from "@/components/crm/crmShared";

type RefundApplicationModalProps = {
  open: boolean;
  order: COrderItem | null;
  orders?: COrderItem[];
  onClose: () => void;
  onSubmitted: () => Promise<void> | void;
};

type RefundFormValues = {
  refundMethod: "FULL" | "BY_SKU" | "PARTIAL";
  refundAmount?: number;
  refundSkuItemIds?: number[];
  refundReason: string;
  convertToRefundStudent: boolean;
};

const ACTIVE_REFUND_STATUSES = [
  "PENDING_APPROVAL",
  "APPROVING",
  "PENDING_REFUND",
  "REFUNDING",
  "FINANCE_PENDING",
];

function remainingAmount(order: COrderItem) {
  return Math.max(0, Number(order.paidAmount || 0) - Number(order.refundedAmount || 0));
}

function canBatchRefund(order: COrderItem) {
  return (
    order.status !== "PENDING_PAY" &&
    order.status !== "CANCELLED" &&
    order.status !== "CANCELED" &&
    Number(order.paidAmount || 0) > 0 &&
    remainingAmount(order) > 0 &&
    !ACTIVE_REFUND_STATUSES.includes(order.refundStatus || "")
  );
}

/**
 * Submit a refund application for one order or batch full-refund applications.
 */
function RefundApplicationModal({
  open,
  order,
  orders = [],
  onClose,
  onSubmitted,
}: RefundApplicationModalProps) {
  const [form] = Form.useForm<RefundFormValues>();
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [refundable, setRefundable] = useState<COrderRefundable | null>(null);
  const refundMethod = Form.useWatch("refundMethod", form);
  const selectedSkuIds = Form.useWatch("refundSkuItemIds", form) || [];
  const isBatch = orders.length > 0;
  const batchRefundableOrders = useMemo(
    () => orders.filter(canBatchRefund),
    [orders],
  );
  const batchTotalAmount = batchRefundableOrders.reduce(
    (sum, item) => sum + remainingAmount(item),
    0,
  );
  const toCent = (value: number | undefined) =>
    Math.round(Number(value || 0) * 100);

  useEffect(() => {
    if (!open || (!order && !isBatch)) return;
    form.resetFields();
    form.setFieldsValue({
      refundMethod: "FULL",
      convertToRefundStudent: true,
      refundSkuItemIds: [],
    });
    if (isBatch) {
      setRefundable(null);
      return;
    }
    if (!order) return;
    setLoading(true);
    fetchCOrderRefundable(order.id)
      .then((data) => {
        setRefundable(data);
        form.setFieldValue("refundAmount", data.refundableAmount);
      })
      .catch((error) => {
        messageApi.error(
          error instanceof Error ? error.message : "加载可退信息失败",
        );
      })
      .finally(() => setLoading(false));
  }, [form, isBatch, messageApi, open, order]);

  const selectedSkuAmount = useMemo(() => {
    if (!refundable) return 0;
    return refundable.skuItems
      .filter((item) => selectedSkuIds.includes(item.id))
      .reduce((sum, item) => sum + Number(item.amount || 0), 0);
  }, [refundable, selectedSkuIds]);

  const selectedSkuAmountExceeds =
    refundMethod === "BY_SKU" &&
    refundable !== null &&
    toCent(selectedSkuAmount) > toCent(refundable.refundableAmount);

  useEffect(() => {
    if (!refundable) return;
    if (refundMethod === "FULL") {
      form.setFieldValue("refundAmount", refundable.refundableAmount);
    }
    if (refundMethod === "BY_SKU") {
      form.setFieldValue("refundAmount", Number(selectedSkuAmount.toFixed(2)));
    }
    if (refundMethod === "PARTIAL") {
      form.setFieldValue("refundSkuItemIds", []);
    }
  }, [form, refundable, refundMethod, selectedSkuAmount]);

  const columns: ColumnsType<COrderRefundSkuItem> = [
    { title: "SKU", dataIndex: "skuName", width: 180 },
    { title: "编码", dataIndex: "skuCode", width: 140 },
    { title: "数量", dataIndex: "quantity", width: 80 },
    {
      title: "可退金额",
      dataIndex: "amount",
      width: 120,
      render: formatCurrency,
    },
  ];

  const submit = async () => {
    if (!order && !isBatch) return;
    const values = await form.validateFields();
    if (
      !isBatch &&
      values.refundMethod === "BY_SKU" &&
      refundable &&
      toCent(Number(values.refundAmount || 0)) > toCent(refundable.refundableAmount)
    ) {
      messageApi.error("所选SKU退费金额不能超过订单可退金额");
      return;
    }
    if (isBatch && batchRefundableOrders.length === 0) {
      messageApi.warning("所选订单暂无可发起退款的订单");
      return;
    }
    setSubmitting(true);
    try {
      if (isBatch) {
        const result = await batchCreateCOrderRefundApplications({
          orderIds: batchRefundableOrders.map((item) => item.id),
          refundReason: values.refundReason,
          convertToRefundStudent: values.convertToRefundStudent,
        });
        messageApi.success(`已提交 ${result.successCount} 条退费申请`);
        if (result.failedCount > 0) {
          messageApi.warning(`${result.failedCount} 条订单提交失败`);
        }
      } else if (order) {
        await createCOrderRefundApplication(order.id, {
          refundMethod: values.refundMethod,
          refundAmount: values.refundAmount,
          refundSkuItemIds: values.refundSkuItemIds,
          refundReason: values.refundReason,
          convertToRefundStudent: values.convertToRefundStudent,
        });
        messageApi.success("退费申请已提交审批");
      }
      await onSubmitted();
      onClose();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "提交退费申请失败");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      title={isBatch ? "批量申请退款" : "申请退款"}
      open={open}
      onCancel={onClose}
      onOk={submit}
      confirmLoading={submitting}
      okButtonProps={{ disabled: selectedSkuAmountExceeds }}
      okText="提交审批"
      width={760}
      destroyOnClose
    >
      {contextHolder}
      <Spin spinning={loading}>
        {isBatch ? (
          <div className="space-y-4">
            <Alert
              type="info"
              showIcon
              message={`已选择 ${orders.length} 个订单，其中 ${batchRefundableOrders.length} 个可提交全额退款，合计 ${formatCurrency(batchTotalAmount)}`}
            />
            <Form form={form} layout="vertical">
              <Form.Item
                name="refundReason"
                label="退费原因"
                rules={[
                  { required: true, message: "请填写退费原因" },
                  { max: 500, message: "退费原因不能超过500字" },
                ]}
              >
                <Input.TextArea rows={4} placeholder="请填写退费原因" />
              </Form.Item>
              <Form.Item name="convertToRefundStudent" valuePropName="checked">
                <Checkbox>转为退费学员并将订单标记为订单失效</Checkbox>
              </Form.Item>
            </Form>
          </div>
        ) : order && refundable ? (
          <div className="space-y-4">
            <Alert
              type="info"
              showIcon
              message={`订单 ${order.orderNo} 可退金额 ${formatCurrency(refundable.refundableAmount)}，${refundable.refundSourceType === "LEGACY_SYNC" ? "审批通过后进入财务手动退费" : "审批通过后将发起系统原路退费"}`}
            />
            <Form form={form} layout="vertical">
              <Form.Item
                name="refundMethod"
                label="退费方式"
                rules={[{ required: true, message: "请选择退费方式" }]}
              >
                <Radio.Group
                  optionType="button"
                  buttonStyle="solid"
                  options={[
                    { label: "全额退费", value: "FULL" },
                    { label: "按SKU退费", value: "BY_SKU" },
                    { label: "部分退费", value: "PARTIAL" },
                  ]}
                />
              </Form.Item>
              {refundMethod === "BY_SKU" ? (
                <>
                  <Form.Item
                    name="refundSkuItemIds"
                    label="可退SKU"
                    rules={[{ required: true, message: "请选择可退SKU" }]}
                  >
                    <Table<COrderRefundSkuItem>
                      rowKey="id"
                      size="small"
                      pagination={false}
                      columns={columns}
                      dataSource={refundable.skuItems}
                      rowSelection={{
                        selectedRowKeys: selectedSkuIds,
                        getCheckboxProps: (record) => ({
                          disabled:
                            toCent(record.amount) > toCent(refundable.refundableAmount),
                        }),
                        onChange: (keys) =>
                          form.setFieldValue("refundSkuItemIds", keys.map(Number)),
                      }}
                    />
                  </Form.Item>
                  {selectedSkuAmountExceeds ? (
                    <Alert
                      type="error"
                      showIcon
                      message="所选SKU退费金额不能超过订单可退金额"
                    />
                  ) : null}
                </>
              ) : null}
              <Form.Item
                name="refundAmount"
                label="退费金额"
                rules={[
                  { required: true, message: "请输入退费金额" },
                  {
                    validator: (_, value) => {
                      if (Number(value) <= 0) {
                        return Promise.reject(new Error("退费金额必须大于0"));
                      }
                      if (Number(value) > refundable.refundableAmount) {
                        return Promise.reject(new Error("退费金额不能超过可退金额"));
                      }
                      return Promise.resolve();
                    },
                  },
                ]}
              >
                <InputNumber
                  className="w-full"
                  min={0.01}
                  precision={2}
                  disabled={refundMethod !== "PARTIAL"}
                  addonBefore="¥"
                />
              </Form.Item>
              <Form.Item
                name="refundReason"
                label="退费原因"
                rules={[
                  { required: true, message: "请填写退费原因" },
                  { max: 500, message: "退费原因不能超过500字" },
                ]}
              >
                <Input.TextArea rows={4} placeholder="请填写退费原因" />
              </Form.Item>
              <Form.Item name="convertToRefundStudent" valuePropName="checked">
                <Checkbox>转为退费学员并将订单标记为订单失效</Checkbox>
              </Form.Item>
            </Form>
          </div>
        ) : null}
      </Spin>
    </Modal>
  );
}

export default RefundApplicationModal;
