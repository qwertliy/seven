import { useEffect, useMemo, useState } from "react";
import { Input, Text, View } from "@tarojs/components";
import { useRouter } from "@tarojs/taro";
import AppPage from "@/components/AppPage";
import InvoiceProgressDialog from "@/components/InvoiceProgressDialog";
import InvoiceRecordCard from "@/components/InvoiceRecordCard";
import StudentTabBar from "@/components/StudentTabBar";
import StudentPageHeader from "@/components/StudentPageHeader";
import StudentNotice from "@/components/StudentNotice";
import { fetchCurrentStudent } from "@/api/auth";
import {
  fetchStudentInvoiceOverview,
  resubmitStudentInvoiceApplication,
  submitStudentInvoiceApplication,
  type StudentInvoiceOrderSummary,
  type StudentInvoiceOverview,
  type StudentInvoiceRecord,
} from "@/api/service";
import type { StudentUser } from "@/types/auth";
import { getStorageText, navigateTo, ROUTES, showToast, STUDENT_PORTAL_SELECTED_ARCHIVE_KEY } from "@/utils/platform";

function money(value?: number | null) {
  return `¥${Number(value || 0).toFixed(2)}`;
}

type InvoicePane = "available" | "records";

type InvoiceTitleType = "PERSONAL" | "ENTERPRISE";

type SelectedArchive = {
  selectionTitle?: string;
  productName?: string;
  certificateName?: string;
};

function readSelectedArchive() {
  const raw = getStorageText(STUDENT_PORTAL_SELECTED_ARCHIVE_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as SelectedArchive;
  } catch {
    return null;
  }
}

/** Render the student invoice cards page. */
function InvoicePage() {
  const router = useRouter();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [overview, setOverview] = useState<StudentInvoiceOverview | null>(null);
  const [activePane, setActivePane] = useState<InvoicePane>("available");
  const [titleType, setTitleType] = useState<InvoiceTitleType>("PERSONAL");
  const [invoiceTitle, setInvoiceTitle] = useState("");
  const [taxNo, setTaxNo] = useState("");
  const [invoiceEmail, setInvoiceEmail] = useState("");
  const [currentStudent, setCurrentStudent] = useState<StudentUser | null>(null);
  const [submittingApply, setSubmittingApply] = useState(false);
  const [applyOpen, setApplyOpen] = useState(false);
  const [applyVisible, setApplyVisible] = useState(false);
  const [orderSelectOpen, setOrderSelectOpen] = useState(false);
  const [typeSelectOpen, setTypeSelectOpen] = useState(false);
  const [applyingSummary, setApplyingSummary] = useState<StudentInvoiceOrderSummary | null>(null);
  const [reapplyingRecord, setReapplyingRecord] = useState<StudentInvoiceRecord | null>(null);
  const [progressRecord, setProgressRecord] = useState<StudentInvoiceRecord | null>(null);
  const [feeDetailSummary, setFeeDetailSummary] = useState<StudentInvoiceOrderSummary | null>(null);
  const [feeDetailOpen, setFeeDetailOpen] = useState(false);
  const [autoApplyHandled, setAutoApplyHandled] = useState(false);
  const selectedArchive = useMemo(() => readSelectedArchive(), []);
  const targetOrderId = useMemo(() => {
    const rawOrderId = router.params.orderId ? Number(router.params.orderId) : NaN;
    return Number.isFinite(rawOrderId) && rawOrderId > 0 ? rawOrderId : undefined;
  }, [router.params.orderId]);
  const shouldAutoApply = router.params.apply === "1";

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    fetchStudentInvoiceOverview(targetOrderId)
      .then((data) => {
        if (!mounted) return;
        setOverview(data);
        setError("");
      })
      .catch((err: Error) => {
        if (!mounted) return;
        setError(err.message || "我的发票数据加载失败");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    let mounted = true;
    fetchCurrentStudent()
      .then((student) => {
        if (mounted) setCurrentStudent(student);
      })
      .catch(() => {
        if (mounted) setCurrentStudent(null);
      });
    return () => {
      mounted = false;
    };
  }, [targetOrderId]);

  useEffect(() => {
    if (!applyVisible || reapplyingRecord) return;
    if (!invoiceTitle.trim() && currentStudent?.studentName) {
      setInvoiceTitle(currentStudent.studentName);
    }
    if (!invoiceEmail.trim() && currentStudent?.email) {
      setInvoiceEmail(currentStudent.email);
    }
  }, [applyVisible, currentStudent, reapplyingRecord]);

  useEffect(() => {
    if (!shouldAutoApply || autoApplyHandled || loading || error || !overview) return;
    const targetSummary = targetOrderId
      ? (overview.summaries || []).find((item) => item.orderId === targetOrderId) || overview.summary
      : overview.summary;
    if (!targetSummary?.orderId) return;
    setAutoApplyHandled(true);
    setActivePane("available");
    if (targetSummary.canApply) {
      openApplySheet(targetSummary);
      return;
    }
    unavailable(targetSummary.applyMessage || "当前订单暂无可申请开票金额");
  }, [shouldAutoApply, autoApplyHandled, loading, error, overview, targetOrderId]);

  function unavailable(message: string) {
    setNotice(message);
    showToast(message);
  }

  function loadInvoiceOverview() {
    setLoading(true);
    return fetchStudentInvoiceOverview(targetOrderId)
      .then((data) => {
        setOverview(data);
        setError("");
      })
      .catch((err: Error) => {
        setError(err.message || "我的发票数据加载失败");
      })
      .finally(() => {
        setLoading(false);
      });
  }

  async function handleSubmitApply() {
    if (!activeApplySummary?.orderId) {
      unavailable("未找到可申请开票的订单");
      return;
    }
    if (!invoiceTitle.trim()) {
      unavailable("请输入发票抬头");
      return;
    }
    if (titleType === "ENTERPRISE" && !taxNo.trim()) {
      unavailable("请输入纳税人识别号");
      return;
    }
    if (!invoiceEmail.trim()) {
      unavailable("请输入收票邮箱");
      return;
    }
    const amount = reapplyingRecord?.invoiceAmount ?? availableAmount;
    if (amount <= 0) {
      unavailable("当前订单暂无可申请开票金额");
      return;
    }
    setSubmittingApply(true);
    try {
      const payload = {
        invoiceTitle: invoiceTitle.trim(),
        titleType,
        taxNo: titleType === "ENTERPRISE" ? taxNo.trim() : undefined,
        buyerEmail: invoiceEmail.trim(),
        invoiceContent: "培训费",
        requestedAmount: amount,
      };
      if (reapplyingRecord?.id) {
        await resubmitStudentInvoiceApplication(activeApplySummary.orderId, reapplyingRecord.id, payload);
      } else {
        await submitStudentInvoiceApplication(activeApplySummary.orderId, payload);
      }
      const successMessage = reapplyingRecord ? "开票申请已重新提交" : "开票申请已提交";
      setNotice(successMessage);
      showToast(successMessage);
      closeApplySheet();
      setActivePane("records");
      await loadInvoiceOverview();
    } catch (err) {
      unavailable(err instanceof Error ? err.message : "开票申请提交失败");
    } finally {
      setSubmittingApply(false);
    }
  }

  function switchPane(nextPane: InvoicePane) {
    if (nextPane === activePane) {
      return;
    }
    setActivePane(nextPane);
  }

  function openApplySheet(summary: StudentInvoiceOrderSummary) {
    if (!summary.canApply) {
      unavailable("当前不可申请开票");
      return;
    }
    setTitleType("PERSONAL");
    setInvoiceTitle(currentStudent?.studentName || "");
    setTaxNo("");
    setInvoiceEmail(currentStudent?.email || "");
    setApplyingSummary(summary);
    setReapplyingRecord(null);
    setOrderSelectOpen(false);
    setTypeSelectOpen(false);
    setApplyVisible(true);
    requestAnimationFrame(() => {
      setApplyOpen(true);
    });
  }

  function openReapplySheet(record: StudentInvoiceRecord) {
    const summary = invoiceSummaries.find((item) => item.orderId === record.orderId);
    if (!summary) {
      unavailable("未找到可重新申请的订单");
      return;
    }
    setTitleType(record.invoiceTitle && /^[\u4e00-\u9fa5A-Za-z\s]+$/.test(record.invoiceTitle) ? "PERSONAL" : "ENTERPRISE");
    setInvoiceTitle(record.invoiceTitle || "");
    setTaxNo("");
    setInvoiceEmail(record.buyerEmail || currentStudent?.email || "");
    setApplyingSummary(summary);
    setReapplyingRecord(record);
    setOrderSelectOpen(false);
    setTypeSelectOpen(false);
    setApplyVisible(true);
    requestAnimationFrame(() => {
      setApplyOpen(true);
    });
  }

  function checkInvoiceProgress(item: StudentInvoiceRecord) {
    setProgressRecord(item);
  }

  function openFeeDetail(summary: StudentInvoiceOrderSummary) {
    setFeeDetailSummary(summary);
    requestAnimationFrame(() => {
      setFeeDetailOpen(true);
    });
  }

  function closeFeeDetail() {
    setFeeDetailOpen(false);
    setTimeout(() => {
      setFeeDetailSummary(null);
    }, 180);
  }

  function closeApplySheet() {
    setApplyOpen(false);
    setTimeout(() => {
      setApplyVisible(false);
      setApplyingSummary(null);
      setReapplyingRecord(null);
      setSubmittingApply(false);
      setOrderSelectOpen(false);
      setTypeSelectOpen(false);
    }, 220);
  }

  const productName = selectedArchive?.selectionTitle || selectedArchive?.certificateName || selectedArchive?.productName || "当前报名服务";
  const rawInvoiceSummaries = overview?.summaries?.length ? overview.summaries : overview?.summary ? [overview.summary] : [];
  const invoiceSummaries = useMemo(
    () => rawInvoiceSummaries.map((summary, index) => ({ summary, index })).sort((left, right) => {
      if (left.summary.canApply !== right.summary.canApply) {
        return left.summary.canApply ? -1 : 1;
      }
      return left.index - right.index;
    }).map((item) => item.summary),
    [rawInvoiceSummaries],
  );
  const activeApplySummary = applyingSummary || overview?.summary || null;
  const activeProductName = activeApplySummary?.certificateName || activeApplySummary?.productName || productName;
  const availableAmount = activeApplySummary?.availableInvoiceAmount ?? overview?.summary?.availableInvoiceAmount ?? 0;
  const canApplyInvoice = Boolean(activeApplySummary?.canApply);
  const invoiceTypeOptions = [
    { label: "个人", value: "PERSONAL" as InvoiceTitleType },
    { label: "单位", value: "ENTERPRISE" as InvoiceTitleType },
  ];
  const invoiceTypeIndex = invoiceTypeOptions.findIndex((item) => item.value === titleType);
  const applyOrderOptions = useMemo(() => {
    const options = invoiceSummaries.filter((item) => item.canApply);
    if (activeApplySummary && !options.some((item) => item.orderId === activeApplySummary.orderId)) {
      return [activeApplySummary, ...options];
    }
    return options;
  }, [activeApplySummary, invoiceSummaries]);
  const activeOrderIndex = Math.max(0, applyOrderOptions.findIndex((item) => item.orderId === activeApplySummary?.orderId));
  const applyOrderLabels = applyOrderOptions.map((item) => `${item.orderNo || "订单"} · 可开票 ${money(item.availableInvoiceAmount)}`);
  const selectedInvoiceTypeLabel = invoiceTypeOptions[Math.max(0, invoiceTypeIndex)]?.label || "个人";
  const feeDetailItems = feeDetailSummary?.feeItems?.length ? feeDetailSummary.feeItems : [];
  const feeDetailPaidTotal = feeDetailItems.reduce((total, item) => total + Number(item.paidAmount || 0), 0);

  return (
    <AppPage className="invoice-page" showBack={false} title="我的发票">
      <StudentNotice message={notice} tone="info" onClose={() => setNotice("")} />
      <View className="invoice-shell">
        <View className="invoice-hero">
          <StudentPageHeader title="我的发票" />
          <View className="invoice-summary">
            <View className="invoice-summary-item">
              <Text className="invoice-summary-value">{money(overview?.summary.invoiceBaseAmount ?? overview?.summary.availableInvoiceAmount)}</Text>
              <Text className="invoice-summary-label">可开票基数</Text>
            </View>
            <View className="invoice-summary-item">
              <Text className="invoice-summary-value">{money(overview?.summary.issuedInvoiceAmount)}</Text>
              <Text className="invoice-summary-label">已开票</Text>
            </View>
            <View className="invoice-summary-item">
              <Text className="invoice-summary-value">{money(overview?.summary.availableInvoiceAmount)}</Text>
              <Text className="invoice-summary-label">剩余可开</Text>
            </View>
          </View>
        </View>

        <View className="invoice-content">
          <View className="invoice-segment-wrap">
            <View className="invoice-segment-shell">
              <View className="invoice-segment">
                <View className={`invoice-segment-item ${activePane === "available" ? "active" : ""}`} onClick={() => switchPane("available")}>
                  可开票
                </View>
                <View className={`invoice-segment-item ${activePane === "records" ? "active" : ""}`} onClick={() => switchPane("records")}>
                  申请记录
                </View>
              </View>
              <View className={`invoice-segment-underline ${activePane === "records" ? "records" : "available"}`} />
            </View>
          </View>

          {loading ? (
            <View className="invoice-empty-card">
              <Text className="invoice-empty-title">发票数据加载中...</Text>
              <Text className="invoice-empty-desc">正在同步学员的开票数据</Text>
            </View>
          ) : null}
          {!loading && error ? <View className="student-empty error">{error}</View> : null}

          <View className="invoice-pane-window">
            <View className={`invoice-pane-track ${activePane === "records" ? "records" : "available"}`}>
            <View className="invoice-pane">
              {invoiceSummaries.map((summary) => {
                const summaryProductName = summary.certificateName || summary.productName || "报名服务";
                const summaryPaymentStatusText = (summary.paidAmount || 0) > 0 ? "已支付" : "待支付";
                const summaryAvailableAmount = summary.availableInvoiceAmount || 0;
                const summaryBaseAmount = summary.invoiceBaseAmount ?? summary.availableInvoiceAmount ?? 0;
                return (
              <View key={summary.orderId} className="invoice-card">
                <View className="invoice-card-head">
                  <Text className="invoice-card-title">{summaryProductName}</Text>
                  <View className={`invoice-card-tag ${summary.canApply ? "green" : "gray"}`}>{summaryPaymentStatusText}</View>
                </View>
                <View className="invoice-detail-grid">
                  <View className="invoice-detail-row">
                    <Text className="invoice-detail-label">订单号</Text>
                    <Text className="invoice-detail-value">{summary.orderNo || "-"}</Text>
                  </View>
                  <View className="invoice-detail-row">
                    <Text className="invoice-detail-label">已收金额</Text>
                    <Text className="invoice-detail-value strong">{money(summary.paidAmount)}</Text>
                  </View>
                </View>
                <View className="invoice-amount-grid invoice-amount-grid-fixed">
                  <View className="invoice-amount-cell">
                    <Text className="invoice-amount-value">{money(summaryBaseAmount)}</Text>
                    <Text className="invoice-amount-label">可开票基数</Text>
                  </View>
                  <View className="invoice-amount-cell">
                    <Text className="invoice-amount-value muted">{money((summary.issuedInvoiceAmount || 0) + (summary.approvingInvoiceAmount || 0))}</Text>
                    <Text className="invoice-amount-label">已开+开票中</Text>
                  </View>
                  <View className="invoice-amount-cell primary">
                    <Text className="invoice-amount-value strong">{money(summaryAvailableAmount)}</Text>
                    <Text className="invoice-amount-label">剩余可开额</Text>
                  </View>
                </View>
                <View className="invoice-action-grid">
                  <View className={`invoice-action primary ${summary.canApply ? "" : "disabled"}`} onClick={summary.canApply ? () => openApplySheet(summary) : undefined}>
                    <Text>申请开票</Text>
                  </View>
                  <View className="invoice-action ghost" onClick={() => openFeeDetail(summary)}>
                    <Text>费用明细</Text>
                  </View>
                </View>
              </View>
                );
              })}
              {!loading && invoiceSummaries.length === 0 ? (
                <View className="invoice-empty-card">
                  <Text className="invoice-empty-title">暂无可开票产品</Text>
                  <Text className="invoice-empty-desc">当前账号未查询到可展示的购买产品</Text>
                </View>
              ) : null}
            </View>

            <View className="invoice-pane">
              <View className="invoice-section">
                {(overview?.items || []).map((item: StudentInvoiceRecord) => (
                  <InvoiceRecordCard
                    key={`${item.id}-${item.applicationNo}`}
                    item={item}
                    onView={() => unavailable("发票查看能力待接入")}
                    onCheckProgress={checkInvoiceProgress}
                    onModifyTitle={() => unavailable("修改抬头能力待接入")}
                    onResubmit={openReapplySheet}
                  />
                ))}
                {!loading && (overview?.items || []).length === 0 ? (
                  <View className="invoice-empty-card">
                    <Text className="invoice-empty-title">暂无申请记录</Text>
                    <Text className="invoice-empty-desc">您还没有提交过发票申请</Text>
                  </View>
                ) : null}
                </View>
              </View>
            </View>
          </View>
        </View>
      </View>
      {applyVisible ? (
        <View className={`invoice-sheet-mask ${applyOpen ? "open" : ""}`} onClick={closeApplySheet}>
          <View className={`invoice-sheet ${applyOpen ? "open" : ""}`} onClick={(event) => event.stopPropagation()}>
            <View className="invoice-sheet-head">
              <View className="invoice-sheet-title-block">
                <Text className="invoice-sheet-title">申请电子发票</Text>
              </View>
              <View className="invoice-sheet-close" onClick={closeApplySheet}>
                <Text className="invoice-sheet-close-icon">×</Text>
              </View>
            </View>
            <View className="invoice-sheet-body">
              <View className="invoice-apply-order-field">
                <Text className="invoice-apply-label compact">选择已支付订单</Text>
                <View className={`invoice-select ${orderSelectOpen ? "open" : ""}`}>
                  <View
                    className={`invoice-picker-field ${reapplyingRecord ? "disabled" : ""}`}
                    onClick={reapplyingRecord ? undefined : () => {
                      setOrderSelectOpen((value) => !value);
                      setTypeSelectOpen(false);
                    }}
                  >
                    <Text className="invoice-picker-text">{applyOrderLabels[activeOrderIndex] || "暂无可申请订单"}</Text>
                    <View className={`invoice-picker-arrow ${orderSelectOpen ? "open" : ""}`}>
                      <View className="invoice-picker-arrow-line left" />
                      <View className="invoice-picker-arrow-line right" />
                    </View>
                  </View>
                  {orderSelectOpen ? (
                    <View className="invoice-select-menu">
                      {applyOrderOptions.map((item, index) => (
                        <View
                          key={item.orderId}
                          className={`invoice-select-option ${index === activeOrderIndex ? "active" : ""}`}
                          onClick={() => {
                            setApplyingSummary(item);
                            setOrderSelectOpen(false);
                          }}
                        >
                          <View className="invoice-select-option-main">
                            <Text className="invoice-select-option-title">{item.orderNo || "订单"}</Text>
                            <Text className="invoice-select-option-desc">{item.certificateName || item.productName || "报名服务"}</Text>
                          </View>
                          <Text className="invoice-select-option-amount">{money(item.availableInvoiceAmount)}</Text>
                        </View>
                      ))}
                    </View>
                  ) : null}
                </View>
                <View className="invoice-eligible-card">
                  <Text className="invoice-eligible-title">本次可申请 {money(reapplyingRecord?.invoiceAmount ?? availableAmount)}</Text>
                  <Text className="invoice-eligible-desc">{activeProductName} · 订单 {activeApplySummary?.orderNo || "-"}</Text>
                </View>
              </View>
              <View className="invoice-apply-section">
                <View className="invoice-form-field">
                  <Text className="invoice-apply-label">发票类型<Text className="invoice-required">*</Text></Text>
                  <View className={`invoice-select ${typeSelectOpen ? "open" : ""}`}>
                    <View
                      className="invoice-picker-field"
                      onClick={() => {
                        setTypeSelectOpen((value) => !value);
                        setOrderSelectOpen(false);
                      }}
                    >
                      <Text className="invoice-picker-text">{selectedInvoiceTypeLabel}</Text>
                      <View className={`invoice-picker-arrow ${typeSelectOpen ? "open" : ""}`}>
                        <View className="invoice-picker-arrow-line left" />
                        <View className="invoice-picker-arrow-line right" />
                      </View>
                    </View>
                    {typeSelectOpen ? (
                      <View className="invoice-select-menu compact">
                        {invoiceTypeOptions.map((item) => (
                          <View
                            key={item.value}
                            className={`invoice-select-option ${item.value === titleType ? "active" : ""}`}
                            onClick={() => {
                              setTitleType(item.value);
                              setTypeSelectOpen(false);
                            }}
                          >
                            <Text className="invoice-select-option-title">{item.label}</Text>
                          </View>
                        ))}
                      </View>
                    ) : null}
                  </View>
                </View>
                <View className="invoice-form-field">
                  <Text className="invoice-apply-label">发票抬头<Text className="invoice-required">*</Text></Text>
                  <Input className="invoice-input" value={invoiceTitle} onInput={(event) => setInvoiceTitle(event.detail.value)} placeholder="请输入姓名或公司名称" />
                </View>
                {titleType === "ENTERPRISE" ? (
                  <View className="invoice-form-field">
                    <Text className="invoice-apply-label">纳税人识别号<Text className="invoice-required">*</Text></Text>
                    <Input className="invoice-input" value={taxNo} onInput={(event) => setTaxNo(event.detail.value)} placeholder="请输入纳税人识别号" />
                  </View>
                ) : null}
                <View className="invoice-form-field">
                  <Text className="invoice-apply-label">接收邮箱<Text className="invoice-required">*</Text></Text>
                  <Input className="invoice-input" value={invoiceEmail} onInput={(event) => setInvoiceEmail(event.detail.value)} placeholder="用于接收电子发票 PDF" />
                  <View className="invoice-email-tip">
                    <Text>电子发票将发送至该邮箱，</Text>
                    <Text className="invoice-email-link" onClick={() => void navigateTo(ROUTES.profile)}>绑定邮箱</Text>
                    <Text>后下次可自动带入，提交更快捷。</Text>
                  </View>
                </View>
              </View>
            </View>
            <View className="invoice-sheet-footer">
              <View
                className={`invoice-submit-button ${submittingApply || !canApplyInvoice ? "disabled" : ""}`}
                onClick={submittingApply || !canApplyInvoice ? undefined : () => void handleSubmitApply()}
              >
                <Text>{submittingApply ? "提交中..." : canApplyInvoice ? "提交申请" : "不可申请开票"}</Text>
              </View>
            </View>
          </View>
        </View>
      ) : null}
      {feeDetailSummary ? (
        <View className={`invoice-dialog-mask ${feeDetailOpen ? "open" : ""}`} onClick={closeFeeDetail}>
          <View className={`invoice-fee-dialog ${feeDetailOpen ? "open" : ""}`} onClick={(event) => event.stopPropagation()}>
            <View className="invoice-dialog-head">
              <View className="invoice-dialog-title-block">
                <Text className="invoice-dialog-title">费用明细</Text>
                <Text className="invoice-dialog-subtitle">{feeDetailSummary.orderNo || "订单"} · 已收金额组成</Text>
              </View>
              <View className="invoice-dialog-close" onClick={closeFeeDetail}>
                <Text className="invoice-dialog-close-icon">×</Text>
              </View>
            </View>
            <View className="invoice-fee-summary">
              <View className="invoice-fee-summary-item">
                <Text className="invoice-fee-summary-value">{money(feeDetailSummary.paidAmount)}</Text>
                <Text className="invoice-fee-summary-label">订单已收</Text>
              </View>
              <View className="invoice-fee-summary-item">
                <Text className="invoice-fee-summary-value">{money(feeDetailPaidTotal || feeDetailSummary.paidAmount)}</Text>
                <Text className="invoice-fee-summary-label">明细合计</Text>
              </View>
            </View>
            <View className="invoice-fee-list">
              {feeDetailItems.length ? feeDetailItems.map((item, index) => (
                <View key={`${item.id || index}-${item.componentName}`} className="invoice-fee-row">
                  <View className="invoice-fee-main">
                    <Text className="invoice-fee-name">{item.componentName || "费用项目"}</Text>
                    <Text className="invoice-fee-desc">费用金额 {money(item.amount)} · 已退 {money(item.refundedAmount || 0)}</Text>
                  </View>
                  <Text className="invoice-fee-paid">{money(item.paidAmount)}</Text>
                </View>
              )) : (
                <View className="invoice-fee-empty">
                  <Text>暂无费用明细，当前订单已收金额为 {money(feeDetailSummary.paidAmount)}</Text>
                </View>
              )}
            </View>
          </View>
        </View>
      ) : null}
      <InvoiceProgressDialog visible={Boolean(progressRecord)} record={progressRecord} onClose={() => setProgressRecord(null)} />
      <StudentTabBar active="mine" />
    </AppPage>
  );
}

export default InvoicePage;
