import { useEffect, useMemo, useState } from "react";
import {
  Alert,
  Checkbox,
  Form,
  Input,
  InputNumber,
  Modal,
  Radio,
  Spin,
  Table,
  message,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import {
  batchCreateCOrderRefundApplications,
  createCOrderRefundApplication,
  fetchCOrderRefundable,
  type COrderItem,
  type COrderRefundSkuItem,
  type COrderRefundable,
} from "@/api/crm";
import type { FileAsset } from "@/api/storage";
import { formatCurrency } from "@/components/crm/crmShared";
import FileUploader from "@/components/FileUploader";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import { formatDateTime } from "@/utils/date";
import { enumLabel } from "../../cCrmShared";

type RefundApplicationModalProps = {
  open: boolean;
  order: COrderItem | null;
  orders?: COrderItem[];
  onClose: () => void;
  onSubmitted: () => Promise<void> | void;
};

type RefundFormValues = {
  refundMethod: "FULL" | "BY_SKU" | "PARTIAL";
  refundAmount?: number;
  refundSkuItemIds?: number[];
  refundReason: string;
  originalInvoiceNo?: string;
  attachmentFiles?: FileAsset[];
  convertToRefundStudent: boolean;
  unableRecoverRebate?: boolean;
  unableRecoverRebateFiles?: FileAsset[];
  batchItems?: Array<{ orderId: number; originalInvoiceNo?: string }>;
};

const ACTIVE_REFUND_STATUSES = [
  "PENDING_APPROVAL",
  "APPROVING",
  "PENDING_REFUND",
  "REFUNDING",
  "FINANCE_PENDING",
];

const rebateApprovalStatusLabels: Record<string, string> = {
  PENDING_APPROVAL: "待审批",
  APPROVING: "审批中",
  APPROVED: "审批通过",
  APPROVAL_REJECTED: "审批驳回",
  CANCELLED: "已取消",
};

const rebatePaymentStatusLabels: Record<string, string> = {
  PENDING_PAYMENT: "待付款",
  PAYING: "付款中",
  PAID: "已付款",
  PAY_FAILED: "付款失败",
  CANCELLED: "已取消",
};

function remainingAmount(order: COrderItem) {
  return Math.max(
    0,
    Number(order.paidAmount || 0) - Number(order.refundedAmount || 0),
  );
}

function canBatchRefund(order: COrderItem) {
  return (
    order.status !== "PENDING_PAY" &&
    order.status !== "CANCELLED" &&
    order.status !== "CANCELED" &&
    Number(order.paidAmount || 0) > 0 &&
    remainingAmount(order) > 0 &&
    !ACTIVE_REFUND_STATUSES.includes(order.refundStatus || "")
  );
}

function hasUploadedFiles(files?: FileAsset[]) {
  return Array.isArray(files) && files.length > 0;
}

/**
 * Submit a refund application for one order or batch full-refund applications.
 */
function RefundApplicationModal({
  open,
  order,
  orders = [],
  onClose,
  onSubmitted,
}: RefundApplicationModalProps) {
  const [form] = Form.useForm<RefundFormValues>();
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [refundable, setRefundable] = useState<COrderRefundable | null>(null);
  const [batchRefundableMap, setBatchRefundableMap] = useState<
    Record<number, COrderRefundable>
  >({});
  const batchOrderIdsKey = orders.map((item) => item.id).join(",");
  const refundMethod = Form.useWatch("refundMethod", form);
  const unableRecoverRebate = Form.useWatch("unableRecoverRebate", form);
  const selectedSkuIds = Form.useWatch("refundSkuItemIds", form) || [];
  const isBatch = orders.length > 0;
  const batchEligibleOrders = useMemo(
    () => orders.filter(canBatchRefund),
    [orders],
  );
  const batchTotalAmount = batchEligibleOrders.reduce(
    (sum, item) => sum + remainingAmount(item),
    0,
  );
  const toCent = (value: number | undefined) =>
    Math.round(Number(value || 0) * 100);

  useEffect(() => {
    if (!open || (!order && !isBatch)) return;
    form.resetFields();
    form.setFieldsValue({
      refundMethod: "FULL",
      convertToRefundStudent: true,
      unableRecoverRebate: false,
      refundSkuItemIds: [],
      attachmentFiles: [],
    });
    if (isBatch) {
      setRefundable(null);
      setBatchRefundableMap({});
      form.setFieldValue(
        "batchItems",
        orders.map((item) => ({ orderId: item.id, originalInvoiceNo: "" })),
      );
      setLoading(true);
      let cancelled = false;
      Promise.all(
        batchEligibleOrders.map(
          async (item) =>
            [item.id, await fetchCOrderRefundable(item.id)] as const,
        ),
      )
        .then((entries) => {
          if (!cancelled) {
            const refundableMap = Object.fromEntries(entries) as Record<
              number,
              COrderRefundable
            >;
            setBatchRefundableMap(refundableMap);
            form.setFieldValue(
              "batchItems",
              orders.map((item) => ({
                orderId: item.id,
                originalInvoiceNo:
                  refundableMap[item.id]?.originalInvoiceNo || "",
              })),
            );
          }
        })
        .catch((error) => {
          if (!cancelled) {
            messageApi.error(
              error instanceof Error ? error.message : "加载批量可退信息失败",
            );
          }
        })
        .finally(() => {
          if (!cancelled) {
            setLoading(false);
          }
        });
      return () => {
        cancelled = true;
      };
    }
    if (!order) return;
    setLoading(true);
    let cancelled = false;
    fetchCOrderRefundable(order.id)
      .then((data) => {
        if (!cancelled) {
          setRefundable(data);
          form.setFieldValue("refundAmount", data.refundableAmount);
          form.setFieldValue("originalInvoiceNo", data.originalInvoiceNo || "");
        }
      })
      .catch((error) => {
        if (!cancelled) {
          messageApi.error(
            error instanceof Error ? error.message : "加载可退信息失败",
          );
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [batchOrderIdsKey, form, isBatch, messageApi, open, order?.id]);

  const selectedSkuAmount = useMemo(() => {
    if (!refundable) return 0;
    return refundable.skuItems
      .filter((item) => selectedSkuIds.includes(item.id))
      .reduce((sum, item) => sum + Number(item.amount || 0), 0);
  }, [refundable, selectedSkuIds]);

  const selectedSkuAmountExceeds =
    refundMethod === "BY_SKU" &&
    refundable !== null &&
    toCent(selectedSkuAmount) > toCent(refundable.refundableAmount);

  useEffect(() => {
    if (!refundable) return;
    if (refundMethod === "FULL") {
      form.setFieldValue("refundAmount", refundable.refundableAmount);
    }
    if (refundMethod === "BY_SKU") {
      form.setFieldValue("refundAmount", Number(selectedSkuAmount.toFixed(2)));
    }
    if (refundMethod === "PARTIAL") {
      form.setFieldValue("refundSkuItemIds", []);
    }
  }, [form, refundable, refundMethod, selectedSkuAmount]);

  useEffect(() => {
    if (!unableRecoverRebate) {
      form.setFieldValue("unableRecoverRebateFiles", []);
    }
  }, [form, unableRecoverRebate]);

  const columns: ColumnsType<COrderRefundSkuItem> = [
    { title: "SKU", dataIndex: "skuName", width: 180 },
    { title: "编码", dataIndex: "skuCode", width: 140 },
    { title: "数量", dataIndex: "quantity", width: 80 },
    {
      title: "可退金额",
      dataIndex: "amount",
      width: 120,
      render: formatCurrency,
    },
  ];

  const submit = async () => {
    if (!order && !isBatch) return;
    const values = await form.validateFields();
    if (
      !isBatch &&
      values.refundMethod === "BY_SKU" &&
      refundable &&
      toCent(Number(values.refundAmount || 0)) >
        toCent(refundable.refundableAmount)
    ) {
      messageApi.error("所选SKU退费金额不能超过订单可退金额");
      return;
    }
    if (isBatch && batchEligibleOrders.length === 0) {
      messageApi.warning("所选订单暂无可发起退款的订单");
      return;
    }
    setSubmitting(true);
    try {
      if (isBatch) {
        const batchItems = (values.batchItems || []).filter((item) =>
          orders.some((order) => order.id === item.orderId),
        );
        const missingOriginalInvoiceNoOrder = batchEligibleOrders.find(
          (order) => {
            const refundableInfo = batchRefundableMap[order.id];
            if (!refundableInfo?.needsOriginalInvoiceNo) return false;
            const batchItem = batchItems.find(
              (item) => item.orderId === order.id,
            );
            return !String(batchItem?.originalInvoiceNo || "").trim();
          },
        );
        if (missingOriginalInvoiceNoOrder) {
          messageApi.error(
            `订单【${missingOriginalInvoiceNoOrder.orderNo}】请填写原始发票号码`,
          );
          return;
        }
        const needsOriginalInvoiceFile = batchEligibleOrders.some(
          (item) => batchRefundableMap[item.id]?.needsOriginalInvoiceFile,
        );
        if (
          needsOriginalInvoiceFile &&
          !hasUploadedFiles(values.attachmentFiles)
        ) {
          messageApi.error("所选订单中存在已开票订单，请先上传原发票文件");
          return;
        }
        const result = await batchCreateCOrderRefundApplications({
          items: batchItems,
          refundReason: values.refundReason,
          attachmentFiles: values.attachmentFiles || [],
          convertToRefundStudent: values.convertToRefundStudent,
        });
        messageApi.success(`已提交 ${result.successCount} 条退费申请`);
        if (result.failedCount > 0) {
          messageApi.warning(`${result.failedCount} 条订单提交失败`);
        }
      } else if (order) {
        await createCOrderRefundApplication(order.id, {
          refundMethod: values.refundMethod,
          refundAmount: values.refundAmount,
          refundSkuItemIds: values.refundSkuItemIds,
          refundReason: values.refundReason,
          originalInvoiceNo: values.originalInvoiceNo,
          attachmentFiles: values.attachmentFiles || [],
          convertToRefundStudent: values.convertToRefundStudent,
          unableRecoverRebate: values.unableRecoverRebate,
          unableRecoverRebateFiles: values.unableRecoverRebateFiles,
        });
        messageApi.success("退费申请已提交审批");
      }
      await onSubmitted();
      onClose();
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "提交退费申请失败",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      title={isBatch ? "批量申请退款" : "申请退款"}
      open={open}
      onCancel={onClose}
      onOk={submit}
      confirmLoading={submitting}
      okButtonProps={{ disabled: selectedSkuAmountExceeds }}
      okText="提交审批"
      width={760}
      destroyOnClose
    >
      {contextHolder}
      <Spin spinning={loading}>
        {isBatch ? (
          <div className="space-y-4">
            <Alert
              type="info"
              showIcon
              message={`已选择 ${orders.length} 个订单，其中 ${batchEligibleOrders.length} 个可提交全额退款，合计 ${formatCurrency(batchTotalAmount)}`}
            />
            <Form form={form} layout="vertical">
              <Form.List name="batchItems">
                {(fields) => (
                  <div className="space-y-3">
                    {fields.map((field, index) => {
                      const currentOrder = orders[index];
                      const currentRefundable = currentOrder
                        ? batchRefundableMap[currentOrder.id]
                        : undefined;
                      const isEligible = currentOrder
                        ? canBatchRefund(currentOrder)
                        : false;
                      return (
                        <div
                          key={field.key}
                          className="rounded-[8px] border border-slate-200 bg-white p-3"
                        >
                          <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
                            <div>
                              <div className="text-sm font-medium text-slate-900">
                                订单 {currentOrder?.orderNo || "-"}
                              </div>
                              <div className="mt-1 text-xs text-slate-500">
                                {currentOrder?.createdAt
                                  ? `创建于 ${formatDateTime(currentOrder.createdAt)}`
                                  : " "}
                              </div>
                            </div>
                            <div className="text-xs text-slate-500">
                              {isEligible
                                ? "可提交退款"
                                : "当前订单不参与本次退款"}
                            </div>
                          </div>
                          {currentOrder ? (
                            <div className="mb-3 grid grid-cols-2 gap-2 text-xs text-slate-600 md:grid-cols-3">
                              <div>
                                学员：
                                <StudentProfilePopover
                                  studentId={currentOrder.studentId}
                                  name={
                                    currentOrder.studentName ||
                                    currentOrder.customerName
                                  }
                                  phone={currentOrder.phone}
                                />
                              </div>
                              <div>
                                成交金额：
                                {formatCurrency(currentOrder.paidAmount || 0)}
                              </div>
                              <div>
                                已退金额：
                                {formatCurrency(
                                  currentOrder.refundedAmount || 0,
                                )}
                              </div>
                              <div>
                                可退金额：
                                {formatCurrency(remainingAmount(currentOrder))}
                              </div>
                              <div>
                                支付状态：
                                {enumLabel(
                                  {},
                                  "C_PAYMENT_STATUS",
                                  currentOrder.paymentStatus,
                                )}
                              </div>
                              <div>
                                开票状态：
                                {enumLabel(
                                  {},
                                  "C_INVOICE_STATUS",
                                  currentOrder.invoiceStatus,
                                )}
                              </div>
                              <div>
                                订单状态：
                                {enumLabel(
                                  {},
                                  "C_ORDER_STATUS",
                                  currentOrder.status,
                                )}
                              </div>
                              <div>
                                退款状态：
                                {enumLabel(
                                  {},
                                  "REFUND_STATUS",
                                  currentOrder.refundStatus,
                                )}
                              </div>
                            </div>
                          ) : null}
                          <Form.Item name={[field.name, "orderId"]} hidden>
                            <Input />
                          </Form.Item>
                          {isEligible &&
                          currentRefundable?.needsOriginalInvoiceNo ? (
                            <Form.Item
                              name={[field.name, "originalInvoiceNo"]}
                              label="原始发票号码"
                              rules={[
                                {
                                  required: true,
                                  message: "请填写原始发票号码",
                                },
                                {
                                  max: 128,
                                  message: "原始发票号码不能超过128个字符",
                                },
                              ]}
                            >
                              <Input
                                placeholder="请输入原始发票号码"
                                maxLength={128}
                              />
                            </Form.Item>
                          ) : null}
                          {isEligible &&
                          currentRefundable?.needsOriginalInvoiceFile ? (
                            <div className="text-xs text-amber-700">
                              该订单已开票，请在下方上传原发票文件
                              {currentRefundable?.needsOriginalInvoiceNo
                                ? "，并必填原始发票号码"
                                : ""}
                            </div>
                          ) : null}
                        </div>
                      );
                    })}
                  </div>
                )}
              </Form.List>
              <Form.Item
                name="refundReason"
                label="退费原因"
                rules={[
                  { required: true, message: "请填写退费原因" },
                  { max: 500, message: "退费原因不能超过500字" },
                ]}
              >
                <Input.TextArea rows={4} placeholder="请填写退费原因" />
              </Form.Item>
              <Form.Item
                name="attachmentFiles"
                label="退款附件/原发票文件"
                rules={[
                  {
                    validator: (_, value: FileAsset[] | undefined) => {
                      const needsOriginalInvoiceFile =
                        batchEligibleOrders.some(
                          (item) =>
                            batchRefundableMap[item.id]
                              ?.needsOriginalInvoiceFile,
                        );
                      if (
                        !needsOriginalInvoiceFile ||
                        hasUploadedFiles(value)
                      ) {
                        return Promise.resolve();
                      }
                      return Promise.reject(
                        new Error("已开票订单请上传原发票文件"),
                      );
                    },
                  },
                ]}
                extra={
                  batchEligibleOrders.some(
                    (item) =>
                      batchRefundableMap[item.id]?.needsOriginalInvoiceFile,
                  )
                    ? "所选订单中存在已开票订单，需上传原发票文件后才能提交退款审批"
                    : undefined
                }
              >
                <FileUploader
                  bizType="crm/refund-application"
                  buttonText="上传附件/原发票文件"
                  maxCount={10}
                  visibility="PRIVATE"
                />
              </Form.Item>
              <Form.Item name="convertToRefundStudent" valuePropName="checked">
                <Checkbox>转为退费学员并将订单标记为订单失效</Checkbox>
              </Form.Item>
            </Form>
          </div>
        ) : order && refundable ? (
          <div className="space-y-4">
            <Alert
              type="info"
              showIcon
              message={`订单 ${order.orderNo} 可退金额 ${formatCurrency(refundable.refundableAmount)}，${refundable.refundSourceType === "LEGACY_SYNC" ? "审批通过后进入财务手动退费" : "审批通过后将发起系统原路退费"}`}
            />
            {refundable.hasRebate && refundable.rebateSummary ? (
              <div className="rounded-[8px] border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
                <div className="mb-2 font-medium">返费信息</div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    返费单号：{refundable.rebateSummary.applicationNo || "-"}
                  </div>
                  <div>
                    返费金额：
                    {formatCurrency(refundable.rebateSummary.rebateAmount)}
                  </div>
                  <div>
                    审批状态：
                    {rebateApprovalStatusLabels[
                      refundable.rebateSummary.approvalStatus || ""
                    ] || "-"}
                  </div>
                  <div>
                    付款状态：
                    {rebatePaymentStatusLabels[
                      refundable.rebateSummary.paymentStatus || ""
                    ] || "-"}
                  </div>
                  <div>
                    收款对象：{refundable.rebateSummary.payeeName || "-"}
                  </div>
                  <div>
                    追回应收：
                    {refundable.rebateSummary.recoveryReceivableNo || "-"}
                  </div>
                </div>
                <Alert
                  className="mt-3"
                  type="warning"
                  showIcon
                  message="当前订单已存在返费，申请退款时需要同步追回返费。退款审批通过后系统将自动生成对应应收账款。"
                />
              </div>
            ) : null}
            <Form form={form} layout="vertical">
              {refundable.needsOriginalInvoiceFile ? (
                <Alert
                  className="mb-4"
                  type="warning"
                  showIcon
                  message={
                    refundable.needsOriginalInvoiceNo
                      ? "该订单已开票，请填写原始发票号码并上传原发票文件后再提交退款审批"
                      : "该订单已开票，请上传原发票文件后再提交退款审批"
                  }
                />
              ) : null}
              {refundable.needsOriginalInvoiceNo ? (
                <>
                  <Form.Item
                    name="originalInvoiceNo"
                    label="原始发票号码"
                    rules={[
                      { required: true, message: "请填写原始发票号码" },
                      { max: 128, message: "原始发票号码不能超过128个字符" },
                    ]}
                  >
                    <Input placeholder="请输入原始发票号码" maxLength={128} />
                  </Form.Item>
                </>
              ) : null}
              <Form.Item
                name="refundMethod"
                label="退费方式"
                rules={[{ required: true, message: "请选择退费方式" }]}
              >
                <Radio.Group
                  optionType="button"
                  buttonStyle="solid"
                  options={[
                    { label: "全额退费", value: "FULL" },
                    { label: "按SKU退费", value: "BY_SKU" },
                    { label: "部分退费", value: "PARTIAL" },
                  ]}
                />
              </Form.Item>
              {refundMethod === "BY_SKU" ? (
                <>
                  <Form.Item
                    name="refundSkuItemIds"
                    label="可退SKU"
                    rules={[{ required: true, message: "请选择可退SKU" }]}
                  >
                    <Table<COrderRefundSkuItem>
                      rowKey="id"
                      size="small"
                      pagination={false}
                      columns={columns}
                      dataSource={refundable.skuItems}
                      rowSelection={{
                        selectedRowKeys: selectedSkuIds,
                        getCheckboxProps: (record) => ({
                          disabled:
                            toCent(record.amount) >
                            toCent(refundable.refundableAmount),
                        }),
                        onChange: (keys) =>
                          form.setFieldValue(
                            "refundSkuItemIds",
                            keys.map(Number),
                          ),
                      }}
                    />
                  </Form.Item>
                  {selectedSkuAmountExceeds ? (
                    <Alert
                      type="error"
                      showIcon
                      message="所选SKU退费金额不能超过订单可退金额"
                    />
                  ) : null}
                </>
              ) : null}
              <Form.Item
                name="refundAmount"
                label="退费金额"
                rules={[
                  { required: true, message: "请输入退费金额" },
                  {
                    validator: (_, value) => {
                      if (Number(value) <= 0) {
                        return Promise.reject(new Error("退费金额必须大于0"));
                      }
                      if (Number(value) > refundable.refundableAmount) {
                        return Promise.reject(
                          new Error("退费金额不能超过可退金额"),
                        );
                      }
                      return Promise.resolve();
                    },
                  },
                ]}
              >
                <InputNumber
                  className="w-full"
                  min={0.01}
                  precision={2}
                  disabled={refundMethod !== "PARTIAL"}
                  addonBefore="¥"
                />
              </Form.Item>
              <Form.Item
                name="refundReason"
                label="退费原因"
                rules={[
                  { required: true, message: "请填写退费原因" },
                  { max: 500, message: "退费原因不能超过500字" },
                ]}
              >
                <Input.TextArea rows={4} placeholder="请填写退费原因" />
              </Form.Item>
              <Form.Item
                name="attachmentFiles"
                label={
                  refundable.needsOriginalInvoiceFile
                    ? "退款附件/原发票文件"
                    : "退款附件"
                }
                rules={[
                  {
                    validator: (_, value: FileAsset[] | undefined) => {
                      if (
                        !refundable.needsOriginalInvoiceFile ||
                        hasUploadedFiles(value)
                      ) {
                        return Promise.resolve();
                      }
                      return Promise.reject(
                        new Error("已开票订单请上传原发票文件"),
                      );
                    },
                  },
                ]}
                extra={
                  refundable.needsOriginalInvoiceFile
                    ? "原发票文件会随退款附件进入审批资料"
                    : undefined
                }
              >
                <FileUploader
                  bizType="crm/refund-application"
                  buttonText={
                    refundable.needsOriginalInvoiceFile
                      ? "上传原发票文件"
                      : "上传附件"
                  }
                  maxCount={10}
                  visibility="PRIVATE"
                />
              </Form.Item>
              {refundable.hasRebate ? (
                <>
                  <Form.Item name="unableRecoverRebate" valuePropName="checked">
                    <Checkbox>无法追回返费</Checkbox>
                  </Form.Item>
                  {unableRecoverRebate ? (
                    <Form.Item
                      name="unableRecoverRebateFiles"
                      label="特殊说明文件"
                      rules={[
                        {
                          validator: (_, value: FileAsset[] | undefined) =>
                            value && value.length > 0
                              ? Promise.resolve()
                              : Promise.reject(new Error("请上传特殊说明文件")),
                        },
                      ]}
                    >
                      <FileUploader
                        bizType="crm/refund-rebate-recovery"
                        buttonText="上传特殊说明"
                        maxCount={5}
                        visibility="PRIVATE"
                      />
                    </Form.Item>
                  ) : null}
                </>
              ) : null}
              <Form.Item name="convertToRefundStudent" valuePropName="checked">
                <Checkbox>转为退费学员并将订单标记为订单失效</Checkbox>
              </Form.Item>
            </Form>
          </div>
        ) : null}
      </Spin>
    </Modal>
  );
}

export default RefundApplicationModal;
