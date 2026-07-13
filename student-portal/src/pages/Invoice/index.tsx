import { useEffect, useMemo, useState } from "react";
import { Input, Text, View } from "@tarojs/components";
import AppPage from "@/components/AppPage";
import InvoiceProgressDialog from "@/components/InvoiceProgressDialog";
import InvoiceRecordCard from "@/components/InvoiceRecordCard";
import StudentTabBar from "@/components/StudentTabBar";
import StudentPageHeader from "@/components/StudentPageHeader";
import StudentNotice from "@/components/StudentNotice";
import {
  fetchStudentInvoiceOverview,
  resubmitStudentInvoiceApplication,
  submitStudentInvoiceApplication,
  type StudentInvoiceOrderSummary,
  type StudentInvoiceOverview,
  type StudentInvoiceRecord,
} from "@/api/service";
import { getStorageText, showToast, STUDENT_PORTAL_SELECTED_ARCHIVE_KEY } from "@/utils/platform";

function money(value?: number | null) {
  return `¥${Number(value || 0).toFixed(2)}`;
}

function toMoneyNumber(value?: number | string | null) {
  const amount = Number(value);
  return Number.isFinite(amount) ? Math.round(amount * 100) / 100 : 0;
}

type InvoicePane = "available" | "records";

type InvoiceTitleType = "PERSONAL" | "ENTERPRISE";

type SelectedArchive = {
  selectionTitle?: string;
  productName?: string;
  certificateName?: string;
};

type InvoiceApplySheetOptions = {
  title: string;
};

const defaultApplySheetOptions: InvoiceApplySheetOptions = {
  title: "申请开票",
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
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [overview, setOverview] = useState<StudentInvoiceOverview | null>(null);
  const [activePane, setActivePane] = useState<InvoicePane>("available");
  const [titleType, setTitleType] = useState<InvoiceTitleType>("PERSONAL");
  const [invoiceTitle, setInvoiceTitle] = useState("");
  const [personIdNo, setPersonIdNo] = useState("");
  const [taxNo, setTaxNo] = useState("");
  const [invoiceEmail, setInvoiceEmail] = useState("");
  const [invoiceContent, setInvoiceContent] = useState("培训费");
  const [invoiceAmount, setInvoiceAmount] = useState("");
  const [submittingApply, setSubmittingApply] = useState(false);
  const [applyOpen, setApplyOpen] = useState(false);
  const [applyVisible, setApplyVisible] = useState(false);
  const [applySheetOptions, setApplySheetOptions] = useState<InvoiceApplySheetOptions>(defaultApplySheetOptions);
  const [applyingSummary, setApplyingSummary] = useState<StudentInvoiceOrderSummary | null>(null);
  const [reapplyingRecord, setReapplyingRecord] = useState<StudentInvoiceRecord | null>(null);
  const [progressRecord, setProgressRecord] = useState<StudentInvoiceRecord | null>(null);
  const selectedArchive = useMemo(() => readSelectedArchive(), []);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    fetchStudentInvoiceOverview()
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

  function unavailable(message: string) {
    setNotice(message);
    showToast(message);
  }

  function handleInvoiceAmountInput(value: string) {
    const normalizedValue = value.replace(/[^\d.]/g, "").replace(/(\..*)\./g, "$1");
    setInvoiceAmount(normalizedValue);
    const amount = toMoneyNumber(normalizedValue);
    if (amount > availableAmount) {
      unavailable(`申请金额不能超过剩余可开额 ${money(availableAmount)}`);
    }
  }

  function loadInvoiceOverview() {
    setLoading(true);
    return fetchStudentInvoiceOverview()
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
    if (titleType === "PERSONAL" && !personIdNo.trim()) {
      unavailable("请输入身份证号");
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
    const amount = toMoneyNumber(invoiceAmount);
    if (amount <= 0) {
      unavailable("请输入大于 0 的申请金额");
      return;
    }
    if (amount > availableAmount) {
      unavailable(`申请金额不能超过剩余可开额 ${money(availableAmount)}`);
      return;
    }
    setSubmittingApply(true);
    try {
      const payload = {
        invoiceTitle: invoiceTitle.trim(),
        titleType,
        taxNo: titleType === "ENTERPRISE" ? taxNo.trim() : undefined,
        personIdNo: titleType === "PERSONAL" ? personIdNo.trim() : undefined,
        buyerEmail: invoiceEmail.trim(),
        invoiceContent,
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
    setInvoiceTitle("");
    setPersonIdNo("");
    setTaxNo("");
    setInvoiceEmail("");
    setInvoiceContent("培训费");
    setApplyingSummary(summary);
    setReapplyingRecord(null);
    setApplySheetOptions(defaultApplySheetOptions);
    setInvoiceAmount(summary.availableInvoiceAmount ? String(toMoneyNumber(summary.availableInvoiceAmount)) : "");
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
    setPersonIdNo("");
    setTaxNo("");
    setInvoiceEmail(record.buyerEmail || "");
    setInvoiceContent("培训费");
    setApplyingSummary(summary);
    setReapplyingRecord(record);
    setApplySheetOptions({ title: "正在重新申请开票" });
    setInvoiceAmount(record.invoiceAmount ? String(toMoneyNumber(record.invoiceAmount)) : String(toMoneyNumber(summary.availableInvoiceAmount)));
    setApplyVisible(true);
    requestAnimationFrame(() => {
      setApplyOpen(true);
    });
  }

  function checkInvoiceProgress(item: StudentInvoiceRecord) {
    setProgressRecord(item);
  }

  function closeApplySheet() {
    setApplyOpen(false);
    setTimeout(() => {
      setApplyVisible(false);
      setApplyingSummary(null);
      setReapplyingRecord(null);
      setApplySheetOptions(defaultApplySheetOptions);
      setSubmittingApply(false);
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
  const activePaymentStatusText = (activeApplySummary?.paidAmount || 0) > 0 ? "已支付" : "待支付";
  const availableAmount = activeApplySummary?.availableInvoiceAmount ?? overview?.summary?.availableInvoiceAmount ?? 0;
  const baseAmount = activeApplySummary?.invoiceBaseAmount ?? overview?.summary?.invoiceBaseAmount ?? 0;
  const amountInputValue = toMoneyNumber(invoiceAmount);
  const amountError = amountInputValue > availableAmount ? `申请金额不可超过剩余可开额 ${money(availableAmount)}` : "";
  const contentOptions = ["培训费", "资料费", "培训服务"];
  const canApplyInvoice = Boolean(activeApplySummary?.canApply);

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
                  <View className="invoice-action ghost" onClick={() => unavailable("费用明细能力待接入")}>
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
              <Text className="invoice-sheet-title">申请开票</Text>
              <View className="invoice-sheet-close" onClick={closeApplySheet}>
                <Text className="invoice-sheet-close-icon">×</Text>
              </View>
            </View>
            <View className="invoice-sheet-body">
              <View className="invoice-card invoice-sheet-summary">
                <View className="invoice-card-head">
                  <Text className="invoice-card-title">{applySheetOptions.title}</Text>
                  <View className={`invoice-card-tag ${activeApplySummary?.canApply ? "green" : "gray"}`}>{activePaymentStatusText}</View>
                </View>
                <View className="invoice-detail-grid">
                  <View className="invoice-detail-row">
                    <Text className="invoice-detail-label">订单号</Text>
                    <Text className="invoice-detail-value">{activeApplySummary?.orderNo || "-"}</Text>
                  </View>
                  <View className="invoice-detail-row">
                    <Text className="invoice-detail-label">可开票基数</Text>
                    <Text className="invoice-detail-value strong">{money(baseAmount)}</Text>
                  </View>
                  <View className="invoice-detail-row">
                    <Text className="invoice-detail-label">剩余可开额</Text>
                    <Text className="invoice-detail-value strong">{money(availableAmount)}</Text>
                  </View>
                </View>
              </View>
              <View className="invoice-tip-card">
                <Text>默认不支持未收先开；可按剩余可开额多次拆分申请，累计开票金额不超过可开票基数。</Text>
              </View>
              <View className="invoice-form-grid">
                <View className="invoice-form-field">
                  <Text className="invoice-detail-label">抬头类型<Text className="invoice-required">*</Text></Text>
                  <View className="invoice-seg">
                    <View className={`invoice-seg-item ${titleType === "PERSONAL" ? "on" : ""}`} onClick={() => setTitleType("PERSONAL")}>
                      个人
                    </View>
                    <View className={`invoice-seg-item ${titleType === "ENTERPRISE" ? "on" : ""}`} onClick={() => setTitleType("ENTERPRISE")}>
                      企业
                    </View>
                  </View>
                </View>
                <View className="invoice-form-field">
                  <Text className="invoice-detail-label">发票抬头<Text className="invoice-required">*</Text></Text>
                  <Input className="invoice-input" value={invoiceTitle} onInput={(event) => setInvoiceTitle(event.detail.value)} placeholder="请输入姓名或公司名称" />
                </View>
                {titleType === "PERSONAL" ? (
                  <View className="invoice-form-field">
                    <Text className="invoice-detail-label">身份证号<Text className="invoice-required">*</Text></Text>
                    <Input className="invoice-input" value={personIdNo} onInput={(event) => setPersonIdNo(event.detail.value)} placeholder="请输入身份证号" />
                  </View>
                ) : null}
                {titleType === "ENTERPRISE" ? (
                  <View className="invoice-form-field">
                    <Text className="invoice-detail-label">纳税人识别号<Text className="invoice-required">*</Text></Text>
                    <Input className="invoice-input" value={taxNo} onInput={(event) => setTaxNo(event.detail.value)} placeholder="请输入纳税人识别号" />
                  </View>
                ) : null}
                <View className="invoice-form-field">
                  <Text className="invoice-detail-label">收票邮箱<Text className="invoice-required">*</Text></Text>
                  <Input className="invoice-input" value={invoiceEmail} onInput={(event) => setInvoiceEmail(event.detail.value)} placeholder="用于接收电子发票 PDF" />
                  <Text className="invoice-help">电子发票将发送至该邮箱。</Text>
                </View>
                <View className="invoice-form-field">
                  <Text className="invoice-detail-label">开票内容<Text className="invoice-required">*</Text></Text>
                  <View className="invoice-chip-row">
                    {contentOptions.map((item) => (
                      <View key={item} className={`invoice-chip ${invoiceContent === item ? "on" : ""}`} onClick={() => setInvoiceContent(item)}>
                        {item}
                      </View>
                    ))}
                  </View>
                  <Text className="invoice-help">仅可选择当前支持的开票内容。</Text>
                </View>
                <View className="invoice-form-field">
                  <Text className="invoice-detail-label">申请金额<Text className="invoice-required">*</Text></Text>
                  <Input
                    className="invoice-input"
                    type="digit"
                    value={invoiceAmount}
                    onInput={(event) => handleInvoiceAmountInput(event.detail.value)}
                    placeholder="请输入开票金额"
                  />
                  <Text className={`invoice-help ${amountError ? "error" : ""}`}>{amountError || `申请金额需 ≤ 剩余可开额 ${money(availableAmount)}。`}</Text>
                </View>
                <View className="invoice-form-field">
                  <Text className="invoice-detail-label">来源对象</Text>
                  <View className="invoice-source-box">
                    <Text className="invoice-source-title">{activeProductName}</Text>
                    <Text className="invoice-source-sub">订单号 {activeApplySummary?.orderNo || "-"}</Text>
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
      <InvoiceProgressDialog visible={Boolean(progressRecord)} record={progressRecord} onClose={() => setProgressRecord(null)} />
      <StudentTabBar active="mine" />
    </AppPage>
  );
}

export default InvoicePage;
