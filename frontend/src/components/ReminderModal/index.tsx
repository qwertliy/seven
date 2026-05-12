import dayjs, { type Dayjs } from "dayjs";
import { Checkbox, DatePicker, Form, Input, Modal, message } from "antd";
import Select from "@/components/Select";
import { createReminderTask } from "@/api/reminders";
import { submitOnEnter } from "@/utils/form";

export type ReminderReceiverOption = { id: number; name: string };

type ReminderFormValues = {
  reminderTime?: Dayjs;
  content?: string;
  receiverId?: number;
  scheduleTypes?: string[];
};

type ReminderModalProps = {
  open: boolean;
  bizType: string;
  bizId?: number;
  bizTitle?: string;
  title?: string;
  defaultContent?: string;
  defaultReminderTime?: string;
  defaultReceiverId?: number;
  receiverOptions?: ReminderReceiverOption[];
  onCancel: () => void;
  onSuccess?: () => void | Promise<void>;
};

const scheduleOptions = [
  { label: "提前一天", value: "BEFORE_1_DAY" },
  { label: "提前一小时", value: "BEFORE_1_HOUR" },
  { label: "到时间", value: "ON_TIME" },
];

/**
 * Render the generic reminder creation modal shared by business modules.
 */
function ReminderModal({
  open,
  bizType,
  bizId,
  bizTitle,
  title = "设置提醒",
  defaultContent,
  defaultReminderTime,
  defaultReceiverId,
  receiverOptions = [],
  onCancel,
  onSuccess,
}: ReminderModalProps) {
  const [form] = Form.useForm<ReminderFormValues>();
  const [messageApi, contextHolder] = message.useMessage();

  const resetWithDefaults = () => {
    form.setFieldsValue({
      reminderTime: defaultReminderTime
        ? dayjs(defaultReminderTime)
        : undefined,
      content:
        defaultContent || (bizTitle ? `请按计划跟进：${bizTitle}` : undefined),
      receiverId: defaultReceiverId,
      scheduleTypes: ["BEFORE_1_HOUR", "ON_TIME"],
    });
  };

  const submit = async () => {
    if (!bizId) return;
    const values = await form.validateFields();
    await createReminderTask({
      bizType,
      bizId,
      bizTitle,
      title,
      content: values.content!,
      reminderTime: values.reminderTime!.format("YYYY-MM-DD HH:mm:ss"),
      receiverId: values.receiverId,
      scheduleTypes: values.scheduleTypes?.length
        ? values.scheduleTypes
        : ["ON_TIME"],
      sourceModule: "crm_c",
    });
    messageApi.success("提醒已创建");
    onCancel();
    await onSuccess?.();
  };

  return (
    <Modal
      destroyOnHidden
      open={open}
      title={title}
      onCancel={onCancel}
      onOk={submit}
      afterOpenChange={(visible) => {
        if (visible) {
          resetWithDefaults();
        } else {
          form.resetFields();
        }
      }}
    >
      {contextHolder}
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <Form.Item
          label="提醒时间"
          name="reminderTime"
          rules={[{ required: true, message: "请选择提醒时间" }]}
        >
          <DatePicker
            className="w-full"
            showTime
            format="YYYY-MM-DD HH:mm"
            placeholder="请选择提醒时间"
          />
        </Form.Item>
        <Form.Item
          label="提醒内容"
          name="content"
          rules={[
            { required: true, message: "请输入提醒内容" },
            { max: 1000, message: "提醒内容不能超过 1000 个字符" },
          ]}
        >
          <Input.TextArea rows={4} placeholder="请输入提醒内容" />
        </Form.Item>
        {receiverOptions.length ? (
          <Form.Item
            label="提醒对象"
            name="receiverId"
            rules={[{ required: true, message: "请选择提醒对象" }]}
          >
            <Select
              options={receiverOptions.map((item) => ({
                label: item.name,
                value: item.id,
              }))}
              placeholder="请选择提醒对象"
            />
          </Form.Item>
        ) : null}
        <Form.Item
          label="通知时间"
          name="scheduleTypes"
          rules={[{ required: true, message: "请选择通知时间" }]}
        >
          <Checkbox.Group options={scheduleOptions} />
        </Form.Item>
      </Form>
    </Modal>
  );
}

export default ReminderModal;
