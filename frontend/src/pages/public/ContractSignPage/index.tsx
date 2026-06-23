import { useEffect, useState } from "react";
import { Alert, Button, Spin, message } from "antd";
import {
  createPublicCContractPaymentQrCode,
  fetchPublicCContractSigning,
  publicCContractPdfDownloadUrl,
  recordPublicCContractScroll,
  type PublicCContractSigning,
} from "@/api/crm";
import { formatCurrency } from "@/components/crm/crmShared";
import { formatDateTime } from "@/utils/date";
import ContractSignaturePanel from "./ContractSignaturePanel";
import "./index.css";

type ContractStep = "sign" | "payment";

/**
 * Render the public C-end contract signing page.
 */
function ContractSignPage() {
  const token = new URLSearchParams(window.location.search).get("token") || "";
  const [contract, setContract] = useState<PublicCContractSigning | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [readToEnd, setReadToEnd] = useState(false);
  const [paying, setPaying] = useState(false);
  const [activeStep, setActiveStep] = useState<ContractStep>("sign");
  const [messageApi, contextHolder] = message.useMessage();

  useEffect(() => {
    const load = async () => {
      if (!token) {
        setError("签署链接缺少 token");
        setLoading(false);
        return;
      }
      try {
        const nextContract = await fetchPublicCContractSigning(token);
        setContract(nextContract);
        setActiveStep(nextContract.signStatus === "SIGNED" ? "payment" : "sign");
      } catch (err) {
        setError(err instanceof Error ? err.message : "合同加载失败");
      } finally {
        setLoading(false);
      }
    };
    void load();
  }, [token]);

  useEffect(() => {
    const onScroll = () => {
      const bottom = window.innerHeight + window.scrollY >= document.body.scrollHeight - 80;
      if (bottom && !readToEnd) {
        setReadToEnd(true);
        void recordPublicCContractScroll(token).catch(() => undefined);
      }
    };
    window.addEventListener("scroll", onScroll);
    onScroll();
    return () => window.removeEventListener("scroll", onScroll);
  }, [readToEnd, token]);

  if (loading) {
    return (
      <div className="contract-sign-page contract-sign-loading">
        <Spin tip="正在加载合同" />
      </div>
    );
  }

  if (error || !contract) {
    return (
      <div className="contract-sign-page contract-sign-error">
        <Alert type="error" showIcon message="合同不可用" description={error || "合同不存在"} />
      </div>
    );
  }

  const signed = contract.signStatus === "SIGNED";
  const canPay = signed && contract.payable;
  const payableAmount = contract.unpaidAmount ?? contract.amount;
  const flowSteps = [
    { key: "sign" as const, title: "签署合同", desc: signed ? "已完成签署" : readToEnd ? "可进行手写签名" : "请先完整阅读合同" },
    {
      key: "payment" as const,
      title: "支付费用",
      desc: signed ? (contract.payable ? `待支付 ${formatCurrency(payableAmount)}` : "无需在线支付") : "签署后继续支付",
    },
  ];

  const handleSigned = (nextContract: PublicCContractSigning) => {
    setContract(nextContract);
    setActiveStep("payment");
    window.setTimeout(() => window.scrollTo({ top: 0, behavior: "smooth" }), 120);
  };

  const startPayment = async () => {
    setPaying(true);
    try {
      const payment = await createPublicCContractPaymentQrCode(token);
      const paymentUrl = payment.paymentUrl || payment.billQRCode;
      if (!paymentUrl) {
        throw new Error("支付链接生成失败，请联系工作人员");
      }
      window.location.href = paymentUrl;
    } catch (err) {
      messageApi.error(err instanceof Error ? err.message : "支付链接生成失败");
    } finally {
      setPaying(false);
    }
  };

  return (
    <div className="contract-sign-page">
      {contextHolder}
      <div className="contract-step-sticky">
        <section className="contract-flow" aria-label="合同签署流程">
          {flowSteps.map((step) => {
            const state = activeStep === step.key ? "active" : step.key === "sign" && signed ? "done" : "todo";
            return (
              <button
                type="button"
                className={`contract-flow-step contract-flow-step-${state}`}
                key={step.key}
                onClick={() => setActiveStep(step.key)}
              >
                <div className="contract-flow-marker">{step.key === "sign" ? 1 : 2}</div>
                <div className="contract-flow-copy">
                  <div className="contract-flow-title">{step.title}</div>
                  <div className="contract-flow-desc">{step.desc}</div>
                </div>
              </button>
            );
          })}
        </section>
      </div>
      <main className="contract-sign-main">
        {activeStep === "sign" ? (
          <>
            <article
              className="contract-paper"
              dangerouslySetInnerHTML={{ __html: contract.content }}
            />
            <ContractSignaturePanel
              token={token}
              contract={contract}
              readToEnd={readToEnd}
              onSigned={handleSigned}
            />
          </>
        ) : (
          <div className="contract-payment-stack">
            <section className="contract-summary-card">
              <div className="contract-sign-title">
                <div className="contract-sign-title-main">{contract.contractName}</div>
                <div className="contract-sign-title-sub">合同编号：{contract.contractNo}</div>
              </div>
              <div className="contract-summary-actions">
                <div className="contract-sign-status">
                  {signed ? `已签署：${formatDateTime(contract.signedAt)}` : "待签署"}
                </div>
                {signed ? (
                  <Button onClick={() => { window.location.href = publicCContractPdfDownloadUrl(token); }}>下载 PDF</Button>
                ) : null}
              </div>
            </section>
            <section className="contract-payment-panel">
              {signed ? (
                <>
                  <div>
                    <div className="contract-payment-title">
                      {contract.payable ? "合同已签署，可以继续完成支付" : "合同已签署，本订单无需在线支付"}
                    </div>
                    <div className="contract-payment-sub">
                      订单编号：{contract.orderNo || "-"} · {contract.payable ? `待支付金额：${formatCurrency(payableAmount)}` : "请等待工作人员后续跟进"}
                    </div>
                  </div>
                  {canPay ? (
                    <Button className="contract-payment-button" type="primary" size="large" loading={paying} onClick={startPayment}>
                      立即支付
                    </Button>
                  ) : null}
                </>
              ) : (
                <div>
                  <div className="contract-payment-title">请先完成合同签署</div>
                  <div className="contract-payment-sub">
                    完成手写签名并确认提交后，会自动进入支付步骤。
                  </div>
                </div>
              )}
            </section>
          </div>
        )}
      </main>
    </div>
  );
}

export default ContractSignPage;
