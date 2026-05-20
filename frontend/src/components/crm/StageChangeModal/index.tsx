import { useEffect } from "react";
import { Form, Input, Modal, Switch } from "antd";
import type { StageChangePayload, StageOption } from "../../../api/crm";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";

type StageChangeModalProps = {
  open: boolean;
  currentStage: string;
  stages: StageOption[];
  loading?: boolean;
  showLostFields?: boolean;
  defaultTargetStage?: string;
  onCancel: () => void;
  onSubmit: (payload: StageChangePayload) => Promise<void>;
};

function StageChangeModal({
  open,
  currentStage,
  stages,
  loading = false,
  showLostFields = false,
  defaultTargetStage,
  onCancel,
  onSubmit,
}: StageChangeModalProps) {
  const [form] = Form.useForm<StageChangePayload>();
  const targetStage = Form.useWatch("toStage", form);

  useEffect(() => {
    if (!open) {
      return;
    }
    form.setFieldsValue({
      toStage: defaultTargetStage,
      changeReason: undefined,
      lostReason: undefined,
      competitorName: undefined,
      reactivatable: false,
    });
  }, [defaultTargetStage, form, open]);

  const submit = async () => {
    const values = await form.validateFields();
    await onSubmit(values);
  };

  return (
    <Modal
      destroyOnHidden
      open={open}
      title="推进阶段"
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={submit}
    >
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <Form.Item label="当前阶段">
          <Input disabled value={currentStage} />
        </Form.Item>
        <Form.Item
          label="目标阶段"
          name="toStage"
          rules={[{ required: true, message: "请选择目标阶段" }]}
        >
          <Select
            options={stages.map((item) => ({
              label: item.label,
              value: item.code,
            }))}
            placeholder="请选择目标阶段"
          />
        </Form.Item>
        <Form.Item label="变更说明" name="changeReason">
          <Input.TextArea rows={3} placeholder="请输入阶段推进说明" />
        </Form.Item>
        {showLostFields && targetStage === "lost" ? (
          <>
            <Form.Item label="输单原因" name="lostReason">
              <Input.TextArea rows={3} placeholder="请输入输单原因" />
            </Form.Item>
            <Form.Item label="竞争对手" name="competitorName">
              <Input placeholder="请输入竞争对手名称" />
            </Form.Item>
            <Form.Item
              label="可再次激活"
              name="reactivatable"
              valuePropName="checked"
            >
              <Switch checkedChildren="是" unCheckedChildren="否" />
            </Form.Item>
          </>
        ) : null}
      </Form>
    </Modal>
  );
}

export default StageChangeModal;
