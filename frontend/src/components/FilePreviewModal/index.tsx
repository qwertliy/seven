import { Button, Empty, Modal, Spin, message } from "antd";
import { LeftOutlined, RightOutlined } from "@ant-design/icons";
import { useEffect, useMemo, useRef, useState } from "react";
import * as XLSX from "xlsx";
import {
  fetchFileAccessUrl,
  fetchFilePreviewHtml,
  type FileAsset,
} from "@/api/storage";

type FilePreviewModalProps = {
  open: boolean;
  file?: FileAsset | null;
  files?: FileAsset[];
  initialFile?: FileAsset | null;
  bizType?: string;
  bizId?: number;
  onClose: () => void;
};

const EMPTY_FILES: FileAsset[] = [];
type PreviewCacheItem = {
  accessUrl: string;
  previewHtml: string;
};
const imageExtensions = new Set(["jpg", "jpeg", "png", "gif", "webp", "bmp"]);
const officeExtensions = new Set(["doc", "docx", "ppt", "pptx"]);
const spreadsheetExtensions = new Set(["xls", "xlsx", "csv"]);
const textExtensions = new Set(["txt", "sql", "md", "markdown"]);
const officeMimeTypes = new Map([
  ["application/msword", "doc"],
  ["application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"],
  ["application/vnd.ms-excel", "xls"],
  ["application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"],
  ["application/vnd.ms-powerpoint", "ppt"],
  ["application/vnd.openxmlformats-officedocument.presentationml.presentation", "pptx"],
]);
const spreadsheetMimeTypes = new Set([
  "application/vnd.ms-excel",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "text/csv",
  "application/csv",
]);
const textMimeTypes = new Set([
  "text/plain",
  "text/markdown",
  "text/x-markdown",
  "text/x-sql",
  "application/sql",
]);
const SPREADSHEET_PREVIEW_MAX_ROWS = 200;
const SPREADSHEET_PREVIEW_MAX_COLUMNS = 40;
const TEXT_PREVIEW_MAX_CHARS = 1024 * 1024;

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
  if (spreadsheetExtensions.has(extension) || spreadsheetMimeTypes.has(mimeType.toLowerCase())) {
    return "spreadsheet";
  }
  if (textExtensions.has(extension) || textMimeTypes.has(mimeType.toLowerCase())) {
    return "text";
  }
  if (officeExtensions.has(extension) || officeMimeTypes.has(mimeType.toLowerCase())) {
    return "office";
  }
  return "unsupported";
}

function isOfficePreview(file?: FileAsset | null) {
  return getPreviewType(file) === "office";
}

function fileIdentity(file?: FileAsset | null) {
  return file?.key || file?.url || file?.name || "";
}

function isTemporaryObjectUrl(value?: string) {
  return typeof value === "string" && value.startsWith("blob:");
}

function previewCacheKey(file: FileAsset, bizType?: string, bizId?: number) {
  return [
    bizType || "",
    bizId || "",
    file.key,
    file.visibility || "PRIVATE",
    file.url || "",
  ].join("|");
}

function getPreviewUrl(file?: FileAsset | null) {
  if (file?.url && !isTemporaryObjectUrl(file.url)) return file.url;
  if (file?.previewUrl && !isTemporaryObjectUrl(file.previewUrl)) return file.previewUrl;
  return "";
}

function escapeHtml(value: unknown) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function worksheetToPreviewTable(sheet: XLSX.WorkSheet) {
  const rows = XLSX.utils.sheet_to_json<unknown[]>(sheet, {
    header: 1,
    defval: "",
    raw: false,
  });
  const visibleRows = rows.slice(0, SPREADSHEET_PREVIEW_MAX_ROWS);
  const maxColumnCount = Math.min(
    SPREADSHEET_PREVIEW_MAX_COLUMNS,
    visibleRows.reduce((maxCount, row) => Math.max(maxCount, row.length), 0),
  );
  const tableRows = visibleRows
    .map((row, rowIndex) => {
      const cells = Array.from({ length: maxColumnCount }, (_, columnIndex) => {
        const tag = rowIndex === 0 ? "th" : "td";
        return `<${tag}>${escapeHtml(row[columnIndex])}</${tag}>`;
      }).join("");
      return `<tr>${cells}</tr>`;
    })
    .join("");
  const truncatedRows = rows.length > SPREADSHEET_PREVIEW_MAX_ROWS;
  const truncatedColumns = rows.some((row) => row.length > SPREADSHEET_PREVIEW_MAX_COLUMNS);
  return {
    html: tableRows ? `<table>${tableRows}</table>` : `<div class="empty-sheet">空工作表</div>`,
    truncatedRows,
    truncatedColumns,
  };
}

async function createSpreadsheetPreviewHtml(fileUrl: string, filename?: string) {
  const response = await fetch(fileUrl);
  if (!response.ok) {
    throw new Error("Excel文件读取失败，请下载后查看");
  }
  const data = await response.arrayBuffer();
  const workbook = XLSX.read(data, { type: "array", cellDates: true });
  const sheetNames = workbook.SheetNames.slice(0, 5);
  if (!sheetNames.length) {
    throw new Error("Excel文件为空，请下载后查看");
  }
  let hasTruncatedRows = false;
  let hasTruncatedColumns = false;
  const sheetsHtml = sheetNames
    .map((sheetName) => {
      const preview = worksheetToPreviewTable(workbook.Sheets[sheetName] as XLSX.WorkSheet);
      hasTruncatedRows = hasTruncatedRows || preview.truncatedRows;
      hasTruncatedColumns = hasTruncatedColumns || preview.truncatedColumns;
      return `
        <section class="sheet">
          <h2>${escapeHtml(sheetName)}</h2>
          <div class="table-wrap">${preview.html}</div>
        </section>
      `;
    })
    .join("");
  const hiddenSheets = workbook.SheetNames.length > sheetNames.length;
  const tips = [
    hiddenSheets ? `仅展示前 ${sheetNames.length} 个工作表` : "",
    hasTruncatedRows ? `每个工作表最多展示前 ${SPREADSHEET_PREVIEW_MAX_ROWS} 行` : "",
    hasTruncatedColumns ? `每个工作表最多展示前 ${SPREADSHEET_PREVIEW_MAX_COLUMNS} 列` : "",
  ].filter(Boolean);
  return `<!doctype html>
<html>
  <head>
    <meta charset="utf-8" />
    <title>${escapeHtml(filename || "Excel预览")}</title>
    <style>
      body { margin: 0; background: #f8fafc; color: #0f172a; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
      .page { padding: 16px; }
      .title { margin: 0 0 12px; font-size: 18px; font-weight: 700; }
      .tips { margin: 0 0 14px; color: #64748b; font-size: 12px; }
      .sheet { margin-bottom: 18px; border: 1px solid #e2e8f0; border-radius: 8px; background: #ffffff; overflow: hidden; }
      h2 { margin: 0; padding: 10px 12px; border-bottom: 1px solid #e2e8f0; background: #f1f5f9; font-size: 14px; }
      .table-wrap { overflow: auto; max-height: 520px; }
      table { border-collapse: collapse; min-width: 100%; font-size: 12px; }
      th, td { border: 1px solid #e2e8f0; padding: 6px 8px; min-width: 80px; max-width: 260px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      th { position: sticky; top: 0; z-index: 1; background: #f8fafc; font-weight: 600; }
      tr:nth-child(even) td { background: #fbfdff; }
      .empty-sheet { padding: 16px; color: #64748b; }
    </style>
  </head>
  <body>
    <main class="page">
      <h1 class="title">${escapeHtml(filename || "Excel预览")}</h1>
      ${tips.length ? `<p class="tips">${tips.map(escapeHtml).join("，")}；完整内容请下载原文件查看。</p>` : ""}
      ${sheetsHtml}
    </main>
  </body>
</html>`;
}

async function createTextPreviewHtml(fileUrl: string, filename?: string) {
  const response = await fetch(fileUrl);
  if (!response.ok) {
    throw new Error("文本文件读取失败，请下载后查看");
  }
  const content = await response.text();
  const previewContent = content.slice(0, TEXT_PREVIEW_MAX_CHARS);
  const truncated = content.length > TEXT_PREVIEW_MAX_CHARS;
  return `<!doctype html>
<html>
  <head>
    <meta charset="utf-8" />
    <title>${escapeHtml(filename || "文本预览")}</title>
    <style>
      body { margin: 0; background: #f8fafc; color: #0f172a; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
      .page { padding: 16px; }
      .title { margin: 0 0 12px; font-size: 18px; font-weight: 700; }
      .tips { margin: 0 0 14px; color: #64748b; font-size: 12px; }
      pre { margin: 0; min-height: calc(100vh - 32px); border: 1px solid #e2e8f0; border-radius: 8px; background: #ffffff; padding: 14px 16px; overflow: auto; font-family: "SFMono-Regular", Consolas, "Liberation Mono", Menlo, monospace; font-size: 13px; line-height: 1.7; white-space: pre-wrap; word-break: break-word; tab-size: 2; }
    </style>
  </head>
  <body>
    <main class="page">
      <h1 class="title">${escapeHtml(filename || "文本预览")}</h1>
      ${truncated ? `<p class="tips">文件内容较大，仅展示前 ${Math.round(TEXT_PREVIEW_MAX_CHARS / 1024)}KB，完整内容请下载原文件查看。</p>` : ""}
      <pre>${escapeHtml(previewContent)}</pre>
    </main>
  </body>
</html>`;
}

function FilePreviewModal({
  open,
  file,
  files = EMPTY_FILES,
  initialFile,
  bizType,
  bizId,
  onClose,
}: FilePreviewModalProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [accessUrl, setAccessUrl] = useState("");
  const [previewHtml, setPreviewHtml] = useState("");
  const [loading, setLoading] = useState(false);
  const previewCacheRef = useRef<Map<string, PreviewCacheItem>>(new Map());
  const previewFiles = useMemo(() => {
    const sourceFiles = files.length ? files : file ? [file] : [];
    const seenKeys = new Set<string>();
    return sourceFiles.filter((item) => {
      const key = fileIdentity(item);
      if (!key || seenKeys.has(key)) {
        return false;
      }
      seenKeys.add(key);
      return true;
    });
  }, [file, files]);
  const initialKey = fileIdentity(initialFile || file);
  const initialIndex = Math.max(0, previewFiles.findIndex((item) => fileIdentity(item) === initialKey));
  const [currentIndex, setCurrentIndex] = useState(initialIndex);
  const currentFile = previewFiles[currentIndex] || file || null;
  const previewType = getPreviewType(currentFile);
  const canSwitch = previewFiles.length > 1;

  useEffect(() => {
    if (!open) {
      setCurrentIndex(0);
      return;
    }
    setCurrentIndex(initialIndex);
  }, [initialIndex, open]);

  const showPrevious = () => {
    if (!previewFiles.length) return;
    setCurrentIndex((value) => (value - 1 + previewFiles.length) % previewFiles.length);
  };

  const showNext = () => {
    if (!previewFiles.length) return;
    setCurrentIndex((value) => (value + 1) % previewFiles.length);
  };

  useEffect(() => {
    if (!open) {
      setAccessUrl("");
      setPreviewHtml("");
      previewCacheRef.current.clear();
      return;
    }
    if (!open || !currentFile?.key) {
      setAccessUrl("");
      setPreviewHtml("");
      return;
    }
    const loadAccessUrl = async () => {
      setLoading(true);
      try {
        const cacheKey = previewCacheKey(currentFile, bizType, bizId);
        const cached = previewCacheRef.current.get(cacheKey);
        if (cached) {
          setAccessUrl(cached.accessUrl);
          setPreviewHtml(cached.previewHtml);
          setLoading(false);
          return;
        }
        let nextAccessUrl = "";
        let nextPreviewHtml = "";
        if (previewType === "spreadsheet") {
          const previewUrl = getPreviewUrl(currentFile);
          if (previewUrl) {
            nextAccessUrl = previewUrl;
          } else {
            const response = await fetchFileAccessUrl({
              key: currentFile.key,
              visibility: currentFile.visibility || "PRIVATE",
              expiresSeconds: 600,
              bizType,
              bizId,
            });
            nextAccessUrl = response.url;
          }
          nextPreviewHtml = await createSpreadsheetPreviewHtml(nextAccessUrl, currentFile.name);
        } else if (previewType === "text") {
          const previewUrl = getPreviewUrl(currentFile);
          if (previewUrl) {
            nextAccessUrl = previewUrl;
          } else {
            const response = await fetchFileAccessUrl({
              key: currentFile.key,
              visibility: currentFile.visibility || "PRIVATE",
              expiresSeconds: 600,
              bizType,
              bizId,
            });
            nextAccessUrl = response.url;
          }
          nextPreviewHtml = await createTextPreviewHtml(nextAccessUrl, currentFile.name);
        } else if (isOfficePreview(currentFile)) {
          const html = await fetchFilePreviewHtml({
            key: currentFile.key,
            filename: currentFile.name,
            visibility: currentFile.visibility || "PRIVATE",
            expiresSeconds: 600,
            bizType,
            bizId,
          });
          nextPreviewHtml = html;
          const previewUrl = getPreviewUrl(currentFile);
          if (previewUrl) {
            nextAccessUrl = previewUrl;
          } else {
            const response = await fetchFileAccessUrl({
              key: currentFile.key,
              visibility: currentFile.visibility || "PRIVATE",
              expiresSeconds: 600,
              bizType,
              bizId,
            });
            nextAccessUrl = response.url;
          }
        } else {
          const previewUrl = getPreviewUrl(currentFile);
          if (previewUrl) {
            nextAccessUrl = previewUrl;
          } else {
            const response = await fetchFileAccessUrl({
              key: currentFile.key,
              visibility: currentFile.visibility || "PRIVATE",
              expiresSeconds: 600,
              bizType,
              bizId,
            });
            nextAccessUrl = response.url;
          }
        }
        previewCacheRef.current.set(cacheKey, {
          accessUrl: nextAccessUrl,
          previewHtml: nextPreviewHtml,
        });
        setAccessUrl(nextAccessUrl);
        setPreviewHtml(nextPreviewHtml);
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
  }, [bizId, bizType, currentFile?.key, currentFile?.name, currentFile?.type, currentFile?.url, currentFile?.visibility, messageApi, open, previewType]);

  const hasPreviewHtml = Boolean(previewHtml);
  const shouldShowFallback =
    !loading &&
    !(
      (previewType === "image" && accessUrl) ||
      (previewType === "pdf" && accessUrl) ||
      ((previewType === "office" || previewType === "spreadsheet" || previewType === "text") && hasPreviewHtml)
    );

  return (
    <Modal
      destroyOnHidden
      open={open}
      title={
        <div className="min-w-0">
          <div className="truncate text-base font-semibold text-slate-900">
            {currentFile?.name || "文件预览"}
          </div>
          <div className="mt-1 text-xs font-normal text-slate-500">
            {getFileExtension(currentFile)?.toUpperCase() || "文件"} ·
            私有文件短时效授权访问{canSwitch ? ` · ${currentIndex + 1}/${previewFiles.length}` : ""}
          </div>
        </div>
      }
      width="min(1120px, calc(100vw - 32px))"
      footer={
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex justify-center gap-2 sm:justify-start">
            {canSwitch ? (
              <>
                <Button icon={<LeftOutlined />} onClick={showPrevious}>
                  上一个
                </Button>
                <Button icon={<RightOutlined />} onClick={showNext}>
                  下一个
                </Button>
              </>
            ) : null}
          </div>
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
        </div>
      }
      onCancel={onClose}
    >
      {contextHolder}
      <div className="h-[70vh] overflow-hidden rounded-[8px] border border-slate-200 bg-slate-50">
        {loading ? (
          <div className="flex h-full items-center justify-center">
            <Spin description="正在获取临时访问地址" />
          </div>
        ) : null}
        {!loading && accessUrl && previewType === "image" ? (
          <div className="flex h-full items-center justify-center overflow-auto bg-slate-950/5 p-4">
            <img
              src={accessUrl}
              alt={currentFile?.name}
              className="max-h-full max-w-full rounded-[8px] object-contain shadow-sm"
            />
          </div>
        ) : null}
        {!loading && hasPreviewHtml && (previewType === "office" || previewType === "spreadsheet" || previewType === "text") ? (
          <iframe
            title={currentFile?.name}
            srcDoc={previewHtml}
            className="h-full w-full border-0 bg-white"
          />
        ) : null}
        {!loading && accessUrl && previewType === "pdf" ? (
          <iframe
            title={currentFile?.name}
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
                  ? "Office 文件已转换为在线预览。若渲染失败，可使用授权下载查看。"
                  : previewType === "spreadsheet"
                    ? "Excel 表格预览失败，请使用授权下载查看。"
                    : previewType === "text"
                      ? "文本文件预览失败，请使用授权下载查看。"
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
