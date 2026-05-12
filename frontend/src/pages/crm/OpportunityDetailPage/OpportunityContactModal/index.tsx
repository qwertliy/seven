import { useEffect } from "react";
import { Button, Form, Input, Modal, Switch } from "antd";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";
import type {
  EnterpriseContactItem,
  OpportunityContactFormPayload,
  OpportunityContactItem,
} from "@/api/crm";

type OpportunityContactModalProps = {
  open: boolean;
  contacts: EnterpriseContactItem[];
  canCreateEnterpriseContact?: boolean;
  initialValues?: OpportunityContactItem | null;
  loading?: boolean;
  onCancel: () => void;
  onCreateEnterpriseContact?: () => void;
  onSubmit: (payload: OpportunityContactFormPayload) => Promise<void>;
};

function OpportunityContactModal({
  open,
  contacts,
  canCreateEnterpriseContact = false,
  initialValues,
  loading = false,
  onCancel,
  onCreateEnterpriseContact,
  onSubmit,
}: OpportunityContactModalProps) {
  const [form] = Form.useForm<OpportunityContactFormPayload>();

  useEffect(() => {
    if (!open) {
      return;
    }
    form.setFieldsValue(
      initialValues
        ? {
            contactId: initialValues.contactId,
            roleType: initialValues.roleType,
            influenceLevel: initialValues.influenceLevel,
            attitude: initialValues.attitude,
            relationshipLevel: initialValues.relationshipLevel,
            isKeyPerson: initialValues.isKeyPerson,
            isInsideSource: initialValues.isInsideSource,
            intelligenceNote: initialValues.intelligenceNote,
          }
        : { isKeyPerson: false, isInsideSource: false }
    );
  }, [form, initialValues, open]);

  const submit = async () => {
    const values = await form.validateFields();
    await onSubmit(values);
  };

  return (
    <Modal
      destroyOnHidden
      open={open}
      title={initialValues ? "编辑关键人/内线" : "新增关键人/内线"}
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={submit}
    >
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <Form.Item
          label="企业联系人"
          name="contactId"
          rules={[{ required: true, message: "请选择联系人" }]}
        >
          <Select
            options={contacts.map((item) => ({
              label: `${item.name} / ${item.position || "未设置职位"}`,
              value: item.id,
            }))}
            placeholder="请选择企业联系人"
          />
        </Form.Item>
        {!initialValues && canCreateEnterpriseContact ? (
          <div className="mb-4 flex items-center justify-between rounded-[10px] border border-dashed border-slate-300 bg-slate-50 px-3 py-2.5">
            <div className="text-xs leading-5 text-slate-500">
              联系人不在列表里时，可先直接新增企业联系人，再继续补充关键人/内线信息。
            </div>
            <Button
              size="small"
              type="link"
              onClick={onCreateEnterpriseContact}
            >
              新增企业联系人
            </Button>
          </div>
        ) : null}
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item label="角色类型" name="roleType">
            <Input placeholder="例如 决策者 / 影响者 / 使用者" />
          </Form.Item>
          <Form.Item label="影响力等级" name="influenceLevel">
            <Input placeholder="例如 高 / 中 / 低" />
          </Form.Item>
          <Form.Item label="态度" name="attitude">
            <Input placeholder="例如 支持 / 观望 / 阻力" />
          </Form.Item>
          <Form.Item label="关系等级" name="relationshipLevel">
            <Input placeholder="例如 A / B / C" />
          </Form.Item>
          <Form.Item label="关键人" name="isKeyPerson" valuePropName="checked">
            <Switch checkedChildren="是" unCheckedChildren="否" />
          </Form.Item>
          <Form.Item label="内线" name="isInsideSource" valuePropName="checked">
            <Switch checkedChildren="是" unCheckedChildren="否" />
          </Form.Item>
        </div>
        <Form.Item label="情报备注" name="intelligenceNote">
          <Input.TextArea rows={4} placeholder="请输入商机级情报备注" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

export default OpportunityContactModal;
