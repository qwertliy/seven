import { useRef, useState, type PointerEvent } from "react";
import { Alert, Button, Checkbox, message } from "antd";
import {
  fetchPublicCContractSignatureUploadCredential,
  submitPublicCContractSignature,
  type PublicCContractSigning,
} from "@/api/crm";

type ContractSignaturePanelProps = {
  token: string;
  contract: PublicCContractSigning;
  readToEnd: boolean;
  onSigned: (contract: PublicCContractSigning) => void;
};

/**
 * Render the public contract signature form and submit flow.
 */
function ContractSignaturePanel({
  token,
  contract,
  readToEnd,
  onSigned,
}: ContractSignaturePanelProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [submitting, setSubmitting] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const drawingRef = useRef(false);
  const signed = contract.signStatus === "SIGNED";

  const getCanvasPoint = (event: PointerEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return { x: 0, y: 0 };
    const rect = canvas.getBoundingClientRect();
    return {
      x: ((event.clientX - rect.left) / rect.width) * canvas.width,
      y: ((event.clientY - rect.top) / rect.height) * canvas.height,
    };
  };

  const startDraw = (event: PointerEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;
    drawingRef.current = true;
    const point = getCanvasPoint(event);
    context.lineWidth = 3;
    context.lineCap = "round";
    context.strokeStyle = "#111827";
    context.beginPath();
    context.moveTo(point.x, point.y);
  };

  const draw = (event: PointerEvent<HTMLCanvasElement>) => {
    if (!drawingRef.current) return;
    const context = canvasRef.current?.getContext("2d");
    if (!context) return;
    const point = getCanvasPoint(event);
    context.lineTo(point.x, point.y);
    context.stroke();
  };

  const clearSignature = () => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;
    context.clearRect(0, 0, canvas.width, canvas.height);
  };

  const hasSignatureInk = () => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return false;
    const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;
    for (let index = 3; index < pixels.length; index += 4) {
      if (pixels[index] > 0) return true;
    }
    return false;
  };

  const uploadSignatureImage = async (file: File) => {
    const credential = await fetchPublicCContractSignatureUploadCredential({
      token,
      filename: file.name,
    });
    const formData = new FormData();
    formData.append("token", credential.token);
    formData.append("key", credential.key);
    formData.append("file", file, file.name);
    const response = await fetch(credential.uploadUrl, {
      method: "POST",
      body: formData,
    });
    if (!response.ok) {
      throw new Error("签名图片上传失败，请稍后重试");
    }
    return credential.url || credential.key;
  };

  const submit = async () => {
    if (!readToEnd) {
      messageApi.warning("请先阅读到合同底部");
      return;
    }
    if (!confirmed) {
      messageApi.warning("请确认已阅读并同意合同内容");
      return;
    }
    if (!hasSignatureInk()) {
      messageApi.warning("请在签名区域完成手写签名");
      return;
    }
    setSubmitting(true);
    try {
      let signatureImageUrl: string | undefined;
      if (canvasRef.current) {
        const blob = await new Promise<Blob | null>((resolve) =>
          canvasRef.current?.toBlob(resolve, "image/png"),
        );
        if (!blob) {
          throw new Error("手写签名生成失败");
        }
        const file = new File([blob], `signature-${Date.now()}.png`, {
          type: "image/png",
        });
        signatureImageUrl = await uploadSignatureImage(file);
      }
      const next = await submitPublicCContractSignature({
        token,
        signerName: contract.customerName || "签署人",
        signatureType: "HANDWRITING",
        signatureImageUrl,
        readConfirmed: confirmed,
      });
      onSigned(next);
      messageApi.success("合同签署成功");
    } catch (err) {
      messageApi.error(err instanceof Error ? err.message : "签署失败");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="contract-sign-panel">
      {contextHolder}
      {signed ? (
        <Alert type="success" showIcon message="合同已完成签署" />
      ) : (
        <div className="signature-panel-stack">
          <Alert
            type={readToEnd ? "success" : "info"}
            showIcon
            message={readToEnd ? "已阅读到合同底部" : "请阅读完整合同后签署"}
          />
          <div className="signature-field">
            <div className="signature-canvas-header">
              <label>手写签名</label>
              <Button size="small" onClick={clearSignature}>
                清除
              </Button>
            </div>
            <canvas
              ref={canvasRef}
              className="signature-canvas"
              width={720}
              height={220}
              onPointerDown={startDraw}
              onPointerMove={draw}
              onPointerUp={() => {
                drawingRef.current = false;
              }}
              onPointerLeave={() => {
                drawingRef.current = false;
              }}
            />
          </div>
          <Checkbox checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)}>
            我已阅读并同意本合同内容
          </Checkbox>
          <Button
            type="primary"
            block
            loading={submitting}
            disabled={!readToEnd || !confirmed}
            onClick={submit}
          >
            确认签署
          </Button>
        </div>
      )}
    </section>
  );
}

export default ContractSignaturePanel;
