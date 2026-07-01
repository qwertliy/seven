import { useEffect, useMemo, useState } from "react";
import { Button, Modal, Space, Tag, Upload, message, type TableColumnsType, type UploadProps } from "antd";
import { Download, UploadCloud } from "lucide-react";
import * as XLSX from "xlsx";
import DataTable from "@/components/DataTable";
import MaskedCopyText from "@/components/MaskedCopyText";
import PermissionControl from "@/components/auth/PermissionControl";
import {
  confirmEducationClassStudentImport,
  downloadEducationClassStudentImportTemplate,
  previewEducationClassStudentImport,
  type EducationClassDetail,
  type EducationClassStudentImportPreviewRow,
  type EducationClassStudentImportPreviewResult,
  type EducationClassStudentImportRowPayload,
} from "@/api/educationClasses";

type ClassStudentImportModalProps = {
  classItem: EducationClassDetail | null;
  open: boolean;
  onClose: () => void;
  onImported: (detail: EducationClassDetail) => void;
};

type ClassImportPreviewState = {
  result?: EducationClassStudentImportPreviewResult;
  selectedOrderIds: number[];
};

const TEMPLATE_COLUMNS = ["学员名称", "身份证号", "证书名称"];

function normalizeCellValue(value: unknown) {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return value.trim();
  if (typeof value === "number" || typeof value === "boolean") return String(value).trim();
  return String(value).trim();
}

function headersFromSheet(sheet: XLSX.WorkSheet) {
  const rows = XLSX.utils.sheet_to_json<unknown[]>(sheet, {
    header: 1,
    blankrows: false,
    defval: "",
    raw: false,
  });
  return (rows[0] ?? []).map(normalizeCellValue).filter(Boolean);
}

function rowsFromSheet(sheet: XLSX.WorkSheet): EducationClassStudentImportRowPayload[] {
  const rows = XLSX.utils.sheet_to_json<Record<string, unknown>>(sheet, {
    defval: "",
    raw: false,
  });
  return rows
    .map((row, index) => ({
      rowNo: index + 2,
      studentName: normalizeCellValue(row["学员名称"]),
      idCardNo: normalizeCellValue(row["身份证号"]),
      certificateName: normalizeCellValue(row["证书名称"]),
    }))
    .filter((row) => row.studentName || row.idCardNo || row.certificateName);
}

function validateHeaders(headers: string[]) {
  const headerSet = new Set(headers);
  return TEMPLATE_COLUMNS.filter((header) => !headerSet.has(header));
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function resultStatusTag(status: EducationClassStudentImportPreviewRow["status"]) {
  return status === "SUCCESS" ? <Tag color="green">可导入</Tag> : <Tag color="red">不可导入</Tag>;
}

function importRowKey(record: EducationClassStudentImportPreviewRow) {
  return record.status === "SUCCESS" && record.orderId
    ? record.orderId
    : `failed-${record.rowNo}-${record.idCardNo || record.studentName || record.certificateName || ""}`;
}

/** Import students into an education class through the confirmed Excel workflow. */
function ClassStudentImportModal({ classItem, open, onClose, onImported }: ClassStudentImportModalProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [uploading, setUploading] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const [importing, setImporting] = useState(false);
  const [result, setResult] = useState<EducationClassStudentImportPreviewResult>();
  const [selectedOrderIds, setSelectedOrderIds] = useState<number[]>([]);
  const [previewStateByClass, setPreviewStateByClass] = useState<Record<number, ClassImportPreviewState>>({});

  useEffect(() => {
    if (!open) return;
    if (!classItem) {
      setResult(undefined);
      setSelectedOrderIds([]);
      return;
    }
    const cachedState = previewStateByClass[classItem.id];
    setResult(cachedState?.result);
    setSelectedOrderIds(cachedState?.selectedOrderIds ?? []);
  }, [classItem, open, previewStateByClass]);

  const sortedItems = useMemo(
    () =>
      [...(result?.items || [])].sort((left, right) => {
        if (left.status !== right.status) return left.status === "FAILED" ? -1 : 1;
        return left.rowNo - right.rowNo;
      }),
    [result],
  );

  const uploadProps: UploadProps = useMemo(
    () => ({
      accept: ".xlsx,.xls,.csv",
      multiple: false,
      showUploadList: false,
      beforeUpload: async (file) => {
        if (!classItem) {
          messageApi.warning("请先打开班级详情");
          return false;
        }
        setUploading(true);
        try {
          const data = await file.arrayBuffer();
          const workbook = XLSX.read(data, { type: "array" });
          const firstSheet = workbook.SheetNames[0];
          if (!firstSheet) {
            messageApi.error("未找到可导入的工作表");
            return false;
          }
          const sheet = workbook.Sheets[firstSheet] as XLSX.WorkSheet;
          const missingHeaders = validateHeaders(headersFromSheet(sheet));
          if (missingHeaders.length > 0) {
            messageApi.error(`表头格式不正确，缺少：${missingHeaders.join("、")}`);
            return false;
          }
          const rows = rowsFromSheet(sheet);
          if (rows.length === 0) {
            messageApi.warning("未读取到可导入的学员数据");
            return false;
          }
          setPreviewing(true);
          const previewResult = await previewEducationClassStudentImport(classItem.id, rows);
          const nextSelectedOrderIds = previewResult.items.filter((item) => item.status === "SUCCESS" && item.orderId).map((item) => item.orderId as number);
          setResult(previewResult);
          setSelectedOrderIds(nextSelectedOrderIds);
          setPreviewStateByClass((prev) => ({
            ...prev,
            [classItem.id]: { result: previewResult, selectedOrderIds: nextSelectedOrderIds },
          }));
          messageApi.success(
            `已校验 ${previewResult.total} 条，可导入 ${previewResult.successCount} 条，不可导入 ${previewResult.failedCount} 条`,
          );
        } catch (error) {
          messageApi.error(error instanceof Error ? error.message : "Excel解析失败");
        } finally {
          setUploading(false);
          setPreviewing(false);
        }
        return false;
      },
    }),
    [classItem, messageApi],
  );

  async function downloadTemplate() {
    const blob = await downloadEducationClassStudentImportTemplate();
    downloadBlob(blob, "班级学员导入模板.xlsx");
  }

  async function confirmImport() {
    if (!classItem || selectedOrderIds.length === 0) {
      messageApi.warning("请先上传模板并选择可导入学员");
      return;
    }
    setImporting(true);
    try {
      const nextResult = await confirmEducationClassStudentImport(classItem.id, selectedOrderIds);
      onImported(nextResult.detail);
      messageApi.success(`导入完成：已导入 ${nextResult.successCount} 人`);
      setResult(undefined);
      setSelectedOrderIds([]);
      setPreviewStateByClass((prev) => {
        const next = { ...prev };
        delete next[classItem.id];
        return next;
      });
      onClose();
    } finally {
      setImporting(false);
    }
  }

  const columns: TableColumnsType<EducationClassStudentImportPreviewRow> = [
    { title: "行号", dataIndex: "rowNo", width: 80, render: (value) => `第${value}行` },
    { title: "学员名称", dataIndex: "studentName", width: 130, render: (value) => value || "-" },
    {
      title: "身份证号",
      dataIndex: "idCardNo",
      width: 180,
      render: (value) => (
        <MaskedCopyText
          value={value}
          masked
          maskType="idCard"
          tooltipTitle="点击复制身份证号"
          copySuccessMessage="身份证号已复制"
          copyErrorMessage="复制身份证号失败"
        />
      ),
    },
    { title: "证书名称", dataIndex: "certificateName", width: 180, render: (value) => value || "-" },
    { title: "结果", dataIndex: "status", width: 100, render: resultStatusTag },
    { title: "失败原因", dataIndex: "reason", width: 220, render: (value) => value || "-" },
  ];

  return (
    <Modal
      title="导入班级学员"
      open={open}
      width={920}
      okText="确认导入"
      cancelText="取消"
      confirmLoading={importing}
      okButtonProps={{ disabled: selectedOrderIds.length === 0 }}
      onOk={confirmImport}
      onCancel={onClose}
      destroyOnHidden
    >
      {contextHolder}
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-[8px] border border-slate-200 bg-slate-50 p-4">
          <div>
            <div className="text-sm font-medium text-slate-900">Excel模板导入</div>
            <div className="mt-1 text-xs text-slate-600">模板列：{TEMPLATE_COLUMNS.join("、")}</div>
          </div>
          <Space wrap>
            <PermissionControl permission="education:class:student:import">
              <Button icon={<Download size={16} />} onClick={downloadTemplate}>
                下载模板
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:class:student:import">
              <Upload {...uploadProps} disabled={uploading || previewing || !classItem}>
                <Button type="primary" icon={<UploadCloud size={16} />} loading={uploading || previewing}>
                  选择Excel
                </Button>
              </Upload>
            </PermissionControl>
          </Space>
        </div>
        {result ? (
          <div className="space-y-3">
            <Space wrap>
              <Tag color="blue">全部数量：{result.total}</Tag>
              <Tag color="green">可导入数量：{result.successCount}</Tag>
              <Tag color="red">不可导入数量：{result.failedCount}</Tag>
            </Space>
            <DataTable<EducationClassStudentImportPreviewRow>
              rowKey={importRowKey}
              columns={columns}
              dataSource={sortedItems}
              loading={previewing}
              rowSelection={{
                selectedRowKeys: selectedOrderIds,
                onChange: (keys) => {
                  const nextSelectedOrderIds = keys.filter((key): key is number => typeof key === "number");
                  setSelectedOrderIds(nextSelectedOrderIds);
                  if (classItem && result) {
                    setPreviewStateByClass((prev) => ({
                      ...prev,
                      [classItem.id]: { result, selectedOrderIds: nextSelectedOrderIds },
                    }));
                  }
                },
                getCheckboxProps: (record) => ({ disabled: record.status !== "SUCCESS" || !record.orderId }),
              }}
              pagination={{ pageSize: 10, showSizeChanger: false }}
              size="small"
            />
          </div>
        ) : (
          <div className="rounded-[8px] border border-dashed border-slate-200 py-10 text-center text-sm text-slate-500">
            请先下载模板，填写后选择Excel，系统校验通过后再确认导入。
          </div>
        )}
      </div>
    </Modal>
  );
}

export default ClassStudentImportModal;
