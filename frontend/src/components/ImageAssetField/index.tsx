import type { FileAsset } from "@/api/storage";
import FileUploader from "@/components/FileUploader";

type ImageAssetFieldProps = {
  value?: FileAsset[];
  onChange?: (files: FileAsset[]) => void;
  bizType: string;
  disabled?: boolean;
  label?: string;
  visibility?: "PUBLIC" | "PRIVATE";
};

function ImageAssetField({
  value = [],
  onChange,
  bizType,
  disabled,
  label = "上传图片",
  visibility = "PRIVATE",
}: ImageAssetFieldProps) {
  return (
    <FileUploader
      value={value}
      onChange={onChange}
      bizType={bizType}
      maxCount={1}
      disabled={disabled}
      buttonText={label}
      accept="image/*"
      visibility={visibility}
      showFileList={false}
      triggerVariant="image"
    />
  );
}

export default ImageAssetField;
