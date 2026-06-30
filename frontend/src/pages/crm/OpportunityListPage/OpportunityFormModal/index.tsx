import { useEffect } from "react";
import { Form, Input, InputNumber, Modal, Switch } from "antd";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";
import type {
  OpportunityFormPayload,
  OpportunityItem,
  OptionItem,
} from "@/api/crm";

type OpportunityFormModalProps = {
  open: boolean;
  initialValues?: OpportunityItem | null;
  initialPayload?: Partial<OpportunityFormPayload>;
  enterprises: OptionItem[];
  users: OptionItem[];
  loading?: boolean;
  onCancel: () => void;
  onSubmit: (payload: OpportunityFormPayload) => Promise<void>;
};

function OpportunityFormModal({
  open,
  initialValues,
  initialPayload,
  enterprises,
  users,
  loading = false,
  onCancel,
  onSubmit,
}: OpportunityFormModalProps) {
  const [form] = Form.useForm<OpportunityFormPayload>();

  useEffect(() => {
    if (!open) {
      return;
    }

      form.setFieldsValue(
        initialValues
          ? {
            opportunityName: initialValues.opportunityName,
            enterpriseId: initialValues.enterpriseId,
            ownerId: initialValues.ownerId,
            source: initialValues.source,
            opportunityType: initialValues.opportunityType,
            certificateType: initialValues.certificateType,
            estimatedAmount: initialValues.estimatedAmount,
            quoteAmount: initialValues.quoteAmount,
            estimatedPeople: initialValues.estimatedPeople,
            probability: initialValues.probability,
            expectedCloseDate: initialValues.expectedCloseDate,
            needBidding: initialValues.needBidding,
            biddingStatus: initialValues.biddingStatus,
            remark: initialValues.remark,
          }
        : { needBidding: false, ...initialPayload }
    );
  }, [form, initialPayload, initialValues, open]);

  const submit = async () => {
    const values = await form.validateFields();
    await onSubmit(values);
  };

  return (
    <Modal
      destroyOnHidden
      open={open}
      title={initialValues ? "编辑商机" : "新增商机"}
      width={760}
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={submit}
    >
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item
            label="商机名称"
            name="opportunityName"
            rules={[{ required: true, message: "请输入商机名称" }]}
          >
            <Input placeholder="请输入商机名称" />
          </Form.Item>
          <Form.Item
            label="所属企业"
            name="enterpriseId"
            rules={[{ required: true, message: "请选择企业" }]}
          >
            <Select
              options={enterprises.map((item) => ({
                label: item.name,
                value: item.id,
              }))}
              placeholder="请选择企业"
            />
          </Form.Item>
          <Form.Item
            label="负责人"
            name="ownerId"
            rules={[{ required: true, message: "请选择负责人" }]}
          >
            <Select
              options={users.map((item) => ({
                label: item.name,
                value: item.id,
              }))}
              placeholder="请选择负责人"
            />
          </Form.Item>
          <Form.Item label="商机来源" name="source">
            <Input placeholder="例如 老客户转介绍" />
          </Form.Item>
          <Form.Item label="商机类型" name="opportunityType">
            <Input placeholder="例如 年度合作 / 企业培训" />
          </Form.Item>
          <Form.Item label="证书/服务方向" name="certificateType">
            <Input placeholder="例如 消操 / 注安 / 综合培训" />
          </Form.Item>
          <Form.Item label="预计金额" name="estimatedAmount">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="当前报价" name="quoteAmount">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="预计人数" name="estimatedPeople">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="成交概率" name="probability">
            <InputNumber className="w-full" min={0} max={100} />
          </Form.Item>
          <Form.Item label="预计成交日期" name="expectedCloseDate">
            <Input placeholder="例如 2026-05-20" />
          </Form.Item>
          <Form.Item label="招投标状态" name="biddingStatus">
            <Input placeholder="如不需要可留空" />
          </Form.Item>
          <Form.Item
            label="需要招投标"
            name="needBidding"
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

export default OpportunityFormModal;
