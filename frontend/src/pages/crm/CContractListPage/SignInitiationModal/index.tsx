import { Button, Input, Modal, QRCode, message } from "antd";
import type { CContractSignInitiation } from "@/api/crm";
import { dateTimeOrDash } from "../../cCrmShared";

type SignInitiationModalProps = {
  value: CContractSignInitiation | null;
  onClose: () => void;
};

/**
 * Render the C-end contract signing QR code and link modal.
 */
function SignInitiationModal({ value, onClose }: SignInitiationModalProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const signed = value?.contract.signStatus === "SIGNED";
  return (
    <Modal open={Boolean(value)} title="合同签署" footer={null} onCancel={onClose}>
      {contextHolder}
      <div className="flex flex-col items-center gap-4 py-2">
        <QRCode value={value?.signUrl || ""} size={220} />
        <div className={signed ? "text-sm font-medium text-emerald-600" : "text-sm font-medium text-amber-600"}>
          签署状态：{signed ? "已签署" : "等待签署"}
        </div>
        <div className="w-full rounded-[8px] bg-slate-50 p-3 text-sm text-slate-700">
          <div className="mb-2 font-medium">签署地址</div>
          <Input.TextArea readOnly autoSize value={value?.signUrl} />
          <Button
            className="mt-3"
            type="primary"
            onClick={async () => {
              if (!value?.signUrl) return;
              await navigator.clipboard.writeText(value.signUrl);
              messageApi.success("签署地址已复制");
            }}
          >
            复制链接
          </Button>
        </div>
        <div className="text-xs text-slate-500">
          有效期至：{dateTimeOrDash(value?.expiresAt)}
        </div>
      </div>
    </Modal>
  );
}

export default SignInitiationModal;
