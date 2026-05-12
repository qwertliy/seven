import { useEffect } from "react";
import { DatePicker, Form, Input, Modal } from "antd";
import type { Dayjs } from "dayjs";
import type { FollowRecordPayload } from "../../../api/crm";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";

type FollowRecordModalProps = {
  open: boolean;
  loading?: boolean;
  onCancel: () => void;
  onSubmit: (payload: FollowRecordPayload) => Promise<void>;
};

type FollowRecordFormValues = Omit<FollowRecordPayload, "nextFollowTime"> & {
  nextFollowTime?: Dayjs;
};

const followWayOptions = [
  { label: "电话跟进", value: "phone" },
  { label: "微信跟进", value: "wechat" },
  { label: "到访跟进", value: "visit" },
  { label: "线上沟通", value: "online" },
  { label: "其他", value: "other" },
];

function FollowRecordModal({
  open,
  loading = false,
  onCancel,
  onSubmit,
}: FollowRecordModalProps) {
  const [form] = Form.useForm<FollowRecordFormValues>();
  const submit = async () => {
    const values = await form.validateFields();
    await onSubmit({
      ...values,
      nextFollowTime: values.nextFollowTime
        ? values.nextFollowTime.format("YYYY-MM-DD HH:mm:ss")
        : undefined,
    });
  };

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
      onOk={submit}
    >
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <Form.Item
          label="跟进方式"
          name="followWay"
          rules={[{ required: true, message: "请选择跟进方式" }]}
        >
          <Select
            options={followWayOptions}
            placeholder="请选择跟进方式"
            searchMode="off"
          />
        </Form.Item>
        <Form.Item
          label="跟进内容"
          name="content"
          rules={[
            { required: true, message: "请输入跟进内容" },
            { min: 2, message: "跟进内容至少 2 个字符" },
            { max: 2000, message: "跟进内容不能超过 2000 个字符" },
          ]}
        >
          <Input.TextArea rows={4} placeholder="请输入本次跟进内容" />
        </Form.Item>
        <Form.Item
          label="下一步动作"
          name="nextAction"
          rules={[{ max: 1000, message: "下一步动作不能超过 1000 个字符" }]}
        >
          <Input.TextArea rows={3} placeholder="请输入下一步动作" />
        </Form.Item>
        <Form.Item label="下次跟进时间" name="nextFollowTime">
          <DatePicker
            className="w-full"
            showTime
            format="YYYY-MM-DD HH:mm"
            placeholder="请选择下次跟进时间"
          />
        </Form.Item>
      </Form>
    </Modal>
  );
}

export default FollowRecordModal;
