import { useEffect, useState } from "react";
import { Button, DatePicker, Form, Input, InputNumber, Modal, Radio, Switch, message } from "antd";
import dayjs, { type Dayjs } from "dayjs";
import type {
  ContractFormPayload,
  ContractEntityItem,
  ContractItem,
  CDealProductOption,
  EnterpriseFormPayload,
  OptionItem,
  ProjectItem,
} from "@/api/crm";
import { createEnterprise, fetchCDealProductOptions, fetchContractEntities } from "@/api/crm";
import FileUploader from "@/components/FileUploader";
import PermissionControl from "@/components/auth/PermissionControl";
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
  const [entityOptions, setEntityOptions] = useState<ContractEntityItem[]>([]);
  const [enterpriseModalOpen, setEnterpriseModalOpen] = useState(false);
  const [enterpriseSubmitting, setEnterpriseSubmitting] = useState(false);
  const watchedProducts = Form.useWatch("products", form) || [];
  const subjectType = Form.useWatch("subjectType", form) || "ENTERPRISE";
  const selectedEntityId = Form.useWatch("entityId", form);
  const selectedEnterpriseId = Form.useWatch("enterpriseId", form);
  const disabledChannelProductIds = new Set(
    (entityOptions.find((item) => (subjectType === "ENTERPRISE" ? item.enterpriseId === selectedEnterpriseId : item.id === selectedEntityId))?.channelProductIds || [])
      .filter((productId): productId is number => Boolean(productId)),
  );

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
            subjectType: initialValues.subjectType || "ENTERPRISE",
            entityId: initialValues.entityId,
            enterpriseId: initialValues.enterpriseId,
            opportunityId: initialValues.opportunityId,
            opportunityName: initialValues.opportunityName,
            projectId: initialValues.projectId,
            amount: initialValues.amount,
            signDate: initialValues.signDate,
            validityYears: initialValues.validityYears,
            autoRenew: initialValues.autoRenew,
            ownerId: initialValues.ownerId,
            attachments: initialValues.attachments,
            products: initialValues.products || [],
            remark: initialValues.remark,
          }
        : {
            subjectType: "ENTERPRISE",
            autoRenew: false,
            attachments: [],
            products: [],
            ...initialPayload,
          }
    );
  }, [form, initialPayload, initialValues, open]);

  useEffect(() => {
    if (!open || subjectType !== "ENTERPRISE" || !selectedEnterpriseId) {
      return;
    }
    const enterpriseName = enterprises.find((item) => item.id === selectedEnterpriseId)?.name;
    fetchContractEntities({ entityType: "ENTERPRISE", keyword: enterpriseName, page: 1, pageSize: 20 })
      .then((response) => setEntityOptions(response.items))
      .catch(() => setEntityOptions([]));
  }, [enterprises, open, selectedEnterpriseId, subjectType]);

  const submit = async () => {
    const values = await form.validateFields();
    const entityPayload =
      values.subjectType !== "ENTERPRISE" && values.entityPayload
        ? {
            ...values.entityPayload,
            entityType: values.entityPayload.entityType || values.subjectType || subjectType,
          }
        : values.entityPayload;
    await onSubmit({
      ...values,
      currency: "CNY",
      status: "DRAFT",
      startDate: undefined,
      endDate: undefined,
      attachments: values.attachments || [],
      products: values.products || [],
      entityPayload,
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

  const loadEntityOptions = async (type: string, keyword?: string) => {
    if (type === "ENTERPRISE") {
      try {
        const response = await fetchContractEntities({ entityType: type, keyword, page: 1, pageSize: 20 });
        setEntityOptions(response.items);
      } catch {
        setEntityOptions([]);
      }
      return;
    }
    try {
      const response = await fetchContractEntities({ entityType: type, keyword, page: 1, pageSize: 20 });
      setEntityOptions(response.items);
    } catch {
      setEntityOptions([]);
    }
  };

  return (
    <Modal
      destroyOnHidden
      open={open}
      title={initialValues ? "编辑渠道合同" : "新增渠道合同"}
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
                { label: "渠道合同", value: "渠道合同" },
                { label: "补充协议", value: "补充协议" },
              ]}
              placeholder="请选择合同类型"
            />
          </Form.Item>
          <Form.Item label="签约对象类型" name="subjectType" rules={[{ required: true, message: "请选择签约对象类型" }]}>
            <Radio.Group
              optionType="button"
              buttonStyle="solid"
              options={[
                { label: "企业", value: "ENTERPRISE" },
                { label: "社会组织", value: "SOCIAL_ORGANIZATION" },
                { label: "个人", value: "INDIVIDUAL" },
              ]}
              onChange={(event) => {
                form.setFieldsValue({ enterpriseId: undefined, entityId: undefined, entityPayload: undefined });
                void loadEntityOptions(event.target.value);
              }}
            />
          </Form.Item>
          {subjectType === "ENTERPRISE" ? (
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
                  onChange={() => {
                    form.setFieldValue("products", []);
                  }}
                />
              </Form.Item>
              <PermissionControl permission="crm:enterprise:create">
                <Button onClick={() => setEnterpriseModalOpen(true)}>
                  新增企业
                </Button>
              </PermissionControl>
            </div>
          </Form.Item>
          ) : (
            <>
              <Form.Item label={subjectType === "SOCIAL_ORGANIZATION" ? "社会组织签约实体" : "个人签约实体"} name="entityId">
                <Select
                  allowClear
                  showSearch
                  filterOption={false}
                  onSearch={(value) => void loadEntityOptions(subjectType, value)}
                  onFocus={() => void loadEntityOptions(subjectType)}
                  options={entityOptions.map((item) => ({
                    label: `${item.entityName}${item.personPhone ? `（${item.personPhone}）` : ""}`,
                    value: item.id,
                  }))}
                  placeholder="搜索已有签约实体，可不选并在下方新建"
                  onChange={() => {
                    form.setFieldValue("products", []);
                  }}
                />
              </Form.Item>
              <Form.Item
                label={subjectType === "SOCIAL_ORGANIZATION" ? "新建社会组织名称" : "新建个人姓名"}
                name={["entityPayload", subjectType === "SOCIAL_ORGANIZATION" ? "organizationName" : "personName"]}
              >
                <Input placeholder={subjectType === "SOCIAL_ORGANIZATION" ? "未选择已有实体时填写社会组织名称" : "未选择已有实体时填写个人姓名"} />
              </Form.Item>
              <Form.Item
                label={subjectType === "SOCIAL_ORGANIZATION" ? "联系人电话" : "手机号"}
                name={["entityPayload", subjectType === "SOCIAL_ORGANIZATION" ? "contactPhone" : "personPhone"]}
              >
                <Input placeholder={subjectType === "SOCIAL_ORGANIZATION" ? "请输入联系人电话" : "请输入手机号"} />
              </Form.Item>
            </>
          )}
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
          <Form.Item
            label="签署时间"
            name="signDate"
            getValueProps={(value?: string) => ({ value: value ? dayjs(value) : null })}
            getValueFromEvent={(value: Dayjs | null) => value?.format("YYYY-MM-DD HH:mm")}
          >
            <DatePicker
              showTime={{ format: "HH:mm" }}
              className="w-full"
              format="YYYY-MM-DD HH:mm"
              placeholder="请选择签署时间"
            />
          </Form.Item>
          <Form.Item
            label="合同有效时间（年）"
            name="validityYears"
            rules={[{ required: true, message: "请输入合同有效时间" }]}
          >
            <InputNumber className="w-full" min={1} max={99} precision={0} placeholder="请输入有效年限" />
          </Form.Item>
          <Form.Item label="生效规则">
            <Input disabled value="审批通过后立即生效，并按有效年限自动计算截止日期" />
          </Form.Item>
          <Form.Item label="自动续签" name="autoRenew" valuePropName="checked">
            <Switch checkedChildren="是" unCheckedChildren="否" />
          </Form.Item>
        </div>
        <Form.Item
          label="附件资料"
          name="attachments"
          rules={[{ required: true, message: "请上传合同文件、渠道协议或内签协议" }]}
        >
          <FileUploader
            bizType="crm/contract"
            accept=".pdf,.doc,.docx,.jpg,.jpeg,.png"
            maxCount={20}
          />
        </Form.Item>
        <div className="-mt-4 mb-4 text-xs text-slate-500">可上传合同文件、渠道协议、内签协议等附件。</div>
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
                    disabled: selectedProductIds.has(item.id) || disabledChannelProductIds.has(item.id),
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
                          placeholder={disabledChannelProductIds.size ? "已有底价产品不可重复选择" : "请选择产品"}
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
                        <PermissionControl permission={initialValues ? "crm:contract:update" : "crm:contract:create"}>
                          <Button danger onClick={() => remove(field.name)}>
                            删除
                          </Button>
                        </PermissionControl>
                      </div>
                    </div>
                  );
                })}
                <PermissionControl permission={initialValues ? "crm:contract:update" : "crm:contract:create"}>
                  <Button type="dashed" onClick={() => add()}>
                    添加产品
                  </Button>
                </PermissionControl>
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
