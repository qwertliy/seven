import { Button, Empty, Image, Space, Tag } from "antd";
import { EyeOutlined, FileOutlined } from "@ant-design/icons";
import { useState } from "react";
import type { FileAsset } from "@/api/storage";
import FilePreviewModal from "@/components/FilePreviewModal";

type FileAssetListProps = {
  files?: FileAsset[];
  bizType?: string;
  bizId?: number;
  size?: "small" | "default";
  emptyText?: string;
  showThumb?: boolean;
};

const imageExtensions = new Set(["jpg", "jpeg", "png", "gif", "webp", "bmp"]);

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
      return extension;
    }
  }
  return "";
}

function isImageFile(file: FileAsset) {
  return Boolean(file.type?.startsWith("image/") || imageExtensions.has(getFileExtension(file)));
}

function fileUrl(file: FileAsset) {
  return file.url;
}

/** Display uploaded file assets with reusable image thumbnails and preview modal. */
function FileAssetList({
  files = [],
  bizType,
  bizId,
  size = "default",
  emptyText = "暂无文件",
  showThumb = true,
}: FileAssetListProps) {
  const [previewFile, setPreviewFile] = useState<FileAsset | null>(null);

  if (!files.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={emptyText} />;
  }

  return (
    <>
      <div className="flex flex-wrap gap-2">
        {files.map((file, index) => {
          const image = isImageFile(file);
          const url = fileUrl(file);
          const key = file.key || file.url || `${file.name}-${index}`;
          return (
            <button
              key={key}
              type="button"
              className={`group flex max-w-full items-center gap-2 rounded-[8px] border border-slate-200 bg-white text-left transition hover:border-blue-200 hover:bg-blue-50/40 ${
                size === "small" ? "px-2 py-1.5" : "px-3 py-2"
              }`}
              onClick={() => setPreviewFile(file)}
            >
              {showThumb && image && url ? (
                <Image
                  src={url}
                  alt={file.name}
                  width={size === "small" ? 34 : 44}
                  height={size === "small" ? 34 : 44}
                  preview={false}
                  className="rounded-[6px] object-cover"
                  fallback="data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs="
                />
              ) : (
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[6px] bg-slate-100 text-slate-500">
                  <FileOutlined />
                </span>
              )}
              <span className="min-w-0">
                <span className="block max-w-[220px] truncate text-sm font-medium text-slate-800 group-hover:text-blue-700">
                  {file.name || `文件${index + 1}`}
                </span>
                <Space size={4} className="mt-1">
                  {image ? <Tag color="cyan">图片</Tag> : <Tag>文件</Tag>}
                  <span className="text-xs text-slate-400">点击预览</span>
                </Space>
              </span>
              <Button size="small" type="text" icon={<EyeOutlined />} />
            </button>
          );
        })}
      </div>
      <FilePreviewModal
        open={Boolean(previewFile)}
        file={previewFile}
        files={files}
        bizType={bizType}
        bizId={bizId}
        onClose={() => setPreviewFile(null)}
      />
    </>
  );
}

export default FileAssetList;
