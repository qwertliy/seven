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

function rowsFromSheet(sheet: XLSX.WorkSheet) {
  const rawRows = XLSX.utils.sheet_to_json<Record<string, unknown>>(sheet, {
    defval: "",
    raw: false,
  });
  return rawRows.map((row) =>
    Object.fromEntries(
      Object.entries(row).map(([key, value]) => [key, normalizeCellValue(value)]),
    ),
  );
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
          const rows = rowsFromSheet(workbook.Sheets[firstSheet] as XLSX.WorkSheet);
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
    [onClose, onImport],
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
