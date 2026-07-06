import { useEffect, useRef, useState } from "react";
import Taro from "@tarojs/taro";
import { Button, Image, Text, View } from "@tarojs/components";
import { fetchFileAccessUrl, uploadFileToQiniu, type LocalUploadFile } from "@/api/storage";
import type { FileAsset, MaterialField } from "@/types/material";
import { previewImage, showToast } from "@/utils/platform";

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

function readableFileSize(size?: number) {
  if (!size) return "";
  if (size < 1024 * 1024) return `${Math.max(1, Math.round(size / 1024))}KB`;
  return `${(size / 1024 / 1024).toFixed(1)}MB`;
}

function uploadFileName(path: string, index: number, fallbackPrefix: string) {
  const name = path.split("/").pop();
  return name || `${fallbackPrefix}${index + 1}.jpg`;
}

async function chooseImages(count: number): Promise<LocalUploadFile[]> {
  const result = await Taro.chooseImage({
    count,
    sizeType: ["compressed", "original"],
    sourceType: ["album", "camera"],
  });
  const files = (result.tempFiles || []) as Array<{ path?: string; tempFilePath?: string; size?: number; type?: string; originalFileObj?: File }>;
  return files.map((file, index) => {
    const path = file.path || file.tempFilePath || result.tempFilePaths[index];
    return {
      path,
      name: file.originalFileObj?.name || uploadFileName(path, index, "图片"),
      size: file.size,
      type: file.type || file.originalFileObj?.type || "image/*",
    };
  });
}

async function chooseAttachments(count: number): Promise<LocalUploadFile[]> {
  const result = await Taro.chooseMessageFile({
    count,
    type: "file",
  });
  return (result.tempFiles || []).map((file, index) => ({
    path: file.path,
    name: file.name || uploadFileName(file.path, index, "附件"),
    size: file.size,
    type: file.type,
  }));
}

/** Render mobile material upload control backed by Qiniu credentials. */
function MaterialUploadField({ field, value, disabled = false, onChange, onBusyChange }: MaterialUploadFieldProps) {
  const choosingRef = useRef(false);
  const [previewUrls, setPreviewUrls] = useState<Record<string, string>>({});
  const limit = maxUploadCount(field);

  useEffect(() => {
    let canceled = false;
    value.forEach((file) => {
      if (!file.key || file.url || previewUrls[file.key]) return;
      fetchFileAccessUrl({ key: file.key, fieldCode: field.fieldCode, expiresSeconds: 600 })
        .then((result) => {
          if (!canceled) {
            setPreviewUrls((previous) => ({ ...previous, [file.key]: result.url }));
          }
        })
        .catch(() => undefined);
    });
    return () => {
      canceled = true;
    };
  }, [field.fieldCode, previewUrls, value]);

  async function uploadOne(file: LocalUploadFile) {
    onBusyChange?.(true);
    try {
      const uploaded = await uploadFileToQiniu(file, field.fieldCode);
      if (field.fieldType === "IMAGE") {
        setPreviewUrls((previous) => ({ ...previous, [uploaded.key]: uploaded.url || file.path }));
      }
      return uploaded;
    } finally {
      onBusyChange?.(false);
    }
  }

  async function handleChooseFiles() {
    if (disabled || choosingRef.current) return;
    const remainCount = limit - value.length;
    if (remainCount <= 0) {
      showToast(`最多上传${limit}个附件`);
      return;
    }
    choosingRef.current = true;
    onBusyChange?.(true);
    try {
      const incoming = field.fieldType === "IMAGE" ? await chooseImages(remainCount) : await chooseAttachments(remainCount);
      const uploaded = await Promise.all(incoming.map((file) => uploadOne(file)));
      onChange([...value, ...uploaded]);
    } catch (error) {
      if (String((error as { errMsg?: string })?.errMsg || "").includes("cancel")) return;
      showToast(error instanceof Error ? error.message : "附件上传失败");
    } finally {
      onBusyChange?.(false);
      choosingRef.current = false;
    }
  }

  if (field.fieldType === "IMAGE") {
    const imageUrls = value.map((file) => file.url || previewUrls[file.key] || "").filter(Boolean);
    return (
      <View className="image-upload-grid">
        {value.map((file) => {
          const url = file.url || previewUrls[file.key] || "";
          return (
            <View className="image-upload-item" key={file.key}>
              {url ? <Image src={url} mode="aspectFill" onClick={() => previewImage(url, imageUrls)} /> : <Text>已上传</Text>}
              {!disabled ? (
                <Button className="image-upload-remove" onClick={() => onChange(value.filter((item) => item.key !== file.key))}>
                  ×
                </Button>
              ) : null}
            </View>
          );
        })}
        {!disabled && value.length < limit ? (
          <Button className="image-upload-add" onClick={() => void handleChooseFiles()}>
            <Text className="upload-plus">+</Text>
            <Text>上传图片</Text>
          </Button>
        ) : null}
      </View>
    );
  }

  return (
    <View className="attachment-uploader">
      <Button
        className="attachment-upload-button"
        disabled={disabled || value.length >= limit}
        onClick={() => void handleChooseFiles()}
      >
        <Text className="icon-text small">↑</Text>
        上传文件
      </Button>
      {value.length ? (
        <View className="attachment-list">
          {value.map((file) => (
            <View className="attachment-item" key={file.key}>
              <Text className="icon-text small">□</Text>
              <View>
                <Text className="attachment-name">{file.name}</Text>
                <Text className="attachment-size">{readableFileSize(file.size) || "已上传"}</Text>
              </View>
              {!disabled ? (
                <Button className="attachment-remove" aria-label="删除附件" onClick={() => onChange(value.filter((item) => item.key !== file.key))}>
                  ×
                </Button>
              ) : null}
            </View>
          ))}
        </View>
      ) : null}
    </View>
  );
}

export default MaterialUploadField;
