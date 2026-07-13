import { useState } from "react";
import { Form, Input, InputNumber, Modal, message } from "antd";
import { createCOrderSkuPurchase, type COrderItem } from "@/api/crm";
import { fetchProductSkuOptions, type ProductSkuOption } from "@/api/productSku";
import Select from "@/components/Select";
import { formatCurrency } from "@/components/crm/crmShared";
import ChinaumsPaymentModal from "@/pages/crm/components/ChinaumsPaymentModal";

type StudentSkuPurchaseModalProps = {
  open: boolean;
  order: COrderItem | null;
  onClose: () => void;
  onCreated?: () => Promise<void> | void;
};

type SkuPurchaseFormValues = {
  skuId: number;
  quantity: number;
  amount: number;
  remark?: string;
};

const SINGLE_PURCHASE_SALE_MODES = new Set([
  "SINGLE_AND_BUNDLE",
  "SINGLE",
  "SINGLE_ONLY",
  "STANDALONE",
  "ALL",
  "BOTH",
  "SINGLE_AND_PACKAGE",
]);

function moneyNumber(value?: string | number | null) {
  const parsed = Number(value ?? 0);
  return Number.isFinite(parsed) ? parsed : 0;
}

function supportsSinglePurchase(saleMode?: string | null) {
  return SINGLE_PURCHASE_SALE_MODES.has(String(saleMode || "").trim().toUpperCase());
}

/**
 * Render the standalone SKU purchase form for one loaded student profile.
 */
function StudentSkuPurchaseModal({
  open,
  order,
  onClose,
  onCreated,
}: StudentSkuPurchaseModalProps) {
  const [form] = Form.useForm<SkuPurchaseFormValues>();
  const [submitting, setSubmitting] = useState(false);
  const [skuOptions, setSkuOptions] = useState<ProductSkuOption[]>([]);
  const [skuLoading, setSkuLoading] = useState(false);
  const [selectedSku, setSelectedSku] = useState<ProductSkuOption | null>(null);
  const [paymentOrder, setPaymentOrder] = useState<COrderItem | null>(null);

  async function loadSkuOptions() {
    setSelectedSku(null);
    setSkuOptions([]);
    form.setFieldsValue({ skuId: undefined, amount: undefined } as Partial<SkuPurchaseFormValues>);
    if (!order?.certificateId) {
      message.error("当前订单缺少证书，无法发起SKU单购");
      return;
    }
    setSkuLoading(true);
    try {
      const items = await fetchProductSkuOptions({ certificateId: order.certificateId, status: "ACTIVE" });
      setSkuOptions(items.filter((item) => supportsSinglePurchase(item.saleMode)));
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载SKU选项失败");
    } finally {
      setSkuLoading(false);
    }
  }

  function resetFormState() {
    form.resetFields();
    form.setFieldsValue({ quantity: 1 });
    setSelectedSku(null);
    setSkuOptions([]);
  }

  function handleOpenChange(nextOpen: boolean) {
    if (nextOpen) {
      resetFormState();
      void loadSkuOptions();
    }
  }

  function handleSkuChange(skuId?: number) {
    const sku = skuOptions.find((item) => item.id === skuId) ?? null;
    setSelectedSku(sku);
    if (!sku) {
      form.setFieldsValue({ amount: undefined } as Partial<SkuPurchaseFormValues>);
      return;
    }
    const quantity = form.getFieldValue("quantity") || 1;
    form.setFieldsValue({ amount: Number((moneyNumber(sku.basePrice) * quantity).toFixed(2)) });
  }

  function handleQuantityChange(value: number | null) {
    if (!selectedSku || !value) return;
    form.setFieldsValue({ amount: Number((moneyNumber(selectedSku.basePrice) * value).toFixed(2)) });
  }

  async function handleCreate(values: SkuPurchaseFormValues) {
    if (!order) return;
    setSubmitting(true);
    try {
      const result = await createCOrderSkuPurchase({
        sourceType: "order",
        sourceId: order.id,
        sourceOrderId: order.id,
        skuId: values.skuId,
        quantity: values.quantity,
        amount: values.amount,
        dealPayMethod: "ONLINE",
        remark: values.remark,
      });
      message.success("SKU单购订单已创建");
      onClose();
      setPaymentOrder(result.order);
      await onCreated?.();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "创建SKU单购订单失败");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      <Modal
        title="购买单项服务"
        open={open}
        width={640}
        confirmLoading={submitting}
        okText="创建订单并收款"
        cancelText="取消"
        onCancel={onClose}
        onOk={() => form.submit()}
        afterOpenChange={handleOpenChange}
        destroyOnHidden
      >
        <Form<SkuPurchaseFormValues>
          form={form}
          layout="vertical"
          initialValues={{ quantity: 1 }}
          onFinish={handleCreate}
        >
          <div className="mb-4 rounded-[8px] bg-slate-50 px-4 py-3 text-sm text-slate-600">
            来源订单：<span className="font-medium text-slate-800">{order?.orderNo || "-"}</span>
            <span className="mx-2 text-slate-300">|</span>
            证书：{order?.certificateName || order?.certificateType || "-"}
          </div>

          <Form.Item
            name="skuId"
            label="服务SKU"
            rules={[{ required: true, message: "请选择服务SKU" }]}
          >
            <Select<number>
              placeholder={order?.certificateId ? "请选择可单独购买的SKU" : "当前订单缺少证书"}
              disabled={!order?.certificateId}
              loading={skuLoading}
              notFoundContent={order?.certificateId ? "暂无可单独购买的SKU" : "当前订单缺少证书"}
              options={skuOptions.map((item) => ({
                value: item.id,
                label: (
                  <div className="flex min-w-0 items-center justify-between gap-3">
                    <span className="min-w-0 truncate">{item.skuName}</span>
                    <span className="shrink-0 text-xs text-slate-400">
                      {item.skuCode} · {formatCurrency(moneyNumber(item.basePrice))}
                    </span>
                  </div>
                ),
              }))}
              onChange={handleSkuChange}
            />
          </Form.Item>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Form.Item
              name="quantity"
              label="购买数量"
              rules={[{ required: true, message: "请输入购买数量" }]}
            >
              <InputNumber
                className="w-full"
                min={1}
                max={99}
                precision={0}
                placeholder="请输入数量"
                onChange={handleQuantityChange}
              />
            </Form.Item>
            <Form.Item
              name="amount"
              label="成交金额"
              rules={[
                { required: true, message: "请输入成交金额" },
                { type: "number", min: 0.01, message: "成交金额必须大于0" },
              ]}
            >
              <InputNumber
                className="w-full"
                min={0.01}
                precision={2}
                prefix="￥"
                placeholder="请输入成交金额"
              />
            </Form.Item>
          </div>

          <Form.Item name="remark" label="备注" rules={[{ max: 1000, message: "备注不能超过1000个字符" }]}>
            <Input.TextArea rows={3} placeholder="可填写本次单项服务购买说明" showCount maxLength={1000} />
          </Form.Item>
        </Form>
      </Modal>

      <ChinaumsPaymentModal
        open={Boolean(paymentOrder)}
        order={paymentOrder}
        onClose={() => setPaymentOrder(null)}
        onPaid={async (order) => {
          setPaymentOrder(order);
          await onCreated?.();
        }}
        paymentTitle="SKU单购收款"
      />
    </>
  );
}

export default StudentSkuPurchaseModal;
