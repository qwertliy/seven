import { useEffect } from "react";
import { Form, Input, InputNumber, Modal } from "antd";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";
import type { OptionItem, ProjectFormPayload, ProjectItem } from "@/api/crm";

type ProjectFormModalProps = {
  open: boolean;
  initialValues?: ProjectItem | null;
  initialPayload?: Partial<ProjectFormPayload>;
  enterprises: OptionItem[];
  opportunities: OptionItem[];
  users: OptionItem[];
  loading?: boolean;
  onCancel: () => void;
  onSubmit: (payload: ProjectFormPayload) => Promise<void>;
};

function ProjectFormModal({
  open,
  initialValues,
  initialPayload,
  enterprises,
  opportunities,
  users,
  loading = false,
  onCancel,
  onSubmit,
}: ProjectFormModalProps) {
  const [form] = Form.useForm<ProjectFormPayload>();

  useEffect(() => {
    if (!open) {
      return;
    }
    form.setFieldsValue(
      initialValues
        ? {
            projectName: initialValues.projectName,
            projectCode: initialValues.projectCode,
            enterpriseId: initialValues.enterpriseId,
            ownerId: initialValues.ownerId,
            projectType: initialValues.projectType,
            estimatedAmount: initialValues.estimatedAmount,
            actualAmount: initialValues.actualAmount,
            serviceTypes: initialValues.serviceTypes,
            estimatedPeople: initialValues.estimatedPeople,
            actualPeople: initialValues.actualPeople,
            estimatedPeriod: initialValues.estimatedPeriod,
            startDate: initialValues.startDate,
            plannedEndDate: initialValues.plannedEndDate,
            actualEndDate: initialValues.actualEndDate,
            progressPercentage: initialValues.progressPercentage,
            budget: initialValues.budget,
            actualCost: initialValues.actualCost,
            profit: initialValues.profit,
            profitRate: initialValues.profitRate,
            teamMembers: initialValues.teamMembers,
            milestones: initialValues.milestones,
            deliverables: initialValues.deliverables,
            closureSummary: initialValues.closureSummary,
            description: initialValues.description,
            opportunityIds: [],
            remark: initialValues.remark,
          }
        : {
            serviceTypes: [],
            teamMembers: [],
            opportunityIds: [],
            milestones: [],
            deliverables: [],
            progressPercentage: 0,
            ...initialPayload,
          }
    );
  }, [form, initialPayload, initialValues, open]);

  const submit = async () => {
    const values = await form.validateFields();
    await onSubmit(values);
  };

  return (
    <Modal
      destroyOnHidden
      open={open}
      title={initialValues ? "编辑项目" : "新建项目"}
      width={840}
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={submit}
    >
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item
            label="项目名称"
            name="projectName"
            rules={[{ required: true, message: "请输入项目名称" }]}
          >
            <Input placeholder="请输入项目名称" />
          </Form.Item>
          <Form.Item label="项目编号" name="projectCode">
            <Input placeholder="为空则自动生成" />
          </Form.Item>
          <Form.Item
            label="所属企业"
            name="enterpriseId"
            rules={[{ required: true, message: "请选择企业" }]}
          >
            <Select
              options={enterprises.map((item) => ({
                label: item.name,
                value: item.id,
              }))}
              placeholder="请选择企业"
            />
          </Form.Item>
          <Form.Item
            label="项目负责人"
            name="ownerId"
            rules={[{ required: true, message: "请选择负责人" }]}
          >
            <Select
              options={users.map((item) => ({
                label: item.name,
                value: item.id,
              }))}
              placeholder="请选择负责人"
            />
          </Form.Item>
          <Form.Item
            label="项目类型"
            name="projectType"
            rules={[{ required: true, message: "请输入项目类型" }]}
          >
            <Input placeholder="例如 培训项目 / 综合项目" />
          </Form.Item>
          <Form.Item label="来源商机" name="opportunityIds">
            <Select
              mode="multiple"
              allowClear
              options={opportunities.map((item) => ({
                label: item.name,
                value: item.id,
              }))}
              placeholder="请选择来源商机"
            />
          </Form.Item>
          <Form.Item label="服务类型" name="serviceTypes">
            <Select
              mode="tags"
              allowClear
              placeholder="输入后回车，可录入多个服务类型"
            />
          </Form.Item>
          <Form.Item label="预计金额" name="estimatedAmount">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="实际金额" name="actualAmount">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="进度百分比" name="progressPercentage">
            <InputNumber className="w-full" min={0} max={100} />
          </Form.Item>
          <Form.Item label="预计人数" name="estimatedPeople">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="实际人数" name="actualPeople">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="预计周期" name="estimatedPeriod">
            <Input placeholder="例如 3个月" />
          </Form.Item>
          <Form.Item label="开始日期" name="startDate">
            <Input placeholder="例如 2026-05-01" />
          </Form.Item>
          <Form.Item label="计划结束日期" name="plannedEndDate">
            <Input placeholder="例如 2026-08-31" />
          </Form.Item>
          <Form.Item label="实际结束日期" name="actualEndDate">
            <Input placeholder="例如 2026-08-20" />
          </Form.Item>
          <Form.Item label="预算" name="budget">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="实际成本" name="actualCost">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="利润" name="profit">
            <InputNumber className="w-full" />
          </Form.Item>
          <Form.Item label="利润率" name="profitRate">
            <InputNumber className="w-full" />
          </Form.Item>
          <Form.Item label="团队成员" name="teamMembers">
            <Select
              mode="multiple"
              allowClear
              options={users.map((item) => ({
                label: item.name,
                value: item.id,
              }))}
              placeholder="请选择团队成员"
            />
          </Form.Item>
        </div>
        <Form.Item label="项目描述" name="description">
          <Input.TextArea rows={3} placeholder="请输入项目描述" />
        </Form.Item>
        <Form.Item label="结项总结" name="closureSummary">
          <Input.TextArea rows={3} placeholder="请输入结项总结" />
        </Form.Item>
        <Form.Item label="备注" name="remark">
          <Input.TextArea rows={3} placeholder="请输入备注" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

export default ProjectFormModal;
