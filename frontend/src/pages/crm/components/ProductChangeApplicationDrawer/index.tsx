import { useEffect, useMemo, useState } from "react";
import { Alert, Button, Descriptions, Drawer, Form, Input, Space, message } from "antd";
import Select from "@/components/Select";
import UserProfilePopover from "@/components/UserProfilePopover";
import {
  createCOrderProductChangeApplication,
  fetchCDealProductOptions,
  previewCOrderProductChange,
  type CDealProductOption,
  type COrderItem,
  type COrderProductChangePreview,
  type OptionItem,
} from "@/api/crm";
import { formatCurrency } from "@/components/crm/crmShared";

type ProductChangeApplicationDrawerProps = {
  open: boolean;
  order: COrderItem | null;
  users: OptionItem[];
  onClose: () => void;
  onSuccess?: () => void;
};

type FormValues = {
  targetProductId?: number;
  internalReferrerId?: number;
  changeReason?: string;
  remark?: string;
};

/**
 * Submit a product-change application for one paid C-end order.
 */
function ProductChangeApplicationDrawer({
  open,
  order,
  users,
  onClose,
  onSuccess,
}: ProductChangeApplicationDrawerProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [form] = Form.useForm<FormValues>();
  const [products, setProducts] = useState<CDealProductOption[]>([]);
  const [preview, setPreview] = useState<COrderProductChangePreview | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!open) return;
    form.resetFields();
    setPreview(null);
    fetchCDealProductOptions({ limit: 100 })
      .then(setProducts)
      .catch((error) => messageApi.error(error instanceof Error ? error.message : "加载产品失败"));
  }, [form, messageApi, open]);

  const productOptions = useMemo(
    () =>
      products
        .filter((item) => item.id !== order?.productId)
        .map((item) => ({
          label: `${item.productName}${item.salePrice ? ` / ${formatCurrency(Number(item.salePrice))}` : ""}`,
          value: item.id,
        })),
    [order?.productId, products],
  );

  const userOptions = useMemo(
    () => users.map((item) => ({ label: item.name, value: item.id })),
    [users],
  );

  const loadPreview = async (targetProductId?: number) => {
    if (!order || !targetProductId) {
      setPreview(null);
      return;
    }
    try {
      setPreview(await previewCOrderProductChange(order.id, targetProductId));
    } catch (error) {
      setPreview(null);
      messageApi.error(error instanceof Error ? error.message : "计算差价失败");
    }
  };

  const submit = async () => {
    if (!order || !preview) return;
    const values = await form.validateFields();
    setSubmitting(true);
    try {
      await createCOrderProductChangeApplication(order.id, {
        targetProductId: Number(values.targetProductId),
        internalReferrerId: values.internalReferrerId,
        changeReason: values.changeReason || "",
        remark: values.remark,
      });
      messageApi.success("产品变更申请已提交");
      onSuccess?.();
      onClose();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "提交产品变更失败");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Drawer
      open={open}
      title={order ? `变更产品 - ${order.orderNo}` : "变更产品"}
      width={880}
      onClose={onClose}
      extra={
        <Space>
          <Button onClick={onClose}>取消</Button>
          <Button type="primary" loading={submitting} disabled={!preview} onClick={() => void submit()}>
            提交申请
          </Button>
        </Space>
      }
    >
      {contextHolder}
      {order ? (
        <div className="space-y-4">
          <Descriptions bordered size="small" column={2}>
            <Descriptions.Item label="当前产品">{order.productName}</Descriptions.Item>
            <Descriptions.Item label="当前金额">{formatCurrency(order.amount)}</Descriptions.Item>
            <Descriptions.Item label="已收金额">{formatCurrency(order.paidAmount)}</Descriptions.Item>
            <Descriptions.Item label="负责人">
              <UserProfilePopover userId={order.ownerId} name={order.ownerName} />
            </Descriptions.Item>
          </Descriptions>

          <Form form={form} layout="vertical">
            <Form.Item name="targetProductId" label="目标产品" rules={[{ required: true, message: "请选择目标产品" }]}>
              <Select
                placeholder="请选择目标产品"
                options={productOptions}
                onChange={(value) => void loadPreview(Number(value))}
              />
            </Form.Item>
            <Form.Item name="internalReferrerId" label="内部推荐员工">
              <Select placeholder="请选择内部推荐员工" options={userOptions} allowClear />
            </Form.Item>
            <Form.Item name="changeReason" label="变更原因" rules={[{ required: true, message: "请输入变更原因" }, { max: 500, message: "变更原因不能超过 500 字" }]}>
              <Input.TextArea rows={3} placeholder="请输入变更原因" />
            </Form.Item>
            <Form.Item name="remark" label="备注" rules={[{ max: 1000, message: "备注不能超过 1000 字" }]}>
              <Input.TextArea rows={2} placeholder="请输入备注" />
            </Form.Item>
          </Form>

          {preview ? (
            <div className="space-y-3">
              <Alert
                type="info"
                showIcon
                message="变更差价按目标产品价格减原订单金额计算；费用组成仅用于后续业绩基数。"
              />
              <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
                <Metric label="原订单金额" value={formatCurrency(preview.sourceTotalAmount)} />
                <Metric label="目标产品价格" value={formatCurrency(preview.targetTotalAmount)} />
                <Metric label="差价" value={formatCurrency(preview.totalDiffAmount)} />
                <Metric label="需补款" value={formatCurrency(preview.extraPaymentAmount)} />
                <Metric label="需退款" value={formatCurrency(preview.refundAmount)} />
              </div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <Metric label="业绩基数" value={formatCurrency(preview.performanceBaseAmount)} />
                <Metric label="内部推荐员工" value="提交后按所选员工记录业绩" />
              </div>
            </div>
          ) : null}
        </div>
      ) : null}
    </Drawer>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded border border-slate-200 bg-slate-50 px-3 py-2">
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-1 text-base font-semibold text-slate-900">{value}</div>
    </div>
  );
}

export default ProductChangeApplicationDrawer;
