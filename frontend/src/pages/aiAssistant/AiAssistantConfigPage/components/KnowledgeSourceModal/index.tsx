import { useEffect } from "react";
import { Form, Input, InputNumber, Modal, Switch } from "antd";
import Select from "@/components/Select";
import type { AiIntentItem, AiKnowledgeSourceItem, AiKnowledgeSourcePayload } from "@/api/aiAssistant";

type Props = {
  open: boolean;
  loading: boolean;
  value: AiKnowledgeSourceItem | null;
  intents: AiIntentItem[];
  onCancel: () => void;
  onSubmit: (payload: AiKnowledgeSourcePayload) => Promise<void>;
};

/** 编辑 AI 知识源范围。 */
export default function KnowledgeSourceModal({ open, loading, value, intents, onCancel, onSubmit }: Props) {
  const [form] = Form.useForm<AiKnowledgeSourcePayload>();

  useEffect(() => {
    if (open && value) form.setFieldsValue(value);
  }, [form, open, value]);

  return (
    <Modal
      title={`编辑知识分类${value ? ` · ${value.bizCategory}` : ""}`}
      open={open}
      width={680}
      okText="保存"
      cancelText="取消"
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={() => form.submit()}
      destroyOnHidden
    >
      <Form form={form} layout="vertical" onFinish={(values) => void onSubmit(values)} className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
        <Form.Item label="范围说明" name="scopeDescription" rules={[{ required: true, message: "请输入范围说明" }, { max: 2000 }]} className="md:col-span-2">
          <Input.TextArea rows={4} />
        </Form.Item>
        <Form.Item label="主体隔离" name="isolationMode" rules={[{ required: true }]}>
          <Select searchMode="off" options={[
            { label: "按主体（仅返回请求人可见主体）", value: "SUBJECT" },
            { label: "全局（不隔离）", value: "GLOBAL" },
          ]} />
        </Form.Item>
        <Form.Item label="低置信转人工目标组" name="escalationGroup" rules={[{ required: true }]}>
          <Select options={[
            { label: "教务组（edu）", value: "edu" }, { label: "财务组（fin）", value: "fin" },
            { label: "销售组（sales）", value: "sales" }, { label: "管理员（admin）", value: "admin" },
          ]} />
        </Form.Item>
        <Form.Item label="知识匹配下限" name="matchScoreThreshold" rules={[{ required: true }]}>
          <InputNumber className="w-full" min={0} max={100} />
        </Form.Item>
        <Form.Item label="检索 top_k" name="topK" rules={[{ required: true }]}>
          <InputNumber className="w-full" min={1} max={20} />
        </Form.Item>
        <Form.Item label="关联意图" name="relatedIntents" className="md:col-span-2">
          <Select mode="multiple" options={intents.map((item) => ({ label: `${item.intentName}（${item.intentCode}）`, value: item.intentCode }))} />
        </Form.Item>
        <Form.Item label="硬规则优先" name="hardRuleFirst" valuePropName="checked">
          <Switch checkedChildren="是" unCheckedChildren="否" />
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
