import { useEffect } from "react";
import { Form, Input, InputNumber, Modal, Switch } from "antd";
import { submitOnEnter } from "@/utils/form";
import type {
  EnterpriseContactFormPayload,
  EnterpriseContactItem,
} from "@/api/crm";

type ContactFormModalProps = {
  open: boolean;
  enterpriseId: number;
  initialValues?: EnterpriseContactItem | null;
  loading?: boolean;
  onCancel: () => void;
  onSubmit: (
    payload: EnterpriseContactFormPayload | Omit<EnterpriseContactFormPayload, "enterpriseId">,
  ) => Promise<void>;
};

function ContactFormModal({
  open,
  enterpriseId,
  initialValues,
  loading = false,
  onCancel,
  onSubmit,
}: ContactFormModalProps) {
  const [form] = Form.useForm<EnterpriseContactFormPayload>();

  useEffect(() => {
    if (!open) {
      return;
    }

    form.setFieldsValue(
      initialValues
        ? {
            enterpriseId,
            name: initialValues.name,
            position: initialValues.position,
            department: initialValues.department,
            phone: initialValues.phone,
            email: initialValues.email,
            wechat: initialValues.wechat,
            communicationPreference: initialValues.communicationPreference,
            isPrimary: initialValues.isPrimary,
            contactFrequency: initialValues.contactFrequency,
            remark: initialValues.remark,
          }
        : {
            enterpriseId,
            isPrimary: false,
            contactFrequency: 0,
          },
    );
  }, [enterpriseId, form, initialValues, open]);

  const submit = async () => {
    const values = await form.validateFields();
    if (initialValues) {
      const { enterpriseId: _enterpriseId, ...rest } = values;
      await onSubmit(rest);
      return;
    }
    await onSubmit({
      ...values,
      enterpriseId,
    });
  };

  return (
    <Modal
      destroyOnHidden
      open={open}
      title={initialValues ? "编辑联系人" : "新增联系人"}
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={submit}
    >
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <Form.Item
          label="姓名"
          name="name"
          rules={[{ required: true, message: "请输入联系人姓名" }]}
        >
          <Input placeholder="请输入联系人姓名" />
        </Form.Item>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item label="职位" name="position">
            <Input placeholder="请输入职位" />
          </Form.Item>
          <Form.Item label="部门" name="department">
            <Input placeholder="请输入部门" />
          </Form.Item>
          <Form.Item label="电话" name="phone">
            <Input placeholder="请输入电话" />
          </Form.Item>
          <Form.Item label="邮箱" name="email">
            <Input placeholder="请输入邮箱" />
          </Form.Item>
          <Form.Item label="微信" name="wechat">
            <Input placeholder="请输入微信" />
          </Form.Item>
          <Form.Item label="沟通偏好" name="communicationPreference">
            <Input placeholder="例如 电话/微信/到访" />
          </Form.Item>
          <Form.Item label="联系频次" name="contactFrequency">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item
            label="主要联系人"
            name="isPrimary"
            valuePropName="checked"
          >
            <Switch checkedChildren="是" unCheckedChildren="否" />
          </Form.Item>
        </div>
        <Form.Item label="备注" name="remark">
          <Input.TextArea rows={3} placeholder="请输入备注" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

export default ContactFormModal;
