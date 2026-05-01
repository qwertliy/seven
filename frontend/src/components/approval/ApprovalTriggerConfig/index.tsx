import { Form, Input, InputNumber, Modal, Switch } from "antd";
import type {
  ApprovalTriggerItem,
  ApprovalTriggerPayload,
} from "@/api/approval";
import Select from "@/components/Select";

type ApprovalTriggerConfigProps = {
  open: boolean;
  loading?: boolean;
  initialValues?: ApprovalTriggerItem | null;
  onCancel: () => void;
  onSubmit: (payload: ApprovalTriggerPayload) => Promise<void>;
};

/**
 * Render one trigger configuration modal.
 */
function ApprovalTriggerConfig({
  open,
  loading = false,
  initialValues,
  onCancel,
  onSubmit,
}: ApprovalTriggerConfigProps) {
  const [form] = Form.useForm<ApprovalTriggerPayload>();

  return (
    <Modal
      destroyOnHidden
      open={open}
      title={initialValues ? "编辑触发器" : "新增触发器"}
      onCancel={onCancel}
      confirmLoading={loading}
      onOk={async () => {
        const values = await form.validateFields();
        await onSubmit(values);
      }}
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{
          triggerType: initialValues?.triggerType || "ON_CREATE",
          triggerAction: initialValues?.triggerAction,
          triggerStatusFrom: initialValues?.triggerStatusFrom,
          triggerStatusTo: initialValues?.triggerStatusTo,
          enabled: initialValues?.enabled ?? true,
          sort: initialValues?.sort ?? 1,
          remark: initialValues?.remark,
        }}
      >
        <Form.Item
          label="触发类型"
          name="triggerType"
          rules={[{ required: true, message: "请选择触发类型" }]}
        >
          <Select
            searchMode="off"
            options={[
              { label: "创建后触发", value: "ON_CREATE" },
              { label: "编辑后触发", value: "ON_UPDATE" },
              { label: "状态变更触发", value: "ON_STATUS_CHANGE" },
              { label: "指定动作触发", value: "ON_ACTION" },
              { label: "手动提交", value: "MANUAL" },
            ]}
          />
        </Form.Item>
        <Form.Item label="动作编码" name="triggerAction">
          <Input placeholder="例如 create_contract" />
        </Form.Item>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item label="原状态" name="triggerStatusFrom">
            <Input placeholder="可选" />
          </Form.Item>
          <Form.Item label="目标状态" name="triggerStatusTo">
            <Input placeholder="可选" />
          </Form.Item>
        </div>
        <Form.Item label="排序" name="sort">
          <InputNumber className="w-full" min={0} />
        </Form.Item>
        <Form.Item label="启用" name="enabled" valuePropName="checked">
          <Switch checkedChildren="启用" unCheckedChildren="停用" />
        </Form.Item>
        <Form.Item label="备注" name="remark">
          <Input.TextArea rows={3} />
        </Form.Item>
      </Form>
    </Modal>
  );
}

export default ApprovalTriggerConfig;
