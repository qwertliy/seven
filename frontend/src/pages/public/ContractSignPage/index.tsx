import { useEffect, useState } from "react";
import { Alert, Button, Spin, message } from "antd";
import {
  createPublicCContractPaymentQrCode,
  fetchPublicCContractSigning,
  recordPublicCContractScroll,
  type PublicCContractSigning,
} from "@/api/crm";
import { formatCurrency } from "@/components/crm/crmShared";
import { formatDateTime } from "@/utils/date";
import ContractSignaturePanel from "./ContractSignaturePanel";
import "./index.css";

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
  const [messageApi, contextHolder] = message.useMessage();

  useEffect(() => {
    const load = async () => {
      if (!token) {
        setError("签署链接缺少 token");
        setLoading(false);
        return;
      }
      try {
        setContract(await fetchPublicCContractSigning(token));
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
      <header className="contract-sign-header">
        <div className="contract-sign-title">
          <div className="contract-sign-title-main">{contract.contractName}</div>
          <div className="contract-sign-title-sub">合同编号：{contract.contractNo}</div>
        </div>
        <div className="contract-sign-status">
          {signed ? `已签署：${formatDateTime(contract.signedAt)}` : "待签署"}
        </div>
        {signed ? (
          <Button onClick={() => window.print()}>
            下载 PDF
          </Button>
        ) : null}
      </header>
      <main className="contract-sign-main">
        <article
          className="contract-paper"
          dangerouslySetInnerHTML={{ __html: contract.content }}
        />
        <ContractSignaturePanel
          token={token}
          contract={contract}
          readToEnd={readToEnd}
          onSigned={setContract}
        />
        {canPay ? (
          <section className="contract-payment-panel">
            <div>
              <div className="contract-payment-title">合同已签署，可以继续完成支付</div>
              <div className="contract-payment-sub">
                订单编号：{contract.orderNo || "-"} · 待支付金额：{formatCurrency(payableAmount)}
              </div>
            </div>
            <Button className="contract-payment-button" type="primary" size="large" loading={paying} onClick={startPayment}>
              立即支付
            </Button>
          </section>
        ) : null}
      </main>
    </div>
  );
}

export default ContractSignPage;
