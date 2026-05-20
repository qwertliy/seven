import { useEffect } from "react";
import { Form, Input, InputNumber, Modal, Switch } from "antd";
import type {
  ContractFormPayload,
  ContractItem,
  OptionItem,
  ProjectItem,
} from "@/api/crm";
import FileUploader from "@/components/FileUploader";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";

type ContractFormModalProps = {
  open: boolean;
  initialValues?: ContractItem | null;
  initialPayload?: Partial<ContractFormPayload>;
  enterprises: OptionItem[];
  projects: ProjectItem[];
  users: OptionItem[];
  loading?: boolean;
  onCancel: () => void;
  onSubmit: (payload: ContractFormPayload) => Promise<void>;
};

function ContractFormModal({
  open,
  initialValues,
  initialPayload,
  enterprises,
  projects,
  users,
  loading = false,
  onCancel,
  onSubmit,
}: ContractFormModalProps) {
  const [form] = Form.useForm<ContractFormPayload>();

  useEffect(() => {
    if (!open) {
      return;
    }
    form.setFieldsValue(
      initialValues
        ? {
            contractNo: initialValues.contractNo,
            contractName: initialValues.contractName || "",
            contractType: initialValues.contractType || "",
            enterpriseId: initialValues.enterpriseId,
            opportunityId: initialValues.opportunityId,
            opportunityName: initialValues.opportunityName,
            projectId: initialValues.projectId,
            amount: initialValues.amount,
            paidAmount: initialValues.paidAmount,
            currency: initialValues.currency || "CNY",
            status: initialValues.status,
            signDate: initialValues.signDate,
            startDate: initialValues.startDate,
            endDate: initialValues.endDate,
            autoRenew: initialValues.autoRenew,
            ownerId: initialValues.ownerId,
            attachments: initialValues.attachments,
            remark: initialValues.remark,
          }
        : {
            currency: "CNY",
            status: "DRAFT",
            autoRenew: false,
            attachments: [],
            ...initialPayload,
          }
    );
  }, [form, initialPayload, initialValues, open]);

  const submit = async () => {
    const values = await form.validateFields();
    await onSubmit({ ...values, attachments: values.attachments || [] });
  };

  return (
    <Modal
      destroyOnHidden
      open={open}
      title={initialValues ? "编辑合同" : "新增合同"}
      width={820}
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={submit}
    >
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item
            label="合同编号"
            name="contractNo"
            rules={[{ required: true, message: "请输入合同编号" }]}
          >
            <Input placeholder="请输入合同编号" />
          </Form.Item>
          <Form.Item
            label="合同名称"
            name="contractName"
            rules={[{ required: true, message: "请输入合同名称" }]}
          >
            <Input placeholder="请输入合同名称" />
          </Form.Item>
          <Form.Item
            label="合同类型"
            name="contractType"
            rules={[{ required: true, message: "请选择合同类型" }]}
          >
            <Select
              searchMode="off"
              options={[
                { label: "培训合同", value: "培训合同" },
                { label: "服务合同", value: "服务合同" },
                { label: "企业合同", value: "企业合同" },
                { label: "补充协议", value: "补充协议" },
              ]}
              placeholder="请选择合同类型"
            />
          </Form.Item>
          <Form.Item label="关联企业" name="enterpriseId">
            <Select
              allowClear
              options={enterprises.map((item) => ({
                label: item.name,
                value: item.id,
              }))}
              placeholder="请选择企业"
            />
          </Form.Item>
          <Form.Item name="opportunityId" hidden>
            <Input />
          </Form.Item>
          <Form.Item label="关联商机" name="opportunityName">
            <Input disabled placeholder="由商机入口自动带入" />
          </Form.Item>
          <Form.Item label="关联项目" name="projectId">
            <Select
              allowClear
              options={projects.map((item) => ({
                label: item.projectName,
                value: item.id,
              }))}
              placeholder="请选择项目"
            />
          </Form.Item>
          <Form.Item label="负责人" name="ownerId">
            <Select
              allowClear
              options={users.map((item) => ({
                label: item.name,
                value: item.id,
              }))}
              placeholder="请选择负责人"
            />
          </Form.Item>
          <Form.Item label="合同金额" name="amount">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="已付金额" name="paidAmount">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="合同状态" name="status">
            <Select
              searchMode="off"
              options={[
                { label: "草稿", value: "DRAFT" },
                { label: "生效中", value: "ACTIVE" },
                { label: "已完成", value: "COMPLETED" },
                { label: "已归档", value: "ARCHIVED" },
                { label: "已终止", value: "TERMINATED" },
                { label: "已作废", value: "VOID" },
              ]}
            />
          </Form.Item>
          <Form.Item label="签署时间" name="signDate">
            <Input placeholder="例如 2026-04-21 15:00" />
          </Form.Item>
          <Form.Item label="生效开始" name="startDate">
            <Input placeholder="例如 2026-04-21" />
          </Form.Item>
          <Form.Item label="有效截止" name="endDate">
            <Input placeholder="例如 2027-04-20" />
          </Form.Item>
          <Form.Item label="币种" name="currency">
            <Input placeholder="默认 CNY" />
          </Form.Item>
          <Form.Item label="自动续签" name="autoRenew" valuePropName="checked">
            <Switch checkedChildren="是" unCheckedChildren="否" />
          </Form.Item>
        </div>
        <Form.Item
          label="合同文件"
          name="attachments"
          rules={[{ required: true, message: "请上传纸质合同文件" }]}
        >
          <FileUploader
            bizType="crm/contract"
            accept=".pdf,.doc,.docx,.jpg,.jpeg,.png"
            maxCount={20}
          />
        </Form.Item>
        <Form.Item label="备注" name="remark">
          <Input.TextArea rows={3} placeholder="请输入备注" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

export default ContractFormModal;
