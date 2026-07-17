import { useEffect } from "react";
import { Alert, Form, Input, InputNumber, Modal, Switch } from "antd";
import Select from "@/components/Select";
import type { AiActionItem, AiIntentItem, AiIntentPayload, AiKnowledgeSourceItem } from "@/api/aiAssistant";

type Props = {
  open: boolean;
  loading: boolean;
  value: AiIntentItem | null;
  actions: AiActionItem[];
  knowledgeSources: AiKnowledgeSourceItem[];
  onCancel: () => void;
  onSubmit: (payload: AiIntentPayload) => Promise<void>;
};

const lineOptions = [
  { label: "ToC（学员端）", value: "TOC" },
  { label: "ToB（老师/后台）", value: "TOB" },
  { label: "双线", value: "BOTH" },
];
const riskOptions = [
  { label: "低", value: "LOW" },
  { label: "中", value: "MEDIUM" },
  { label: "高", value: "HIGH" },
];
const groupOptions = [
  { label: "教务组（edu）", value: "edu" },
  { label: "财务组（fin）", value: "fin" },
  { label: "销售组（sales）", value: "sales" },
  { label: "管理员（admin）", value: "admin" },
];

/** 新增或编辑 AI 意图配置。 */
export default function IntentConfigModal({
  open,
  loading,
  value,
  actions,
  knowledgeSources,
  onCancel,
  onSubmit,
}: Props) {
  const [form] = Form.useForm<AiIntentPayload>();
  const forceEscalate = Form.useWatch("forceEscalate", form);

  useEffect(() => {
    if (!open) return;
    form.setFieldsValue(
      value ?? {
        intentCode: "",
        intentName: "",
        applicableLine: "TOC",
        riskLevel: "LOW",
        requiresConfirmation: false,
        forceEscalate: false,
        autoThreshold: 80,
        humanThreshold: 60,
        escalationGroup: "edu",
        boundActions: [],
        knowledgeScopes: [],
        enabled: true,
        sortOrder: 99,
        remark: null,
      },
    );
  }, [form, open, value]);

  useEffect(() => {
    if (!forceEscalate) return;
    const allowedCodes = new Set(
      actions.filter((item) => !["WRITE", "HIGH_RISK"].includes(item.actionType)).map((item) => item.actionCode),
    );
    const currentCodes = form.getFieldValue("boundActions") ?? [];
    form.setFieldValue("boundActions", currentCodes.filter((code) => allowedCodes.has(code)));
  }, [actions, forceEscalate, form]);

  const actionOptions = actions
    .filter((item) => !forceEscalate || !["WRITE", "HIGH_RISK"].includes(item.actionType))
    .map((item) => ({ label: `${item.actionName}（${item.actionCode}）`, value: item.actionCode }));

  return (
    <Modal
      title={`${value ? "编辑" : "新增"}意图${value ? ` · ${value.intentName}` : ""}`}
      open={open}
      width={760}
      okText="保存"
      cancelText="取消"
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={() => form.submit()}
      destroyOnHidden
    >
      {forceEscalate ? (
        <Alert className="mb-4" type="warning" showIcon title="强制转人工意图不能绑定写动作或高风险动作。" />
      ) : null}
      <Form
        form={form}
        layout="vertical"
        onFinish={(values) => void onSubmit(values)}
        className="grid grid-cols-1 gap-x-4 md:grid-cols-2"
      >
        <Form.Item
          label="意图码"
          name="intentCode"
          rules={[
            { required: true, message: "请输入意图码" },
            { pattern: /^[a-z][a-z0-9_]*$/, message: "仅支持小写字母、数字和下划线，且须以字母开头" },
            { max: 128, message: "最多 128 个字符" },
          ]}
        >
          <Input disabled={Boolean(value)} placeholder="例如 toc_query_progress" />
        </Form.Item>
        <Form.Item label="意图名称" name="intentName" rules={[{ required: true, message: "请输入意图名称" }, { max: 128 }]}>
          <Input placeholder="请输入中文意图名称" />
        </Form.Item>
        <Form.Item label="适用线" name="applicableLine" rules={[{ required: true }]}>
          <Select options={lineOptions} searchMode="off" />
        </Form.Item>
        <Form.Item label="风险等级" name="riskLevel" rules={[{ required: true }]}>
          <Select options={riskOptions} searchMode="off" />
        </Form.Item>
        <Form.Item label="自动执行阈值" name="autoThreshold" rules={[{ required: true }]}>
          <InputNumber className="w-full" min={1} max={100} />
        </Form.Item>
        <Form.Item
          label="转人工阈值"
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
        <Form.Item label="转人工目标组" name="escalationGroup" rules={[{ required: true }]}>
          <Select options={groupOptions} />
        </Form.Item>
        <Form.Item label="排序" name="sortOrder" rules={[{ required: true }]}>
          <InputNumber className="w-full" min={0} max={9999} />
        </Form.Item>
        <Form.Item label="绑定动作白名单" name="boundActions" className="md:col-span-2">
          <Select mode="multiple" options={actionOptions} placeholder="请选择允许的动作" />
        </Form.Item>
        <Form.Item label="知识库范围" name="knowledgeScopes" className="md:col-span-2">
          <Select
            mode="multiple"
            options={knowledgeSources.map((item) => ({ label: item.bizCategory, value: item.bizCategory }))}
            placeholder="请选择知识分类"
          />
        </Form.Item>
        <Form.Item label="需人工确认" name="requiresConfirmation" valuePropName="checked">
          <Switch checkedChildren="是" unCheckedChildren="否" />
        </Form.Item>
        <Form.Item label="强制转人工" name="forceEscalate" valuePropName="checked">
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
