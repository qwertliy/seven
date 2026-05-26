import { useEffect, useState } from "react";
import { Button, Form, Input, InputNumber, Modal, Switch, message } from "antd";
import type {
  ContractFormPayload,
  ContractItem,
  CDealProductOption,
  EnterpriseFormPayload,
  OptionItem,
  ProjectItem,
} from "@/api/crm";
import { createEnterprise, fetchCDealProductOptions } from "@/api/crm";
import FileUploader from "@/components/FileUploader";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";
import EnterpriseFormModal from "../../EnterpriseListPage/EnterpriseFormModal";

type ContractFormModalProps = {
  open: boolean;
  initialValues?: ContractItem | null;
  initialPayload?: Partial<ContractFormPayload>;
  enterprises: OptionItem[];
  projects: ProjectItem[];
  users: OptionItem[];
  loading?: boolean;
  onEnterpriseCreated?: (enterprise: OptionItem) => void;
  onCancel: () => void;
  onSubmit: (payload: ContractFormPayload) => Promise<void>;
};

function ContractFormModal({
  open,
  initialValues,
  initialPayload,
  enterprises,
  projects,
  users,
  loading = false,
  onEnterpriseCreated,
  onCancel,
  onSubmit,
}: ContractFormModalProps) {
  const [form] = Form.useForm<ContractFormPayload>();
  const [messageApi, contextHolder] = message.useMessage();
  const [productOptions, setProductOptions] = useState<CDealProductOption[]>([]);
  const [enterpriseModalOpen, setEnterpriseModalOpen] = useState(false);
  const [enterpriseSubmitting, setEnterpriseSubmitting] = useState(false);
  const watchedProducts = Form.useWatch("products", form) || [];

  useEffect(() => {
    fetchCDealProductOptions()
      .then(setProductOptions)
      .catch(() => setProductOptions([]));
  }, []);

  useEffect(() => {
    if (!open) {
      return;
    }
    form.setFieldsValue(
      initialValues
        ? {
            contractName: initialValues.contractName || "",
            contractType: initialValues.contractType || "",
            enterpriseId: initialValues.enterpriseId,
            opportunityId: initialValues.opportunityId,
            opportunityName: initialValues.opportunityName,
            projectId: initialValues.projectId,
            amount: initialValues.amount,
            currency: initialValues.currency || "CNY",
            status: initialValues.status,
            signDate: initialValues.signDate,
            startDate: initialValues.startDate,
            endDate: initialValues.endDate,
            autoRenew: initialValues.autoRenew,
            ownerId: initialValues.ownerId,
            attachments: initialValues.attachments,
            products: initialValues.products || [],
            remark: initialValues.remark,
          }
        : {
            currency: "CNY",
            status: "DRAFT",
            autoRenew: false,
            attachments: [],
            products: [],
            ...initialPayload,
          }
    );
  }, [form, initialPayload, initialValues, open]);

  const submit = async () => {
    const values = await form.validateFields();
    await onSubmit({
      ...values,
      attachments: values.attachments || [],
      products: values.products || [],
    });
  };

  const createEnterpriseFromContract = async (payload: EnterpriseFormPayload) => {
    setEnterpriseSubmitting(true);
    try {
      const enterprise = await createEnterprise(payload);
      const option = { id: enterprise.id, name: enterprise.enterpriseName };
      form.setFieldValue("enterpriseId", enterprise.id);
      onEnterpriseCreated?.(option);
      setEnterpriseModalOpen(false);
      messageApi.success("企业已创建");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "企业创建失败");
    } finally {
      setEnterpriseSubmitting(false);
    }
  };

  return (
    <Modal
      destroyOnHidden
      open={open}
      title={initialValues ? "编辑合同" : "新增合同"}
      width={820}
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={submit}
    >
      {contextHolder}
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {initialValues ? (
            <Form.Item label="合同编号">
              <Input value={initialValues.contractNo} disabled />
            </Form.Item>
          ) : null}
          <Form.Item
            label="合同名称"
            name="contractName"
            rules={[{ required: true, message: "请输入合同名称" }]}
          >
            <Input placeholder="请输入合同名称" />
          </Form.Item>
          <Form.Item
            label="合同类型"
            name="contractType"
            rules={[{ required: true, message: "请选择合同类型" }]}
          >
            <Select
              searchMode="off"
              options={[
                { label: "培训合同", value: "培训合同" },
                { label: "服务合同", value: "服务合同" },
                { label: "企业合同", value: "企业合同" },
                { label: "补充协议", value: "补充协议" },
              ]}
              placeholder="请选择合同类型"
            />
          </Form.Item>
          <Form.Item label="关联企业" required>
            <div className="flex gap-2">
              <Form.Item
                className="mb-0 min-w-0 flex-1"
                name="enterpriseId"
                rules={[{ required: true, message: "请选择企业" }]}
              >
                <Select
                  allowClear
                  options={enterprises.map((item) => ({
                    label: item.name,
                    value: item.id,
                  }))}
                  placeholder="请选择企业"
                />
              </Form.Item>
              <Button onClick={() => setEnterpriseModalOpen(true)}>
                新增企业
              </Button>
            </div>
          </Form.Item>
          <Form.Item name="opportunityId" hidden>
            <Input />
          </Form.Item>
          <Form.Item label="关联商机" name="opportunityName">
            <Input disabled placeholder="由商机入口自动带入" />
          </Form.Item>
          <Form.Item label="关联项目" name="projectId">
            <Select
              allowClear
              options={projects.map((item) => ({
                label: item.projectName,
                value: item.id,
              }))}
              placeholder="请选择项目"
            />
          </Form.Item>
          <Form.Item label="负责人" name="ownerId">
            <Select
              allowClear
              options={users.map((item) => ({
                label: item.name,
                value: item.id,
              }))}
              placeholder="请选择负责人"
            />
          </Form.Item>
          <Form.Item label="合同金额" name="amount">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="合同状态" name="status">
            <Select
              searchMode="off"
              options={[
                { label: "草稿", value: "DRAFT" },
                { label: "生效中", value: "ACTIVE" },
                { label: "已完成", value: "COMPLETED" },
                { label: "已归档", value: "ARCHIVED" },
                { label: "已终止", value: "TERMINATED" },
                { label: "已作废", value: "VOID" },
              ]}
            />
          </Form.Item>
          <Form.Item label="签署时间" name="signDate">
            <Input placeholder="例如 2026-04-21 15:00" />
          </Form.Item>
          <Form.Item label="生效开始" name="startDate">
            <Input placeholder="例如 2026-04-21" />
          </Form.Item>
          <Form.Item label="有效截止" name="endDate">
            <Input placeholder="例如 2027-04-20" />
          </Form.Item>
          <Form.Item label="币种" name="currency">
            <Input placeholder="默认 CNY" />
          </Form.Item>
          <Form.Item label="自动续签" name="autoRenew" valuePropName="checked">
            <Switch checkedChildren="是" unCheckedChildren="否" />
          </Form.Item>
        </div>
        <Form.Item
          label="合同文件"
          name="attachments"
          rules={[{ required: true, message: "请上传纸质合同文件" }]}
        >
          <FileUploader
            bizType="crm/contract"
            accept=".pdf,.doc,.docx,.jpg,.jpeg,.png"
            maxCount={20}
          />
        </Form.Item>
        <Form.Item label="签约产品" required>
          <Form.List
            name="products"
            rules={[
              {
                validator: async (_, value) => {
                  if (!value || value.length === 0) {
                    throw new Error("请至少添加一个签约产品");
                  }
                },
              },
            ]}
          >
            {(fields, { add, remove }, { errors }) => (
              <div className="flex flex-col gap-3">
                {fields.map((field) => {
                  const selectedProductIds = new Set(
                    watchedProducts
                      .map((item: { productId?: number }, index: number) =>
                        index === field.name ? undefined : item?.productId
                      )
                      .filter(Boolean)
                  );
                  const options = productOptions.map((item) => ({
                    label: item.productName,
                    value: item.id,
                    disabled: selectedProductIds.has(item.id),
                  }));
                  return (
                    <div
                      key={field.key}
                      className="grid grid-cols-1 gap-3 rounded border border-slate-200 p-3 md:grid-cols-[minmax(0,1.8fr)_minmax(0,1fr)_minmax(0,1fr)_80px]"
                    >
                      <Form.Item
                        label="产品"
                        name={[field.name, "productId"]}
                        rules={[{ required: true, message: "请选择产品" }]}
                      >
                        <Select
                          popupMatchSelectWidth={560}
                          options={options}
                          placeholder="请选择产品"
                          onChange={(value) => {
                            const product = productOptions.find((item) => item.id === value);
                            if (product?.salePrice !== undefined) {
                              form.setFieldValue(["products", field.name, "productPrice"], product.salePrice);
                              form.setFieldValue(["products", field.name, "contractPrice"], product.salePrice);
                              form.setFieldValue(["products", field.name, "channelBasePrice"], product.salePrice);
                              form.validateFields([["products", field.name, "contractPrice"]]).catch(() => undefined);
                            }
                          }}
                        />
                      </Form.Item>
                      <Form.Item label="产品价格" name={[field.name, "productPrice"]}>
                        <InputNumber className="w-full" min={0} precision={2} disabled />
                      </Form.Item>
                      <Form.Item
                        label="合同价"
                        name={[field.name, "contractPrice"]}
                        rules={[
                          { required: true, message: "请输入合同价" },
                          {
                            validator: async (_, value) => {
                              const productPrice = form.getFieldValue(["products", field.name, "productPrice"]);
                              if (value !== undefined && productPrice !== undefined && Number(value) > Number(productPrice)) {
                                throw new Error("合同价不能高于产品价格");
                              }
                            },
                          },
                        ]}
                      >
                        <InputNumber
                          className="w-full"
                          min={0}
                          precision={2}
                          onChange={(value) => {
                            form.setFieldValue(["products", field.name, "channelBasePrice"], value);
                            form.validateFields([["products", field.name, "contractPrice"]]).catch(() => undefined);
                          }}
                        />
                      </Form.Item>
                      <div className="flex items-end">
                        <Button danger onClick={() => remove(field.name)}>
                          删除
                        </Button>
                      </div>
                    </div>
                  );
                })}
                <Button type="dashed" onClick={() => add()}>
                  添加产品
                </Button>
                <Form.ErrorList errors={errors} />
              </div>
            )}
          </Form.List>
        </Form.Item>
        <Form.Item label="备注" name="remark">
          <Input.TextArea rows={3} placeholder="请输入备注" />
        </Form.Item>
      </Form>
      <EnterpriseFormModal
        open={enterpriseModalOpen}
        users={users}
        loading={enterpriseSubmitting}
        onCancel={() => setEnterpriseModalOpen(false)}
        onSubmit={createEnterpriseFromContract}
      />
    </Modal>
  );
}

export default ContractFormModal;
