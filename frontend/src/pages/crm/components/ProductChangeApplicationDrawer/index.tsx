import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { Alert, Button, Drawer, Form, Input, InputNumber, Space, message } from "antd";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import UserProfilePopover from "@/components/UserProfilePopover";
import {
  createCOrderProductChangeApplication,
  fetchCDealProductOptions,
  fetchMatchableFundLedgers,
  fetchPaymentBusinessSubjectOptions,
  fetchReceiptAccountOptions,
  previewCOrderProductChange,
  type BusinessSubjectItem,
  type CDealProductOption,
  type FinanceFundLedgerItem,
  type COrderItem,
  type COrderProductChangeApplication,
  type COrderProductChangePreview,
  type OptionItem,
  type ReceiptAccountItem,
} from "@/api/crm";
import { formatCurrency } from "@/components/crm/crmShared";
import { dealPayMethodOptions } from "../../cCrmShared";

type ProductChangeApplicationDrawerProps = {
  open: boolean;
  order: COrderItem | null;
  users: OptionItem[];
  defaultInternalReferrerId?: number;
  sourceKeyword?: string;
  onClose: () => void;
  onSuccess?: (item: COrderProductChangeApplication) => void;
};

type FormValues = {
  targetProductId?: number;
  internalReferrerId?: number;
  dealPrice?: number;
  discountAmount?: number;
  discountReason?: string;
  dealPayMethod?: "ONLINE" | "BANK_TRANSFER";
  businessSubjectId?: number;
  receiptAccountId?: number;
  fundLedgerId?: number;
  changeReason?: string;
  remark?: string;
};

function sourceDealPayMethod(order?: COrderItem | null): "ONLINE" | "BANK_TRANSFER" {
  if (order?.dealPayMethod === "BANK_TRANSFER" || order?.receiptAccountId || order?.receiptAccountSnapshot) {
    return "BANK_TRANSFER";
  }
  return "ONLINE";
}

function snapshotNumber(snapshot: Record<string, unknown> | undefined, key: string): number | undefined {
  const value = snapshot?.[key];
  return typeof value === "number" && Number.isFinite(value) ? value : undefined;
}

function sourcePaymentSubjectId(order?: COrderItem | null): number | undefined {
  if (!order) return undefined;
  if (sourceDealPayMethod(order) === "BANK_TRANSFER") {
    return snapshotNumber(order.receiptAccountSnapshot, "businessSubjectId") || order.paymentBusinessSubjectId;
  }
  return order.paymentBusinessSubjectId;
}

function pickBusinessSubjectId(subjects: BusinessSubjectItem[], order?: COrderItem | null, preferredSubjectId?: number): number | undefined {
  const sourceSubjectId = preferredSubjectId || sourcePaymentSubjectId(order);
  return (
    subjects.find((item) => item.id === sourceSubjectId)?.id ||
    subjects.find((item) => item.id === order?.paymentBusinessSubjectId)?.id ||
    subjects.find((item) => item.isDefault)?.id ||
    subjects[0]?.id
  );
}

function pickReceiptAccountId(accounts: ReceiptAccountItem[], order?: COrderItem | null): number | undefined {
  const sourceSubjectId = sourcePaymentSubjectId(order);
  const sourceSnapshot = order?.receiptAccountSnapshot;
  return (
    accounts.find((item) => item.id === order?.receiptAccountId)?.id ||
    accounts.find((item) => item.id === snapshotNumber(sourceSnapshot, "id"))?.id ||
    accounts.find((item) => sourceSnapshot?.accountNoMasked && item.accountNoMasked === sourceSnapshot.accountNoMasked)?.id ||
    accounts.find((item) => sourceSnapshot?.accountName && item.accountName === sourceSnapshot.accountName)?.id ||
    accounts.find((item) => sourceSubjectId && item.businessSubjectId === sourceSubjectId)?.id ||
    accounts.find((item) => item.isDefault)?.id ||
    accounts[0]?.id
  );
}

/**
 * Submit a product-change application for one paid C-end order.
 */
function ProductChangeApplicationDrawer({
  open,
  order,
  users,
  defaultInternalReferrerId,
  sourceKeyword,
  onClose,
  onSuccess,
}: ProductChangeApplicationDrawerProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [form] = Form.useForm<FormValues>();
  const [products, setProducts] = useState<CDealProductOption[]>([]);
  const [businessSubjects, setBusinessSubjects] = useState<BusinessSubjectItem[]>([]);
  const [receiptAccounts, setReceiptAccounts] = useState<ReceiptAccountItem[]>([]);
  const [fundLedgerOptions, setFundLedgerOptions] = useState<FinanceFundLedgerItem[]>([]);
  const [fundLedgerLoading, setFundLedgerLoading] = useState(false);
  const [preview, setPreview] = useState<COrderProductChangePreview | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const discountAmount = Number(Form.useWatch("discountAmount", form) || 0);
  const dealPrice = Number(Form.useWatch("dealPrice", form) || 0);
  const selectedDealPayMethod = Form.useWatch("dealPayMethod", form);
  const selectedBusinessSubjectId = Form.useWatch("businessSubjectId", form);
  const selectedReceiptAccountId = Form.useWatch("receiptAccountId", form);
  const selectedFundLedgerId = Form.useWatch("fundLedgerId", form);
  const isLowerTargetProduct = Boolean(
    preview && Number(preview.targetTotalAmount || 0) < Number(preview.sourceTotalAmount || 0),
  );
  const effectiveDealPrice = isLowerTargetProduct ? dealPrice : Number(preview?.dealPrice ?? preview?.targetTotalAmount ?? 0);
  const totalDiffAmount = preview ? effectiveDealPrice - Number(preview.sourceTotalAmount || 0) : 0;
  const discountLimit = Math.max(0, totalDiffAmount);
  const finalExtraPaymentAmount = Math.max(0, discountLimit - discountAmount);
  const refundAmount = Math.max(0, -totalDiffAmount);
  const shouldShowExtraPayment = discountLimit > 0 || finalExtraPaymentAmount > 0;
  const shouldShowRefund = refundAmount > 0;
  const settlementTone = shouldShowRefund ? "refund" : shouldShowExtraPayment ? "payment" : "flat";
  const settlementLabel = shouldShowRefund ? "需退款" : shouldShowExtraPayment ? "需补款" : "无需补退";
  const settlementAmount = shouldShowRefund ? refundAmount : shouldShowExtraPayment ? finalExtraPaymentAmount : 0;
  const originalDealPayMethod = sourceDealPayMethod(order);
  const sourceReceiptAccount = useMemo(
    () => receiptAccounts.find((item) => item.id === order?.receiptAccountId),
    [order?.receiptAccountId, receiptAccounts],
  );
  const originalPaymentSubjectId = sourcePaymentSubjectId(order) || sourceReceiptAccount?.businessSubjectId;
  const selectedReceiptAccount = useMemo(
    () => receiptAccounts.find((item) => item.id === selectedReceiptAccountId),
    [receiptAccounts, selectedReceiptAccountId],
  );
  const selectedPaymentSubjectId = selectedDealPayMethod === "BANK_TRANSFER"
    ? selectedReceiptAccount?.businessSubjectId
    : selectedBusinessSubjectId;
  const paymentSubjectChanged = Boolean(
    originalPaymentSubjectId && selectedPaymentSubjectId && selectedPaymentSubjectId !== originalPaymentSubjectId,
  );
  const originalPaymentSubjectName = originalDealPayMethod === "BANK_TRANSFER"
    ? order?.receiptAccountSnapshot?.businessSubjectName || sourceReceiptAccount?.businessSubjectName || order?.paymentBusinessSubjectName
    : order?.paymentBusinessSubjectName;

  useEffect(() => {
    if (!open) return;
    form.resetFields();
    form.setFieldsValue({ internalReferrerId: defaultInternalReferrerId, dealPayMethod: sourceDealPayMethod(order) });
    setPreview(null);
    setFundLedgerOptions([]);
    fetchCDealProductOptions({
      limit: 100,
      studentId: order?.studentId,
      phone: order?.phone,
      idCardNo: order?.idCardNo,
    })
      .then(setProducts)
      .catch((error) => messageApi.error(error instanceof Error ? error.message : "加载产品失败"));
    fetchPaymentBusinessSubjectOptions()
      .then((items) => {
        setBusinessSubjects(items);
        if (sourceDealPayMethod(order) !== "BANK_TRANSFER") {
          const businessSubjectId = pickBusinessSubjectId(items, order);
          if (businessSubjectId) {
            form.setFieldValue("businessSubjectId", businessSubjectId);
          }
        }
      })
      .catch(() => setBusinessSubjects([]));
    fetchReceiptAccountOptions()
      .then((items) => {
        setReceiptAccounts(items);
        if (sourceDealPayMethod(order) === "BANK_TRANSFER") {
          const receiptAccountId = pickReceiptAccountId(items, order);
          if (receiptAccountId) {
            form.setFieldValue("receiptAccountId", receiptAccountId);
          }
        }
      })
      .catch(() => setReceiptAccounts([]));
  }, [defaultInternalReferrerId, form, messageApi, open, order]);

  const productOptions = useMemo(
    () =>
      products
        .filter((item) => item.id !== order?.productId)
        .map((item) => ({
          label: `${item.productName}${item.salePrice ? ` / ${formatCurrency(Number(item.salePrice))}` : ""}`,
          value: item.id,
        })),
    [order?.productId, products],
  );

  const userOptions = useMemo(
    () => users.map((item) => ({ label: item.name, value: item.id })),
    [users],
  );
  const selectedFundLedger = useMemo(
    () => fundLedgerOptions.find((item) => item.id === selectedFundLedgerId),
    [fundLedgerOptions, selectedFundLedgerId],
  );

  useEffect(() => {
    if (!open || selectedDealPayMethod !== "BANK_TRANSFER" || !selectedReceiptAccountId) {
      setFundLedgerOptions([]);
      return;
    }
    setFundLedgerLoading(true);
    fetchMatchableFundLedgers({ receiptAccountId: selectedReceiptAccountId, page: 1, pageSize: 10 })
      .then((response) => setFundLedgerOptions(response.items))
      .catch(() => setFundLedgerOptions([]))
      .finally(() => setFundLedgerLoading(false));
  }, [open, selectedDealPayMethod, selectedReceiptAccountId]);

  const loadPreview = async (targetProductId?: number) => {
    if (!order || !targetProductId) {
      setPreview(null);
      return;
    }
    try {
      const nextPreview = await previewCOrderProductChange(order.id, targetProductId, sourceKeyword);
      setPreview(nextPreview);
      form.setFieldsValue({
        dealPrice: nextPreview.dealPrice ?? nextPreview.targetTotalAmount,
        discountAmount: 0,
        discountReason: undefined,
      });
    } catch (error) {
      setPreview(null);
      messageApi.error(error instanceof Error ? error.message : "计算差价失败");
    }
  };

  const submit = async () => {
    if (!order || !preview) return;
    const values = await form.validateFields();
    setSubmitting(true);
    try {
      const item = await createCOrderProductChangeApplication(order.id, {
        targetProductId: Number(values.targetProductId),
        internalReferrerId: values.internalReferrerId,
        dealPrice: isLowerTargetProduct ? Number(values.dealPrice) : undefined,
        discountAmount: discountLimit > 0 ? Number(values.discountAmount || 0) : 0,
        discountReason: discountLimit > 0 ? values.discountReason : undefined,
        changeReason: values.changeReason || "",
        dealPayMethod: finalExtraPaymentAmount > 0 ? values.dealPayMethod || "ONLINE" : undefined,
        businessSubjectId: finalExtraPaymentAmount > 0 && values.dealPayMethod !== "BANK_TRANSFER" ? values.businessSubjectId : undefined,
        receiptAccountId: finalExtraPaymentAmount > 0 && values.dealPayMethod === "BANK_TRANSFER" ? values.receiptAccountId : undefined,
        fundLedgerId: finalExtraPaymentAmount > 0 && values.dealPayMethod === "BANK_TRANSFER" ? values.fundLedgerId : undefined,
        sourceKeyword,
        remark: values.remark,
      });
      messageApi.success(
        finalExtraPaymentAmount > 0
          ? values.dealPayMethod === "BANK_TRANSFER"
            ? "产品变更申请已提交，请确认对公转账流水"
            : "产品变更申请已提交，请完成在线补款后发起审批"
          : "产品变更申请已提交",
      );
      onSuccess?.(item);
      onClose();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "提交产品变更失败");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Drawer
      open={open}
      title={order ? `变更产品 - ${order.orderNo}` : "变更产品"}
      width={880}
      onClose={onClose}
      extra={
        <Space>
          <Button onClick={onClose}>取消</Button>
          <PermissionControl permission="crm:c-order:product-change-apply">
            <Button type="primary" loading={submitting} disabled={!preview} onClick={() => void submit()}>
              提交申请
            </Button>
          </PermissionControl>
        </Space>
      }
    >
      {contextHolder}
      {order ? (
        <div className="space-y-4">
          <Form form={form} layout="vertical">
            <section className="rounded-[8px] border border-slate-200 bg-white p-4">
              <SectionHeader title="产品对比" subtitle={order.orderNo} />
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-[minmax(0,1fr)_44px_minmax(0,1fr)]">
                <ProductPanel
                  title="原订单"
                  productName={order.productName}
                  amountLabel="原订单金额"
                  amount={Number(order.amount || 0)}
                  tone="source"
                >
                  <InfoLine label="已收金额" value={formatCurrency(order.paidAmount)} />
                  <InfoLine
                    label="负责人"
                    value={<UserProfilePopover userId={order.ownerId} name={order.ownerName} />}
                  />
                </ProductPanel>
                <div className="hidden items-center justify-center lg:flex">
                  <div className="flex h-9 w-9 items-center justify-center rounded-full border border-slate-200 bg-slate-50 text-slate-500">
                    <i className="bi bi-arrow-right" />
                  </div>
                </div>
                <ProductPanel
                  title="目标产品"
                  productName={preview?.targetProductName || "待选择"}
                  amountLabel="目标产品价格"
                  amount={Number(preview?.targetTotalAmount || 0)}
                  tone="target"
                  muted={!preview}
                >
                  {preview ? (
                    <>
                      {isLowerTargetProduct ? (
                        <InfoLine label="成交价格" value={formatCurrency(effectiveDealPrice)} strong />
                      ) : null}
                      <InfoLine label="价格差额" value={formatCurrency(totalDiffAmount)} strong />
                    </>
                  ) : (
                    <InfoLine label="价格差额" value="-" />
                  )}
                </ProductPanel>
              </div>
            </section>

            <section className="rounded-[8px] border border-slate-200 bg-white p-4">
              <SectionHeader title="变更设置" subtitle="申请信息" />
              <div className="grid grid-cols-1 gap-x-3 md:grid-cols-2">
                <Form.Item name="targetProductId" label="目标产品" rules={[{ required: true, message: "请选择目标产品" }]}>
                  <Select
                    placeholder="请选择目标产品"
                    options={productOptions}
                    onChange={(value) => void loadPreview(Number(value))}
                  />
                </Form.Item>
                <Form.Item name="internalReferrerId" label="内部推荐员工" rules={[{ required: true, message: "请选择内部推荐员工" }]}>
                  <Select placeholder="请选择内部推荐员工" options={userOptions} allowClear />
                </Form.Item>
                {preview && isLowerTargetProduct ? (
                  <Form.Item
                    name="dealPrice"
                    label="成交价格"
                    rules={[
                      { required: true, message: "请输入成交价格" },
                      { type: "number", min: 0, message: "成交价格不能小于 0" },
                    ]}
                  >
                    <InputNumber
                      className="w-full"
                      min={0}
                      precision={2}
                      placeholder="请输入成交价格"
                    />
                  </Form.Item>
                ) : null}
                {preview && discountLimit > 0 ? (
                  <>
                    <Form.Item
                      name="discountAmount"
                      label="优惠抵扣金额"
                      rules={[
                        { type: "number", min: 0, message: "优惠抵扣金额不能小于 0" },
                        {
                          validator: (_, value) => {
                            if (Number(value || 0) > discountLimit) {
                              return Promise.reject(new Error("优惠抵扣金额不能超过产品差额"));
                            }
                            return Promise.resolve();
                          },
                        },
                      ]}
                    >
                      <InputNumber
                        className="w-full"
                        min={0}
                        max={discountLimit}
                        precision={2}
                        placeholder="请输入优惠抵扣金额"
                      />
                    </Form.Item>
                    <Form.Item
                      name="discountReason"
                      label="优惠原因"
                      rules={[
                        { max: 500, message: "优惠原因不能超过 500 字" },
                        {
                          validator: (_, value) => {
                            if (discountAmount > 0 && !String(value || "").trim()) {
                              return Promise.reject(new Error("请输入优惠原因"));
                            }
                            return Promise.resolve();
                          },
                        },
                      ]}
                    >
                      <Input placeholder="请输入优惠原因" />
                    </Form.Item>
                  </>
                ) : null}
                {preview && finalExtraPaymentAmount > 0 ? (
                  <>
                    <Form.Item
                      className="md:col-span-2"
                      name="dealPayMethod"
                      label="补款支付方式"
                      rules={[{ required: true, message: "请选择补款支付方式" }]}
                    >
                      <Select
                        searchMode="off"
                        placeholder="请选择补款支付方式"
                        options={dealPayMethodOptions().filter((item) => item.value !== "FREE_SERVICE")}
                        onChange={(value) => {
                          if (value === "BANK_TRANSFER") {
                            form.setFieldsValue({
                              businessSubjectId: undefined,
                              receiptAccountId: pickReceiptAccountId(receiptAccounts, order),
                              fundLedgerId: undefined,
                            });
                          } else {
                            form.setFieldsValue({
                              businessSubjectId: pickBusinessSubjectId(businessSubjects, order, originalPaymentSubjectId),
                              receiptAccountId: undefined,
                              fundLedgerId: undefined,
                            });
                          }
                        }}
                      />
                    </Form.Item>
                    <Alert
                      className="mb-3 md:col-span-2"
                      type={paymentSubjectChanged ? "warning" : "info"}
                      showIcon
                      message={
                        paymentSubjectChanged
                          ? "当前选择的支付主体与原订单不一致，后续将无法与原订单统一开票。"
                          : "已默认继承原订单支付方式和支付主体；如选择其他主体，将无法与原订单统一开票。"
                      }
                      description={originalPaymentSubjectName ? `原订单支付主体：${originalPaymentSubjectName}` : undefined}
                    />
                    {selectedDealPayMethod !== "BANK_TRANSFER" ? (
                      <Form.Item
                        className="md:col-span-2"
                        name="businessSubjectId"
                        label="支付主体"
                        rules={[{ required: true, message: "请选择支付主体" }]}
                      >
                        <Select
                          showSearch
                          placeholder="请选择在线支付主体"
                          disabled={businessSubjects.length === 0}
                          notFoundContent="暂无已配置在线支付的主体"
                          options={businessSubjects.map((item) => ({
                            value: item.id,
                            label: item.isDefault ? `${item.subjectName}（默认）` : item.subjectName,
                          }))}
                        />
                      </Form.Item>
                    ) : null}
                    {selectedDealPayMethod === "BANK_TRANSFER" ? (
                      <>
                        <Alert
                          className="mb-3 md:col-span-2"
                          type="info"
                          showIcon
                          message="对公转账可先提交申请，到账后再关联流水确认补款；如已到账，也可以直接选择收款流水。"
                        />
                        <Form.Item
                          className="md:col-span-2"
                          name="receiptAccountId"
                          label="到账账户"
                          rules={[{ required: true, message: "请选择到账账户" }]}
                        >
                          <Select
                            showSearch
                            placeholder="请选择对公转账到账账户"
                            onChange={() => form.setFieldsValue({ fundLedgerId: undefined })}
                            options={receiptAccounts.map((item) => ({
                              value: item.id,
                              label: `${item.accountName}${item.bankName ? ` / ${item.bankName}` : ""}（${item.accountNoMasked || "-"}）`,
                            }))}
                          />
                        </Form.Item>
                        <Form.Item className="md:col-span-2" name="fundLedgerId" label="关联收款流水（可选）">
                          <Select
                            showSearch
                            allowClear
                            loading={fundLedgerLoading}
                            placeholder="可选择未匹配或部分匹配的收款流水"
                            filterOption={false}
                            onSearch={(keyword) => {
                              if (!selectedReceiptAccountId) return;
                              fetchMatchableFundLedgers({
                                receiptAccountId: selectedReceiptAccountId,
                                keyword,
                                page: 1,
                                pageSize: 10,
                              })
                                .then((response) => setFundLedgerOptions(response.items))
                                .catch(() => setFundLedgerOptions([]));
                            }}
                            options={fundLedgerOptions.map((item) => ({
                              value: item.id,
                              label: `${item.ledgerNo} / ${formatCurrency(item.unsettledAmount)} / ${item.counterpartyName || "-"}`,
                            }))}
                          />
                        </Form.Item>
                        {selectedFundLedger ? (
                          <div className="md:col-span-2 rounded-[8px] border border-emerald-100 bg-emerald-50/70 px-3 py-3 text-xs text-slate-600">
                            <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
                              <span>流水金额：{formatCurrency(selectedFundLedger.amount)}</span>
                              <span>已匹配：{formatCurrency(selectedFundLedger.settledAmount)}</span>
                              <span className="font-semibold text-emerald-700">剩余可匹配：{formatCurrency(selectedFundLedger.unsettledAmount)}</span>
                            </div>
                          </div>
                        ) : null}
                      </>
                    ) : null}
                  </>
                ) : null}
                <Form.Item className="md:col-span-2" name="changeReason" label="变更原因" rules={[{ required: true, message: "请输入变更原因" }, { max: 500, message: "变更原因不能超过 500 字" }]}>
                  <Input.TextArea rows={3} placeholder="请输入变更原因" />
                </Form.Item>
                <Form.Item className="md:col-span-2" name="remark" label="备注" rules={[{ max: 1000, message: "备注不能超过 1000 字" }]}>
                  <Input.TextArea rows={2} placeholder="请输入备注" />
                </Form.Item>
              </div>
            </section>
          </Form>

          {preview ? (
            <section className="space-y-3 rounded-[8px] border border-slate-200 bg-white p-4">
              <SectionHeader title="结算结果" subtitle="多退少补" />
              <Alert
                type="info"
                showIcon
                message="变更差价按成交价格减原订单金额计算；未单独设置成交价格时默认使用目标产品价格。"
              />
              {preview.riskSnapshot?.messages?.length ? (
                <Alert
                  type="warning"
                  showIcon
                  message="产品变更风险提示"
                  description={
                    <div className="space-y-1">
                      {preview.riskSnapshot.messages.map((item) => (
                        <div key={item}>{item}</div>
                      ))}
                    </div>
                  }
                />
              ) : null}
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-[260px_minmax(0,1fr)]">
                <SettlementSummary
                  label={settlementLabel}
                  amount={settlementAmount}
                  tone={settlementTone}
                />
                <div className="grid grid-cols-1 gap-2 rounded-[8px] border border-slate-100 bg-slate-50/70 p-3 md:grid-cols-2">
                  <InfoLine label="原订单金额" value={formatCurrency(preview.sourceTotalAmount)} />
                  <InfoLine label="目标产品价格" value={formatCurrency(preview.targetTotalAmount)} />
                  {isLowerTargetProduct ? <InfoLine label="成交价格" value={formatCurrency(effectiveDealPrice)} strong /> : null}
                  <InfoLine label="价格差额" value={formatCurrency(totalDiffAmount)} strong />
                  {shouldShowExtraPayment ? (
                    <>
                      <InfoLine label="优惠前补款" value={formatCurrency(discountLimit)} tone="payment" />
                      <InfoLine label="优惠后补款" value={formatCurrency(finalExtraPaymentAmount)} tone="payment" />
                    </>
                  ) : null}
                  {shouldShowRefund ? <InfoLine label="需退款" value={formatCurrency(refundAmount)} tone="refund" /> : null}
                  <InfoLine label="业绩基数" value={formatCurrency(finalExtraPaymentAmount)} />
                  <InfoLine label="内部推荐员工" value="提交后按所选员工记录业绩" />
                </div>
              </div>
            </section>
          ) : null}
        </div>
      ) : null}
    </Drawer>
  );
}

function SectionHeader({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <div className="mb-3 flex items-center justify-between gap-3">
      <div className="text-sm font-semibold text-slate-900">{title}</div>
      {subtitle ? <div className="text-xs text-slate-500">{subtitle}</div> : null}
    </div>
  );
}

function ProductPanel({
  title,
  productName,
  amountLabel,
  amount,
  tone,
  muted = false,
  children,
}: {
  title: string;
  productName?: string;
  amountLabel: string;
  amount: number;
  tone: "source" | "target";
  muted?: boolean;
  children?: ReactNode;
}) {
  const accent = tone === "source" ? "border-slate-200 bg-slate-50" : "border-blue-100 bg-blue-50/50";
  const valueColor = tone === "source" ? "text-slate-900" : "text-blue-700";
  return (
    <div className={`rounded-[8px] border px-4 py-3 ${accent}`}>
      <div className="mb-2 flex items-center justify-between gap-3">
        <div className="text-xs font-semibold text-slate-500">{title}</div>
        <div className="text-xs text-slate-400">{amountLabel}</div>
      </div>
      <div className={`min-h-[44px] text-base font-semibold leading-6 ${muted ? "text-slate-400" : "text-slate-900"}`}>
        {productName || "-"}
      </div>
      <div className={`mt-3 text-2xl font-semibold ${muted ? "text-slate-400" : valueColor}`}>
        {muted ? "-" : formatCurrency(amount)}
      </div>
      {children ? <div className="mt-3 space-y-2 border-t border-white/80 pt-3">{children}</div> : null}
    </div>
  );
}

function InfoLine({
  label,
  value,
  strong = false,
  tone,
}: {
  label: string;
  value: ReactNode;
  strong?: boolean;
  tone?: "payment" | "refund";
}) {
  const toneClass = tone === "payment" ? "text-emerald-600" : tone === "refund" ? "text-rose-600" : "text-slate-900";
  return (
    <div className="flex min-h-[24px] items-center justify-between gap-3 text-sm">
      <span className="shrink-0 text-slate-500">{label}</span>
      <span className={`min-w-0 text-right ${strong ? "font-semibold" : ""} ${toneClass}`}>{value}</span>
    </div>
  );
}

function SettlementSummary({ label, amount, tone }: { label: string; amount: number; tone: "payment" | "refund" | "flat" }) {
  const toneClass =
    tone === "payment"
      ? "border-emerald-100 bg-emerald-50 text-emerald-700"
      : tone === "refund"
        ? "border-rose-100 bg-rose-50 text-rose-700"
        : "border-slate-200 bg-slate-50 text-slate-700";
  return (
    <div className={`flex min-h-[140px] flex-col justify-center rounded-[8px] border px-4 py-4 ${toneClass}`}>
      <div className="text-sm font-medium">{label}</div>
      <div className="mt-2 text-3xl font-semibold">{formatCurrency(amount)}</div>
      <div className="mt-3 text-xs opacity-80">最终结算金额</div>
    </div>
  );
}

export default ProductChangeApplicationDrawer;
