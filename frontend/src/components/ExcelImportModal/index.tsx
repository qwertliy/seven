import { useMemo, useState } from "react";
import { Button, Modal, Upload, message } from "antd";
import type { UploadProps } from "antd";
import { InboxOutlined } from "@ant-design/icons";
import * as XLSX from "xlsx";

type ExcelImportModalProps = {
  open: boolean;
  title: string;
  description?: string;
  sampleColumns: string[];
  onClose: () => void;
  onImport: (items: Array<Record<string, unknown>>) => Promise<void> | void;
};

function normalizeCellValue(value: unknown) {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return value.trim();
  if (typeof value === "number" || typeof value === "boolean") return value;
  return String(value).trim();
}

function isPlaceholderColumn(key: string) {
  return key.trim() === "" || key.startsWith("__EMPTY");
}

function normalizeHeader(value: unknown) {
  return normalizeCellValue(value).toString();
}

function headersFromSheet(sheet: XLSX.WorkSheet) {
  const rows = XLSX.utils.sheet_to_json<unknown[]>(sheet, {
    header: 1,
    blankrows: false,
    defval: "",
    raw: false,
  });
  const firstRow = rows[0] ?? [];
  return firstRow
    .map(normalizeHeader)
    .filter((header) => header !== "" && !isPlaceholderColumn(header));
}

function validateHeaders(headers: string[], requiredHeaders: string[]) {
  const headerSet = new Set(headers);
  return requiredHeaders.filter((header) => !headerSet.has(header));
}

function rowsFromSheet(sheet: XLSX.WorkSheet) {
  const rawRows = XLSX.utils.sheet_to_json<Record<string, unknown>>(sheet, {
    defval: "",
    raw: false,
  });
  return rawRows
    .map((row, index) => ({
      ...Object.fromEntries(
        Object.entries(row)
          .filter(([key]) => !isPlaceholderColumn(key))
          .map(([key, value]) => [key.trim(), normalizeCellValue(value)])
          .filter(([, value]) => value !== ""),
      ),
      __rowNo: index + 2,
    }))
    .filter((row) => Object.keys(row).length > 1);
}

/**
 * Render a reusable Excel import modal that parses local files on the client.
 */
function ExcelImportModal({
  open,
  title,
  description,
  sampleColumns,
  onClose,
  onImport,
}: ExcelImportModalProps) {
  const [loading, setLoading] = useState(false);

  const uploadProps: UploadProps = useMemo(
    () => ({
      accept: ".xlsx,.xls,.csv",
      multiple: false,
      showUploadList: false,
      beforeUpload: async (file) => {
        setLoading(true);
        try {
          const data = await file.arrayBuffer();
          const workbook = XLSX.read(data, { type: "array" });
          const firstSheet = workbook.SheetNames[0];
          if (!firstSheet) {
            message.error("未找到可导入的工作表");
            return false;
          }
          const sheet = workbook.Sheets[firstSheet] as XLSX.WorkSheet;
          const headers = headersFromSheet(sheet);
          const missingHeaders = validateHeaders(headers, sampleColumns);
          if (missingHeaders.length > 0) {
            const currentHeaders = headers.length > 0 ? headers.join("、") : "未识别到表头";
            message.error(`表头格式不正确，缺少：${missingHeaders.join("、")}；当前表头：${currentHeaders}`);
            return false;
          }
          const rows = rowsFromSheet(sheet);
          if (rows.length === 0) {
            message.warning("未读取到可导入的数据");
            return false;
          }
          await onImport(rows);
          message.success(`已读取 ${rows.length} 条数据`);
          onClose();
        } catch (error) {
          message.error(error instanceof Error ? error.message : "文件解析失败");
        } finally {
          setLoading(false);
        }
        return false;
      },
    }),
    [onClose, onImport, sampleColumns],
  );

  return (
    <Modal
      open={open}
      title={title}
      onCancel={onClose}
      footer={<Button onClick={onClose}>关闭</Button>}
      destroyOnClose
      width={680}
    >
      <div className="space-y-4">
        {description ? <div className="text-sm text-slate-500">{description}</div> : null}
        <div className="rounded-[12px] border border-dashed border-slate-300 bg-slate-50 p-6">
          <Upload.Dragger {...uploadProps} disabled={loading}>
            <p className="ant-upload-drag-icon">
              <InboxOutlined />
            </p>
            <p className="ant-upload-text">点击或拖拽 Excel 文件到这里上传</p>
            <p className="ant-upload-hint">支持 `.xlsx` / `.xls` / `.csv`，上传后仅在当前会话解析，不保存原文件。</p>
          </Upload.Dragger>
        </div>
        <div className="text-xs text-slate-500">
          示例列：{sampleColumns.join("、")}
        </div>
      </div>
    </Modal>
  );
}

export default ExcelImportModal;
