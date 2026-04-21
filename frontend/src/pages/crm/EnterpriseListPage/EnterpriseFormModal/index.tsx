import { useEffect } from "react";
import { Form, Input, InputNumber, Modal } from "antd";
import Select from "@/components/Select";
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
            annualRevenue: initialValues.annualRevenue,
            province: initialValues.province,
            city: initialValues.city,
            address: initialValues.address,
            website: initialValues.website,
            customerLevel: initialValues.customerLevel,
            lifecycleStage: initialValues.lifecycleStage,
            contactName: initialValues.contactName,
            contactPhone: initialValues.contactPhone,
            ownerId: initialValues.ownerId,
            customerValueScore: initialValues.customerValueScore,
            potentialValueScore: initialValues.potentialValueScore,
            activeContracts: initialValues.activeContracts,
            totalContractValue: initialValues.totalContractValue,
            activeProjects: initialValues.activeProjects,
            totalTrainees: initialValues.totalTrainees,
            status: initialValues.status,
            remark: initialValues.remark,
          }
        : {
            activeContracts: 0,
            totalContractValue: 0,
            activeProjects: 0,
            totalTrainees: 0,
            status: "ACTIVE",
          },
    );
  }, [form, initialValues, open]);

  return (
    <Modal
      destroyOnHidden
      open={open}
      title={initialValues ? "编辑企业" : "新增企业"}
      confirmLoading={loading}
      width={860}
      onCancel={onCancel}
      onOk={async () => {
        const values = await form.validateFields();
        await onSubmit(values);
      }}
    >
      <Form form={form} layout="vertical">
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
          <Form.Item label="生命周期阶段" name="lifecycleStage">
            <Input placeholder="例如 意向/合作/沉默" />
          </Form.Item>
          <Form.Item label="官网" name="website">
            <Input placeholder="请输入官网地址" />
          </Form.Item>
          <Form.Item label="价值评分" name="customerValueScore">
            <InputNumber className="w-full" min={0} max={100} />
          </Form.Item>
          <Form.Item label="潜力评分" name="potentialValueScore">
            <InputNumber className="w-full" min={0} max={100} />
          </Form.Item>
          <Form.Item label="有效合同数" name="activeContracts">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="合同总金额" name="totalContractValue">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="执行中项目数" name="activeProjects">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="累计培训人数" name="totalTrainees">
            <InputNumber className="w-full" min={0} />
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
          <Form.Item label="年营业额" name="annualRevenue">
            <InputNumber className="w-full" min={0} />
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
