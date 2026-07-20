import { useEffect } from "react";
import { DatePicker, Form, Input, Modal } from "antd";
import dayjs, { type Dayjs } from "dayjs";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";
import type {
  OpportunityContactItem,
  OpportunityIntelligenceRecordItem,
} from "@/api/crm";

type OpportunityIntelligenceModalProps = {
  open: boolean;
  contacts: OpportunityContactItem[];
  initialValues?: OpportunityIntelligenceRecordItem | null;
  loading?: boolean;
  onCancel: () => void;
  onSubmit: (payload: {
    opportunityContactId: number;
    intelligenceTime?: string;
    intelligenceNote: string;
  }) => Promise<void>;
};

function OpportunityIntelligenceModal({
  open,
  contacts,
  initialValues,
  loading = false,
  onCancel,
  onSubmit,
}: OpportunityIntelligenceModalProps) {
  const [form] = Form.useForm<{
    opportunityContactId: number;
    intelligenceTime?: Dayjs;
    intelligenceNote: string;
  }>();

  useEffect(() => {
    if (!open) {
      return;
    }
    form.setFieldsValue(
      initialValues
        ? {
            opportunityContactId: initialValues.opportunityContactId,
            intelligenceTime: initialValues.intelligenceTime ? dayjs(initialValues.intelligenceTime) : undefined,
            intelligenceNote: initialValues.intelligenceNote,
          }
        : {
            intelligenceNote: "",
          }
    );
  }, [form, initialValues, open]);

  const submit = async () => {
    const values = await form.validateFields();
    await onSubmit({
      ...values,
      intelligenceTime: values.intelligenceTime
        ? values.intelligenceTime.toISOString()
        : undefined,
    });
  };

  return (
    <Modal
      destroyOnHidden
      open={open}
      title={initialValues ? "编辑商机情报记录" : "新增商机情报记录"}
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={submit}
    >
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <Form.Item
          label="关键人"
          name="opportunityContactId"
          rules={[{ required: true, message: "请选择关键人" }]}
        >
          <Select
            options={contacts.map((item) => ({
              label: `${item.contactName} / ${item.position || "未设置职位"}${
                item.isKeyPerson ? " / 关键人" : ""
              }${item.isInsideSource ? " / 内线" : ""}`,
              value: item.id,
            }))}
            placeholder="请选择关键人"
          />
        </Form.Item>
        <Form.Item label="情报时间" name="intelligenceTime">
          <DatePicker
            showTime
            className="w-full"
            placeholder="请选择情报时间"
            format="YYYY-MM-DD HH:mm:ss"
          />
        </Form.Item>
        <Form.Item
          label="情报内容"
          name="intelligenceNote"
          rules={[{ required: true, message: "请输入商机情报" }]}
        >
          <Input.TextArea rows={4} placeholder="请输入商机情报" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

export default OpportunityIntelligenceModal;
