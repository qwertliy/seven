import { useEffect } from "react";
import { Form, Input, Modal } from "antd";
import type { FollowRecordPayload } from "../../../api/crm";

type FollowRecordModalProps = {
  open: boolean;
  loading?: boolean;
  onCancel: () => void;
  onSubmit: (payload: FollowRecordPayload) => Promise<void>;
};

function FollowRecordModal({
  open,
  loading = false,
  onCancel,
  onSubmit,
}: FollowRecordModalProps) {
  const [form] = Form.useForm<FollowRecordPayload>();

  useEffect(() => {
    if (!open) {
      return;
    }
    form.setFieldsValue({});
  }, [form, open]);

  return (
    <Modal
      destroyOnHidden
      open={open}
      title="新增跟进"
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={async () => {
        const values = await form.validateFields();
        await onSubmit(values);
      }}
    >
      <Form form={form} layout="vertical">
        <Form.Item label="跟进方式" name="followWay">
          <Input placeholder="例如 电话 / 到访 / 微信" />
        </Form.Item>
        <Form.Item
          label="跟进内容"
          name="content"
          rules={[{ required: true, message: "请输入跟进内容" }]}
        >
          <Input.TextArea rows={4} placeholder="请输入本次跟进内容" />
        </Form.Item>
        <Form.Item label="下一步动作" name="nextAction">
          <Input.TextArea rows={3} placeholder="请输入下一步动作" />
        </Form.Item>
        <Form.Item label="下次跟进时间" name="nextFollowTime">
          <Input placeholder="例如 2026-04-25 14:00" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

export default FollowRecordModal;
