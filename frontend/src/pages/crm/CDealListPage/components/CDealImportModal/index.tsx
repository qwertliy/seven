import { useMemo, useState } from "react";
import { Button, Empty, Modal, Space, Tag, Upload, message, type TableColumnsType, type UploadProps } from "antd";
import { Download, FileSpreadsheet, UploadCloud } from "lucide-react";
import * as XLSX from "xlsx";
import DataTable from "@/components/DataTable";
import MaskedCopyText from "@/components/MaskedCopyText";
import {
  downloadCDealImportTemplate,
  importCDeals,
  type CDealImportResult,
  type CDealImportResultRow,
  type CDealImportRowPayload,
} from "@/api/crm";

type CDealImportModalProps = {
  open: boolean;
  onClose: () => void;
  onImported: () => void;
};

type ParsedImportRow = CDealImportRowPayload & {
  clientErrors: string[];
  serverErrors: string[];
  status: "PENDING" | "SUCCESS" | "FAILED";
  orderNo?: string;
};

const TEMPLATE_COLUMNS = [
  "姓名",
  "手机号",
  "身份证号码",
  "性别",
  "学历",
  "地区",
  "是否在职",
  "成交站点",
  "成交渠道",
  "培训费",
  "鉴定费",
  "成交产品",
  "支付方式",
  "支付主体",
  "是否先服务后收费",
  "到账流水号",
  "备注",
];

const PAY_METHOD_LABELS = new Set(["在线支付", "线上支付", "银联支付", "扫码支付", "对公转账", "银行转账", "转账", "免费服务"]);
const REGION_LABELS = new Set(["主城", "区县", "省外"]);

function normalizeCellValue(value: unknown) {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return value.trim();
  if (typeof value === "number" || typeof value === "boolean") return String(value).trim();
  return String(value).trim();
}

function normalizeAmount(value: unknown) {
  const text = normalizeCellValue(value).replace(/,/g, "");
  if (!text) return undefined;
  const amount = Number(text);
  return Number.isFinite(amount) ? amount : Number.NaN;
}

function normalizeBoolean(value: unknown) {
  const text = normalizeCellValue(value);
  if (["是", "Y", "YES", "true", "TRUE", "1"].includes(text)) return true;
  if (["否", "N", "NO", "false", "FALSE", "0"].includes(text)) return false;
  return undefined;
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

function validateHeaders(headers: string[]) {
  const headerSet = new Set(headers);
  return TEMPLATE_COLUMNS.filter((header) => !headerSet.has(header));
}

function validateImportRow(row: CDealImportRowPayload) {
  const errors: string[] = [];
  const requiredChecks: Array<[keyof CDealImportRowPayload, string]> = [
    ["customerName", "姓名不能为空"],
    ["phone", "手机号不能为空"],
    ["idCardNo", "身份证号码不能为空"],
    ["studentRegionTypeLabel", "地区不能为空"],
    ["siteName", "成交站点不能为空"],
    ["productName", "成交产品不能为空"],
    ["dealPayMethodLabel", "支付方式不能为空"],
    ["remark", "备注不能为空"],
  ];
  requiredChecks.forEach(([key, error]) => {
    if (!normalizeCellValue(row[key])) errors.push(error);
  });
  if (row.isEmployed === undefined) errors.push("是否在职不能为空或不合法");
  if (row.serviceFirst === undefined) errors.push("是否先服务后收费不能为空或不合法");
  if (row.phone && !/^1\d{10}$/.test(row.phone)) errors.push("手机号格式不正确");
  if (row.idCardNo && !/(^\d{15}$)|(^\d{17}[\dXx]$)/.test(row.idCardNo)) errors.push("身份证号码格式不正确");
  if (row.sexLabel && !["男", "女", "MALE", "FEMALE", "1", "2"].includes(row.sexLabel)) errors.push("性别不合法");
  if (row.studentRegionTypeLabel && !REGION_LABELS.has(row.studentRegionTypeLabel)) errors.push("地区请填写主城、区县或省外");
  if (row.dealPayMethodLabel && !PAY_METHOD_LABELS.has(row.dealPayMethodLabel)) errors.push("支付方式请填写在线支付、扫码支付、对公转账或免费服务");
  if (Number.isNaN(row.trainingFeeAmount)) errors.push("培训费必须是数字");
  if (Number.isNaN(row.appraisalFeeAmount)) errors.push("鉴定费必须是数字");
  const trainingFeeAmount = Number(row.trainingFeeAmount || 0);
  const appraisalFeeAmount = Number(row.appraisalFeeAmount || 0);
  if (trainingFeeAmount < 0) errors.push("培训费不能小于0");
  if (appraisalFeeAmount < 0) errors.push("鉴定费不能小于0");
  if (row.dealPayMethodLabel !== "免费服务" && trainingFeeAmount + appraisalFeeAmount <= 0) {
    errors.push("非免费服务订单的培训费和鉴定费合计必须大于0");
  }
  if (["在线支付", "线上支付", "银联支付", "扫码支付", "对公转账", "银行转账", "转账"].includes(row.dealPayMethodLabel || "") && !row.businessSubjectName) {
    errors.push("支付主体不能为空");
  }
  if (["对公转账", "银行转账", "转账"].includes(row.dealPayMethodLabel || "") && !row.serviceFirst && !row.fundLedgerNo) {
    errors.push("对公转账且非先服务后收费时，到账流水号不能为空");
  }
  return errors;
}

function rowsFromSheet(sheet: XLSX.WorkSheet): ParsedImportRow[] {
  const rows = XLSX.utils.sheet_to_json<Record<string, unknown>>(sheet, {
    defval: "",
    raw: false,
  });
  return rows
    .map((row, index) => {
      const parsed: CDealImportRowPayload = {
        rowNo: index + 2,
        customerName: normalizeCellValue(row["姓名"]),
        phone: normalizeCellValue(row["手机号"]),
        idCardNo: normalizeCellValue(row["身份证号码"]),
        sexLabel: normalizeCellValue(row["性别"]),
        education: normalizeCellValue(row["学历"]),
        studentRegionTypeLabel: normalizeCellValue(row["地区"]),
        isEmployed: normalizeBoolean(row["是否在职"]),
        siteName: normalizeCellValue(row["成交站点"]),
        channelName: normalizeCellValue(row["成交渠道"]),
        trainingFeeAmount: normalizeAmount(row["培训费"]),
        appraisalFeeAmount: normalizeAmount(row["鉴定费"]),
        productName: normalizeCellValue(row["成交产品"]),
        dealPayMethodLabel: normalizeCellValue(row["支付方式"]),
        businessSubjectName: normalizeCellValue(row["支付主体"]),
        serviceFirst: normalizeBoolean(row["是否先服务后收费"]) ?? false,
        fundLedgerNo: normalizeCellValue(row["到账流水号"]),
        remark: normalizeCellValue(row["备注"]),
      };
      const hasValue = TEMPLATE_COLUMNS.some((column) => normalizeCellValue(row[column]));
      return hasValue
        ? {
            ...parsed,
            clientErrors: validateImportRow(parsed),
            serverErrors: [],
            status: "PENDING" as const,
          }
        : undefined;
    })
    .filter(Boolean) as ParsedImportRow[];
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function mergeServerResult(rows: ParsedImportRow[], result: CDealImportResult) {
  const resultMap = new Map<number, CDealImportResultRow>();
  result.rows.forEach((row) => resultMap.set(row.rowNo, row));
  return rows.map((row) => {
    const serverRow = resultMap.get(row.rowNo);
    if (!serverRow) return row;
    return {
      ...row,
      status: serverRow.status,
      serverErrors: serverRow.errors || [],
      orderNo: serverRow.orderNo,
    };
  });
}

function statusTag(row: ParsedImportRow) {
  if (row.clientErrors.length || row.serverErrors.length || row.status === "FAILED") {
    return <Tag color="red">不可导入</Tag>;
  }
  if (row.status === "SUCCESS") {
    return <Tag color="green">导入成功</Tag>;
  }
  return <Tag color="blue">待导入</Tag>;
}

/** Import C-end deal orders from a local Excel file. */
function CDealImportModal({ open, onClose, onImported }: CDealImportModalProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [uploading, setUploading] = useState(false);
  const [importing, setImporting] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [rows, setRows] = useState<ParsedImportRow[]>([]);

  const sortedRows = useMemo(
    () =>
      [...rows].sort((left, right) => {
        const leftFailed = left.clientErrors.length > 0 || left.serverErrors.length > 0 || left.status === "FAILED";
        const rightFailed = right.clientErrors.length > 0 || right.serverErrors.length > 0 || right.status === "FAILED";
        if (leftFailed !== rightFailed) return leftFailed ? -1 : 1;
        return left.rowNo - right.rowNo;
      }),
    [rows],
  );
  const clientFailedCount = rows.filter((row) => row.clientErrors.length > 0).length;
  const serverFailedCount = rows.filter((row) => row.serverErrors.length > 0 || row.status === "FAILED").length;
  const successCount = rows.filter((row) => row.status === "SUCCESS").length;
  const canImport = rows.length > 0 && clientFailedCount === 0 && successCount === 0;

  const uploadProps: UploadProps = useMemo(
    () => ({
      accept: ".xlsx,.xls,.csv",
      multiple: false,
      showUploadList: false,
      beforeUpload: async (file) => {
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
          const nextRows = rowsFromSheet(sheet);
          if (nextRows.length === 0) {
            messageApi.warning("未读取到可导入的成交订单");
            return false;
          }
          if (nextRows.length > 1000) {
            messageApi.error("单次最多导入1000行，请拆分文件后重试");
            return false;
          }
          setRows(nextRows);
          const failedCount = nextRows.filter((row) => row.clientErrors.length > 0).length;
          messageApi.success(`已解析 ${nextRows.length} 行，发现 ${failedCount} 行格式问题`);
        } catch (error) {
          messageApi.error(error instanceof Error ? error.message : "Excel解析失败");
        } finally {
          setUploading(false);
        }
        return false;
      },
    }),
    [messageApi],
  );

  async function handleDownloadTemplate() {
    setDownloading(true);
    try {
      const blob = await downloadCDealImportTemplate();
      downloadBlob(blob, "订单导入模板.xlsx");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "下载模板失败");
    } finally {
      setDownloading(false);
    }
  }

  async function handleImport() {
    if (!canImport) {
      messageApi.warning("请先上传并修正错误数据");
      return;
    }
    setImporting(true);
    try {
      const result = await importCDeals(
        rows.map((row) => ({
          customerName: row.customerName,
          phone: row.phone,
          idCardNo: row.idCardNo,
          sexLabel: row.sexLabel,
          education: row.education,
          studentRegionTypeLabel: row.studentRegionTypeLabel,
          isEmployed: row.isEmployed,
          siteName: row.siteName,
          trainingFeeAmount: row.trainingFeeAmount,
          appraisalFeeAmount: row.appraisalFeeAmount,
          productName: row.productName,
          dealPayMethodLabel: row.dealPayMethodLabel,
          businessSubjectName: row.businessSubjectName,
          serviceFirst: row.serviceFirst,
          fundLedgerNo: row.fundLedgerNo,
          remark: row.remark,
        })),
      );
      const nextRows = mergeServerResult(rows, result);
      setRows(nextRows);
      if (result.failedCount > 0) {
        messageApi.error(`导入失败 ${result.failedCount} 行，请查看错误信息`);
        return;
      }
      messageApi.success(`导入完成：成功 ${result.successCount} 行`);
      onImported();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "导入失败");
    } finally {
      setImporting(false);
    }
  }

  function handleClose() {
    setRows([]);
    onClose();
  }

  const columns: TableColumnsType<ParsedImportRow> = [
    { title: "行号", dataIndex: "rowNo", width: 80, fixed: "left", render: (value) => `第${value}行` },
    { title: "状态", width: 110, fixed: "left", render: (_, record) => statusTag(record) },
    { title: "姓名", dataIndex: "customerName", width: 120, render: (value) => value || "-" },
    {
      title: "手机号",
      dataIndex: "phone",
      width: 140,
      render: (value) => (
        <MaskedCopyText value={value} masked maskType="phone" tooltipTitle="点击复制手机号" copySuccessMessage="手机号已复制" />
      ),
    },
    {
      title: "身份证号码",
      dataIndex: "idCardNo",
      width: 190,
      render: (value) => (
        <MaskedCopyText value={value} masked maskType="idCard" tooltipTitle="点击复制身份证号" copySuccessMessage="身份证号已复制" />
      ),
    },
    { title: "地区", dataIndex: "studentRegionTypeLabel", width: 100, render: (value) => value || "-" },
    { title: "在职", dataIndex: "isEmployed", width: 90, render: (value) => (value === undefined ? "-" : value ? "是" : "否") },
    { title: "成交站点", dataIndex: "siteName", width: 150, render: (value) => value || "-" },
    { title: "成交渠道", dataIndex: "channelName", width: 220, render: (value) => value || "-" },
    { title: "成交产品", dataIndex: "productName", width: 260, render: (value) => value || "-" },
    { title: "培训费", dataIndex: "trainingFeeAmount", width: 100, render: (value) => (value === undefined ? "-" : value) },
    { title: "鉴定费", dataIndex: "appraisalFeeAmount", width: 100, render: (value) => (value === undefined ? "-" : value) },
    { title: "支付方式", dataIndex: "dealPayMethodLabel", width: 120, render: (value) => value || "-" },
    { title: "支付主体", dataIndex: "businessSubjectName", width: 220, render: (value) => value || "-" },
    { title: "先服务后收费", dataIndex: "serviceFirst", width: 130, render: (value) => (value ? "是" : "否") },
    { title: "到账流水号", dataIndex: "fundLedgerNo", width: 150, render: (value) => value || "-" },
    { title: "订单编号", dataIndex: "orderNo", width: 140, render: (value) => value || "-" },
    {
      title: "错误信息",
      width: 320,
      fixed: "right",
      render: (_, record) => {
        const errors = [...record.clientErrors, ...record.serverErrors];
        return errors.length ? <span className="text-rose-600">{errors.join("；")}</span> : "-";
      },
    },
  ];

  return (
    <Modal
      destroyOnHidden
      open={open}
      width="86vw"
      title="导入成交订单"
      onCancel={handleClose}
      footer={[
        <Button key="close" onClick={handleClose}>关闭</Button>,
        <Button key="import" type="primary" loading={importing} disabled={!canImport} onClick={handleImport}>确认导入</Button>,
      ]}
    >
      {contextHolder}
      <div className="space-y-4">
        <div className="flex flex-col gap-3 rounded-md border border-slate-200 bg-slate-50 p-4 md:flex-row md:items-center md:justify-between">
          <div className="flex items-start gap-3">
            <FileSpreadsheet className="mt-1 text-blue-600" size={24} />
            <div>
              <div className="text-sm font-medium text-slate-900">Excel模板导入</div>
              <div className="text-xs text-slate-500">先下载模板，填写后选择文件；前端解析校验通过后再提交后端业务校验。</div>
            </div>
          </div>
          <Space wrap>
            <Button icon={<Download size={16} />} loading={downloading} onClick={handleDownloadTemplate}>下载模板</Button>
            <Upload {...uploadProps} disabled={uploading || importing}>
              <Button type="primary" icon={<UploadCloud size={16} />} loading={uploading}>选择Excel</Button>
            </Upload>
            <Button disabled={rows.length === 0 || importing} onClick={() => setRows([])}>清空</Button>
          </Space>
        </div>
        <Space wrap>
          <Tag color="blue">解析总数：{rows.length}</Tag>
          <Tag color={clientFailedCount ? "red" : "green"}>前端错误：{clientFailedCount}</Tag>
          <Tag color={serverFailedCount ? "red" : "green"}>后端错误：{serverFailedCount}</Tag>
          <Tag color={successCount ? "green" : "default"}>导入成功：{successCount}</Tag>
        </Space>
        {rows.length > 0 ? (
          <DataTable
            rowKey={(record) => `${record.rowNo}-${record.phone || record.customerName || ""}`}
            columns={columns}
            dataSource={sortedRows}
            pagination={false}
            scroll={{ x: 2600, y: 460 }}
          />
        ) : (
          <div className="rounded-md border border-dashed border-slate-200 py-10">
            <Empty description="请先选择Excel文件" />
          </div>
        )}
      </div>
    </Modal>
  );
}

export default CDealImportModal;
