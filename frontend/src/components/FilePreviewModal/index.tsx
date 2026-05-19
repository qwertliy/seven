import { Button, Empty, Modal, Spin, message } from "antd";
import { useEffect, useState } from "react";
import { fetchFileAccessUrl, type FileAsset } from "@/api/storage";

type FilePreviewModalProps = {
  open: boolean;
  file?: FileAsset | null;
  bizType?: string;
  bizId?: number;
  onClose: () => void;
};

const imageExtensions = new Set(["jpg", "jpeg", "png", "gif", "webp", "bmp"]);
const officeExtensions = new Set(["doc", "docx", "xls", "xlsx", "ppt", "pptx"]);

function getFileExtension(file?: FileAsset | null) {
  const sources = [file?.type, file?.name, file?.key, file?.url].filter(Boolean) as string[];
  for (const source of sources) {
    const normalized = source.split("?")[0];
    const match = normalized.match(/\.([a-zA-Z0-9]+)$/) || normalized.match(/\/([a-zA-Z0-9.+-]+)$/);
    const extension = match?.[1]?.toLowerCase().replace(/^x-/, "");
    if (extension) {
      if (extension.includes("jpeg")) return "jpg";
      if (extension.includes("png")) return "png";
      if (extension.includes("gif")) return "gif";
      if (extension.includes("webp")) return "webp";
      if (extension.includes("pdf")) return "pdf";
      return extension;
    }
  }
  return "";
}

function getPreviewType(file?: FileAsset | null) {
  const extension = getFileExtension(file);
  const mimeType = file?.type || "";
  if (mimeType.startsWith("image/") || imageExtensions.has(extension)) {
    return "image";
  }
  if (mimeType === "application/pdf" || extension === "pdf") {
    return "pdf";
  }
  if (officeExtensions.has(extension)) {
    return "office";
  }
  return "unsupported";
}

function FilePreviewModal({
  open,
  file,
  bizType,
  bizId,
  onClose,
}: FilePreviewModalProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [accessUrl, setAccessUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const previewType = getPreviewType(file);

  useEffect(() => {
    if (!open) {
      setAccessUrl("");
      return;
    }
    if (file?.url) {
      setAccessUrl(file.url);
      return;
    }
    if (!open || !file?.key) {
      setAccessUrl("");
      return;
    }
    const loadAccessUrl = async () => {
      setLoading(true);
      try {
        const response = await fetchFileAccessUrl({
          key: file.key,
          visibility: file.visibility || "PRIVATE",
          expiresSeconds: 600,
          bizType,
          bizId,
        });
        setAccessUrl(response.url);
      } catch (error) {
        messageApi.error(
          error instanceof Error ? error.message : "获取文件访问地址失败"
        );
      } finally {
        setLoading(false);
      }
    };
    void loadAccessUrl();
  }, [bizId, bizType, file?.key, file?.visibility, messageApi, open]);

  const canInlinePreview = previewType === "image" || previewType === "pdf";

  return (
    <Modal
      destroyOnHidden
      open={open}
      title={
        <div className="min-w-0">
          <div className="truncate text-base font-semibold text-slate-900">
            {file?.name || "文件预览"}
          </div>
          <div className="mt-1 text-xs font-normal text-slate-500">
            {getFileExtension(file)?.toUpperCase() || "文件"} ·
            私有文件短时效授权访问
          </div>
        </div>
      }
      width="min(1120px, calc(100vw - 32px))"
      footer={
        <div className="flex justify-end gap-2">
          {accessUrl ? (
            <Button href={accessUrl} target="_blank" rel="noreferrer">
              授权下载
            </Button>
          ) : null}
          <Button type="primary" onClick={onClose}>
            关闭
          </Button>
        </div>
      }
      onCancel={onClose}
    >
      {contextHolder}
      <div className="h-[70vh] overflow-hidden rounded-[8px] border border-slate-200 bg-slate-50">
        {loading ? (
          <div className="flex h-full items-center justify-center">
            <Spin tip="正在获取临时访问地址" />
          </div>
        ) : null}
        {!loading && accessUrl && previewType === "image" ? (
          <div className="flex h-full items-center justify-center overflow-auto bg-slate-950/5 p-4">
            <img
              src={accessUrl}
              alt={file?.name}
              className="max-h-full max-w-full rounded-[8px] object-contain shadow-sm"
            />
          </div>
        ) : null}
        {!loading && accessUrl && previewType === "pdf" ? (
          <iframe
            title={file?.name}
            src={accessUrl}
            className="h-full w-full border-0 bg-white"
          />
        ) : null}
        {!loading && (!accessUrl || !canInlinePreview) ? (
          <div className="flex h-full items-center justify-center px-6 text-center">
            <Empty
              image={Empty.PRESENTED_IMAGE_SIMPLE}
              description={
                previewType === "office"
                  ? "Word / Excel / PPT 为内部私有文件，不使用第三方在线预览。请使用短时效授权下载后查看。"
                  : "当前文件类型暂不支持安全在线预览，请使用短时效授权下载后查看。"
              }
            />
          </div>
        ) : null}
      </div>
    </Modal>
  );
}

export default FilePreviewModal;
