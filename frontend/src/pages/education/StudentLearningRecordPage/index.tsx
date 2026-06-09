import { useEffect, useState } from "react";
import {
  Button,
  DatePicker,
  Drawer,
  Form,
  Input,
  Modal,
  Select,
  Space,
  Statistic,
  Upload,
  message,
  type TableColumnsType,
} from "antd";
import {
  DownloadOutlined,
  FileExcelOutlined,
  ReloadOutlined,
  SearchOutlined,
  UploadOutlined,
} from "@ant-design/icons";
import * as XLSX from "xlsx";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import ProductCascadeSelector, {
  type ProductCascadeValue,
} from "@/components/ProductCascadeSelector";
import StatusTag from "@/components/StatusTag";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import PermissionControl from "@/components/auth/PermissionControl";
import {
  downloadStudentLearningImportTemplate,
  exportStudentLearningImport,
  fetchStudentLearningLessons,
  fetchStudentLearningRecords,
  previewStudentLearningImport,
  type StudentLearningCompleteStatus,
  type StudentLearningImportPreviewItem,
  type StudentLearningImportRowPayload,
  type StudentLearningLessonItem,
  type StudentLearningRecordItem,
  type StudentLearningStatus,
} from "@/api/studentLearningRecords";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  productSelection?: ProductCascadeValue;
  learningStatus?: StudentLearningStatus;
  studiedRange?: [unknown, unknown];
};

const learningStatusOptions = [
  { label: "未开始", value: "UNSTARTED" },
  { label: "学习中", value: "STUDYING" },
  { label: "已学完", value: "COMPLETED" },
];

const completeStatusOptions = [
  { label: "已看完", value: "COMPLETED" },
  { label: "未看完", value: "UNCOMPLETED" },
];

const importStatusLabels: Record<StudentLearningImportPreviewItem["status"], string> = {
  MATCHED: "已匹配",
  NOT_MATCHED: "未匹配",
  DUPLICATED: "重复匹配",
  INVALID: "字段错误",
};

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function durationText(seconds?: number) {
  const total = Math.max(0, Math.floor(seconds ?? 0));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secondsPart = total % 60;
  if (hours > 0) return `${hours}小时${minutes}分${secondsPart}秒`;
  if (minutes > 0) return `${minutes}分${secondsPart}秒`;
  return `${secondsPart}秒`;
}

function learningStatus(record: StudentLearningRecordItem) {
  if (!record.studiedLessonCount) return { label: "未开始", variant: "warning" as const };
  if (record.totalLessonCount > 0 && record.studiedLessonCount >= record.totalLessonCount) {
    return { label: "已学完", variant: "success" as const };
  }
  return { label: "学习中", variant: "info" as const };
}

function readExcelCell(value: unknown) {
  return String(value ?? "").trim();
}

async function parseStudentImportWorkbook(file: File): Promise<StudentLearningImportRowPayload[]> {
  const arrayBuffer = await file.arrayBuffer();
  const workbook = XLSX.read(arrayBuffer, { type: "array" });
  const sheetName = workbook.SheetNames[0];
  if (!sheetName) {
    throw new Error("Excel文件为空，请使用模板填写后再导入");
  }
  const worksheet = workbook.Sheets[sheetName];
  const matrix = XLSX.utils.sheet_to_json<unknown[]>(worksheet, {
    header: 1,
    defval: "",
    raw: false,
  }) as unknown[][];
  const headers = (matrix[0] ?? []).map(readExcelCell);
  const headerIndex = new Map(headers.map((header, index) => [header, index]));
  const missingHeaders = ["姓名", "手机号", "身份证号"].filter((header) => !headerIndex.has(header));
  if (missingHeaders.length) {
    throw new Error(`导入模板缺少字段：${missingHeaders.join("、")}`);
  }
  const rows = matrix
    .slice(1)
    .map((row, index) => {
      const name = readExcelCell(row[headerIndex.get("姓名") ?? -1]);
      const phone = readExcelCell(row[headerIndex.get("手机号") ?? -1]);
      const idCardNo = readExcelCell(row[headerIndex.get("身份证号") ?? -1]);
      return { rowNo: index + 2, name, phone, idCardNo };
    })
    .filter((row) => row.name || row.phone || row.idCardNo);
  if (!rows.length) {
    throw new Error("导入数据为空，请至少填写一行学员信息");
  }
  if (rows.length > 5000) {
    throw new Error("单次最多匹配5000行学员信息，请拆分后再导入");
  }
  return rows;
}

function ImportLearningRecordModal({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const [fileName, setFileName] = useState("");
  const [rows, setRows] = useState<StudentLearningImportRowPayload[]>([]);
  const [items, setItems] = useState<StudentLearningImportPreviewItem[]>([]);
  const [stats, setStats] = useState<{
    total: number;
    matchedCount: number;
    notMatchedCount: number;
    duplicatedCount: number;
    invalidCount: number;
  } | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [downloading, setDownloading] = useState(false);

  const reset = () => {
    setFileName("");
    setRows([]);
    setItems([]);
    setStats(null);
  };

  const handleClose = () => {
    reset();
    onClose();
  };

  const downloadTemplate = async () => {
    setDownloading(true);
    try {
      const blob = await downloadStudentLearningImportTemplate();
      downloadBlob(blob, "学员学习记录导入模板.xlsx");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "下载模板失败");
    } finally {
      setDownloading(false);
    }
  };

  const previewRows = async (nextRows: StudentLearningImportRowPayload[]) => {
    setPreviewing(true);
    try {
      const data = await previewStudentLearningImport(nextRows);
      setItems(data.items);
      setStats(data.stats);
      message.success("名单匹配完成");
      return true;
    } catch (error) {
      setItems([]);
      setStats(null);
      message.error(error instanceof Error ? error.message : "名单匹配失败");
      return false;
    } finally {
      setPreviewing(false);
    }
  };

  const parseAndPreview = async (file: File) => {
    try {
      const nextRows = await parseStudentImportWorkbook(file);
      setFileName(file.name);
      const success = await previewRows(nextRows);
      setRows(success ? nextRows : []);
    } catch (error) {
      reset();
      message.error(error instanceof Error ? error.message : "Excel解析失败，请检查模板格式");
    }
  };

  const exportImport = async () => {
    if (!rows.length) {
      message.warning("请先选择Excel并完成匹配");
      return;
    }
    setExporting(true);
    try {
      const blob = await exportStudentLearningImport(rows);
      downloadBlob(blob, `学员学习情况统计表-${new Date().toISOString().slice(0, 10)}.xlsx`);
      message.success("匹配结果已下载");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "下载匹配结果失败");
    } finally {
      setExporting(false);
    }
  };

  const columns: TableColumnsType<StudentLearningImportPreviewItem> = [
    { title: "行号", dataIndex: "rowNo", width: 80 },
    { title: "姓名", dataIndex: "name", width: 120 },
    { title: "手机号", dataIndex: "phone", width: 140 },
    { title: "身份证号", dataIndex: "idCardNo", width: 190 },
    {
      title: "匹配状态",
      dataIndex: "status",
      width: 110,
      render: (value: StudentLearningImportPreviewItem["status"]) => {
        const variant = value === "MATCHED" ? "success" : value === "DUPLICATED" ? "warning" : "danger";
        return <StatusTag variant={variant} label={importStatusLabels[value] ?? value} />;
      },
    },
    {
      title: "匹配学员",
      dataIndex: "studentName",
      width: 160,
      render: (value, record) =>
        record.studentId ? (
          <StudentProfilePopover
            studentId={record.studentId}
            name={value}
            phone={record.matchedPhone}
            idCardNo={record.matchedIdCardNo}
          />
        ) : (
          value || "-"
        ),
    },
    { title: "说明", dataIndex: "reason", width: 240, render: (value) => value || "-" },
  ];

  return (
    <Modal
      title="匹配学员学习记录"
      open={open}
      width={980}
      onCancel={handleClose}
      footer={[
        <Button key="template" icon={<DownloadOutlined />} loading={downloading} onClick={downloadTemplate}>
          下载模板
        </Button>,
        <PermissionControl key="export" permission="education:student-learning-record:export">
          <Button type="primary" icon={<FileExcelOutlined />} loading={exporting} disabled={!rows.length} onClick={exportImport}>
            下载匹配结果
          </Button>
        </PermissionControl>,
      ]}
    >
      <div className="space-y-4">
        <div className="flex flex-col gap-3 rounded-[8px] border border-dashed border-slate-300 bg-slate-50 p-4 md:flex-row md:items-center md:justify-between">
          <div className="min-w-0">
            <div className="text-sm font-medium text-slate-900">{fileName || "请选择按模板填写的Excel文件"}</div>
            <div className="mt-1 text-xs text-slate-500">文件只在浏览器本地解析，不会上传到服务器；解析后仅提交姓名、手机号、身份证号用于匹配。</div>
          </div>
          <Upload
            accept=".xlsx,.xls"
            maxCount={1}
            showUploadList={false}
            beforeUpload={(file) => {
              void parseAndPreview(file);
              return false;
            }}
          >
            <Button icon={<UploadOutlined />} loading={previewing}>
              {rows.length ? "重新选择Excel" : "选择Excel并匹配"}
            </Button>
          </Upload>
        </div>
        {stats ? (
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            <div className="rounded-[8px] bg-slate-50 p-3 text-center">
              <Statistic title="总行数" value={stats.total} />
            </div>
            <div className="rounded-[8px] bg-emerald-50 p-3 text-center">
              <Statistic title="已匹配" value={stats.matchedCount} />
            </div>
            <div className="rounded-[8px] bg-amber-50 p-3 text-center">
              <Statistic title="未匹配" value={stats.notMatchedCount} />
            </div>
            <div className="rounded-[8px] bg-orange-50 p-3 text-center">
              <Statistic title="重复匹配" value={stats.duplicatedCount} />
            </div>
            <div className="rounded-[8px] bg-rose-50 p-3 text-center">
              <Statistic title="字段错误" value={stats.invalidCount} />
            </div>
          </div>
        ) : null}
        <DataTable<StudentLearningImportPreviewItem>
          rowKey="rowNo"
          size="small"
          columns={columns}
          dataSource={items}
          pagination={items.length > 10 ? { pageSize: 10 } : false}
          scroll={{ x: 1040 }}
        />
      </div>
    </Modal>
  );
}

function LearningRecordDetailDrawer({
  record,
  onClose,
}: {
  record: StudentLearningRecordItem | null;
  onClose: () => void;
}) {
  const [form] = Form.useForm<{ keyword?: string; completeStatus?: StudentLearningCompleteStatus }>();
  const [items, setItems] = useState<StudentLearningLessonItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);

  const loadLessons = async (nextPage = page, nextPageSize = pageSize) => {
    if (!record) return;
    const values = form.getFieldsValue();
    setLoading(true);
    try {
      const data = await fetchStudentLearningLessons(record.studentId, record.certificateId, {
        keyword: values.keyword?.trim(),
        completeStatus: values.completeStatus,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(data.items);
      setTotal(data.total);
      setPage(data.page);
      setPageSize(data.pageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "学习明细加载失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (record) {
      form.resetFields();
      void loadLessons(1, 10);
    }
  }, [record?.studentId, record?.certificateId]);

  const columns: TableColumnsType<StudentLearningLessonItem> = [
    { title: "课时标题", dataIndex: "lessonTitle", width: 260 },
    { title: "所属课程", dataIndex: "courseName", width: 240 },
    { title: "所属章节", dataIndex: "chapterName", width: 220 },
    { title: "学习次数", dataIndex: "studyCount", width: 100 },
    {
      title: "是否看完",
      dataIndex: "isCompleteWatch",
      width: 110,
      render: (value) =>
        value ? <StatusTag variant="success" label="已看完" /> : <StatusTag variant="warning" label="未看完" />,
    },
    {
      title: "学习时长",
      dataIndex: "studyTimeSeconds",
      width: 130,
      render: (value) => durationText(value),
    },
    {
      title: "开始学习时间",
      dataIndex: "firstStudiedAt",
      width: 170,
      render: (value) => formatDateTime(value),
    },
    {
      title: "最后学习时间",
      dataIndex: "lastStudiedAt",
      width: 170,
      render: (value) => formatDateTime(value),
    },
  ];

  return (
    <Drawer
      title={record ? `${record.studentName} - ${record.certificateName} 学习明细` : "学习明细"}
      open={Boolean(record)}
      width={980}
      onClose={onClose}
      destroyOnHidden
    >
      <div className="space-y-4">
        {record ? (
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <div className="rounded-[8px] bg-slate-50 p-3 text-center">
              <Statistic title="总课时数" value={record.totalLessonCount} />
            </div>
            <div className="rounded-[8px] bg-slate-50 p-3 text-center">
              <Statistic title="已学课时数" value={record.studiedLessonCount} />
            </div>
            <div className="rounded-[8px] bg-slate-50 p-3 text-center">
              <Statistic title="学习次数" value={record.studyCount} />
            </div>
            <div className="rounded-[8px] bg-slate-50 p-3 text-center">
              <Statistic title="学习时长" value={durationText(record.studyTimeSeconds)} />
            </div>
          </div>
        ) : null}
        <Form form={form} layout="vertical" onFinish={() => loadLessons(1, pageSize)}>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <Form.Item label="关键词" name="keyword" className="mb-0">
              <Input allowClear placeholder="课时/课程/章节" />
            </Form.Item>
            <Form.Item label="是否看完" name="completeStatus" className="mb-0">
              <Select allowClear options={completeStatusOptions} placeholder="全部" />
            </Form.Item>
            <Form.Item label=" " className="mb-0">
              <Space>
                <Button type="primary" htmlType="submit" icon={<SearchOutlined />}>
                  查询
                </Button>
                <Button
                  icon={<ReloadOutlined />}
                  onClick={() => {
                    form.resetFields();
                    loadLessons(1, pageSize);
                  }}
                >
                  重置
                </Button>
              </Space>
            </Form.Item>
          </div>
        </Form>
        <DataTable<StudentLearningLessonItem>
          rowKey="lessonId"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            onChange: (nextPage, nextPageSize) => loadLessons(nextPage, nextPageSize),
          }}
          scroll={{ x: 1400 }}
        />
      </div>
    </Drawer>
  );
}

/**
 * Render student certificate learning summaries with import-export tools.
 */
function StudentLearningRecordPage() {
  const [form] = Form.useForm<FilterValues>();
  const [items, setItems] = useState<StudentLearningRecordItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [importOpen, setImportOpen] = useState(false);
  const [detailRecord, setDetailRecord] = useState<StudentLearningRecordItem | null>(null);

  const buildQuery = (nextPage = page, nextPageSize = pageSize) => {
    const values = form.getFieldsValue();
    const range = values.studiedRange as
      | [{ format: (pattern: string) => string }, { format: (pattern: string) => string }]
      | undefined;
    return {
      keyword: values.keyword?.trim(),
      productId: values.productSelection?.productId,
      certificateId: values.productSelection?.certificateId,
      workTypeId: values.productSelection?.workTypeId,
      workLevelId: values.productSelection?.workLevelId,
      workDirectionId: values.productSelection?.workDirectionId,
      learningStatus: values.learningStatus,
      studiedStart: range?.[0]?.format("YYYY-MM-DD"),
      studiedEnd: range?.[1]?.format("YYYY-MM-DD"),
      page: nextPage,
      pageSize: nextPageSize,
    };
  };

  const loadRecords = async (nextPage = page, nextPageSize = pageSize) => {
    setLoading(true);
    try {
      const data = await fetchStudentLearningRecords(buildQuery(nextPage, nextPageSize));
      setItems(data.items);
      setTotal(data.total);
      setPage(data.page);
      setPageSize(data.pageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "学习记录加载失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadRecords(1, pageSize);
  }, []);

  const columns: TableColumnsType<StudentLearningRecordItem> = [
    {
      title: "学员",
      dataIndex: "studentName",
      width: 170,
      render: (_, record) => (
        <StudentProfilePopover
          studentId={record.studentId}
          name={record.studentName}
          phone={record.phone}
          idCardNo={record.idCardNo}
          certificateName={record.certificateName}
        />
      ),
    },
    { title: "证书", dataIndex: "certificateName", width: 240 },
    { title: "总课时数", dataIndex: "totalLessonCount", width: 110 },
    { title: "已学课时数", dataIndex: "studiedLessonCount", width: 120 },
    { title: "学习次数", dataIndex: "studyCount", width: 110 },
    {
      title: "学习时长",
      dataIndex: "studyTimeSeconds",
      width: 130,
      render: (value) => durationText(value),
    },
    {
      title: "开始学习时间",
      dataIndex: "firstStudiedAt",
      width: 170,
      render: (value) => formatDateTime(value),
    },
    {
      title: "最后学习时间",
      dataIndex: "lastStudiedAt",
      width: 170,
      render: (value) => formatDateTime(value),
    },
    {
      title: "学习状态",
      key: "learningStatus",
      width: 110,
      render: (_, record) => {
        const status = learningStatus(record);
        return <StatusTag variant={status.variant} label={status.label} />;
      },
    },
    {
      title: "操作",
      key: "actions",
      width: 120,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="education:student-learning-record:detail">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => setDetailRecord(record)}
            >
              学习明细
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="学习记录"
        actions={
          <PermissionControl permission="education:student-learning-record:import">
            <Button type="primary" icon={<UploadOutlined />} onClick={() => setImportOpen(true)}>
              匹配学员学习记录
            </Button>
          </PermissionControl>
        }
      />

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" onFinish={() => loadRecords(1, pageSize)}>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
            <Form.Item label="关键词" name="keyword" className="mb-0">
              <Input allowClear placeholder="姓名/手机号/身份证/编号" />
            </Form.Item>
            <Form.Item label="产品证书" name="productSelection" className="mb-0">
              <ProductCascadeSelector placeholder="工种/等级/方向/证书/产品" />
            </Form.Item>
            <Form.Item label="学习状态" name="learningStatus" className="mb-0">
              <Select allowClear options={learningStatusOptions} placeholder="全部" />
            </Form.Item>
            <Form.Item label="学习时间" name="studiedRange" className="mb-0">
              <DatePicker.RangePicker className="w-full" />
            </Form.Item>
            <Form.Item label=" " className="mb-0">
              <Space>
                <Button type="primary" htmlType="submit" icon={<SearchOutlined />}>
                  查询
                </Button>
                <Button
                  icon={<ReloadOutlined />}
                  onClick={() => {
                    form.resetFields();
                    loadRecords(1, pageSize);
                  }}
                >
                  重置
                </Button>
              </Space>
            </Form.Item>
          </div>
        </Form>
      </div>

      <div className="prototype-table-card">
        <DataTable<StudentLearningRecordItem>
          rowKey={(record) => `${record.studentId}-${record.certificateId}`}
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            onChange: (nextPage, nextPageSize) => loadRecords(nextPage, nextPageSize),
          }}
          scroll={{ x: 1500 }}
        />
      </div>

      <ImportLearningRecordModal open={importOpen} onClose={() => setImportOpen(false)} />
      <LearningRecordDetailDrawer record={detailRecord} onClose={() => setDetailRecord(null)} />
    </div>
  );
}

export default StudentLearningRecordPage;
