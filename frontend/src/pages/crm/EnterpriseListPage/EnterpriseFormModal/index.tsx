import { useEffect } from "react";
import { Form, Input, Modal } from "antd";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";
import type {
  EnterpriseFormPayload,
  EnterpriseItem,
  OptionItem,
} from "@/api/crm";

type EnterpriseFormModalProps = {
  open: boolean;
  initialValues?: EnterpriseItem | null;
  users: OptionItem[];
  loading?: boolean;
  onCancel: () => void;
  onSubmit: (payload: EnterpriseFormPayload) => Promise<void>;
};

function EnterpriseFormModal({
  open,
  initialValues,
  users,
  loading = false,
  onCancel,
  onSubmit,
}: EnterpriseFormModalProps) {
  const [form] = Form.useForm<EnterpriseFormPayload>();

  useEffect(() => {
    if (!open) {
      return;
    }

    form.setFieldsValue(
      initialValues
        ? {
            enterpriseName: initialValues.enterpriseName,
            unifiedSocialCreditCode: initialValues.unifiedSocialCreditCode,
            industry: initialValues.industry,
            companySize: initialValues.companySize,
            province: initialValues.province,
            city: initialValues.city,
            address: initialValues.address,
            customerLevel: initialValues.customerLevel,
            contactName: initialValues.contactName,
            contactPhone: initialValues.contactPhone,
            ownerId: initialValues.ownerId,
            status: initialValues.status,
            remark: initialValues.remark,
          }
        : {
            status: "ACTIVE",
          },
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
      title={initialValues ? "编辑企业" : "新增企业"}
      confirmLoading={loading}
      width={860}
      onCancel={onCancel}
      onOk={submit}
    >
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item
            label="企业名称"
            name="enterpriseName"
            rules={[{ required: true, message: "请输入企业名称" }]}
          >
            <Input placeholder="请输入企业名称" />
          </Form.Item>
          <Form.Item label="统一社会信用代码" name="unifiedSocialCreditCode">
            <Input placeholder="请输入统一社会信用代码" />
          </Form.Item>
          <Form.Item label="行业" name="industry">
            <Input placeholder="例如 物业/建筑/消防工程" />
          </Form.Item>
          <Form.Item label="企业规模" name="companySize">
            <Input placeholder="例如 100-300人" />
          </Form.Item>
          <Form.Item label="省份" name="province">
            <Input placeholder="请输入省份" />
          </Form.Item>
          <Form.Item label="城市" name="city">
            <Input placeholder="请输入城市" />
          </Form.Item>
          <Form.Item label="企业联系人" name="contactName">
            <Input placeholder="请输入联系人姓名" />
          </Form.Item>
          <Form.Item label="联系电话" name="contactPhone">
            <Input placeholder="请输入联系电话" />
          </Form.Item>
          <Form.Item label="负责人" name="ownerId">
            <Select
              allowClear
              options={users.map((item) => ({ label: item.name, value: item.id }))}
              placeholder="请选择负责人"
            />
          </Form.Item>
          <Form.Item label="客户等级" name="customerLevel">
            <Select
              searchMode="off"
              allowClear
              options={["A", "B", "C", "D", "VIP"].map((item) => ({
                label: item,
                value: item,
              }))}
              placeholder="请选择客户等级"
            />
          </Form.Item>
          <Form.Item label="状态" name="status">
            <Select
              searchMode="off"
              options={[
                { label: "合作中", value: "ACTIVE" },
                { label: "已停用", value: "INACTIVE" },
              ]}
            />
          </Form.Item>
        </div>
        <Form.Item label="详细地址" name="address">
          <Input.TextArea rows={2} placeholder="请输入详细地址" />
        </Form.Item>
        <Form.Item label="备注" name="remark">
          <Input.TextArea rows={3} placeholder="请输入备注" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

export default EnterpriseFormModal;
