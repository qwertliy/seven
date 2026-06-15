import { Image } from "antd";
import type { FileAsset } from "@/api/storage";
import FileUploader from "@/components/FileUploader";

type ImageUploadFieldProps = {
  value?: FileAsset[];
  onChange?: (files: FileAsset[]) => void;
  bizType: string;
  disabled?: boolean;
  label?: string;
  imageSize?: number;
  visibility?: "PUBLIC" | "PRIVATE";
};

/** Upload one image and show a compact preview. */
function ImageUploadField({
  value = [],
  onChange,
  bizType,
  disabled,
  label = "涓婁紶鍥剧墖",
  imageSize = 72,
  visibility = "PRIVATE",
}: ImageUploadFieldProps) {
  const file = value[0];
  const previewUrl = file?.url || file?.previewUrl;

  return (
    <div className="space-y-2">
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
      />
      {previewUrl ? (
        <Image
          src={previewUrl}
          alt={file.name}
          width={imageSize}
          height={imageSize}
          preview
          className="rounded-[8px] object-cover"
        />
      ) : null}
    </div>
  );
}

export default ImageUploadField;
