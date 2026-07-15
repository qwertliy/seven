import { useMemo, useState, type Key } from "react";
import { Button, Modal, Space, Tag, Upload, message, type UploadProps, type TableColumnsType } from "antd";
import { Download, UploadCloud } from "lucide-react";
import * as XLSX from "xlsx";
import DataTable from "@/components/DataTable";
import PermissionControl from "@/components/auth/PermissionControl";
import {
  importTeachingPlanStudents,
  type TeachingPlanDetail,
  type TeachingPlanStudentImportResult,
  type TeachingPlanStudentImportResultRow,
  type TeachingPlanStudentImportRowPayload,
} from "@/api/booking";

type StudentImportPanelProps = {
  plan: TeachingPlanDetail | null;
  onImported: (detail: TeachingPlanDetail) => void;
};

const TEMPLATE_COLUMNS = ["学员名称", "身份证号", "证书名称"];

function normalizeCellValue(value: unknown) {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return value.trim();
  if (typeof value === "number" || typeof value === "boolean") return String(value).trim();
  return String(value).trim();
}

function isPlaceholderColumn(key: string) {
  return key.trim() === "" || key.startsWith("__EMPTY");
}

function headersFromSheet(sheet: XLSX.WorkSheet) {
  const rows = XLSX.utils.sheet_to_json<unknown[]>(sheet, {
    header: 1,
    blankrows: false,
    defval: "",
    raw: false,
  });
  return (rows[0] ?? []).map(normalizeCellValue).filter((header) => header && !isPlaceholderColumn(header));
}

function rowsFromSheet(sheet: XLSX.WorkSheet): TeachingPlanStudentImportRowPayload[] {
  const rows = XLSX.utils.sheet_to_json<Record<string, unknown>>(sheet, {
    defval: "",
    raw: false,
  });
  return rows
    .map((row, index) => ({
      rowNo: index + 2,
      studentName: normalizeCellValue(row["学员名称"]),
      idCardNo: normalizeCellValue(row["身份证号"]),
      certificateInfo: normalizeCellValue(row["证书名称"]),
    }))
    .filter((row) => row.studentName || row.idCardNo || row.certificateInfo);
}

function validateHeaders(headers: string[]) {
  const headerSet = new Set(headers);
  return TEMPLATE_COLUMNS.filter((header) => !headerSet.has(header));
}

function downloadTemplate() {
  const worksheet = XLSX.utils.aoa_to_sheet([TEMPLATE_COLUMNS]);
  worksheet["!cols"] = [{ wch: 18 }, { wch: 18 }, { wch: 28 }];
  const workbook = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(workbook, worksheet, "上课学员导入模板");
  XLSX.writeFile(workbook, "教学计划上课学员导入模板.xlsx");
}

function resultStatusTag(status: TeachingPlanStudentImportResultRow["status"]) {
  if (status === "SUCCESS") return <Tag color="green">成功</Tag>;
  if (status === "SKIPPED") return <Tag color="gold">跳过</Tag>;
  return <Tag color="red">失败</Tag>;
}

function importRowKey(record: TeachingPlanStudentImportRowPayload) {
  return `${record.rowNo}-${record.idCardNo || record.studentName || record.certificateInfo}`;
}

/** Import teaching plan students from a local Excel file. */
function StudentImportPanel({ plan, onImported }: StudentImportPanelProps) {
  const [uploading, setUploading] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [confirmRows, setConfirmRows] = useState<TeachingPlanStudentImportRowPayload[]>([]);
  const [selectedImportRowKeys, setSelectedImportRowKeys] = useState<Key[]>([]);
  const [importing, setImporting] = useState(false);
  const [resultOpen, setResultOpen] = useState(false);
  const [result, setResult] = useState<TeachingPlanStudentImportResult>();

  const sortedItems = useMemo(
    () =>
      [...(result?.items || [])].sort((left, right) => {
        const weight = { FAILED: 0, SKIPPED: 1, SUCCESS: 2 };
        if (left.status !== right.status) return weight[left.status] - weight[right.status];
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
        if (!plan) {
          message.warning("请先选择教学计划");
          return false;
        }
        setUploading(true);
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
          const missingHeaders = validateHeaders(headers);
          if (missingHeaders.length > 0) {
            message.error(`表头格式不正确，缺少：${missingHeaders.join("、")}`);
            return false;
          }
          const rows = rowsFromSheet(sheet);
          if (rows.length === 0) {
            message.warning("未读取到可导入的学员数据");
            return false;
          }
          setConfirmRows(rows);
          setSelectedImportRowKeys(rows.map(importRowKey));
          setConfirmOpen(true);
          message.success(`已读取 ${rows.length} 条学员数据，请确认无误后导入`);
        } catch (error) {
          message.error(error instanceof Error ? error.message : "Excel解析失败");
        } finally {
          setUploading(false);
        }
        return false;
      },
    }),
    [plan],
  );

  const columns: TableColumnsType<TeachingPlanStudentImportResultRow> = [
    { title: "行号", dataIndex: "rowNo", width: 80, render: (value) => `第${value}行` },
    { title: "学员名称", dataIndex: "studentName", width: 140, render: (value) => value || "-" },
    { title: "身份证号", dataIndex: "idCardNo", width: 180, render: (value) => value || "-" },
    { title: "证书名称", dataIndex: "certificateInfo", width: 180, render: (value) => value || "-" },
    { title: "结果", dataIndex: "status", width: 90, render: resultStatusTag },
    { title: "说明", dataIndex: "message", width: 220, render: (value) => value || "-" },
  ];

  const previewColumns: TableColumnsType<TeachingPlanStudentImportRowPayload> = [
    { title: "行号", dataIndex: "rowNo", width: 80, render: (value) => `第${value}行` },
    { title: "学员名称", dataIndex: "studentName", width: 140, render: (value) => value || "-" },
    { title: "身份证号", dataIndex: "idCardNo", width: 180, render: (value) => value || "-" },
    { title: "证书名称", dataIndex: "certificateInfo", width: 180, render: (value) => value || "-" },
  ];

  const selectedImportRows = useMemo(() => {
    const selectedKeys = new Set(selectedImportRowKeys);
    return confirmRows.filter((row) => selectedKeys.has(importRowKey(row)));
  }, [confirmRows, selectedImportRowKeys]);

  const confirmRowKeys = useMemo(() => confirmRows.map(importRowKey), [confirmRows]);

  async function confirmImport() {
    if (!plan || selectedImportRows.length === 0) {
      message.warning("请至少选择一名学员后再导入");
      return;
    }
    setImporting(true);
    try {
      const nextResult = await importTeachingPlanStudents(plan.id, selectedImportRows);
      setResult(nextResult);
      setResultOpen(true);
      setConfirmOpen(false);
      setConfirmRows([]);
      setSelectedImportRowKeys([]);
      onImported(nextResult.detail);
      message.success(`导入完成：总人数 ${nextResult.total} 人，成功 ${nextResult.successCount} 人`);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "导入失败");
    } finally {
      setImporting(false);
    }
  }

  return (
    <div className="space-y-4 rounded-[8px] border border-slate-200 bg-slate-50 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-sm font-medium text-slate-900">Excel导入上课学员</div>
          <div className="mt-1 text-xs text-slate-600">模板列：{TEMPLATE_COLUMNS.join("、")}</div>
        </div>
        <Space wrap>
          <PermissionControl anyOf={["education:teaching-plan:import-students", "education:teaching-service-plan:import-students"]}>
            <Button icon={<Download size={16} />} onClick={downloadTemplate}>
              下载模板
            </Button>
          </PermissionControl>
          <PermissionControl anyOf={["education:teaching-plan:import-students", "education:teaching-service-plan:import-students"]}>
            <Upload {...uploadProps} disabled={uploading || !plan}>
              <Button type="primary" icon={<UploadCloud size={16} />} loading={uploading}>
                上传Excel
              </Button>
            </Upload>
          </PermissionControl>
        </Space>
      </div>
      <Modal
        title="确认导入学员"
        open={confirmOpen}
        width={760}
        okText="确认导入"
        cancelText="取消"
        confirmLoading={importing}
        okButtonProps={{ disabled: selectedImportRows.length === 0 }}
        onOk={confirmImport}
        onCancel={() => {
          if (!importing) {
            setConfirmOpen(false);
            setSelectedImportRowKeys([]);
          }
        }}
        destroyOnHidden
      >
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3 text-sm text-slate-600">
          <span>已从Excel读取 {confirmRows.length} 条学员数据，已选择 {selectedImportRows.length} 条。</span>
          <Space size="small">
            <Button size="small" onClick={() => setSelectedImportRowKeys(confirmRowKeys)} disabled={confirmRows.length === 0}>
              全选学员
            </Button>
            <Button size="small" onClick={() => setSelectedImportRowKeys([])} disabled={selectedImportRows.length === 0}>
              清空选择
            </Button>
          </Space>
        </div>
        <DataTable<TeachingPlanStudentImportRowPayload>
          rowKey={importRowKey}
          columns={previewColumns}
          dataSource={confirmRows}
          rowSelection={{
            selectedRowKeys: selectedImportRowKeys,
            onChange: setSelectedImportRowKeys,
          }}
          pagination={false}
          scroll={{ y: 420 }}
          size="small"
        />
      </Modal>
      <Modal
        title="导入结果"
        open={resultOpen}
        width={920}
        footer={[
          <Button key="close" type="primary" onClick={() => setResultOpen(false)}>
            关闭
          </Button>,
        ]}
        onCancel={() => setResultOpen(false)}
        destroyOnHidden
      >
        {result ? (
          <div className="space-y-4">
            <Space wrap>
              <Tag color="blue">导入总人数：{result.total}</Tag>
              <Tag color="green">成功：{result.successCount}</Tag>
              <Tag color="gold">跳过：{result.skippedCount}</Tag>
              <Tag color="red">失败：{result.failedCount}</Tag>
            </Space>
            <DataTable<TeachingPlanStudentImportResultRow>
              rowKey={(record) => `${record.rowNo}-${record.idCardNo || record.studentName || record.certificateInfo}`}
              columns={columns}
              dataSource={sortedItems}
              pagination={{ pageSize: 10, showSizeChanger: false }}
              size="small"
            />
          </div>
        ) : null}
      </Modal>
    </div>
  );
}

export default StudentImportPanel;
