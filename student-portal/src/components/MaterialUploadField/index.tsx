import { useRef } from "react";
import { Button, ImageUploader, Toast } from "antd-mobile";
import type { ImageUploadItem } from "antd-mobile";
import { FileText, Trash2, Upload } from "lucide-react";
import { uploadFileToQiniu } from "@/api/storage";
import type { FileAsset, MaterialField } from "@/types/material";

type MaterialUploadFieldProps = {
  field: MaterialField;
  value: FileAsset[];
  disabled?: boolean;
  onChange: (value: FileAsset[]) => void;
  onBusyChange?: (busy: boolean) => void;
};

function maxUploadCount(field: MaterialField) {
  return field.fieldType === "IMAGE" ? 5 : 10;
}

function toImageUploadItem(file: FileAsset): ImageUploadItem {
  return {
    key: file.key,
    url: file.url || "",
    extra: file,
  };
}

function toFileAsset(item: ImageUploadItem): FileAsset {
  return item.extra as FileAsset;
}

function readableFileSize(size?: number) {
  if (!size) return "";
  if (size < 1024 * 1024) return `${Math.max(1, Math.round(size / 1024))}KB`;
  return `${(size / 1024 / 1024).toFixed(1)}MB`;
}

/** Render mobile material upload control backed by Qiniu credentials. */
function MaterialUploadField({ field, value, disabled = false, onChange, onBusyChange }: MaterialUploadFieldProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const limit = maxUploadCount(field);

  async function uploadOne(file: File) {
    onBusyChange?.(true);
    try {
      const uploaded = await uploadFileToQiniu(file, field.fieldCode);
      return uploaded;
    } finally {
      onBusyChange?.(false);
    }
  }

  async function handleAttachmentFiles(files: FileList | null) {
    if (!files?.length || disabled) return;
    const incoming = Array.from(files);
    if (value.length + incoming.length > limit) {
      Toast.show(`最多上传${limit}个附件`);
      return;
    }
    onBusyChange?.(true);
    try {
      const uploaded = await Promise.all(incoming.map((file) => uploadFileToQiniu(file, field.fieldCode)));
      onChange([...value, ...uploaded]);
    } catch (error) {
      Toast.show(error instanceof Error ? error.message : "附件上传失败");
    } finally {
      onBusyChange?.(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  }

  if (field.fieldType === "IMAGE") {
    return (
      <ImageUploader
        value={value.map(toImageUploadItem)}
        maxCount={limit}
        multiple
        accept="image/*"
        disableUpload={disabled}
        showUpload={!disabled}
        deletable={!disabled}
        columns={3}
        upload={async (file) => {
          const uploaded = await uploadOne(file);
          return {
            key: uploaded.key,
            url: uploaded.url || URL.createObjectURL(file),
            extra: uploaded,
          };
        }}
        onChange={(items) => onChange(items.map(toFileAsset).filter(Boolean))}
        onCountExceed={() => Toast.show(`最多上传${limit}张图片`)}
      />
    );
  }

  return (
    <div className="attachment-uploader">
      <Button
        block
        fill="outline"
        color="primary"
        disabled={disabled || value.length >= limit}
        onClick={() => fileInputRef.current?.click()}
      >
        <Upload size={16} />
        上传文件
      </Button>
      <input
        ref={fileInputRef}
        type="file"
        multiple
        hidden
        disabled={disabled}
        onChange={(event) => void handleAttachmentFiles(event.target.files)}
      />
      {value.length ? (
        <div className="attachment-list">
          {value.map((file) => (
            <div className="attachment-item" key={file.key}>
              <FileText size={18} />
              <div>
                <strong>{file.name}</strong>
                <span>{readableFileSize(file.size) || "已上传"}</span>
              </div>
              {!disabled ? (
                <button type="button" aria-label="删除附件" onClick={() => onChange(value.filter((item) => item.key !== file.key))}>
                  <Trash2 size={16} />
                </button>
              ) : null}
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}

export default MaterialUploadField;
