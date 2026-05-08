import { useEffect, useState } from "react";
import { Alert, Button, Spin } from "antd";
import {
  fetchPublicCContractSigning,
  recordPublicCContractScroll,
  type PublicCContractSigning,
} from "@/api/crm";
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

  return (
    <div className="contract-sign-page">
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
      </main>
    </div>
  );
}

export default ContractSignPage;
