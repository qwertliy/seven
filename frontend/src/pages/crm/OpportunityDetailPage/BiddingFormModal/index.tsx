import { useEffect } from "react";
import { Button, Form, Input, InputNumber, Modal, Switch } from "antd";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";
import FileUploader from "@/components/FileUploader";
import type {
  OpportunityBiddingFormPayload,
  OpportunityBiddingItem,
  OpportunityItem,
} from "@/api/crm";

type BiddingFormModalProps = {
  open: boolean;
  initialValues?: OpportunityBiddingItem | null;
  opportunities?: OpportunityItem[];
  selectedOpportunityId?: number;
  onOpportunityChange?: (opportunityId?: number) => void;
  loading?: boolean;
  onCancel: () => void;
  onSubmit: (payload: OpportunityBiddingFormPayload) => Promise<void>;
};

function BiddingFormModal({
  open,
  initialValues,
  opportunities = [],
  selectedOpportunityId,
  onOpportunityChange,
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
            tenderRequirements: initialValues.tenderRequirements,
            biddingDocuments: initialValues.biddingDocuments || [],
            competitors: initialValues.competitors || [],
            lostReview: initialValues.lostReview,
            isPeriodic: initialValues.isPeriodic,
            nextExpectedBiddingDate: initialValues.nextExpectedBiddingDate,
            remark: initialValues.remark,
          }
        : {
            status: "PENDING",
            biddingDocuments: [],
            competitors: [],
            isPeriodic: false,
          }
    );
  }, [form, initialValues, open]);

  const submit = async () => {
    const values = await form.validateFields();
    await onSubmit({
      ...values,
      biddingDocuments: values.biddingDocuments || [],
      competitors: values.competitors || [],
      isPeriodic: Boolean(values.isPeriodic),
    });
  };

  return (
    <Modal
      destroyOnHidden
      open={open}
      title={initialValues ? "编辑招投标" : "新增招投标"}
      width={860}
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={submit}
    >
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        {opportunities.length ? (
          <Form.Item label="关联商机" required>
            <Select
              disabled={Boolean(initialValues)}
              value={selectedOpportunityId}
              onChange={onOpportunityChange}
              options={opportunities.map((item) => ({
                label: `${item.opportunityName} / ${
                  item.enterpriseName || "未命名企业"
                }`,
                value: item.id,
              }))}
              placeholder="请选择关联商机"
            />
          </Form.Item>
        ) : null}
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
              allowClear
              options={[
                { label: "公开招标", value: "公开招标" },
                { label: "邀请招标", value: "邀请招标" },
                { label: "竞争性谈判", value: "竞争性谈判" },
                { label: "单一来源", value: "单一来源" },
              ]}
              placeholder="请选择项目类型"
            />
          </Form.Item>
          <Form.Item label="截止时间" name="bidDeadline">
            <Input placeholder="例如 2026-05-10" />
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
          <Form.Item
            label="周期性项目"
            name="isPeriodic"
            valuePropName="checked"
          >
            <Switch checkedChildren="是" unCheckedChildren="否" />
          </Form.Item>
          <Form.Item label="预计下次招标" name="nextExpectedBiddingDate">
            <Input placeholder="例如 2027-04-10" />
          </Form.Item>
        </div>
        <Form.Item label="招标要求" name="tenderRequirements">
          <Input.TextArea
            rows={3}
            placeholder="请输入投标资质、保证金、服务期限等要求"
          />
        </Form.Item>
        <Form.Item label="投标文件" name="biddingDocuments">
          <FileUploader bizType="crm/bidding" maxCount={20} />
        </Form.Item>
        <Form.List name="competitors">
          {(fields, { add, remove }) => (
            <div className="mb-4">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-sm font-medium text-slate-700">
                  竞争对手
                </span>
                <PermissionControl permission={initialValues ? "crm:bidding:update" : "crm:bidding:create"}>
                  <Button size="small" onClick={() => add({})}>
                    添加竞对
                  </Button>
                </PermissionControl>
              </div>
              <div className="space-y-3">
                {fields.map((field) => (
                  <div
                    key={field.key}
                    className="rounded-[8px] border border-slate-200 p-3"
                  >
                    <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                      <Form.Item label="公司名称" name={[field.name, "name"]}>
                        <Input placeholder="请输入竞对公司" />
                      </Form.Item>
                      <Form.Item
                        label="应对策略"
                        name={[field.name, "strategy"]}
                      >
                        <Input placeholder="请输入应对策略" />
                      </Form.Item>
                      <Form.Item
                        label="优势分析"
                        name={[field.name, "advantage"]}
                      >
                        <Input.TextArea rows={2} />
                      </Form.Item>
                      <Form.Item
                        label="劣势分析"
                        name={[field.name, "disadvantage"]}
                      >
                        <Input.TextArea rows={2} />
                      </Form.Item>
                    </div>
                    <PermissionControl permission={initialValues ? "crm:bidding:update" : "crm:bidding:create"}>
                      <Button
                        danger
                        size="small"
                        onClick={() => remove(field.name)}
                      >
                        删除竞对
                      </Button>
                    </PermissionControl>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Form.List>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item label="中标公司" name={["lostReview", "winner"]}>
            <Input placeholder="流失标复盘时填写" />
          </Form.Item>
          <Form.Item label="中标金额" name={["lostReview", "winningAmount"]}>
            <InputNumber className="w-full" min={0} />
          </Form.Item>
        </div>
        <Form.Item label="流失原因" name={["lostReview", "reason"]}>
          <Input.TextArea rows={2} placeholder="未中标或放弃时填写原因" />
        </Form.Item>
        <Form.Item label="改进建议" name={["lostReview", "improvement"]}>
          <Input.TextArea rows={2} placeholder="请输入下一次投标改进建议" />
        </Form.Item>
        <Form.Item label="备注" name="remark">
          <Input.TextArea rows={3} placeholder="请输入备注" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

export default BiddingFormModal;
