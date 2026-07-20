import { useState } from "react";
import { Form, Input, InputNumber, Modal } from "antd";
import Select from "@/components/Select";

export type CreateMockExamFormValues = {
  name: string;
  mode: "TEACHER_PAD" | "STUDENT_PAPER";
  className: string;
  teacher?: string;
  durationMinutes: number;
};

type CreateMockExamModalProps = {
  open: boolean;
  classOptions: Array<{ label: string; value: string }>;
  onCancel: () => void;
  onSubmit: (values: CreateMockExamFormValues) => Promise<void> | void;
};

const createModeOptions = [
  { label: "老师/PAD 智能模考", value: "TEACHER_PAD" },
  { label: "学员端普通理论模考", value: "STUDENT_PAPER" },
];

/** Render and validate the new mock-exam draft form. */
function CreateMockExamModal({ open, classOptions, onCancel, onSubmit }: CreateMockExamModalProps) {
  const [form] = Form.useForm<CreateMockExamFormValues>();
  const [submitting, setSubmitting] = useState(false);

  const handleCancel = () => {
    form.resetFields();
    onCancel();
  };

  const handleOk = async () => {
    const values = await form.validateFields();
    setSubmitting(true);
    try {
      await onSubmit(values);
      form.resetFields();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      open={open}
      title="新建模考"
      okText="创建草稿"
      cancelText="取消"
      confirmLoading={submitting}
      onCancel={handleCancel}
      onOk={() => void handleOk()}
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{ mode: "TEACHER_PAD", className: classOptions[0]?.value, durationMinutes: 45 }}
      >
        <Form.Item
          name="name"
          label="模考名称"
          rules={[{ required: true, message: "请输入模考名称" }, { max: 80, message: "模考名称不能超过 80 个字符" }]}
        >
          <Input placeholder="请输入模考名称" maxLength={80} showCount />
        </Form.Item>
        <Form.Item name="mode" label="模考类型" rules={[{ required: true, message: "请选择模考类型" }]}>
          <Select options={createModeOptions} searchMode="off" />
        </Form.Item>
        <Form.Item name="className" label="考试范围" rules={[{ required: true, message: "请选择考试范围" }]}>
          <Select options={classOptions} searchMode="local" />
        </Form.Item>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item name="teacher" label="负责老师" rules={[{ max: 30, message: "负责老师不能超过 30 个字符" }]}>
            <Input placeholder="请输入负责老师" maxLength={30} />
          </Form.Item>
          <Form.Item
            name="durationMinutes"
            label="考试时长（分钟）"
            rules={[{ required: true, message: "请输入考试时长" }, { type: "number", min: 1, max: 480, message: "考试时长需在 1-480 分钟之间" }]}
          >
            <InputNumber className="w-full" min={1} max={480} precision={0} />
          </Form.Item>
        </div>
      </Form>
    </Modal>
  );
}

export default CreateMockExamModal;
