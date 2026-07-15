import { DatePicker, Form, Input, InputNumber, Modal, Select, Switch } from "antd";
import dayjs, { type Dayjs } from "dayjs";
import { activityTypeOptions, type ActivityFormValues, type ActivityItem } from "../../constants";

type ActivityFormModalProps = {
  open: boolean;
  mode: "create" | "edit";
  record?: ActivityItem | null;
  onCancel: () => void;
  onSubmit: (values: ActivityFormValues) => void;
};

type InternalFormValues = Omit<ActivityFormValues, "activityTime"> & {
  activityTime: [Dayjs, Dayjs];
};

/** Render the create/edit modal for activity base information. */
function ActivityFormModal({ open, mode, record, onCancel, onSubmit }: ActivityFormModalProps) {
  const [form] = Form.useForm<InternalFormValues>();

  return (
    <Modal
      title={mode === "create" ? "新增活动" : "编辑活动"}
      open={open}
      width={720}
      destroyOnHidden
      onCancel={onCancel}
      onOk={() => form.submit()}
      okText="保存"
      cancelText="取消"
      afterOpenChange={(visible) => {
        if (!visible) {
          form.resetFields();
          return;
        }
        form.setFieldsValue({
          activityName: record?.activityName ?? "",
          activityType: record?.activityType,
          activityTime: record ? [dayjs(record.startAt), dayjs(record.endAt)] : undefined,
          enabled: record?.enabled ?? true,
          participantCount: record?.participantCount ?? 0,
          conversionAmount: record?.conversionAmount ?? 0,
          ruleConfig: record?.ruleConfig ?? "",
          description: record?.description ?? "",
        });
      }}
    >
      <Form
        form={form}
        layout="vertical"
        onFinish={(values) => onSubmit(values)}
      >
        <Form.Item
          label="活动名称"
          name="activityName"
          rules={[
            { required: true, message: "请输入活动名称" },
            { min: 1, max: 100, message: "活动名称需为 1-100 字" },
          ]}
        >
          <Input placeholder="请输入活动名称" />
        </Form.Item>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item
            label="活动类型"
            name="activityType"
            rules={[{ required: true, message: "请选择活动类型" }]}
          >
            <Select showSearch options={activityTypeOptions} placeholder="请选择活动类型" />
          </Form.Item>

          <Form.Item label="是否启用" name="enabled" valuePropName="checked">
            <Switch checkedChildren="启用" unCheckedChildren="停用" />
          </Form.Item>
        </div>

        <Form.Item
          label="活动时间"
          name="activityTime"
          rules={[
            { required: true, message: "请选择活动时间" },
            {
              validator: (_, value?: [Dayjs, Dayjs]) => {
                if (!value?.[0] || !value?.[1]) {
                  return Promise.reject(new Error("请选择活动时间"));
                }
                if (!value[1].isAfter(value[0])) {
                  return Promise.reject(new Error("结束时间必须晚于开始时间"));
                }
                return Promise.resolve();
              },
            },
          ]}
        >
          <DatePicker.RangePicker showTime className="w-full" />
        </Form.Item>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item label="参与人次" name="participantCount">
            <InputNumber min={0} precision={0} className="w-full" />
          </Form.Item>

          <Form.Item label="转化金额" name="conversionAmount">
            <InputNumber min={0} precision={2} className="w-full" addonBefore="¥" />
          </Form.Item>
        </div>

        <Form.Item label="活动规则 JSON" name="ruleConfig">
          <Input.TextArea rows={3} placeholder="可填写活动规则 JSON 配置" />
        </Form.Item>

        <Form.Item label="活动描述" name="description">
          <Input.TextArea rows={3} placeholder="请输入活动描述" maxLength={500} showCount />
        </Form.Item>
      </Form>
    </Modal>
  );
}

export default ActivityFormModal;
