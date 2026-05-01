import { useEffect } from "react";
import { Form, Input, InputNumber, Modal } from "antd";
import type {
  BiddingLibraryFormPayload,
  BiddingLibraryItem,
  OptionItem,
} from "@/api/crm";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";

type BiddingLibraryFormModalProps = {
  open: boolean;
  initialValues?: BiddingLibraryItem | null;
  enterprises: OptionItem[];
  users: OptionItem[];
  loading?: boolean;
  onCancel: () => void;
  onSubmit: (payload: BiddingLibraryFormPayload) => Promise<void>;
};

function BiddingLibraryFormModal({
  open,
  initialValues,
  enterprises,
  users,
  loading = false,
  onCancel,
  onSubmit,
}: BiddingLibraryFormModalProps) {
  const [form] = Form.useForm<BiddingLibraryFormPayload>();

  useEffect(() => {
    if (!open) {
      return;
    }
    form.setFieldsValue(
      initialValues
        ? {
            enterpriseId: initialValues.enterpriseId,
            projectType: initialValues.projectType,
            biddingCycle: initialValues.biddingCycle,
            historicalBiddingMonths: initialValues.historicalBiddingMonths,
            lastBiddingDate: initialValues.lastBiddingDate,
            lastWinner: initialValues.lastWinner,
            estimatedAmountRange: initialValues.estimatedAmountRange,
            reminderDaysAdvance: initialValues.reminderDaysAdvance,
            reminderRecipients: initialValues.reminderRecipients,
            relatedBids: initialValues.relatedBids,
            remark: initialValues.remark,
          }
        : {
            historicalBiddingMonths: [],
            reminderDaysAdvance: 30,
            reminderRecipients: [],
            relatedBids: [],
          }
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
      title={initialValues ? "编辑招标库" : "手动新增"}
      width={760}
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={submit}
    >
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item
            label="甲方名称"
            name="enterpriseId"
            rules={[{ required: true, message: "请选择甲方企业" }]}
          >
            <Select
              options={enterprises.map((item) => ({
                label: item.name,
                value: item.id,
              }))}
              placeholder="请选择甲方企业"
            />
          </Form.Item>
          <Form.Item
            label="招标项目类型"
            name="projectType"
            rules={[{ required: true, message: "请输入项目类型" }]}
          >
            <Select
              searchMode="off"
              options={[
                { label: "消防培训", value: "消防培训" },
                { label: "维保", value: "维保" },
                { label: "安全培训", value: "安全培训" },
                { label: "综合", value: "综合" },
              ]}
              placeholder="请选择项目类型"
            />
          </Form.Item>
          <Form.Item label="招标周期" name="biddingCycle">
            <Select
              searchMode="off"
              options={[
                { label: "每年", value: "yearly" },
                { label: "每半年", value: "biyearly" },
                { label: "每两年", value: "every_two_years" },
                { label: "不定期", value: "irregular" },
              ]}
              placeholder="请选择招标周期"
            />
          </Form.Item>
          <Form.Item label="历史招标月份" name="historicalBiddingMonths">
            <Select
              mode="multiple"
              options={Array.from({ length: 12 }, (_, index) => ({
                label: `${index + 1}月`,
                value: index + 1,
              }))}
              placeholder="请选择月份"
            />
          </Form.Item>
          <Form.Item label="上次招标时间" name="lastBiddingDate">
            <Input placeholder="例如 2025-04-15" />
          </Form.Item>
          <Form.Item label="上次中标方" name="lastWinner">
            <Input placeholder="请输入上次中标方" />
          </Form.Item>
          <Form.Item label="预估金额范围" name="estimatedAmountRange">
            <Input placeholder="例如 40-50万" />
          </Form.Item>
          <Form.Item label="提前提醒天数" name="reminderDaysAdvance">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="提醒接收人" name="reminderRecipients">
            <Select
              mode="multiple"
              options={users.map((item) => ({
                label: item.name,
                value: item.id,
              }))}
              placeholder="请选择提醒人"
            />
          </Form.Item>
        </div>
        <Form.Item label="备注" name="remark">
          <Input.TextArea rows={3} placeholder="请输入备注" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

export default BiddingLibraryFormModal;
