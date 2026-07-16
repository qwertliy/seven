import { DatePicker, Form, Input, InputNumber, Modal, Select, Switch } from "antd";
import dayjs, { type Dayjs } from "dayjs";
import {
  type OperationCouponDiscountType,
  type OperationCouponItem,
  type OperationCouponPayload,
  type OperationCouponType,
} from "@/api/operation";

type CouponFormModalProps = {
  open: boolean;
  mode: "create" | "edit";
  record?: OperationCouponItem | null;
  submitting?: boolean;
  onCancel: () => void;
  onSubmit: (payload: OperationCouponPayload) => Promise<void> | void;
};

type CouponFormValues = {
  couponName: string;
  couponType: OperationCouponType;
  enabled: boolean;
  validRange?: [Dayjs, Dayjs];
  amountValue?: number;
  thresholdType: "ORDER_AMOUNT" | "NO_THRESHOLD";
  thresholdAmount?: number;
  issuedQuantity?: number;
  ruleConfig?: string;
  description?: string;
};

const couponTypeOptions: { label: string; value: OperationCouponType }[] = [
  { label: "满减券", value: "FULL_REDUCTION" },
  { label: "折扣券", value: "DISCOUNT" },
  { label: "代金券", value: "CASH" },
];

const thresholdTypeOptions = [
  { label: "订单金额", value: "ORDER_AMOUNT" },
  { label: "无门槛", value: "NO_THRESHOLD" },
];

function stringifyRuleConfig(value: Record<string, unknown> | null | undefined) {
  if (!value || Object.keys(value).length === 0) {
    return "";
  }
  return JSON.stringify(value);
}

function parseRuleConfig(value?: string) {
  const text = value?.trim();
  if (!text) {
    return null;
  }
  let parsed: unknown;
  try {
    parsed = JSON.parse(text) as unknown;
  } catch {
    throw new Error("请输入有效的 JSON 对象");
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("请输入有效的 JSON 对象");
  }
  return parsed as Record<string, unknown>;
}

function discountTypeOf(couponType: OperationCouponType): OperationCouponDiscountType {
  return couponType === "DISCOUNT" ? "PERCENT" : "AMOUNT";
}

/** Render the create/edit modal for operation coupon records. */
function CouponFormModal({
  open,
  mode,
  record,
  submitting = false,
  onCancel,
  onSubmit,
}: CouponFormModalProps) {
  const [form] = Form.useForm<CouponFormValues>();
  const couponType = Form.useWatch("couponType", form);
  const thresholdType = Form.useWatch("thresholdType", form);
  const isDiscount = couponType === "DISCOUNT";

  const submit = async () => {
    const values = await form.validateFields();
    let ruleConfig: Record<string, unknown> | null = null;
    try {
      ruleConfig = parseRuleConfig(values.ruleConfig);
    } catch (error) {
      form.setFields([
        {
          name: "ruleConfig",
          errors: [error instanceof Error ? error.message : "请输入有效的 JSON 对象"],
        },
      ]);
      return;
    }
    const validRange = values.validRange as [Dayjs, Dayjs];
    await onSubmit({
      couponName: values.couponName.trim(),
      couponType: values.couponType,
      discountType: discountTypeOf(values.couponType),
      amountValue: values.amountValue ?? 0,
      thresholdType: values.thresholdType,
      thresholdAmount: values.thresholdType === "ORDER_AMOUNT" ? values.thresholdAmount ?? null : null,
      issuedQuantity: values.issuedQuantity ?? 1,
      validStart: validRange[0].toISOString(),
      validEnd: validRange[1].toISOString(),
      enabled: values.enabled ?? true,
      ruleConfig,
      description: values.description?.trim() || undefined,
    });
  };

  return (
    <Modal
      title={mode === "create" ? "新增优惠券" : "编辑优惠券"}
      open={open}
      width={720}
      destroyOnHidden
      confirmLoading={submitting}
      okText="保存"
      cancelText="取消"
      onCancel={onCancel}
      onOk={() => void submit()}
      afterOpenChange={(visible) => {
        if (!visible) {
          form.resetFields();
          return;
        }
        form.setFieldsValue({
          couponName: record?.couponName ?? "",
          couponType: record?.couponType ?? "FULL_REDUCTION",
          enabled: record?.enabled ?? record?.status !== "PAUSED",
          validRange: record ? [dayjs(record.validStart), dayjs(record.validEnd)] : undefined,
          amountValue: record?.amountValue,
          thresholdType: record?.thresholdType ?? "ORDER_AMOUNT",
          thresholdAmount: record?.thresholdAmount ?? undefined,
          issuedQuantity: record?.issuedQuantity ?? 100,
          ruleConfig: stringifyRuleConfig(record?.ruleConfig),
          description: record?.description ?? "",
        });
      }}
    >
      <Form form={form} layout="vertical" className="pt-2">
        <Form.Item
          label="优惠券名称"
          name="couponName"
          rules={[
            { required: true, message: "请输入优惠券名称" },
            { max: 128, message: "优惠券名称不能超过128个字符" },
          ]}
        >
          <Input placeholder="请输入优惠券名称" />
        </Form.Item>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item
            label="优惠券类型"
            name="couponType"
            rules={[{ required: true, message: "请选择优惠券类型" }]}
          >
            <Select showSearch options={couponTypeOptions} placeholder="请选择优惠券类型" />
          </Form.Item>

          <Form.Item label="是否启用" name="enabled" valuePropName="checked">
            <Switch checkedChildren="启用" unCheckedChildren="停用" />
          </Form.Item>
        </div>

        <Form.Item
          label="有效时间"
          name="validRange"
          rules={[
            { required: true, message: "请选择有效时间" },
            {
              validator: (_, value?: [Dayjs, Dayjs]) => {
                if (!value?.[0] || !value?.[1]) {
                  return Promise.reject(new Error("请选择有效时间"));
                }
                if (!value[1].isAfter(value[0])) {
                  return Promise.reject(new Error("结束时间必须晚于开始时间"));
                }
                return Promise.resolve();
              },
            },
          ]}
        >
          <DatePicker.RangePicker showTime format="YYYY-MM-DD HH:mm:ss" className="w-full" />
        </Form.Item>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item
            label={isDiscount ? "优惠折扣" : "优惠金额"}
            name="amountValue"
            rules={[
              { required: true, message: isDiscount ? "请输入优惠折扣" : "请输入优惠金额" },
              {
                validator: (_, value?: number) => {
                  if (value === undefined || value === null) {
                    return Promise.reject(new Error(isDiscount ? "请输入优惠折扣" : "请输入优惠金额"));
                  }
                  if (isDiscount && (value <= 0 || value > 10)) {
                    return Promise.reject(new Error("折扣需大于0且不超过10"));
                  }
                  if (!isDiscount && value <= 0) {
                    return Promise.reject(new Error("优惠金额需大于0"));
                  }
                  return Promise.resolve();
                },
              },
            ]}
          >
            <InputNumber
              min={isDiscount ? 0.1 : 0.01}
              max={isDiscount ? 10 : 999999}
              precision={isDiscount ? 1 : 2}
              className="w-full"
              addonBefore={isDiscount ? undefined : "¥"}
              addonAfter={isDiscount ? "折" : undefined}
            />
          </Form.Item>

          <Form.Item
            label="发放数量"
            name="issuedQuantity"
            rules={[
              { required: true, message: "请输入发放数量" },
              { type: "number", min: 1, message: "发放数量至少为1" },
            ]}
          >
            <InputNumber min={1} max={1000000} precision={0} className="w-full" />
          </Form.Item>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item
            label="使用门槛"
            name="thresholdType"
            rules={[{ required: true, message: "请选择使用门槛" }]}
          >
            <Select options={thresholdTypeOptions} placeholder="请选择使用门槛" />
          </Form.Item>

          {thresholdType === "ORDER_AMOUNT" ? (
            <Form.Item
              label="门槛金额"
              name="thresholdAmount"
              rules={[
                { required: true, message: "请输入门槛金额" },
                { type: "number", min: 0.01, message: "门槛金额需大于0" },
              ]}
            >
              <InputNumber min={0.01} precision={2} className="w-full" addonBefore="¥" />
            </Form.Item>
          ) : (
            <div />
          )}
        </div>

        <Form.Item label="优惠券规则 JSON" name="ruleConfig">
          <Input.TextArea rows={3} placeholder="可填写优惠券规则 JSON 配置" />
        </Form.Item>

        <Form.Item
          label="优惠券描述"
          name="description"
          rules={[{ max: 500, message: "优惠券描述不能超过500个字符" }]}
        >
          <Input.TextArea rows={3} placeholder="请输入优惠券描述" maxLength={500} showCount />
        </Form.Item>
      </Form>
    </Modal>
  );
}

export default CouponFormModal;
