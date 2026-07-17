import { useEffect } from "react";
import { Alert, Form, Input, InputNumber, Modal } from "antd";
import type { AiGlobalConfig } from "@/api/aiAssistant";

type Props = {
  open: boolean;
  loading: boolean;
  value: AiGlobalConfig;
  onCancel: () => void;
  onSubmit: (payload: AiGlobalConfig) => Promise<void>;
};

/** 编辑 AI 助理全局阈值。 */
export default function GlobalConfigModal({ open, loading, value, onCancel, onSubmit }: Props) {
  const [form] = Form.useForm<AiGlobalConfig>();

  useEffect(() => {
    if (open) form.setFieldsValue(value);
  }, [form, open, value]);

  return (
    <Modal
      title="调整全局置信度阈值"
      open={open}
      width={640}
      okText="保存"
      cancelText="取消"
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={() => form.submit()}
      destroyOnHidden
    >
      <Alert className="mb-4" type="warning" showIcon title="全局默认值会影响所有未单独配置的意图，转人工阈值必须小于自动执行阈值。" />
      <Form form={form} layout="vertical" onFinish={(values) => void onSubmit(values)} className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
        <Form.Item label="高置信 / 自动执行阈值" name="autoThreshold" rules={[{ required: true }]}>
          <InputNumber className="w-full" min={1} max={100} />
        </Form.Item>
        <Form.Item
          label="低置信 / 转人工阈值"
          name="humanThreshold"
          dependencies={["autoThreshold"]}
          rules={[
            { required: true },
            ({ getFieldValue }) => ({
              validator(_, current) {
                return Number(current) < Number(getFieldValue("autoThreshold"))
                  ? Promise.resolve()
                  : Promise.reject(new Error("转人工阈值必须小于自动执行阈值"));
              },
            }),
          ]}
        >
          <InputNumber className="w-full" min={0} max={99} />
        </Form.Item>
        <Form.Item label="知识匹配下限" name="matchScoreThreshold" rules={[{ required: true }]}>
          <InputNumber className="w-full" min={0} max={100} />
        </Form.Item>
        <Form.Item label="检索 top_k 默认值" name="topK" rules={[{ required: true }]}>
          <InputNumber className="w-full" min={1} max={20} />
        </Form.Item>
        <Form.Item label="学员端固定免责声明" name="disclaimer" rules={[{ required: true }, { max: 500 }]} className="md:col-span-2">
          <Input.TextArea rows={3} showCount maxLength={500} />
        </Form.Item>
      </Form>
    </Modal>
  );
}
