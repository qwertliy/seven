import { Button, Empty, Modal, Spin, message } from "antd";
import { useEffect, useState } from "react";
import {
  fetchFileAccessUrl,
  fetchFilePreviewHtml,
  type FileAsset,
} from "@/api/storage";

type FilePreviewModalProps = {
  open: boolean;
  file?: FileAsset | null;
  bizType?: string;
  bizId?: number;
  onClose: () => void;
};

const imageExtensions = new Set(["jpg", "jpeg", "png", "gif", "webp", "bmp"]);
const officeExtensions = new Set(["doc", "docx", "xls", "xlsx", "ppt", "pptx"]);
const officeMimeTypes = new Map([
  ["application/msword", "doc"],
  ["application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"],
  ["application/vnd.ms-excel", "xls"],
  ["application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"],
  ["application/vnd.ms-powerpoint", "ppt"],
  ["application/vnd.openxmlformats-officedocument.presentationml.presentation", "pptx"],
]);

function getFileExtension(file?: FileAsset | null) {
  const sources = [file?.name, file?.key, file?.url].filter(Boolean) as string[];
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
  const mimeType = file?.type?.toLowerCase() || "";
  if (mimeType.startsWith("image/")) {
    if (mimeType.includes("jpeg")) return "jpg";
    if (mimeType.includes("png")) return "png";
    if (mimeType.includes("gif")) return "gif";
    if (mimeType.includes("webp")) return "webp";
    if (mimeType.includes("bmp")) return "bmp";
    return "image";
  }
  if (mimeType === "application/pdf") {
    return "pdf";
  }
  if (officeMimeTypes.has(mimeType)) {
    return officeMimeTypes.get(mimeType) || "";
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
  if (officeExtensions.has(extension) || officeMimeTypes.has(mimeType.toLowerCase())) {
    return "office";
  }
  return "unsupported";
}

function isOfficePreview(file?: FileAsset | null) {
  return getPreviewType(file) === "office";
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
  const [previewHtml, setPreviewHtml] = useState("");
  const [loading, setLoading] = useState(false);
  const previewType = getPreviewType(file);

  useEffect(() => {
    if (!open) {
      setAccessUrl("");
      setPreviewHtml("");
      return;
    }
    if (!open || !file?.key) {
      setAccessUrl("");
      setPreviewHtml("");
      return;
    }
    const loadAccessUrl = async () => {
      setLoading(true);
      try {
        if (isOfficePreview(file)) {
          const html = await fetchFilePreviewHtml({
            key: file.key,
            filename: file.name,
            visibility: file.visibility || "PRIVATE",
            expiresSeconds: 600,
            bizType,
            bizId,
          });
          setPreviewHtml(html);
          if (file.url) {
            setAccessUrl(file.url);
          } else {
            const response = await fetchFileAccessUrl({
              key: file.key,
              visibility: file.visibility || "PRIVATE",
              expiresSeconds: 600,
              bizType,
              bizId,
            });
            setAccessUrl(response.url);
          }
        } else {
          if (file.url) {
            setAccessUrl(file.url);
          } else {
            const response = await fetchFileAccessUrl({
              key: file.key,
              visibility: file.visibility || "PRIVATE",
              expiresSeconds: 600,
              bizType,
              bizId,
            });
            setAccessUrl(response.url);
          }
          setPreviewHtml("");
        }
      } catch (error) {
        setAccessUrl("");
        setPreviewHtml("");
        messageApi.error(
          error instanceof Error ? error.message : "获取文件访问地址失败"
        );
      } finally {
        setLoading(false);
      }
    };
    void loadAccessUrl();
  }, [bizId, bizType, file?.key, file?.name, file?.type, file?.url, file?.visibility, messageApi, open, previewType]);

  const hasPreviewHtml = Boolean(previewHtml);
  const shouldShowFallback =
    !loading &&
    !(
      (previewType === "image" && accessUrl) ||
      (previewType === "pdf" && accessUrl) ||
      (previewType === "office" && hasPreviewHtml)
    );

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
        {!loading && hasPreviewHtml && previewType === "office" ? (
          <iframe
            title={file?.name}
            srcDoc={previewHtml}
            className="h-full w-full border-0 bg-white"
          />
        ) : null}
        {!loading && accessUrl && previewType === "pdf" ? (
          <iframe
            title={file?.name}
            src={accessUrl}
            className="h-full w-full border-0 bg-white"
          />
        ) : null}
        {shouldShowFallback ? (
          <div className="flex h-full items-center justify-center px-6 text-center">
            <Empty
              image={Empty.PRESENTED_IMAGE_SIMPLE}
              description={
                previewType === "office"
                  ? "Word / Excel / PPT 已转换为在线预览。若渲染失败，可使用授权下载查看。"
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
