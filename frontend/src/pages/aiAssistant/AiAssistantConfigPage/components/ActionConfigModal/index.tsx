import { useEffect } from "react";
import { Alert, Form, Input, Modal, Switch } from "antd";
import Select from "@/components/Select";
import type { AiActionItem, AiActionPayload } from "@/api/aiAssistant";

type Props = {
  open: boolean;
  loading: boolean;
  value: AiActionItem | null;
  onCancel: () => void;
  onSubmit: (payload: AiActionPayload) => Promise<void>;
};

/** 编辑 AI 动作白名单。 */
export default function ActionConfigModal({ open, loading, value, onCancel, onSubmit }: Props) {
  const [form] = Form.useForm<AiActionPayload>();
  const actionType = Form.useWatch("actionType", form);

  useEffect(() => {
    if (open && value) form.setFieldsValue(value);
  }, [form, open, value]);

  useEffect(() => {
    if (["WRITE", "HIGH_RISK"].includes(actionType)) {
      form.setFieldValue("directExecute", false);
    }
  }, [actionType, form]);

  return (
    <Modal
      title={`编辑动作${value ? ` · ${value.actionCode}` : ""}`}
      open={open}
      width={640}
      okText="保存"
      cancelText="取消"
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={() => form.submit()}
      destroyOnHidden
    >
      {["WRITE", "HIGH_RISK"].includes(actionType) ? (
        <Alert className="mb-4" type="warning" showIcon title="写动作和高风险动作只能进入人工确认或审批流，不能由 AI 直接落库。" />
      ) : null}
      <Form form={form} layout="vertical" onFinish={(values) => void onSubmit(values)} className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
        <Form.Item label="动作名称" name="actionName" rules={[{ required: true, message: "请输入动作名称" }, { max: 128 }]}>
          <Input />
        </Form.Item>
        <Form.Item label="目标对象" name="targetType" rules={[{ required: true }, { max: 64 }]}>
          <Input />
        </Form.Item>
        <Form.Item label="动作类型" name="actionType" rules={[{ required: true }]}>
          <Select searchMode="off" options={[
            { label: "只读查询", value: "READ" },
            { label: "草稿生成", value: "DRAFT" },
            { label: "写动作", value: "WRITE" },
            { label: "高风险动作", value: "HIGH_RISK" },
          ]} />
        </Form.Item>
        <Form.Item label="风险等级" name="riskLevel" rules={[{ required: true }]}>
          <Select searchMode="off" options={[
            { label: "低", value: "LOW" }, { label: "中", value: "MEDIUM" }, { label: "高", value: "HIGH" },
          ]} />
        </Form.Item>
        <Form.Item label="可执行 / 确认角色" name="executionRole" rules={[{ required: true }, { max: 255 }]} className="md:col-span-2">
          <Input />
        </Form.Item>
        <Form.Item label="底层接口或执行说明" name="endpoint" rules={[{ max: 500 }]} className="md:col-span-2">
          <Input />
        </Form.Item>
        <Form.Item label="需人工确认" name="requiresConfirmation" valuePropName="checked">
          <Switch checkedChildren="是" unCheckedChildren="否" />
        </Form.Item>
        <Form.Item label="允许直接执行" name="directExecute" valuePropName="checked">
          <Switch disabled={["WRITE", "HIGH_RISK"].includes(actionType)} checkedChildren="是" unCheckedChildren="否" />
        </Form.Item>
        <Form.Item label="启用状态" name="enabled" valuePropName="checked">
          <Switch checkedChildren="启用" unCheckedChildren="停用" />
        </Form.Item>
        <Form.Item label="备注" name="remark" className="md:col-span-2">
          <Input.TextArea rows={3} maxLength={500} showCount />
        </Form.Item>
      </Form>
    </Modal>
  );
}
