import { useEffect, useMemo, useState } from "react";
import { Button, Checkbox, Drawer, Form, Image, Input, InputNumber, Modal, Spin, Tag, Tooltip, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import FileUploader from "@/components/FileUploader";
import FilePreviewModal from "@/components/FilePreviewModal";
import Select from "@/components/Select";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import StatusTag from "@/components/StatusTag";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash, enumLabel, textOrDash } from "@/pages/crm/cCrmShared";
import {
  fetchFinanceRebateApplicationCandidates,
  fetchFinanceRebateApplications,
  submitFinanceRebateApplicationRequest,
  type FinanceRebateApplication,
  type FinanceRebateApplicationCandidate,
  type FinanceRebateApplicationSubmitItem,
} from "@/api/finance";
import { fetchSystemOrderChannelOptions, type SystemOrderChannelOption } from "@/api/system";
import type { FileAsset } from "@/api/storage";

type RebateSubmitRow = FinanceRebateApplicationSubmitItem & {
  orderNo: string;
  customerName?: string;
  phone?: string;
  studentId?: number;
  productId?: number;
  productName?: string;
  orderAmount: number;
  channelName?: string;
  channelType?: string;
  isSpecialChannel?: boolean;
  channelBasePrice?: number;
  defaultRebateAmount?: number;
  validationMessage?: string;
  paidAt?: string;
  channelLocked?: boolean;
};

type RebateFormValues = {
  rebateReason: string;
  invoiceFiles: FileAsset[];
  remark?: string;
  items: RebateSubmitRow[];
};

type RebateApplicationSubmitDrawerProps = {
  open: boolean;
  onClose: () => void;
  onSubmitted?: () => void | Promise<void>;
};

type ListField = {
  key: number;
  name: number;
};

type CompactFileUploaderProps = {
  value?: FileAsset[];
  onChange?: (files: FileAsset[]) => void;
  bizType: string;
  buttonText: string;
};

type InvoicePickerState = {
  rowIndex: number;
  selectedKeys: string[];
} | null;

const CANDIDATE_PAGE_SIZE = 100;
const SPECIAL_CHANNEL_DEFAULT_REBATE_AMOUNT = 200;

function channelHasProduct(channel: SystemOrderChannelOption | undefined, productId?: number) {
  if (!channel) {
    return false;
  }
  if (channel.channelType === "SPECIAL") {
    return true;
  }
  if (!productId) return false;
  return Boolean(channel.productPrices?.some((item) => item.productId === productId));
}

function channelOptionsForProduct(row: RebateSubmitRow | undefined, channelOptions: SystemOrderChannelOption[]) {
  return channelOptions
    .filter((item) => channelHasProduct(item, row?.productId))
    .map((item) => ({
      label: item.channelType === "SPECIAL" ? `${item.label}（特殊渠道）` : item.label,
      value: item.value,
    }));
}

function toSubmitRow(
  candidate: FinanceRebateApplicationCandidate,
  channelOptions: SystemOrderChannelOption[] = [],
): RebateSubmitRow {
  const draftRow: RebateSubmitRow = {
    orderId: candidate.orderId,
    orderNo: candidate.orderNo,
    customerName: candidate.customerName,
    phone: candidate.phone,
    studentId: candidate.studentId,
    productId: candidate.productId,
    productName: candidate.productName,
    orderAmount: candidate.orderAmount,
    channelId: candidate.channelId,
    channelName: candidate.channelName,
    channelType: candidate.channelType,
    isSpecialChannel: candidate.isSpecialChannel,
    channelBasePrice: candidate.channelBasePrice,
    defaultRebateAmount: candidate.defaultRebateAmount,
    validationMessage: candidate.validationMessage,
    paidAt: candidate.paidAt,
    channelLocked: Boolean(candidate.channelId && !candidate.channelMissing),
    rebateAmount: candidate.defaultRebateAmount,
    amountModified: false,
    amountRemark: "",
    invoiceFiles: [],
    transferScreenshotFiles: [],
  };
  const cap = getChannelCap(draftRow, channelOptions);
  if (cap.maxAmount === undefined) {
    return draftRow;
  }
  return {
    ...draftRow,
    isSpecialChannel: cap.isSpecial,
    channelBasePrice: cap.basePrice,
    defaultRebateAmount: cap.defaultAmount,
    validationMessage: cap.validationMessage,
    rebateAmount: cap.defaultAmount,
  };
}

function fileRequired(messageText: string) {
  return {
    validator: (_: unknown, value?: FileAsset[]) => {
      if (Array.isArray(value) && value.length > 0) {
        return Promise.resolve();
      }
      return Promise.reject(new Error(messageText));
    },
  };
}

function getChannelCap(
  row: RebateSubmitRow | undefined,
  channelOptions: SystemOrderChannelOption[],
) {
  if (!row?.channelId) {
    return {
      isSpecial: false,
      basePrice: row?.channelBasePrice,
      defaultAmount: row?.defaultRebateAmount,
      maxAmount: row?.defaultRebateAmount,
      validationMessage: row?.validationMessage || "请选择渠道",
    };
  }
  const channel = channelOptions.find((item) => item.value === row.channelId);
  const isSpecial = channel ? channel.channelType === "SPECIAL" : row.isSpecialChannel === true;
  if (isSpecial) {
    const maxAmount = Number(row.orderAmount || 0);
    return {
      isSpecial,
      basePrice: undefined,
      defaultAmount: Math.min(SPECIAL_CHANNEL_DEFAULT_REBATE_AMOUNT, maxAmount),
      maxAmount,
      validationMessage: undefined,
    };
  }
  const matchedPrice = channel?.productPrices?.find((item) => item.productId === row.productId);
  if (channel && !matchedPrice) {
    return {
      isSpecial,
      basePrice: undefined,
      defaultAmount: undefined,
      maxAmount: undefined,
      validationMessage: "当前产品未配置该渠道",
    };
  }
  const basePrice = matchedPrice?.basePrice ?? row.channelBasePrice;
  if (basePrice === undefined || basePrice === null) {
    return {
      isSpecial,
      basePrice,
      defaultAmount: undefined,
      maxAmount: undefined,
      validationMessage: row.validationMessage || "未设置底价无法反费",
    };
  }
  const maxAmount = Math.max(0, Number(row.orderAmount || 0) - Number(basePrice || 0));
  return {
    isSpecial,
    basePrice,
    defaultAmount: maxAmount,
    maxAmount,
    validationMessage: undefined,
  };
}

function formatAmount(value?: number | null) {
  if (value === undefined || value === null || Number.isNaN(Number(value))) {
    return "-";
  }
  return formatCurrency(Number(value));
}

function fileAssetKey(file: FileAsset) {
  return file.key || file.url || file.name || "";
}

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
  return Boolean(file.type?.startsWith("image/") || ["jpg", "jpeg", "png", "gif", "webp", "bmp"].includes(getFileExtension(file)));
}

function shouldKeepInitialRow(row: RebateSubmitRow) {
  if (row.defaultRebateAmount === undefined || row.defaultRebateAmount === null) {
    return true;
  }
  return Number(row.defaultRebateAmount) > 0;
}

function CompactFileUploader({
  value = [],
  onChange,
  bizType,
  buttonText,
}: CompactFileUploaderProps) {
  const visibleFiles = value.slice(0, 2);
  const hiddenFiles = value.slice(2);
  const removeFile = (target: FileAsset) => {
    onChange?.(value.filter((item) => (item.key || item.url || item.name) !== (target.key || target.url || target.name)));
  };

  return (
    <div className="flex min-w-[240px] items-center gap-2 overflow-hidden">
      <div className="shrink-0">
        <FileUploader
          bizType={bizType}
          maxCount={10}
          buttonText={buttonText}
          showFileList={false}
          value={value}
          onChange={onChange}
        />
      </div>
      <div className="flex min-w-0 flex-1 items-center gap-1 overflow-hidden">
        {visibleFiles.length ? (
          visibleFiles.map((file, index) => {
            const key = file.key || file.url || `${file.name}-${index}`;
            return (
              <Tooltip key={key} title={file.name || `文件${index + 1}`}>
                <Tag
                  closable
                  className="m-0 max-w-[110px] shrink-0"
                  onClose={(event) => {
                    event.preventDefault();
                    removeFile(file);
                  }}
                >
                  <span className="inline-block max-w-[78px] truncate align-bottom">
                    {file.name || `文件${index + 1}`}
                  </span>
                </Tag>
              </Tooltip>
            );
          })
        ) : (
          <span className="truncate text-xs text-slate-400">未上传</span>
        )}
        {hiddenFiles.length ? (
          <Tooltip title={hiddenFiles.map((file) => file.name || "文件").join("、")}>
            <Tag className="m-0 shrink-0">+{hiddenFiles.length}</Tag>
          </Tooltip>
        ) : null}
      </div>
    </div>
  );
}

type InvoiceThumbnailProps = {
  file: FileAsset;
  selected?: boolean;
  compact?: boolean;
  onPreview?: (file: FileAsset) => void;
  onRemove?: (file: FileAsset) => void;
  onToggle?: (file: FileAsset) => void;
};

function InvoiceThumbnail({ file, selected = false, compact = false, onPreview, onRemove, onToggle }: InvoiceThumbnailProps) {
  const imageFile = isImageFile(file);
  const title = file.name || "发票";
  return (
    <div
      className={`group relative overflow-hidden rounded-[8px] border bg-white shadow-sm transition ${
        selected ? "border-blue-500 ring-2 ring-blue-100" : "border-slate-200 hover:border-blue-300"
      } ${compact ? "h-[70px] w-[86px]" : "h-[108px] w-[132px]"}`}
    >
      <button
        type="button"
        className="block h-full w-full text-left"
        onClick={() => (onToggle ? onToggle(file) : onPreview?.(file))}
      >
        {imageFile && file.url ? (
          <Image
            src={file.url}
            alt={title}
            preview={false}
            className="h-full w-full object-cover"
            fallback="data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs="
          />
        ) : (
          <div className="flex h-full w-full flex-col items-center justify-center bg-slate-50 text-slate-500">
            <i className="bi bi-file-earmark-image text-2xl" />
            <span className="mt-1 text-xs">{getFileExtension(file).toUpperCase() || "文件"}</span>
          </div>
        )}
      </button>
      <div className="absolute inset-x-0 bottom-0 bg-white/95 px-2 py-1">
        <div className="truncate text-xs text-slate-700">{title}</div>
      </div>
      {onToggle ? (
        <Checkbox
          checked={selected}
          className="absolute left-2 top-2 rounded bg-white/90 px-1"
          onChange={() => onToggle(file)}
        />
      ) : null}
      <div className="absolute right-1 top-1 flex gap-1 opacity-0 transition group-hover:opacity-100">
        <Button size="small" type="text" className="bg-white/90 px-1" onClick={() => onPreview?.(file)}>
          查看
        </Button>
        {onRemove ? (
          <Button size="small" danger type="text" className="bg-white/90 px-1" onClick={() => onRemove(file)}>
            删
          </Button>
        ) : null}
      </div>
    </div>
  );
}

/**
 * Submit channel rebate applications directly from the C-end deal list.
 */
function RebateApplicationSubmitDrawer({ open, onClose, onSubmitted }: RebateApplicationSubmitDrawerProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [form] = Form.useForm<RebateFormValues>();
  const formItems = Form.useWatch("items", form) || [];
  const invoiceFiles = Form.useWatch("invoiceFiles", form) || [];
  const [rowSnapshots, setRowSnapshots] = useState<RebateSubmitRow[]>([]);
  const [channelOptions, setChannelOptions] = useState<SystemOrderChannelOption[]>([]);
  const [initialLoading, setInitialLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [candidateOpen, setCandidateOpen] = useState(false);
  const [candidateLoading, setCandidateLoading] = useState(false);
  const [candidateKeyword, setCandidateKeyword] = useState("");
  const [candidateList, setCandidateList] = useState<FinanceRebateApplicationCandidate[]>([]);
  const [selectedCandidateIds, setSelectedCandidateIds] = useState<number[]>([]);
  const [candidatePage, setCandidatePage] = useState(1);
  const [candidatePageSize, setCandidatePageSize] = useState(10);
  const [candidateTotal, setCandidateTotal] = useState(0);
  const [recordOpen, setRecordOpen] = useState(false);
  const [recordLoading, setRecordLoading] = useState(false);
  const [recordKeyword, setRecordKeyword] = useState("");
  const [recordList, setRecordList] = useState<FinanceRebateApplication[]>([]);
  const [recordPage, setRecordPage] = useState(1);
  const [recordPageSize, setRecordPageSize] = useState(10);
  const [recordTotal, setRecordTotal] = useState(0);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();
  const [previewFile, setPreviewFile] = useState<FileAsset | null>(null);
  const [invoicePicker, setInvoicePicker] = useState<InvoicePickerState>(null);

  const totals = useMemo(() => {
    const rows = formItems || [];
    return {
      count: rows.length,
      orderAmount: rowSnapshots.reduce((sum, row) => sum + Number(row?.orderAmount || 0), 0),
      rebateAmount: rows.reduce((sum, row) => sum + Number(row?.rebateAmount || 0), 0),
    };
  }, [formItems, rowSnapshots]);

  const invoiceFileMap = useMemo(() => {
    const entries = invoiceFiles
      .map((file) => [fileAssetKey(file), file] as const)
      .filter(([key]) => Boolean(key));
    return new Map(entries);
  }, [invoiceFiles]);

  const invoiceOptions = useMemo(
    () =>
      invoiceFiles
        .map((file, index) => {
          const key = fileAssetKey(file);
          return key ? { label: file.name || `发票${index + 1}`, value: key } : null;
        })
        .filter((item): item is { label: string; value: string } => Boolean(item)),
    [invoiceFiles],
  );

  useEffect(() => {
    const validKeys = new Set(invoiceOptions.map((item) => item.value));
    const rows: RebateSubmitRow[] = form.getFieldValue("items") || [];
    const nextRows = rows.map((row) => {
      const selected = (row.invoiceFiles || []).filter((file) => validKeys.has(fileAssetKey(file)));
      return selected.length === (row.invoiceFiles || []).length ? row : { ...row, invoiceFiles: selected };
    });
    if (nextRows.some((row, index) => row !== rows[index])) {
      form.setFieldValue("items", nextRows);
    }
  }, [form, invoiceOptions]);

  const loadAllChannelCandidates = async () => {
    const first = await fetchFinanceRebateApplicationCandidates({
      missingChannel: false,
      page: 1,
      pageSize: CANDIDATE_PAGE_SIZE,
    });
    const items = [...first.items];
    const pageCount = Math.ceil(first.total / CANDIDATE_PAGE_SIZE);
    for (let currentPage = 2; currentPage <= pageCount; currentPage += 1) {
      const response = await fetchFinanceRebateApplicationCandidates({
        missingChannel: false,
        page: currentPage,
        pageSize: CANDIDATE_PAGE_SIZE,
      });
      items.push(...response.items);
    }
    return items;
  };

  const initialize = async () => {
    setInitialLoading(true);
    try {
      const [channels, candidates] = await Promise.all([
        fetchSystemOrderChannelOptions(),
        loadAllChannelCandidates(),
      ]);
      setChannelOptions(channels);
      const rows = candidates
        .map((item) => toSubmitRow(item, channels))
        .filter(shouldKeepInitialRow);
      setRowSnapshots(rows);
      form.resetFields();
      form.setFieldsValue({
        rebateReason: "渠道返费",
        invoiceFiles: [],
        remark: "",
        items: rows,
      });
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载返费订单失败");
    } finally {
      setInitialLoading(false);
    }
  };

  useEffect(() => {
    if (!open) return;
    void initialize();
  }, [open]);

  const loadMissingChannelCandidates = async () => {
    setCandidateLoading(true);
    try {
      const response = await fetchFinanceRebateApplicationCandidates({
        keyword: candidateKeyword || undefined,
        missingChannel: true,
        page: candidatePage,
        pageSize: candidatePageSize,
      });
      const existingIds = new Set(rowSnapshots.map((item) => item.orderId));
      setCandidateList(response.items.filter((item) => !existingIds.has(item.orderId)));
      setCandidateTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载未关联渠道订单失败");
    } finally {
      setCandidateLoading(false);
    }
  };

  useEffect(() => {
    if (!candidateOpen) return;
    void loadMissingChannelCandidates();
  }, [candidateOpen, candidatePage, candidatePageSize]);

  const loadApplicationRecords = async (overrides?: { keyword?: string; page?: number; pageSize?: number }) => {
    setRecordLoading(true);
    try {
      const response = await fetchFinanceRebateApplications({
        keyword: (overrides?.keyword ?? recordKeyword) || undefined,
        onlyApproved: false,
        page: overrides?.page ?? recordPage,
        pageSize: overrides?.pageSize ?? recordPageSize,
      });
      setRecordList(response.items);
      setRecordTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载申请记录失败");
    } finally {
      setRecordLoading(false);
    }
  };

  useEffect(() => {
    if (!recordOpen) return;
    void loadApplicationRecords();
  }, [recordOpen, recordPage, recordPageSize]);

  const openCandidateModal = () => {
    setCandidateKeyword("");
    setSelectedCandidateIds([]);
    setCandidatePage(1);
    setCandidateOpen(true);
  };

  const openRecordModal = () => {
    setRecordKeyword("");
    setRecordPage(1);
    setRecordPageSize(10);
    setRecordOpen(true);
  };

  const appendSelectedOrders = () => {
    const selectedRows = candidateList.filter((item) => selectedCandidateIds.includes(item.orderId));
    if (!selectedRows.length) {
      messageApi.warning("请先选择订单");
      return;
    }
    const currentRows: RebateSubmitRow[] = form.getFieldValue("items") || [];
    const currentIds = new Set(rowSnapshots.map((item) => item.orderId));
    const appendedRows = selectedRows
      .filter((item) => !currentIds.has(item.orderId))
      .map((item) => toSubmitRow(item, channelOptions));
    form.setFieldValue("items", [...currentRows, ...appendedRows]);
    setRowSnapshots((previous) => [...previous, ...appendedRows]);
    setCandidateOpen(false);
    setSelectedCandidateIds([]);
    messageApi.success(`已添加 ${appendedRows.length} 个订单`);
  };

  const updateRowByChannel = (rowIndex: number, channelId?: number) => {
    const rows: RebateSubmitRow[] = [...(form.getFieldValue("items") || [])];
    const row = { ...rowSnapshots[rowIndex], ...rows[rowIndex], channelId };
    const channel = channelOptions.find((item) => item.value === channelId);
    const computed = getChannelCap(row, channelOptions);
    row.channelName = channel?.label;
    row.channelType = channel?.channelType;
    row.isSpecialChannel = computed.isSpecial;
    row.channelBasePrice = computed.basePrice;
    row.defaultRebateAmount = computed.defaultAmount;
    row.validationMessage = computed.validationMessage;
    row.rebateAmount = computed.defaultAmount;
    row.amountModified = false;
    if (!computed.isSpecial) {
      row.transferScreenshotFiles = [];
    }
    rows[rowIndex] = row;
    form.setFieldValue("items", rows);
    setRowSnapshots((previous) => previous.map((item, index) => (index === rowIndex ? { ...item, ...row } : item)));
  };

  const removeRow = (rowIndex: number) => {
    const rows: RebateSubmitRow[] = form.getFieldValue("items") || [];
    form.setFieldValue("items", rows.filter((_: RebateSubmitRow, index: number) => index !== rowIndex));
    setRowSnapshots((previous) => previous.filter((_, index) => index !== rowIndex));
  };

  const updateRowInvoices = (rowIndex: number, selectedKeys: string[]) => {
    const rows: RebateSubmitRow[] = [...(form.getFieldValue("items") || [])];
    const invoiceFilesForRow = selectedKeys
      .map((key) => invoiceFileMap.get(key))
      .filter((file): file is FileAsset => Boolean(file));
    rows[rowIndex] = { ...rows[rowIndex], invoiceFiles: invoiceFilesForRow };
    form.setFieldValue("items", rows);
    setRowSnapshots((previous) => previous.map((item, index) => (index === rowIndex ? { ...item, invoiceFiles: invoiceFilesForRow } : item)));
  };

  const removeInvoiceFromPool = (target: FileAsset) => {
    const targetKey = fileAssetKey(target);
    const nextFiles = invoiceFiles.filter((file) => fileAssetKey(file) !== targetKey);
    form.setFieldValue("invoiceFiles", nextFiles);
    const rows: RebateSubmitRow[] = (form.getFieldValue("items") || []).map((row: RebateSubmitRow) => ({
      ...row,
      invoiceFiles: (row.invoiceFiles || []).filter((file) => fileAssetKey(file) !== targetKey),
    }));
    form.setFieldValue("items", rows);
    setRowSnapshots((previous) => previous.map((row) => ({
      ...row,
      invoiceFiles: (row.invoiceFiles || []).filter((file) => fileAssetKey(file) !== targetKey),
    })));
  };

  const openInvoicePicker = (rowIndex: number) => {
    const row = form.getFieldValue(["items", rowIndex]) as RebateSubmitRow | undefined;
    setInvoicePicker({
      rowIndex,
      selectedKeys: (row?.invoiceFiles || []).map(fileAssetKey).filter(Boolean),
    });
  };

  const togglePickerInvoice = (file: FileAsset) => {
    const key = fileAssetKey(file);
    if (!key) return;
    setInvoicePicker((previous) => {
      if (!previous) return previous;
      const selected = new Set(previous.selectedKeys);
      if (selected.has(key)) {
        selected.delete(key);
      } else {
        selected.add(key);
      }
      return { ...previous, selectedKeys: Array.from(selected) };
    });
  };

  const confirmInvoicePicker = () => {
    if (!invoicePicker) return;
    updateRowInvoices(invoicePicker.rowIndex, invoicePicker.selectedKeys);
    setInvoicePicker(null);
  };

  const submitApplication = async () => {
    const values = await form.validateFields();
    if (!values.items?.length) {
      messageApi.warning("请至少添加一个返费订单");
      return;
    }
    setSaving(true);
    try {
      await submitFinanceRebateApplicationRequest({
        rebateType: "CHANNEL",
        rebateReason: values.rebateReason,
        invoiceFiles: values.invoiceFiles || [],
        remark: values.remark,
        submit: true,
        items: values.items.map((item, index) => ({
          orderId: item.orderId || rowSnapshots[index]?.orderId,
          channelId: item.channelId || rowSnapshots[index]?.channelId,
          rebateAmount: item.rebateAmount,
          amountModified: item.amountModified,
          amountRemark: item.amountRemark,
          invoiceFiles: item.invoiceFiles || [],
          transferScreenshotFiles: item.transferScreenshotFiles || [],
        })),
      });
      messageApi.success("反费申请已提交审批");
      await onSubmitted?.();
      onClose();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "提交反费申请失败");
    } finally {
      setSaving(false);
    }
  };

  const columns: TableColumnsType<ListField> = [
    {
      title: "订单编号",
      dataIndex: "name",
      width: 190,
      fixed: "left",
      render: (_, field) => {
        const row = rowSnapshots[field.name] || formItems[field.name];
        return (
          <div className="min-w-0">
            <div className="font-medium text-slate-800">{row?.orderNo || "-"}</div>
            <div className="mt-1 text-xs text-slate-500">{dateTimeOrDash(row?.paidAt)}</div>
          </div>
        );
      },
    },
    {
      title: "学员",
      dataIndex: "customerName",
      width: 150,
      render: (_, field) => {
        const row = rowSnapshots[field.name] || formItems[field.name];
        return (
          <StudentProfilePopover
            studentId={row?.studentId}
            name={row?.customerName}
            phone={row?.phone}
          />
        );
      },
    },
    {
      title: "报名项目",
      dataIndex: "productName",
      width: 220,
      render: (_, field) => {
        const value = rowSnapshots[field.name]?.productName || formItems[field.name]?.productName;
        return (
          <Tooltip title={value || "-"}>
            <span>{value || "-"}</span>
          </Tooltip>
        );
      },
    },
    {
      title: "渠道",
      dataIndex: "channelId",
      width: 220,
      render: (_, field) => {
        const row = { ...rowSnapshots[field.name], ...formItems[field.name] };
        const availableChannelOptions = channelOptionsForProduct(row, channelOptions);
        if (row.channelLocked) {
          return (
            <>
              <Form.Item hidden name={[field.name, "channelId"]}>
                <InputNumber />
              </Form.Item>
              <span className="text-slate-700">{textOrDash(row.channelName)}</span>
            </>
          );
        }
        return (
          <Form.Item
            className="mb-0"
            name={[field.name, "channelId"]}
            rules={[{ required: true, message: "请选择渠道" }]}
          >
            <Select
              allowClear
              placeholder="请选择渠道"
              options={availableChannelOptions}
              notFoundContent="当前产品暂无可用渠道"
              onChange={(value) => updateRowByChannel(field.name, value as number | undefined)}
            />
          </Form.Item>
        );
      },
    },
    {
      title: "订单金额",
      dataIndex: "orderAmount",
      width: 120,
      render: (_, field) => (
        <span className="font-semibold text-emerald-600">
          {formatAmount(rowSnapshots[field.name]?.orderAmount ?? formItems[field.name]?.orderAmount)}
        </span>
      ),
    },
    {
      title: "底价",
      dataIndex: "channelBasePrice",
      width: 120,
      render: (_, field) => {
        const row = { ...rowSnapshots[field.name], ...formItems[field.name] };
        return formatAmount(getChannelCap(row, channelOptions).basePrice);
      },
    },
    {
      title: "返费上限",
      dataIndex: "defaultRebateAmount",
      width: 130,
      render: (_, field) => {
        const row = { ...rowSnapshots[field.name], ...formItems[field.name] };
        const cap = getChannelCap(row, channelOptions);
        return cap.validationMessage ? (
          <Tooltip title={cap.validationMessage}>
            <span className="text-amber-600">{cap.validationMessage}</span>
          </Tooltip>
        ) : (
          formatAmount(cap.maxAmount)
        );
      },
    },
    {
      title: "反费金额",
      dataIndex: "rebateAmount",
      width: 160,
      render: (_, field) => (
        <Form.Item
          className="mb-0"
          name={[field.name, "rebateAmount"]}
          rules={[
            { required: true, message: "请输入反费金额" },
            {
              validator: (_, value?: number) => {
                const row = { ...rowSnapshots[field.name], ...form.getFieldValue(["items", field.name]) };
                const cap = getChannelCap(row, channelOptions);
                if (value === undefined || value === null) {
                  return Promise.resolve();
                }
                if (value < 0) {
                  return Promise.reject(new Error("不能小于0"));
                }
                if (cap.maxAmount !== undefined && Number(value) > Number(cap.maxAmount)) {
                  return Promise.reject(new Error("不能超过上限"));
                }
                return Promise.resolve();
              },
            },
          ]}
        >
          <InputNumber
            className="w-full"
            min={0}
            precision={2}
            onChange={() => {
              form.setFieldValue(["items", field.name, "amountModified"], true);
            }}
          />
        </Form.Item>
      ),
    },
    {
      title: "关联发票",
      dataIndex: "invoiceFiles",
      width: 300,
      render: (_, field) => {
        const selectedFiles = formItems[field.name]?.invoiceFiles || [];
        return (
          <Form.Item
            className="mb-0"
            name={[field.name, "invoiceFiles"]}
            rules={[fileRequired("请选择关联发票")]}
          >
            <div className="min-w-[260px]">
              <Button
                size="small"
                disabled={!invoiceOptions.length}
                onClick={() => openInvoicePicker(field.name)}
              >
                {selectedFiles.length ? `已选 ${selectedFiles.length} 张发票` : "选择发票"}
              </Button>
              <div className="mt-2 flex max-w-[260px] gap-1 overflow-hidden">
                {selectedFiles.length ? (
                  selectedFiles.slice(0, 3).map((file) => (
                    <InvoiceThumbnail
                      key={fileAssetKey(file)}
                      file={file}
                      compact
                      onPreview={setPreviewFile}
                    />
                  ))
                ) : (
                  <span className="text-xs text-slate-400">{invoiceOptions.length ? "未选择" : "请先上传发票"}</span>
                )}
                {selectedFiles.length > 3 ? <Tag className="m-0 self-start">+{selectedFiles.length - 3}</Tag> : null}
              </div>
            </div>
          </Form.Item>
        );
      },
    },
    {
      title: "转账截图",
      dataIndex: "transferScreenshotFiles",
      width: 320,
      render: (_, field) => {
        const row = { ...rowSnapshots[field.name], ...formItems[field.name] };
        const isSpecial = getChannelCap(row, channelOptions).isSpecial;
        if (!isSpecial) {
          return <span className="text-slate-400">普通渠道无需上传</span>;
        }
        return (
          <Form.Item
            className="mb-0"
            name={[field.name, "transferScreenshotFiles"]}
            rules={[fileRequired("特殊渠道必须上传转账截图")]}
          >
            <CompactFileUploader bizType="finance/rebate-transfer" buttonText="上传截图" />
          </Form.Item>
        );
      },
    },
    {
      title: "操作",
      key: "actions",
      width: 90,
      fixed: "right",
      render: (_, field) => (
        <Form.Item noStyle shouldUpdate>
          {() => {
            return (
              <Button
                size="small"
                color="danger"
                variant="filled"
                onClick={() => {
                  removeRow(field.name);
                }}
              >
                移除
              </Button>
            );
          }}
        </Form.Item>
      ),
    },
  ];

  const candidateColumns: TableColumnsType<FinanceRebateApplicationCandidate> = [
    { title: "订单编号", dataIndex: "orderNo", width: 180, fixed: "left" },
    {
      title: "学员",
      dataIndex: "customerName",
      width: 150,
      render: (_, record) => (
        <StudentProfilePopover
          studentId={record.studentId}
          name={record.customerName}
          phone={record.phone}
        />
      ),
    },
    { title: "报名项目", dataIndex: "productName", width: 220, render: textOrDash },
    { title: "订单金额", dataIndex: "orderAmount", width: 130, render: formatAmount },
    { title: "支付时间", dataIndex: "paidAt", width: 170, render: dateTimeOrDash },
  ];

  const recordColumns: TableColumnsType<FinanceRebateApplication> = [
    { title: "申请单号", dataIndex: "applicationNo", width: 180, fixed: "left" },
    { title: "返费对象", dataIndex: "payeeName", width: 150, render: textOrDash },
    {
      title: "订单数",
      dataIndex: "items",
      width: 90,
      render: (value?: FinanceRebateApplication["items"]) => value?.length ?? "-",
    },
    {
      title: "返费金额",
      dataIndex: "rebateAmount",
      width: 130,
      render: (value?: number) => <span className="font-semibold text-rose-600">{formatAmount(value)}</span>,
    },
    {
      title: "审批状态",
      dataIndex: "approvalStatus",
      width: 130,
      render: (value?: string, record?: FinanceRebateApplication) => {
        const tag = (
          <StatusTag
            variant={value === "APPROVED" ? "success" : value === "APPROVAL_REJECTED" ? "danger" : "warning"}
            label={enumLabel({}, "REFUND_APPROVAL_STATUS", value)}
          />
        );
        return record?.approvalInstanceId ? (
          <button
            type="button"
            className="border-0 bg-transparent p-0"
            onClick={() => setApprovalInstanceId(record.approvalInstanceId)}
          >
            {tag}
          </button>
        ) : tag;
      },
    },
    {
      title: "付款状态",
      dataIndex: "paymentStatus",
      width: 120,
      render: (value?: string) => (
        <StatusTag
          variant={value === "PAID" ? "success" : value === "PAY_FAILED" ? "danger" : "warning"}
          label={enumLabel({}, "REBATE_PAYMENT_STATUS", value)}
        />
      ),
    },
    { title: "申请时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
  ];

  return (
    <>
      {contextHolder}
      <Drawer
        open={open}
        width="100%"
        title="申请反费"
        onClose={onClose}
        destroyOnHidden
        extra={
          <div className="flex items-center gap-2">
            <Button onClick={openRecordModal}>申请记录</Button>
            <Button onClick={openCandidateModal}>拉取订单</Button>
          </div>
        }
        footer={
          <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
            <div className="text-sm text-slate-600">
              共 {totals.count} 个订单，订单金额 {formatAmount(totals.orderAmount)}，反费合计{" "}
              <span className="font-semibold text-rose-600">{formatAmount(totals.rebateAmount)}</span>
              ，发票 {invoiceFiles.length} 项
            </div>
            <div className="flex justify-end gap-2">
              <Button onClick={onClose}>取消</Button>
              <Button type="primary" loading={saving} onClick={() => void submitApplication()}>
                提交申请
              </Button>
            </div>
          </div>
        }
      >
        <Spin spinning={initialLoading}>
          <Form form={form} layout="vertical">
            <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2">
              <Form.Item name="rebateReason" label="返费原因" rules={[{ required: true, message: "请输入返费原因" }]}>
                <Input />
              </Form.Item>
              <Form.Item name="remark" label="备注">
                <Input allowClear placeholder="可填写本次申请说明" />
              </Form.Item>
            </div>
            <div className="mb-4 rounded-[8px] border border-slate-200 bg-slate-50 px-4 py-3">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="text-sm font-semibold text-slate-900">发票凭证</div>
                  <div className="mt-1 text-xs text-slate-500">先上传发票，再在订单明细中选择关联发票</div>
                </div>
                <span className="text-xs text-slate-500">已上传 {invoiceFiles.length} 项</span>
              </div>
              <Form.Item className="mb-0" name="invoiceFiles" rules={[fileRequired("请上传本次返费申请发票")]}>
                <FileUploader
                  bizType="finance/rebate-invoice"
                  maxCount={10}
                  buttonText="上传发票"
                  showFileList={false}
                />
              </Form.Item>
              {invoiceFiles.length ? (
                <div className="mt-3 flex flex-wrap gap-3">
                  {invoiceFiles.map((file) => (
                    <InvoiceThumbnail
                      key={fileAssetKey(file)}
                      file={file}
                      onPreview={setPreviewFile}
                      onRemove={removeInvoiceFromPool}
                    />
                  ))}
                </div>
              ) : (
                <div className="mt-3 rounded-[8px] border border-dashed border-slate-200 bg-white px-3 py-4 text-sm text-slate-400">
                  上传后将在这里展示缩略图，点击可预览。
                </div>
              )}
            </div>
            <Form.List name="items">
              {(fields) => (
                <DataTable<ListField>
                  rowKey="key"
                  columns={columns}
                  dataSource={fields}
                  pagination={false}
                  scroll={{ x: 2040 }}
                  locale={{ emptyText: "暂无可申请反费订单" }}
                />
              )}
            </Form.List>
          </Form>
        </Spin>
      </Drawer>

      <Modal
        open={candidateOpen}
        title="拉取上个月未关联渠道订单"
        width={980}
        okText="添加"
        onOk={appendSelectedOrders}
        onCancel={() => setCandidateOpen(false)}
        destroyOnClose
      >
        <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-center">
          <Input
          allowClear
          className="md:max-w-[320px]"
          placeholder="订单号 / 学员"
          value={candidateKeyword}
          onChange={(event) => setCandidateKeyword(event.target.value)}
        />
          <Button
            type="primary"
            onClick={() => {
              setCandidatePage(1);
              void loadMissingChannelCandidates();
            }}
          >
            查询
          </Button>
        </div>
        <DataTable<FinanceRebateApplicationCandidate>
          rowKey="orderId"
          loading={candidateLoading}
          columns={candidateColumns}
          dataSource={candidateList}
          pagination={{ current: candidatePage, pageSize: candidatePageSize, total: candidateTotal, showSizeChanger: true }}
          rowSelection={{
            selectedRowKeys: selectedCandidateIds,
            onChange: (keys) => setSelectedCandidateIds(keys.map((key) => Number(key))),
          }}
          scroll={{ x: 980 }}
          onChange={(pagination) => {
            setCandidatePage(pagination.current || 1);
            setCandidatePageSize(pagination.pageSize || 10);
          }}
        />
      </Modal>

      <Modal
        open={recordOpen}
        title="反费申请记录"
        width={1120}
        footer={null}
        onCancel={() => setRecordOpen(false)}
        destroyOnClose
      >
        <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-center">
          <Input
            allowClear
            className="md:max-w-[360px]"
            placeholder="申请单号 / 返费对象"
            value={recordKeyword}
            onChange={(event) => setRecordKeyword(event.target.value)}
          />
          <Button
            type="primary"
            onClick={() => {
              setRecordPage(1);
              void loadApplicationRecords({ page: 1 });
            }}
          >
            查询
          </Button>
          <Button
            onClick={() => {
              setRecordKeyword("");
              setRecordPage(1);
              void loadApplicationRecords({ keyword: "", page: 1 });
            }}
          >
            重置
          </Button>
        </div>
        <DataTable<FinanceRebateApplication>
          rowKey="id"
          loading={recordLoading}
          columns={recordColumns}
          dataSource={recordList}
          pagination={{ current: recordPage, pageSize: recordPageSize, total: recordTotal, showSizeChanger: true }}
          scroll={{ x: 1280 }}
          onChange={(pagination) => {
            setRecordPage(pagination.current || 1);
            setRecordPageSize(pagination.pageSize || 10);
          }}
        />
      </Modal>

      <Modal
        open={Boolean(invoicePicker)}
        title="选择关联发票"
        width={860}
        okText="确定"
        cancelText="取消"
        onOk={confirmInvoicePicker}
        onCancel={() => setInvoicePicker(null)}
        destroyOnClose
      >
        <div className="mb-3 flex items-center justify-between text-sm text-slate-500">
          <span>点击发票卡片可勾选，点击“查看”可预览大图</span>
          <span>已选 {invoicePicker?.selectedKeys.length || 0} / {invoiceFiles.length}</span>
        </div>
        {invoiceFiles.length ? (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
            {invoiceFiles.map((file) => {
              const key = fileAssetKey(file);
              return (
                <InvoiceThumbnail
                  key={key}
                  file={file}
                  selected={Boolean(key && invoicePicker?.selectedKeys.includes(key))}
                  onToggle={togglePickerInvoice}
                  onPreview={setPreviewFile}
                />
              );
            })}
          </div>
        ) : (
          <div className="rounded-[8px] border border-dashed border-slate-200 py-10 text-center text-sm text-slate-400">
            请先上传发票
          </div>
        )}
      </Modal>

      <ApprovalDetailDrawer
        open={Boolean(approvalInstanceId)}
        instanceId={approvalInstanceId}
        onClose={() => setApprovalInstanceId(undefined)}
      />
      <FilePreviewModal
        open={Boolean(previewFile)}
        file={previewFile}
        onClose={() => setPreviewFile(null)}
      />
    </>
  );
}

export default RebateApplicationSubmitDrawer;
