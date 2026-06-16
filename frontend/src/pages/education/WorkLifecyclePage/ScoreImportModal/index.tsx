import { useEffect, useMemo, useState } from "react";
import { Button, Empty, Modal, Space, Spin, Upload, message } from "antd";
import type { UploadProps } from "antd";
import { UploadCloud } from "lucide-react";
import * as XLSX from "xlsx";
import DataTable from "@/components/DataTable";
import StatusTag from "@/components/StatusTag";
import {
  fetchLifecycleScoreImportTemplate,
  importLifecycleExamScores,
  type LifecycleScoreImportResult,
  type LifecycleScoreImportResultRow,
  type LifecycleScoreImportRowPayload,
  type LifecycleScoreImportTemplate,
} from "@/api/educationLifecycle";
import { formatDateTime } from "@/utils/date";

type ScoreImportModalProps = {
  open: boolean;
  workTypeId: number;
  workTypeName: string;
  onClose: () => void;
  onImported: () => void;
};

function normalizeCellValue(value: unknown) {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return value.trim();
  if (typeof value === "number" || typeof value === "boolean") return value;
  if (value instanceof Date) return value;
  return String(value).trim();
}

function normalizeHeader(value: unknown) {
  return String(normalizeCellValue(value)).trim();
}

function isPlaceholderColumn(key: string) {
  return key.trim() === "" || key.startsWith("__EMPTY");
}

function padNumber(value: number) {
  return String(value).padStart(2, "0");
}

function excelSerialToDateTime(value: number) {
  const parsed = XLSX.SSF.parse_date_code(value);
  if (!parsed) return "";
  return `${parsed.y}-${padNumber(parsed.m)}-${padNumber(parsed.d)} ${padNumber(parsed.H || 0)}:${padNumber(parsed.M || 0)}:${padNumber(parsed.S || 0)}`;
}

function normalizeDateTimeCell(value: unknown) {
  const normalized = normalizeCellValue(value);
  if (normalized instanceof Date) {
    return `${normalized.getFullYear()}-${padNumber(normalized.getMonth() + 1)}-${padNumber(normalized.getDate())} ${padNumber(normalized.getHours())}:${padNumber(normalized.getMinutes())}:${padNumber(normalized.getSeconds())}`;
  }
  if (typeof normalized === "number") {
    return excelSerialToDateTime(normalized);
  }
  const text = String(normalized).trim();
  if (!text) return "";
  if (/^\d+(\.\d+)?$/.test(text)) {
    return excelSerialToDateTime(Number(text));
  }
  const valueText = text.replace(/\//g, "-").replace("T", " ").replace("Z", "");
  if (/^\d{4}-\d{1,2}-\d{1,2}$/.test(valueText)) {
    const [year, month, day] = valueText.split("-");
    return `${year}-${padNumber(Number(month))}-${padNumber(Number(day))} 00:00:00`;
  }
  const match = valueText.match(/^(\d{4})-(\d{1,2})-(\d{1,2})\s+(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?/);
  if (match) {
    return `${match[1]}-${padNumber(Number(match[2]))}-${padNumber(Number(match[3]))} ${padNumber(Number(match[4]))}:${padNumber(Number(match[5]))}:${padNumber(Number(match[6] || 0))}`;
  }
  return valueText;
}

function normalizeScore(value: unknown) {
  const normalized = normalizeCellValue(value);
  if (normalized === "") return null;
  const score = Number(normalized);
  return Number.isFinite(score) ? score : null;
}

function headersFromSheet(sheet: XLSX.WorkSheet) {
  const rows = XLSX.utils.sheet_to_json<unknown[]>(sheet, {
    header: 1,
    blankrows: false,
    defval: "",
    raw: true,
  });
  return (rows[0] ?? []).map(normalizeHeader).filter((header) => header && !isPlaceholderColumn(header));
}

function rowsFromSheet(sheet: XLSX.WorkSheet) {
  const rows = XLSX.utils.sheet_to_json<Record<string, unknown>>(sheet, {
    defval: "",
    raw: true,
  });
  return rows
    .map((row, index) => ({
      ...Object.fromEntries(
        Object.entries(row)
          .filter(([key]) => !isPlaceholderColumn(key))
          .map(([key, value]) => [key.trim(), normalizeCellValue(value)]),
      ),
      __rowNo: index + 2,
    }))
    .filter((row) => Object.entries(row as Record<string, unknown>).some(([key, value]) => key !== "__rowNo" && value !== ""));
}

function subjectColumnName(template: LifecycleScoreImportTemplate, index: number) {
  if (template.subjects.length === 1) return "成绩";
  return template.subjects[index]?.subjectName || "";
}

function buildImportRows(template: LifecycleScoreImportTemplate, rows: Array<Record<string, unknown>>): LifecycleScoreImportRowPayload[] {
  return rows.map((row) => ({
    rowNo: Number(row.__rowNo || 0),
    studentName: String(row["姓名"] || "").trim(),
    idCardNo: String(row["身份证号"] || "").trim(),
    examTime: normalizeDateTimeCell(row["考试时间"]),
    subjects: template.subjects.map((subject, index) => ({
      subjectCode: subject.subjectCode,
      subjectName: subject.subjectName,
      score: normalizeScore(row[subjectColumnName(template, index)]),
    })),
  }));
}

function validateHeaders(headers: string[], requiredHeaders: string[]) {
  const headerSet = new Set(headers);
  return requiredHeaders.filter((header) => !headerSet.has(header));
}

function downloadTemplate(template: LifecycleScoreImportTemplate) {
  const sampleRow = Object.fromEntries(template.columns.map((column) => [column, column === "考试时间" ? "2026-06-16 09:00:00" : ""]));
  const worksheet = XLSX.utils.json_to_sheet([sampleRow], { header: template.columns });
  const workbook = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(workbook, worksheet, "成绩导入模板");
  XLSX.writeFile(workbook, `${template.workTypeName}成绩导入模板.xlsx`);
}

/** Render the score import workflow for generic lifecycle work types. */
function ScoreImportModal({ open, workTypeId, workTypeName, onClose, onImported }: ScoreImportModalProps) {
  const [template, setTemplate] = useState<LifecycleScoreImportTemplate>();
  const [loadingTemplate, setLoadingTemplate] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState<LifecycleScoreImportResult>();

  useEffect(() => {
    if (!open) return;
    setResult(undefined);
    setLoadingTemplate(true);
    fetchLifecycleScoreImportTemplate(workTypeId)
      .then(setTemplate)
      .catch((error) => {
        setTemplate(undefined);
        message.error(error instanceof Error ? error.message : "导入模板加载失败");
      })
      .finally(() => setLoadingTemplate(false));
  }, [open, workTypeId]);

  const requiredHeaders = useMemo(() => template?.columns ?? ["姓名", "身份证号", "考试时间"], [template]);
  const canUpload = Boolean(template?.subjects.length);
  const resultItems = useMemo(
    () =>
      [...(result?.items || [])].sort((left, right) => {
        if (left.status !== right.status) return left.status === "FAILED" ? -1 : 1;
        return left.rowNo - right.rowNo;
      }),
    [result?.items],
  );

  const uploadProps: UploadProps = useMemo(
    () => ({
      accept: ".xlsx,.xls,.csv",
      multiple: false,
      showUploadList: false,
      beforeUpload: async (file) => {
        if (!template || !canUpload) {
          message.warning("请先配置该工种启用中的考试规则科目");
          return false;
        }
        setUploading(true);
        try {
          const data = await file.arrayBuffer();
          const workbook = XLSX.read(data, { type: "array", cellDates: true });
          const firstSheet = workbook.SheetNames[0];
          if (!firstSheet) {
            message.error("未找到可导入的工作表");
            return false;
          }
          const sheet = workbook.Sheets[firstSheet] as XLSX.WorkSheet;
          const headers = headersFromSheet(sheet);
          const missingHeaders = validateHeaders(headers, requiredHeaders);
          if (missingHeaders.length > 0) {
            const currentHeaders = headers.length ? headers.join("、") : "未识别到表头";
            message.error(`表头格式不正确，缺少：${missingHeaders.join("、")}；当前表头：${currentHeaders}`);
            return false;
          }
          const rows = rowsFromSheet(sheet);
          if (rows.length === 0) {
            message.warning("未读取到可导入的数据");
            return false;
          }
          const nextResult = await importLifecycleExamScores({
            workTypeId,
            rows: buildImportRows(template, rows),
          });
          setResult(nextResult);
          onImported();
          message.success(`导入完成：成功 ${nextResult.successCount} 条，失败 ${nextResult.failedCount} 条`);
        } catch (error) {
          message.error(error instanceof Error ? error.message : "文件解析或导入失败");
        } finally {
          setUploading(false);
        }
        return false;
      },
    }),
    [canUpload, onImported, requiredHeaders, template, workTypeId],
  );

  return (
    <>
    <Modal
      open={open}
      title={`导入${workTypeName}成绩`}
      onCancel={() => {
        if (!uploading) onClose();
      }}
      footer={<Button disabled={uploading} onClick={onClose}>关闭</Button>}
      width={980}
      destroyOnClose
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-[8px] border border-slate-200 bg-slate-50 px-4 py-3">
          <div>
            <div className="text-sm font-medium text-slate-900">模板列</div>
            <div className="mt-1 text-xs text-slate-600">{template?.columns.join("、") || "正在加载模板列"}</div>
          </div>
          <Button
            disabled={!canUpload}
            loading={loadingTemplate}
            onClick={() => template && downloadTemplate(template)}
          >
            下载模板
          </Button>
        </div>
        {!canUpload && !loadingTemplate ? (
          <div className="rounded-[8px] border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
            请先配置该工种启用中的考试规则科目，再下载模板并导入成绩。
          </div>
        ) : null}
        <div className="rounded-[8px] border border-dashed border-slate-300 bg-white p-6">
          <Upload.Dragger {...uploadProps} disabled={!canUpload || uploading || loadingTemplate}>
            <div className="flex flex-col items-center gap-2 py-3">
              <UploadCloud className="text-slate-500" size={34} />
              <div className="text-base font-medium text-slate-900">点击或拖拽 Excel 文件到这里上传</div>
              <div className="text-xs text-slate-500">支持 `.xlsx` / `.xls` / `.csv`，前端解析后提交成绩数据，不保存原文件。</div>
            </div>
          </Upload.Dragger>
        </div>
        {result ? (
          <>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="rounded-[8px] bg-slate-50 px-3 py-2">
                <div className="text-xs text-slate-600">导入总数</div>
                <div className="mt-1 text-lg font-semibold text-slate-900">{result.total}</div>
              </div>
              <div className="rounded-[8px] bg-emerald-50 px-3 py-2">
                <div className="text-xs text-emerald-700">成功数量</div>
                <div className="mt-1 text-lg font-semibold text-emerald-900">{result.successCount}</div>
              </div>
              <div className="rounded-[8px] bg-rose-50 px-3 py-2">
                <div className="text-xs text-rose-700">失败数量</div>
                <div className="mt-1 text-lg font-semibold text-rose-900">{result.failedCount}</div>
              </div>
            </div>
            <DataTable<LifecycleScoreImportResultRow>
              size="small"
              rowKey={(record) => `${record.rowNo}-${record.idCardNo || ""}`}
              pagination={{ defaultPageSize: 10, showSizeChanger: false }}
              scroll={{ x: 980, y: 360 }}
              columns={[
                { title: "行号", dataIndex: "rowNo", width: 80 },
                {
                  title: "导入状态",
                  dataIndex: "status",
                  width: 110,
                  render: (value: LifecycleScoreImportResultRow["status"]) => (
                    <StatusTag variant={value === "SUCCESS" ? "success" : "danger"} label={value === "SUCCESS" ? "导入成功" : "导入失败"} />
                  ),
                },
                { title: "结果说明", dataIndex: "reason", width: 280, render: (value?: string) => value || "-" },
                { title: "姓名", dataIndex: "studentName", width: 120, render: (value?: string) => value || "-" },
                { title: "身份证号", dataIndex: "idCardNo", width: 190, render: (value?: string) => value || "-" },
                { title: "考试时间", dataIndex: "examTime", width: 170, render: (value?: string) => formatDateTime(value) },
                { title: "订单编号", dataIndex: "orderNo", width: 160, render: (value?: string) => value || "-" },
                {
                  title: "成绩",
                  dataIndex: "subjects",
                  width: 260,
                  render: (subjects: LifecycleScoreImportResultRow["subjects"]) => subjects?.length ? (
                    <Space wrap size={[4, 4]}>
                      {subjects.map((subject) => (
                        <span key={subject.subjectCode} className="rounded bg-slate-100 px-2 py-1 text-xs text-slate-700">
                          {subject.subjectName}: {subject.score ?? "-"}
                        </span>
                      ))}
                    </Space>
                  ) : "-",
                },
              ]}
              dataSource={resultItems}
              locale={{ emptyText: <Empty description="暂无导入结果" /> }}
            />
          </>
        ) : null}
      </div>
    </Modal>
    <Modal
      open={uploading}
      centered
      closable={false}
      maskClosable={false}
      keyboard={false}
      footer={null}
      width={360}
    >
      <div className="flex flex-col items-center gap-3 py-4 text-center">
        <Spin size="large" />
        <div className="text-base font-medium text-slate-900">正在上传并导入成绩</div>
        <div className="text-sm text-slate-500">系统正在解析 Excel 并写入成绩，请稍候。</div>
      </div>
    </Modal>
    </>
  );
}

export default ScoreImportModal;
