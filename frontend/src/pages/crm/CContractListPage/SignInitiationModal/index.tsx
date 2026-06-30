import { Button, Input, Modal, QRCode, Steps, message } from "antd";
import { publicCContractPdfDownloadUrl, type CContractSignInitiation } from "@/api/crm";
import PermissionControl from "@/components/auth/PermissionControl";
import { dateTimeOrDash } from "../../cCrmShared";

function tokenFromSignUrl(signUrl: string) {
  try {
    return new URL(signUrl).searchParams.get("token") || "";
  } catch {
    return new URLSearchParams(signUrl.split("?")[1] || "").get("token") || "";
  }
}
type SignInitiationModalProps = {
  value: CContractSignInitiation | null;
  onClose: () => void;
  onNextPayment?: () => void;
};

/**
 * Render the C-end contract signing QR code and link modal.
 */
function SignInitiationModal({ value, onClose, onNextPayment }: SignInitiationModalProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const signed = value?.contract.signStatus === "SIGNED";
  const signUrl = value?.signUrl || "";
  const canShowSignUrl = Boolean(signUrl);
  const signToken = signUrl ? tokenFromSignUrl(signUrl) : "";
  const canViewSignedContract = Boolean(signed && !canShowSignUrl && value?.contract.content);
  return (
    <Modal
      open={Boolean(value)}
      title="合同签署与付款"
      width={canViewSignedContract ? 980 : undefined}
      zIndex={1300}
      footer={null}
      onCancel={onClose}
    >
      {contextHolder}
      <div className="flex flex-col gap-4 py-2">
        <Steps
          current={signed ? 1 : 0}
          items={[
            {
              title: "签署合同",
              description: signed ? "合同已完成签署" : "请先扫码完成合同签署",
            },
            {
              title: "发起付款",
              description: signed ? "合同签署后可继续发起付款" : "签署完成后再进行付款",
            },
          ]}
        />
        {canShowSignUrl ? (
          <div className="flex flex-col items-center gap-4">
            <QRCode value={signUrl} size={220} />
                        <div className={signed ? "text-sm font-medium text-emerald-600" : "text-sm font-medium text-amber-600"}>
              签署状态：{signed ? "已签署" : "等待签署"}
            </div>
            {signed && signToken ? (
              <PermissionControl permission="crm:c-contract:download">
                <Button
                  type="primary"
                  onClick={() => { window.location.href = publicCContractPdfDownloadUrl(signToken); }}
                >
                  下载 PDF
                </Button>
              </PermissionControl>
            ) : null}
          </div>
        ) : canViewSignedContract ? (
          <div className="flex flex-col gap-3">
            <div className="rounded-[8px] border border-emerald-100 bg-emerald-50 p-3">
              <div className="text-sm font-medium text-emerald-700">合同已完成签署，仅支持查看签署后的合同文件</div>
              <div className="mt-1 text-xs text-emerald-700">
                合同编号：{value?.contract.contractNo || "-"} · 签署时间：{dateTimeOrDash(value?.contract.signedAt)}
              </div>
            </div>
            <div
              className="max-h-[58vh] overflow-auto rounded-[8px] border border-slate-200 bg-slate-100 p-4"
            >
              <div
                className="contract-admin-preview-paper mx-auto min-h-[720px] w-full max-w-[794px] rounded-[4px] border border-slate-200 bg-white px-8 py-8 text-[15px] leading-8 text-slate-900 shadow-sm md:px-[72px] md:py-[64px]"
                dangerouslySetInnerHTML={{ __html: value?.contract.content || "" }}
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
            </div>
            {onNextPayment ? (
              <div className="flex justify-end">
                <PermissionControl permission="crm:c-payment:create">
                  <Button type="primary" onClick={onNextPayment}>
                    下一步，继续发起付款
                  </Button>
                </PermissionControl>
              </div>
            ) : null}
          </div>
        ) : (
          <div className="rounded-[8px] border border-amber-100 bg-amber-50 p-4 text-center">
            <div className="text-base font-medium text-amber-700">暂无可查看的合同签署文件</div>
            <div className="mt-2 text-sm text-amber-700">请刷新合同信息后再试</div>
          </div>
        )}
        {canShowSignUrl ? (
          <>
            <div className="w-full rounded-[8px] bg-slate-50 p-3 text-sm text-slate-700">
              <div className="mb-2 font-medium">签署地址</div>
              <Input.TextArea readOnly autoSize value={signUrl} />
              <Button
                className="mt-3"
                type="primary"
                onClick={async () => {
                  if (!signUrl) return;
                  await navigator.clipboard.writeText(signUrl);
                  messageApi.success("签署地址已复制");
                }}
              >
                复制链接
              </Button>
            </div>
            <div className="text-xs text-slate-500">
              有效期至：{dateTimeOrDash(value?.expiresAt)}
            </div>
          </>
        ) : null}
      </div>
    </Modal>
  );
}

export default SignInitiationModal;
