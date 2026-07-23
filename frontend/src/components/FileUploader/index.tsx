import { Avatar, Button, Image, Progress, Tag, Upload, message } from "antd";
import type { UploadProps } from "antd";
import { useEffect, useRef, useState } from "react";
import { CloudUpload } from "lucide-react";
import { sanitizeFileAssetsForSubmit, uploadFileToQiniu, type FileAsset } from "@/api/storage";
import useAuth from "@/components/auth/useAuth";
import FilePreviewModal from "@/components/FilePreviewModal";

type FileUploaderProps = {
  value?: FileAsset[];
  bizType: string;
  maxCount?: number;
  disabled?: boolean;
  buttonText?: string;
  triggerVariant?: "button" | "image" | "dropzone";
  showFileList?: boolean;
  accept?: string;
  visibility?: "PUBLIC" | "PRIVATE";
  previewBizType?: string;
  previewBizId?: number;
  onChange?: (files: FileAsset[]) => void;
  onUploadingChange?: (uploading: boolean) => void;
  maxSizeBytes?: number;
  sizeLimitText?: string;
};

function formatFileSize(size?: number) {
  if (!size) return "-";
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

function getFileExtension(file?: FileAsset | null) {
  const sources = [file?.type, file?.name, file?.key, file?.url, file?.previewUrl].filter(Boolean) as string[];
  for (const source of sources) {
    const normalized = source.split("?")[0];
    const match = normalized.match(/\.([a-zA-Z0-9]+)$/) || normalized.match(/\/([a-zA-Z0-9.+-]+)$/);
    const extension = match?.[1]?.toLowerCase().replace(/^x-/, "");
    if (extension) {
      if (extension.includes("jpeg")) return "jpg";
      if (extension.includes("png")) return "png";
      if (extension.includes("gif")) return "gif";
      if (extension.includes("webp")) return "webp";
      return extension;
    }
  }
  return "";
}

function isImageFile(file: FileAsset) {
  return Boolean(file.type?.startsWith("image/") || ["jpg", "jpeg", "png", "gif", "webp", "bmp"].includes(getFileExtension(file)));
}

function getFileMeta(file: FileAsset) {
  const extension = getFileExtension(file);
  if (extension === "pdf" || file.type === "application/pdf") {
    return { label: "PDF", icon: "bi-file-earmark-pdf", tone: "bg-rose-50 text-rose-600" };
  }
  if (["xls", "xlsx", "csv"].includes(extension)) {
    return { label: "表格", icon: "bi-file-earmark-spreadsheet", tone: "bg-emerald-50 text-emerald-600" };
  }
  if (["doc", "docx"].includes(extension)) {
    return { label: "Word", icon: "bi-file-earmark-word", tone: "bg-blue-50 text-blue-600" };
  }
  if (["ppt", "pptx"].includes(extension)) {
    return { label: "PPT", icon: "bi-file-earmark-ppt", tone: "bg-orange-50 text-orange-600" };
  }
  return { label: extension ? extension.toUpperCase() : "文件", icon: "bi-file-earmark-text", tone: "bg-slate-100 text-slate-600" };
}

function formatUploadedAt(value?: string) {
  if (!value) return "上传时间未知";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "上传时间未知";
  return date.toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
}

function fileAssetIdentity(file: FileAsset) {
  return file.key || file.url || file.previewUrl || file.name;
}

function getFilePreviewUrl(file: FileAsset) {
  return file.url || file.previewUrl;
}

/**
 * Upload files through the shared Qiniu storage flow.
 */
function FileUploader({
  value = [],
  bizType,
  maxCount = 10,
  disabled = false,
  buttonText = "上传文件",
  triggerVariant = "button",
  showFileList = true,
  accept,
  visibility = "PRIVATE",
  previewBizType,
  previewBizId,
  onChange,
  onUploadingChange,
  maxSizeBytes,
  sizeLimitText,
}: FileUploaderProps) {
  const { user } = useAuth();
  const [messageApi, contextHolder] = message.useMessage();
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [previewFile, setPreviewFile] = useState<FileAsset | null>(null);
  const latestValueRef = useRef<FileAsset[]>(value);
  const localPreviewUrlsRef = useRef<Record<string, string>>({});
  const [localPreviewUrls, setLocalPreviewUrls] = useState<Record<string, string>>({});

  useEffect(() => {
    latestValueRef.current = value;
  }, [value]);

  useEffect(() => {
    return () => {
      Object.values(localPreviewUrlsRef.current).forEach((url) => URL.revokeObjectURL(url));
      localPreviewUrlsRef.current = {};
    };
  }, []);

  useEffect(() => {
    onUploadingChange?.(uploading);
  }, [onUploadingChange, uploading]);

  const emitFiles = (files: FileAsset[]) => {
    latestValueRef.current = files;
    onChange?.(sanitizeFileAssetsForSubmit(files));
  };

  const getVisiblePreviewUrl = (file: FileAsset) => {
    return getFilePreviewUrl(file) || localPreviewUrls[fileAssetIdentity(file)] || "";
  };

  const withVisiblePreviewUrl = (file: FileAsset) => {
    const previewUrl = getVisiblePreviewUrl(file);
    return previewUrl && !file.previewUrl ? { ...file, previewUrl } : file;
  };

  const UploadControl = triggerVariant === "dropzone" ? Upload.Dragger : Upload;

  const uploadProps: UploadProps = {
    multiple: maxCount > 1,
    accept,
    showUploadList: false,
    disabled: disabled || uploading,
    customRequest: async ({ file, onSuccess, onError }) => {
      if (!(file instanceof File)) {
        onError?.(new Error("文件格式不正确"));
        return;
      }
      if (maxSizeBytes && file.size > maxSizeBytes) {
        const error = new Error(sizeLimitText || "文件超出大小限制");
        onError?.(error);
        messageApi.error(error.message);
        return;
      }
      setUploading(true);
      setProgress(25);
      try {
        const asset = await uploadFileToQiniu(
          file,
          bizType,
          visibility,
          user ? { id: user.id, name: user.realName || user.username, avatar: user.avatar } : undefined
        );
        const nextAsset: FileAsset = { ...asset, previewUrl: URL.createObjectURL(file) };
        localPreviewUrlsRef.current[fileAssetIdentity(nextAsset)] = nextAsset.previewUrl || "";
        setLocalPreviewUrls((current) => ({ ...current, [fileAssetIdentity(nextAsset)]: nextAsset.previewUrl || "" }));
        setProgress(100);
        const existingFiles = latestValueRef.current;
        const assetKey = fileAssetIdentity(nextAsset);
        const nextFiles =
          maxCount === 1
            ? [nextAsset]
            : existingFiles.some((item) => fileAssetIdentity(item) === assetKey)
              ? existingFiles
              : [...existingFiles, nextAsset].slice(0, maxCount);
        emitFiles(nextFiles);
        onSuccess?.(nextAsset);
      } catch (error) {
        onError?.(error instanceof Error ? error : new Error("文件上传失败"));
        messageApi.error(error instanceof Error ? error.message : "文件上传失败");
      } finally {
        setTimeout(() => setProgress(0), 300);
        setUploading(false);
      }
    },
  };

  const removeFile = (target: FileAsset) => {
    const targetKey = fileAssetIdentity(target);
    emitFiles(value.filter((item) => fileAssetIdentity(item) !== targetKey));
  };

  return (
    <div className="space-y-3">
      {contextHolder}
      <UploadControl {...uploadProps}>
        {triggerVariant === "dropzone" ? (
          <div className="flex min-h-[148px] w-full cursor-pointer flex-col items-center justify-center gap-2 rounded-[8px] border border-dashed border-slate-300 bg-white px-4 py-5 text-center transition hover:border-blue-400 hover:bg-blue-50">
            <CloudUpload size={30} className="text-slate-400" />
            <span className="text-sm text-slate-500">{buttonText}</span>
            {sizeLimitText ? <span className="text-xs text-slate-400">{sizeLimitText}</span> : null}
          </div>
        ) : triggerVariant === "image" ? (
          <button
            type="button"
            disabled={uploadProps.disabled}
            className="group relative flex w-full min-w-[140px] items-center justify-center overflow-hidden rounded-[8px] border border-dashed border-slate-300 bg-white text-left transition hover:border-blue-400 hover:bg-blue-50 disabled:cursor-not-allowed disabled:opacity-70"
          >
            {value.length && maxCount === 1 && getVisiblePreviewUrl(value[0]) ? (
              <>
                <Image
                  src={getVisiblePreviewUrl(value[0])}
                  alt={value[0].name}
                  width="100%"
                  height={120}
                  preview={false}
                  className="h-[120px] w-full object-cover"
                  fallback="data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs="
                />
                <span className="absolute inset-0 flex items-center justify-center bg-black/30 text-sm font-medium text-white opacity-0 transition group-hover:opacity-100">
                  点击修改
                </span>
              </>
            ) : (
              <span className="flex min-h-[120px] flex-col items-center justify-center gap-2 px-4 py-3 text-slate-500">
                <i className="bi bi-image text-2xl" />
                <span className="text-sm">{buttonText}</span>
              </span>
            )}
          </button>
        ) : (
          <Button disabled={uploadProps.disabled} icon={<i className="bi bi-cloud-arrow-up" />}>
            {value.length && maxCount === 1 ? "更换图片" : buttonText}
          </Button>
        )}
      </UploadControl>
      {progress > 0 ? <Progress percent={progress} size="small" /> : null}
      {showFileList ? (
        <div className="space-y-2">
          {value.map((file) => {
            const visiblePreviewUrl = getVisiblePreviewUrl(file);
            const canPreview = file.visibility === "PUBLIC" || Boolean(visiblePreviewUrl) || Boolean(previewBizType && previewBizId);
            const fileMeta = getFileMeta(file);
            const uploaderName = file.uploadedBy?.name || "未知上传人";
            const imageFile = isImageFile(file);
            return (
              <div
                key={fileAssetIdentity(file)}
                className="flex flex-col gap-3 rounded-[8px] border border-slate-200 bg-slate-50 px-3 py-3 md:flex-row md:items-center"
              >
                <button
                  type="button"
                  disabled={!canPreview}
                  className="flex min-w-0 flex-1 items-start gap-3 text-left disabled:cursor-default"
                  onClick={() => (canPreview ? setPreviewFile(withVisiblePreviewUrl(file)) : undefined)}
                >
                  {imageFile && visiblePreviewUrl ? (
                    <Image
                      src={visiblePreviewUrl}
                      alt={file.name}
                      width={40}
                      height={40}
                      preview={false}
                      className="rounded-[8px] object-cover"
                      fallback="data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs="
                    />
                  ) : (
                    <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-[8px] text-lg ${fileMeta.tone}`}>
                      <i className={`bi ${fileMeta.icon}`} />
                    </span>
                  )}
                  <span className="min-w-0">
                    <span className="flex flex-wrap items-center gap-2">
                      <span className="truncate text-sm font-medium text-slate-800 hover:text-blue-600">{file.name}</span>
                      <Tag>{fileMeta.label}</Tag>
                    </span>
                    <span className="mt-1 block text-xs text-slate-500">
                      {formatFileSize(file.size)} {formatUploadedAt(file.uploadedAt)}
                    </span>
                  </span>
                </button>
                <div className="flex items-center gap-2 md:min-w-[150px]">
                  <Avatar size={28} src={file.uploadedBy?.avatar}>
                    {uploaderName.slice(0, 1)}
                  </Avatar>
                  <span className="truncate text-xs text-slate-500">{uploaderName}</span>
                </div>
                {canPreview ? (
                  <Button size="small" type="link" onClick={() => setPreviewFile(withVisiblePreviewUrl(file))}>
                    查看
                  </Button>
                ) : null}
                <Button danger size="small" type="text" disabled={disabled} onClick={() => removeFile(file)}>
                  删除
                </Button>
              </div>
            );
          })}
        </div>
      ) : null}
      <FilePreviewModal open={Boolean(previewFile)} file={previewFile} bizType={previewBizType} bizId={previewBizId} onClose={() => setPreviewFile(null)} />
    </div>
  );
}

export default FileUploader;
