import { useEffect, useState } from "react";
import Taro from "@tarojs/taro";
import { Button, Image, Text, View } from "@tarojs/components";
import { fetchFileAccessUrl, uploadFileToQiniu, type LocalUploadFile } from "@/api/storage";
import type { FileAsset } from "@/types/material";
import { previewImage, showToast } from "@/utils/platform";

export type ProfileImageFieldCode = "id_card_front" | "id_card_back" | "education_certificate" | "candidate_photo";

type ProfileImageFieldProps = {
  file: FileAsset | null;
  label: string;
  fieldCode: ProfileImageFieldCode;
  compact?: boolean;
  invalid?: boolean;
  validating?: boolean;
  deferPreviewUntilValidated?: boolean;
  markerIcon?: string;
  markerText?: string;
  onChange: (file: FileAsset | null) => void;
};

function uploadFileName(path: string | undefined, fallback: string) {
  if (!path) return fallback;
  return path.split(/[\\/]/).pop() || fallback;
}

function withPreviewUrl(file: FileAsset | null, url?: string) {
  if (!file) return null;
  return url ? { ...file, url } : file;
}

async function chooseOneImage(fieldCode: ProfileImageFieldCode): Promise<{ localFile: LocalUploadFile; asset: FileAsset }> {
  const result = await Taro.chooseImage({
    count: 1,
    sizeType: ["compressed", "original"],
    sourceType: ["album", "camera"],
  });
  const tempFile = (result.tempFiles?.[0] || {}) as { path?: string; tempFilePath?: string; size?: number; type?: string; originalFileObj?: File };
  const path = tempFile.path || tempFile.tempFilePath || result.tempFilePaths?.[0];
  if (!path) {
    throw new Error("未获取到图片本地路径，请重新选择图片");
  }
  const localFile = {
    path,
    name: tempFile.originalFileObj?.name || uploadFileName(path, `${fieldCode}.jpg`),
    size: tempFile.size,
    type: tempFile.type || tempFile.originalFileObj?.type || "image/*",
  };
  const uploaded = await uploadFileToQiniu(localFile, fieldCode);
  return {
    localFile,
    asset: { ...uploaded, url: uploaded.url || localFile.path },
  };
}

/** Render one profile image upload tile backed by Qiniu. */
function ProfileImageField({
  file,
  label,
  fieldCode,
  compact = false,
  invalid = false,
  validating = false,
  deferPreviewUntilValidated = false,
  markerIcon,
  markerText,
  onChange,
}: ProfileImageFieldProps) {
  const [uploading, setUploading] = useState(false);
  const [previewFile, setPreviewFile] = useState<FileAsset | null>(file);

  useEffect(() => {
    setPreviewFile(file);
  }, [file]);

  useEffect(() => {
    let canceled = false;
    if (!previewFile?.key || previewFile.url) return undefined;
    fetchFileAccessUrl({ key: previewFile.key, fieldCode, expiresSeconds: 600 })
      .then((result) => {
        if (!canceled) setPreviewFile(withPreviewUrl(previewFile, result.url));
      })
      .catch(() => undefined);
    return () => {
      canceled = true;
    };
  }, [fieldCode, previewFile]);

  async function handleChoose() {
    if (uploading || validating) return;
    setUploading(true);
    try {
      const result = await chooseOneImage(fieldCode);
      if (!deferPreviewUntilValidated) {
        setPreviewFile(result.asset);
      }
      onChange(result.asset);
    } catch (error) {
      if (String((error as { errMsg?: string })?.errMsg || "").includes("cancel")) return;
      showToast(error instanceof Error ? error.message : "图片上传失败");
    } finally {
      setUploading(false);
    }
  }

  function handleRemove() {
    if (uploading || validating) return;
    setPreviewFile(null);
    onChange(null);
  }

  return (
    <View className={`profile-image-field ${compact ? "compact" : ""} ${invalid ? "invalid" : ""} ${uploading ? "uploading" : ""} ${validating ? "validating" : ""}`}>
      {previewFile?.url ? (
        <View className="profile-image-preview">
          <Image src={previewFile.url} mode="aspectFill" onClick={() => previewImage(previewFile.url || "")} />
          {markerText ? (
            <View className="profile-image-marker">
              {markerIcon ? <Text className={`iconfont ${markerIcon} profile-image-marker-icon`} /> : null}
              <Text>{markerText}</Text>
            </View>
          ) : null}
          {uploading || validating ? (
            <View className="profile-image-loading">
              <View className="profile-image-spinner" />
              <Text>{validating ? "校验中" : "上传中"}</Text>
            </View>
          ) : null}
          {uploading || validating ? null : <Button className="image-upload-remove" onClick={handleRemove}>×</Button>}
        </View>
      ) : (
        <Button className="image-upload-add single" disabled={uploading || validating} onClick={() => void handleChoose()}>
          {uploading || validating ? (
            <>
              <View className="profile-image-spinner" />
              <Text>{validating ? "校验中" : "上传中"}</Text>
            </>
          ) : (
            <>
              {markerIcon ? <Text className={`iconfont ${markerIcon} identity-upload-placeholder-icon`} /> : <Text className="upload-plus">+</Text>}
              {markerText ? <Text className="identity-upload-placeholder-title">{markerText}</Text> : null}
              <Text>{label}</Text>
            </>
          )}
        </Button>
      )}
    </View>
  );
}

export default ProfileImageField;
