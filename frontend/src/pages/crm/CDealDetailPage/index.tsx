import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Button, Drawer, Empty, Form, Input, InputNumber, Modal, Spin, Tag, message } from "antd";
import { ArrowLeft, ShoppingCart } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import {
  confirmFinanceReceivableIncome,
  fetchCContractDetail,
  fetchCDealDetail,
  fetchFinanceReceivables,
  fetchReceivableMatchLedgers,
  signCContract,
  type CContractItem,
  type CContractSignInitiation,
  type CDealProductDetail,
  type COrderFeeItem,
  type COrderItem,
  type COrderSkuItem,
  type FinanceFundLedgerItem,
  type FinanceReceivableItem,
} from "@/api/crm";
import COrderStatusTag from "@/components/COrderStatusTag";
import PageHeader from "@/components/PageHeader";
import StatusTag from "@/components/StatusTag";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import StudentSkuPurchaseModal from "@/components/StudentSkuPurchaseModal";
import UserProfilePopover from "@/components/UserProfilePopover";
import { formatCurrency, getCOrderFeeStatusTag } from "@/components/crm/crmShared";
import PermissionControl from "@/components/auth/PermissionControl";
import FundLedgerExactSearch from "@/components/finance/FundLedgerExactSearch";
import SignInitiationModal from "@/pages/crm/CContractListPage/SignInitiationModal";
import {
  DELIVERY_TEMPLATE_LABELS,
  PRODUCT_TYPE_LABELS,
  SALES_CHANNEL_LABELS,
  SKU_CATEGORY_LABELS,
  SKU_ITEM_TYPE_LABELS,
} from "@/constants/product";
import { dateTimeOrDash, enumLabel, textOrDash } from "../cCrmShared";
import { canLinkCOrderReceivable, cOrderReceivableAmount } from "../cOrderActions";
import "@/styles/common.css";
import "./index.css";

type DetailItem = { label: string; value?: ReactNode };
type LabelMap = Record<string, string>;

const FEE_COMPONENT_TYPE_LABELS: LabelMap = {
  COURSE_FEE: "培训费",
  APPRAISAL_FEE: "鉴定费",
  MATERIAL_FEE: "资料费",
  SERVICE_FEE: "服务费",
  OTHER: "其他",
};

function labelOf(labels: LabelMap, value?: string) {
  if (!value) return "-";
  return labels[value] ?? value;
}

function DetailSection({
  title,
  children,
}: {
  title: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="c-deal-detail-section">
      <div className="c-deal-detail-section-title">{title}</div>
      {children}
    </section>
  );
}

function DetailGrid({ items }: { items: DetailItem[] }) {
  return (
    <div className="c-deal-detail-grid">
      {items.map((item) => (
        <div key={item.label}>
          <div className="c-deal-detail-label">{item.label}</div>
          <div className="c-deal-detail-value">{item.value || "-"}</div>
        </div>
      ))}
    </div>
  );
}

function EmptyBlock({ text }: { text: string }) {
  return (
    <div className="c-deal-detail-empty">
      <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={text} />
    </div>
  );
}

const CANCELLED_ORDER_STATUSES = new Set(["CANCELLED", "CANCELED"]);

function isVisibleRelatedSkuPurchase(sku: COrderSkuItem) {
  if (CANCELLED_ORDER_STATUSES.has(sku.purchaseOrderStatus || "")) return false;
  if (CANCELLED_ORDER_STATUSES.has(sku.purchasePaymentStatus || "")) return false;
  return true;
}

function OrderSkuSnapshotTable({ items }: { items: COrderSkuItem[] }) {
  if (!items.length) return <EmptyBlock text="暂无 SKU 明细" />;
  return (
    <div className="c-deal-detail-table">
      <table>
        <thead>
          <tr>
            <th>SKU</th>
            <th>编码</th>
            <th>分类</th>
            <th>交付</th>
            <th>数量</th>
            <th>金额</th>
            <th>补购订单</th>
            <th>权益状态</th>
          </tr>
        </thead>
        <tbody>
          {items.map((sku) => (
            <tr key={sku.id}>
              <td>{sku.skuName || "-"}</td>
              <td>{sku.skuCode || "-"}</td>
              <td>{labelOf(SKU_CATEGORY_LABELS, sku.category)}</td>
              <td>{labelOf(DELIVERY_TEMPLATE_LABELS, sku.deliveryTemplate)}</td>
              <td>{sku.quantity ?? 1}</td>
              <td>{formatCurrency(sku.amount)}</td>
              <td>{sku.purchaseOrderNo || "-"}</td>
              <td>
                <Tag color={sku.entitlementStatus === "ACTIVE" ? "green" : "blue"}>
                  {sku.entitlementStatus === "ACTIVE" ? "已开通" : sku.entitlementStatus === "CLOSED" ? "已关闭" : "待开通"}
                </Tag>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CDealDetailPage() {
  const { id } = useParams();
  const orderId = Number(id);
  const navigate = useNavigate();
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [order, setOrder] = useState<COrderItem | null>(null);
  const [feeItems, setFeeItems] = useState<COrderFeeItem[]>([]);
  const [contractPreview, setContractPreview] = useState<CContractItem | null>(null);
  const [contractLoading, setContractLoading] = useState(false);
  const [contractSigning, setContractSigning] = useState(false);
  const [signInitiation, setSignInitiation] = useState<CContractSignInitiation | null>(null);
  const [skuPurchaseOpen, setSkuPurchaseOpen] = useState(false);
  const [receivableModalOpen, setReceivableModalOpen] = useState(false);
  const [receivableLoading, setReceivableLoading] = useState(false);
  const [receivable, setReceivable] = useState<FinanceReceivableItem | null>(null);
  const [selectedLedger, setSelectedLedger] = useState<FinanceFundLedgerItem | null>(null);
  const [receivableConfirming, setReceivableConfirming] = useState(false);
  const [receivableForm] = Form.useForm<{ settledAmount?: number; remark?: string }>();

  const product: CDealProductDetail | undefined = order?.productDetail;
  const orderSkuItems = order?.skuItems ?? [];
  const relatedSkuPurchaseItems = (order?.relatedSkuPurchaseItems ?? []).filter(isVisibleRelatedSkuPurchase);
  const canLinkReceivable = canLinkCOrderReceivable(order);

  const loadData = useCallback(async () => {
    if (!Number.isFinite(orderId) || orderId <= 0) return;
    setLoading(true);
    try {
      const detail = await fetchCDealDetail(orderId);
      setOrder({
        ...detail.order,
        relatedSkuPurchaseItems: detail.relatedSkuPurchaseItems || [],
        questionEntitlementSnapshots: detail.questionEntitlementSnapshots || [],
      });
      setFeeItems(detail.feeItems || detail.order.feeItems || []);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载成交详情失败");
    } finally {
      setLoading(false);
    }
  }, [messageApi, orderId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const canStartContractSign = Boolean(
    !canLinkReceivable &&
      order?.contractId &&
      (order.contractStatus === "APPROVED" || order.contractStatus === "ACTIVE") &&
      order.signStatus !== "SIGNED",
  );

  async function openReceivableModal() {
    if (!order?.id) return;
    setReceivableModalOpen(true);
    setReceivableLoading(true);
    setSelectedLedger(null);
    receivableForm.setFieldsValue({ settledAmount: cOrderReceivableAmount(order), remark: undefined });
    try {
      const response = await fetchFinanceReceivables({
        orderId: order.id,
        receivableType: "C_ORDER",
        page: 1,
        pageSize: 10,
      });
      const target =
        response.items.find((item) => item.status !== "SETTLED" && Number(item.outstandingAmount || 0) > 0) ||
        null;
      setReceivable(target);
      if (target) {
        receivableForm.setFieldValue("settledAmount", Number(target.outstandingAmount || cOrderReceivableAmount(order)));
      }
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载应收失败");
    } finally {
      setReceivableLoading(false);
    }
  }

  async function loadReceivableLedgers(ledgerNo: string) {
    if (!receivable) return [];
    const response = await fetchReceivableMatchLedgers(receivable.id, {
      ledgerNo,
      page: 1,
      pageSize: 10,
    });
    return response.items;
  }

  async function submitReceivableLedger() {
    if (!receivable || !selectedLedger) {
      messageApi.warning("请选择要关联的到账流水");
      return;
    }
    const values = await receivableForm.validateFields();
    setReceivableConfirming(true);
    try {
      await confirmFinanceReceivableIncome(receivable.id, {
        fundLedgerId: selectedLedger.id,
        settledAmount: Number(values.settledAmount || 0),
        remark: values.remark,
      });
      messageApi.success("应收流水已关联");
      setReceivableModalOpen(false);
      setReceivable(null);
      setSelectedLedger(null);
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "关联流水失败");
    } finally {
      setReceivableConfirming(false);
    }
  }

  async function openContractPreview() {
    if (!order?.contractId) return;
    setContractLoading(true);
    try {
      setContractPreview(await fetchCContractDetail(order.contractId));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载合同预览失败");
    } finally {
      setContractLoading(false);
    }
  }

  async function startContractSign() {
    if (!order?.contractId) return;
    setContractSigning(true);
    try {
      const response = await signCContract(order.contractId);
      setSignInitiation(response);
      messageApi.success("签署链接已生成");
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "发起签署失败");
    } finally {
      setContractSigning(false);
    }
  }

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="成交详情" />
      <div className="c-deal-detail-backdrop">
        <div className="c-deal-detail-panel">
          <div className="c-deal-detail-panel-header">
            <div>
              <div className="c-deal-detail-title">{order?.orderNo || "成交订单详情"}</div>
              <div className="c-deal-detail-subtitle">
                {order ? `${order.customerName || "-"} / ${order.productName || "-"}` : "正在加载订单信息"}
              </div>
            </div>
            <div className="flex flex-wrap items-center justify-end gap-2">
              {canLinkReceivable ? (
                <PermissionControl permission="finance:receivable:confirm-income">
                  <Button type="primary" loading={receivableLoading} onClick={openReceivableModal}>
                    关联流水
                  </Button>
                </PermissionControl>
              ) : null}
              <Button icon={<ArrowLeft size={16} />} onClick={() => navigate("/crm/deals")}>
                返回列表
              </Button>
            </div>
          </div>

          <Spin spinning={loading}>
            {!order ? (
              <DetailSection title="成交详情">
                <EmptyBlock text="暂无成交详情" />
              </DetailSection>
            ) : (
              <>
                <DetailSection title="订单信息">
                  <DetailGrid
                    items={[
                      { label: "订单编号", value: order.orderNo },
                      {
                        label: "订单状态",
                        value: (
                          <COrderStatusTag
                            status={order.status}
                            refundStatus={order.refundStatus}
                            orderEffectStatus={order.orderEffectStatus}
                            orderEffectReason={order.orderEffectReason}
                            paidAmount={order.paidAmount}
                            refundedAmount={order.refundedAmount}
                            depositEnabled={order.depositEnabled}
                          />
                        ),
                      },
                      {
                        label: "支付状态",
                        value: (
                          <StatusTag
                            variant={order.paymentStatus === "PAID" ? "success" : order.paymentStatus === "FREE_SERVICE" ? "info" : "warning"}
                            label={enumLabel({}, "C_PAYMENT_STATUS", order.paymentStatus)}
                          />
                        ),
                      },
                      { label: "成交金额", value: formatCurrency(order.amount) },
                      { label: "定金金额", value: order.depositEnabled ? formatCurrency(order.depositAmount) : "-" },
                      { label: "已收金额", value: formatCurrency(order.paidAmount) },
                      { label: "已退金额", value: formatCurrency(order.refundedAmount) },
                      { label: "成交渠道", value: textOrDash(order.channelName) },
                      { label: "支付主体", value: textOrDash(order.paymentBusinessSubjectName) },
                      { label: "支付方式", value: enumLabel({}, "DEAL_PAY_METHOD", order.dealPayMethod) },
                      { label: "支付时间", value: dateTimeOrDash(order.paidAt) },
                      {
                        label: "负责人",
                        value: order.ownerId ? <UserProfilePopover userId={order.ownerId} name={order.ownerName} /> : textOrDash(order.ownerName),
                      },
                      { label: "创建时间", value: dateTimeOrDash(order.createdAt) },
                    ]}
                  />
                </DetailSection>

                <DetailSection title="客户信息">
                  <DetailGrid
                    items={[
                      {
                        label: "客户姓名",
                        value: <StudentProfilePopover studentId={order.studentId} name={order.customerName} phone={order.phone} />,
                      },
                      { label: "手机号", value: textOrDash(order.phone) },
                      { label: "身份证号", value: textOrDash(order.idCardNo) },
                      { label: "客户ID", value: order.customerId ? String(order.customerId) : "-" },
                      { label: "关联线索", value: order.leadId ? String(order.leadId) : "-" },
                      { label: "关联学员", value: order.studentId ? String(order.studentId) : "-" },
                    ]}
                  />
                </DetailSection>

                <DetailSection title="产品信息">
                  <DetailGrid
                    items={[
                      { label: "产品名称", value: textOrDash(product?.productName || order.productName) },
                      { label: "产品编码", value: textOrDash(product?.productCode) },
                      { label: "产品类型", value: labelOf(PRODUCT_TYPE_LABELS, product?.productType) },
                      { label: "销售渠道", value: labelOf(SALES_CHANNEL_LABELS, product?.salesChannel) },
                      { label: "证书", value: textOrDash(product?.certificateName || order.certificateName || order.certificateType) },
                      { label: "销售价", value: product?.salePrice ? formatCurrency(Number(product.salePrice)) : formatCurrency(order.amount) },
                      { label: "原价", value: product?.originalPrice ? formatCurrency(Number(product.originalPrice)) : "-" },
                      { label: "有效期", value: product?.validityDays ? `${product.validityDays}天` : "-" },
                      { label: "交付摘要", value: textOrDash(product?.deliverySummary) },
                    ]}
                  />
                </DetailSection>

                <DetailSection title="费用明细">
                  {feeItems.length ? (
                    <div className="c-deal-detail-table">
                      <table>
                        <thead>
                          <tr>
                            <th>费用项</th>
                            <th>费用类型</th>
                            <th>金额</th>
                            <th>已收</th>
                            <th>已退</th>
                            <th>计收入</th>
                            <th>状态</th>
                          </tr>
                        </thead>
                        <tbody>
                          {feeItems.map((item) => (
                            <tr key={item.id}>
                              <td>{item.componentName}</td>
                              <td>{labelOf(FEE_COMPONENT_TYPE_LABELS, item.componentType)}</td>
                              <td>{formatCurrency(item.amount)}</td>
                              <td>{formatCurrency(item.paidAmount)}</td>
                              <td>{formatCurrency(item.refundedAmount)}</td>
                              <td>{item.revenueIncluded ? "是" : "否"}</td>
                              <td>
                                {(() => {
                                  const statusTag = getCOrderFeeStatusTag(item);
                                  if (!statusTag) return "-";
                                  return <Tag color={statusTag.color}>{statusTag.label}</Tag>;
                                })()}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <EmptyBlock text="暂无费用明细" />
                  )}
                </DetailSection>

                <DetailSection title="合同信息">
                  <div className="mb-4 flex flex-wrap gap-2">
                    {order.contractId ? (
                      <PermissionControl permission="crm:c-contract:list">
                        <Button loading={contractLoading} onClick={openContractPreview}>
                          合同预览
                        </Button>
                      </PermissionControl>
                    ) : null}
                    {canStartContractSign ? (
                      <PermissionControl permission="crm:c-contract:sign">
                        <Button type="primary" loading={contractSigning} onClick={startContractSign}>
                          签署支付
                        </Button>
                      </PermissionControl>
                    ) : null}
                  </div>
                  <DetailGrid
                    items={[
                      { label: "合同编号", value: textOrDash(order.contractNo) },
                      { label: "合同状态", value: enumLabel({}, "C_CONTRACT_STATUS", order.contractStatus) },
                      { label: "签署状态", value: enumLabel({}, "C_SIGN_STATUS", order.signStatus) },
                      { label: "到账账户", value: order.receiptAccountSnapshot
                        ? [
                            order.receiptAccountSnapshot.accountName,
                            order.receiptAccountSnapshot.bankName,
                            order.receiptAccountSnapshot.accountNoMasked,
                          ].filter(Boolean).join(" / ")
                        : "-" },
                      { label: "备注", value: textOrDash(order.remark) },
                    ]}
                  />
                </DetailSection>

                <DetailSection
                  title={(
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <span>SKU 明细</span>
                      {order.certificateId && order.sourceType !== "SKU_SINGLE_PURCHASE" ? (
                        <PermissionControl permission="crm:c-order:sku-purchase:create">
                          <Button icon={<ShoppingCart size={16} />} onClick={() => setSkuPurchaseOpen(true)}>
                            购买单项服务
                          </Button>
                        </PermissionControl>
                      ) : null}
                    </div>
                  )}
                >
                  {order.sourceType === "SKU_SINGLE_PURCHASE" ? (
                    <OrderSkuSnapshotTable items={orderSkuItems} />
                  ) : product?.skuItems?.length || relatedSkuPurchaseItems.length ? (
                    <>
                      {product?.skuItems?.length ? (
                        <div className="c-deal-detail-table">
                          <table>
                            <thead>
                              <tr>
                                <th>SKU</th>
                                <th>编码</th>
                                <th>分类</th>
                                <th>类型</th>
                                <th>交付</th>
                                <th>数量</th>
                                <th>限制次数</th>
                              </tr>
                            </thead>
                            <tbody>
                              {product.skuItems.map((sku) => (
                                <tr key={sku.skuId}>
                                  <td>{sku.displayName || sku.skuName}</td>
                                  <td>{sku.skuCode || "-"}</td>
                                  <td>{labelOf(SKU_CATEGORY_LABELS, sku.category)}</td>
                                  <td>
                                    <Tag color={sku.skuItemType === "GIFT" ? "blue" : "green"}>
                                      {labelOf(SKU_ITEM_TYPE_LABELS, sku.skuItemType)}
                                    </Tag>
                                  </td>
                                  <td>{labelOf(DELIVERY_TEMPLATE_LABELS, sku.deliveryTemplate)}</td>
                                  <td>{sku.quantity ?? 1}</td>
                                  <td>{sku.limitCount ?? "-"}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      ) : null}
                      {relatedSkuPurchaseItems.length ? (
                        <div className="mt-3">
                          <div className="mb-2 text-sm font-semibold text-slate-900">补购 SKU</div>
                          <OrderSkuSnapshotTable items={relatedSkuPurchaseItems} />
                        </div>
                      ) : null}
                    </>
                  ) : (
                    <EmptyBlock text="暂无 SKU 明细" />
                  )}
                </DetailSection>
                <DetailSection title="订单题库权益">
                  {order?.questionEntitlementSnapshots?.length ? (
                    <div className="c-deal-detail-table">
                      <table>
                        <thead><tr><th>题库</th><th>权限类型</th><th>科目数</th><th>章节数</th><th>有效期</th></tr></thead>
                        <tbody>
                          {order.questionEntitlementSnapshots.map((item) => (
                            <tr key={item.id}>
                              <td>{item.questionBankName || "-"}</td>
                              <td>{item.questionScopeType === "SPRINT" ? "冲刺题" : item.questionScopeType === "BOTH" ? "普通题+冲刺题" : "普通题"}</td>
                              <td>{item.subjectIds.length}</td>
                              <td>{item.chapterIds.length}</td>
                              <td>{dateTimeOrDash(item.validFrom)} 至 {dateTimeOrDash(item.validTo)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : <EmptyBlock text="支付成功后生成题库权益快照" />}
                </DetailSection>
              </>
            )}
          </Spin>
        </div>
      </div>
      <Drawer
        open={Boolean(contractPreview)}
        title="电子合同预览"
        width={940}
        onClose={() => setContractPreview(null)}
      >
        <div
          className="contract-admin-preview-paper mx-auto min-h-[1123px] w-[794px] rounded-[4px] border border-slate-200 bg-white px-[72px] py-[74px] text-[16px] leading-8 text-slate-900 shadow-sm"
          dangerouslySetInnerHTML={{ __html: contractPreview?.content || "" }}
        />
        <style>
          {`
            .contract-admin-preview-paper .contract-signature-result {
              display: inline-flex;
              align-items: center;
              vertical-align: middle;
            }
            .contract-admin-preview-paper .contract-signature-result img {
              width: 120px;
              height: auto;
              max-height: 48px;
              object-fit: contain;
            }
          `}
        </style>
      </Drawer>
      <SignInitiationModal
        value={signInitiation}
        onClose={() => setSignInitiation(null)}
      />
      <StudentSkuPurchaseModal
        open={skuPurchaseOpen}
        order={order}
        onClose={() => setSkuPurchaseOpen(false)}
        onCreated={loadData}
      />
      <Modal
        destroyOnHidden
        open={receivableModalOpen}
        width={860}
        title="关联应收流水"
        okText="确认关联"
        cancelText="关闭"
        confirmLoading={receivableConfirming}
        onCancel={() => setReceivableModalOpen(false)}
        onOk={submitReceivableLedger}
      >
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 rounded-[8px] border border-slate-100 bg-slate-50 p-3 text-sm md:grid-cols-4">
            <div>
              <div className="text-xs text-slate-500">订单编号</div>
              <div className="mt-1 font-medium text-slate-800">{textOrDash(order?.orderNo)}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">已收金额</div>
              <div className="mt-1 font-medium text-slate-800">{formatCurrency(order?.paidAmount)}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">待收金额</div>
              <div className="mt-1 font-medium text-slate-800">{formatCurrency(receivable?.outstandingAmount ?? cOrderReceivableAmount(order))}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">到账账户</div>
              <div className="mt-1 font-medium text-slate-800">
                {order?.receiptAccountSnapshot
                  ? [
                      order.receiptAccountSnapshot.accountName,
                      order.receiptAccountSnapshot.bankName,
                      order.receiptAccountSnapshot.accountNoMasked,
                    ].filter(Boolean).join(" / ")
                  : "-"}
              </div>
            </div>
          </div>
          {receivable ? (
            <>
              <FundLedgerExactSearch
                value={selectedLedger}
                onChange={(ledger) => {
                  setSelectedLedger(ledger);
                  if (ledger) {
                    receivableForm.setFieldValue(
                      "settledAmount",
                      Math.min(Number(receivable.outstandingAmount || 0), Number(ledger.unsettledAmount || 0)),
                    );
                  }
                }}
                loadLedgers={loadReceivableLedgers}
                minUnsettledAmount={Number(receivable.outstandingAmount || 0)}
                emptyDescription="请输入完整流水号后搜索可关联应收流水"
              />
              <Form form={receivableForm} layout="vertical">
                <Form.Item label="关联金额" name="settledAmount" rules={[{ required: true, message: "请输入关联金额" }]}>
                  <InputNumber min={0.01} precision={2} className="w-full" placeholder="请输入关联金额" />
                </Form.Item>
                <Form.Item label="备注" name="remark" rules={[{ max: 500, message: "备注不能超过 500 个字符" }]}>
                  <Input.TextArea rows={3} placeholder="请输入备注" />
                </Form.Item>
              </Form>
            </>
          ) : (
            <Empty description={receivableLoading ? "正在加载应收" : "未找到该订单未结清的应收"} />
          )}
        </div>
      </Modal>
    </div>
  );
}

export default CDealDetailPage;
