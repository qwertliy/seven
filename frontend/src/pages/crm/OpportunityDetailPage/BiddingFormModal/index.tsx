import { useEffect } from "react";
import { Form, Input, InputNumber, Modal } from "antd";
import Select from "@/components/Select";
import type {
  OpportunityBiddingFormPayload,
  OpportunityBiddingItem,
} from "@/api/crm";

type BiddingFormModalProps = {
  open: boolean;
  initialValues?: OpportunityBiddingItem | null;
  loading?: boolean;
  onCancel: () => void;
  onSubmit: (payload: OpportunityBiddingFormPayload) => Promise<void>;
};

function BiddingFormModal({
  open,
  initialValues,
  loading = false,
  onCancel,
  onSubmit,
}: BiddingFormModalProps) {
  const [form] = Form.useForm<OpportunityBiddingFormPayload>();

  useEffect(() => {
    if (!open) {
      return;
    }
    form.setFieldsValue(
      initialValues
        ? {
            biddingName: initialValues.biddingName,
            tenderNo: initialValues.tenderNo,
            tenderCompany: initialValues.tenderCompany,
            biddingType: initialValues.biddingType,
            budgetAmount: initialValues.budgetAmount,
            bidDeadline: initialValues.bidDeadline,
            bidAmount: initialValues.bidAmount,
            status: initialValues.status,
            result: initialValues.result,
            remark: initialValues.remark,
          }
        : {
            status: "PENDING",
          },
    );
  }, [form, initialValues, open]);

  return (
    <Modal
      destroyOnHidden
      open={open}
      title={initialValues ? "编辑招投标" : "新增招投标"}
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={async () => {
        const values = await form.validateFields();
        await onSubmit(values);
      }}
    >
      <Form form={form} layout="vertical">
        <Form.Item
          label="招投标名称"
          name="biddingName"
          rules={[{ required: true, message: "请输入招投标名称" }]}
        >
          <Input placeholder="请输入招投标名称" />
        </Form.Item>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item label="招标编号" name="tenderNo">
            <Input placeholder="请输入招标编号" />
          </Form.Item>
          <Form.Item label="招标单位" name="tenderCompany">
            <Input placeholder="请输入招标单位" />
          </Form.Item>
          <Form.Item label="项目类型" name="biddingType">
            <Select
              searchMode="off"
              allowClear
              options={[
                { label: "公开招标", value: "公开招标" },
                { label: "邀请招标", value: "邀请招标" },
                { label: "竞争性谈判", value: "竞争性谈判" },
              ]}
              placeholder="请选择项目类型"
            />
          </Form.Item>
          <Form.Item label="截止时间" name="bidDeadline">
            <Input placeholder="例如 2026-05-10 17:00" />
          </Form.Item>
          <Form.Item label="预算金额" name="budgetAmount">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="投标金额" name="bidAmount">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="状态" name="status">
            <Select
              searchMode="off"
              options={[
                { label: "准备中", value: "PENDING" },
                { label: "已投标", value: "SUBMITTED" },
                { label: "已中标", value: "WON" },
                { label: "未中标", value: "LOST" },
                { label: "已放弃", value: "ABANDONED" },
              ]}
            />
          </Form.Item>
          <Form.Item label="结果" name="result">
            <Input placeholder="例如 中标 / 未中标" />
          </Form.Item>
        </div>
        <Form.Item label="备注" name="remark">
          <Input.TextArea rows={3} placeholder="请输入备注" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

export default BiddingFormModal;
