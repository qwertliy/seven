import { useEffect, useMemo, useState } from "react";
import { Alert, Button, Empty, Form, Image, Input, Modal, Select, Space, Spin, Statistic, Tag, message, type TableColumnsType } from "antd";
import { Check, Download, FileText, ImageIcon, RefreshCw, Search, X } from "lucide-react";
import DataTable from "@/components/DataTable";
import FilePreviewModal from "@/components/FilePreviewModal";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import StatusTag from "@/components/StatusTag";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import { fetchWorkTypes, type WorkTypeItem } from "@/api/certificates";
import {
  fetchMaterialReviewDetail,
  fetchMaterialReviews,
  reviewMaterialSubmissions,
  type MaterialReviewListItem,
  type MaterialReviewStatus,
  type WorkMaterialTemplate,
} from "@/api/educationLifecycle";
import { fetchFileAccessUrl, type FileAsset } from "@/api/storage";
import { formatDateTime } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  workTypeId?: number;
  reviewStatus?: MaterialReviewStatus;
};

type ReviewFormValues = {
  remark?: string;
};

type ReviewDecision = {
  reviewStatus: "APPROVED" | "REJECTED";
  issueReason?: string;
};

type MaterialDetail = {
  orderId: number;
  template: WorkMaterialTemplate | null;
  items: Array<{
    id: number;
    fieldId: number;
    fieldCode: string;
    fieldName: string;
    valueText?: string | null;
    valueJson?: unknown;
    fileItems?: Array<Record<string, unknown>>;
    reviewStatus?: string;
    issueReason?: string | null;
    submittedAt?: string | null;
    reviewedAt?: string | null;
  }>;
};

const REVIEW_STATUS_OPTIONS = [
  { key: "ALL", label: "鍏ㄩ儴", countKey: "total" },
  { key: "PENDING_REVIEW", label: "寰呭鏍?, countKey: "pendingReview" },
  { key: "WAIT_SUPPLEMENT", label: "寰呰ˉ鍏?, countKey: "waitSupplement" },
  { key: "APPROVED", label: "宸查€氳繃", countKey: "approved" },
  { key: "REJECTED", label: "宸查€€鍥?, countKey: "rejected" },
  { key: "TIMEOUT", label: "瓒呮椂棰勮", countKey: "timeout" },
] as const;

const REVIEW_STATUS_TAGS: Record<string, { variant: "info" | "success" | "warning" | "danger"; label: string }> = {
  PENDING_REVIEW: { variant: "warning", label: "寰呭鏍? },
  WAIT_SUPPLEMENT: { variant: "danger", label: "寰呰ˉ鍏? },
  APPROVED: { variant: "success", label: "宸查€氳繃" },
  REJECTED: { variant: "danger", label: "宸查€€鍥? },
  PENDING: { variant: "warning", label: "寰呭鏍? },
};

function statusTag(status?: string) {
  const config = REVIEW_STATUS_TAGS[status || ""] || { variant: "info" as const, label: status || "-" };
  return <StatusTag variant={config.variant} label={config.label} />;
}

function stayText(hours: number) {
  if (hours <= 0) return "涓嶈冻 1 灏忔椂";
  if (hours < 24) return `${hours} 灏忔椂`;
  return `${Math.floor(hours / 24)} 澶ー;
}

function regionValueText(value: unknown) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return "";
  const region = value as Record<string, unknown>;
  const parts = [region.province, region.city, region.district].filter(Boolean).map(String);
  if (parts.length) return parts.join(" / ");
  if (Array.isArray(region.codes)) return region.codes.map(String).join(" / ");
  return "";
}

function valueText(item: MaterialDetail["items"][number]) {
  if (item.fileItems?.length) return `${item.fileItems.length} 涓檮浠禶;
  if (item.valueText) return item.valueText;
  if (Array.isArray(item.valueJson)) return item.valueJson.join("銆?) || "-";
  if (item.valueJson && typeof item.valueJson === "object") return regionValueText(item.valueJson) || JSON.stringify(item.valueJson);
  if (item.valueJson !== undefined && item.valueJson !== null) return String(item.valueJson);
  return "-";
}

function fieldConfig(detail: MaterialDetail | null, fieldId: number) {
  return detail?.template?.fields.find((field) => field.fieldId === fieldId);
}

const IMAGE_EXTENSIONS = new Set(["jpg", "jpeg", "png", "gif", "webp", "bmp"]);

function fileIdentity(file: FileAsset) {
  return file.key || file.url || file.previewUrl || file.name;
}

function fileExtension(file?: FileAsset | null) {
  const sources = [file?.type, file?.name, file?.key, file?.url, file?.previewUrl].filter(Boolean) as string[];
  for (const source of sources) {
    const normalized = source.split("?")[0];
    const match = normalized.match(/\.([a-zA-Z0-9]+)$/) || normalized.match(/\/([a-zA-Z0-9.+-]+)$/);
    const extension = match?.[1]?.toLowerCase().replace(/^x-/, "");
    if (extension) return extension.includes("jpeg") ? "jpg" : extension;
  }
  return "";
}

function isImageFile(file: FileAsset) {
  return Boolean(file.type?.startsWith("image/") || IMAGE_EXTENSIONS.has(fileExtension(file)));
}

function fileVisibleUrl(file: FileAsset, thumbUrls: Record<string, string>) {
  return thumbUrls[fileIdentity(file)] || file.previewUrl || file.url || "";
}

function csvCell(value: unknown) {
  const text = value === undefined || value === null ? "" : String(value);
  return `"${text.replace(/"/g, '""')}"`;
}

/** Render the student material review list and review modal. */
function StudentMaterialReviewPage() {
  const [form] = Form.useForm<FilterValues>();
  const [reviewForm] = Form.useForm<ReviewFormValues>();
  const [items, setItems] = useState<MaterialReviewListItem[]>([]);
  const [stats, setStats] = useState({ total: 0, pendingReview: 0, waitSupplement: 0, approved: 0, rejected: 0, timeout: 0 });
  const [workTypes, setWorkTypes] = useState<WorkTypeItem[]>([]);
  const [activeStatus, setActiveStatus] = useState<string>("ALL");
  const [loading, setLoading] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [currentRecord, setCurrentRecord] = useState<MaterialReviewListItem | null>(null);
  const [detail, setDetail] = useState<MaterialDetail | null>(null);
  const [modalMode, setModalMode] = useState<"detail" | "review">("detail");
  const [modalOpen, setModalOpen] = useState(false);
  const [previewFile, setPreviewFile] = useState<FileAsset | null>(null);
  const [thumbUrls, setThumbUrls] = useState<Record<string, string>>({});
  const [reviewDrafts, setReviewDrafts] = useState<Record<number, ReviewDecision>>({});

  const workTypeOptions = useMemo(
    () => workTypes.map((item) => ({ value: item.id, label: item.name })),
    [workTypes],
  );

  const reviewableItems = useMemo(
    () => detail?.items.filter((item) => valueText(item) !== "-") || [],
    [detail],
  );

  const reviewProgress = useMemo(() => {
    const reviewedCount = reviewableItems.filter((item) => reviewDrafts[item.fieldId]).length;
    const rejectedCount = reviewableItems.filter((item) => reviewDrafts[item.fieldId]?.reviewStatus === "REJECTED").length;
    const approvedCount = reviewableItems.filter((item) => reviewDrafts[item.fieldId]?.reviewStatus === "APPROVED").length;
    return { total: reviewableItems.length, reviewedCount, approvedCount, rejectedCount };
  }, [reviewDrafts, reviewableItems]);

  async function loadReviews(nextPage = page, nextPageSize = pageSize, nextStatus = activeStatus) {
    const values = form.getFieldsValue();
    setLoading(true);
    try {
      const data = await fetchMaterialReviews({
        keyword: values.keyword?.trim(),
        workTypeId: values.workTypeId,
        reviewStatus: nextStatus !== "ALL" && nextStatus !== "TIMEOUT" ? nextStatus : values.reviewStatus,
        warningStatus: nextStatus === "TIMEOUT" ? "TIMEOUT" : undefined,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(data.items);
      setStats(data.stats);
      setTotal(data.total);
      setPage(data.page);
      setPageSize(data.pageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "璧勬枡瀹℃牳鍒楄〃鍔犺浇澶辫触");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadReviews(1, pageSize);
    fetchWorkTypes({ status: "ACTIVE" }).then(setWorkTypes).catch(() => setWorkTypes([]));
  }, []);

  async function openModal(record: MaterialReviewListItem, mode: "detail" | "review") {
    setCurrentRecord(record);
    setModalMode(mode);
    setModalOpen(true);
    setDetailLoading(true);
    setDetail(null);
    setPreviewFile(null);
    setThumbUrls({});
    setReviewDrafts({});
    reviewForm.resetFields();
    try {
      const data = await fetchMaterialReviewDetail(record.orderId);
      setDetail(data as MaterialDetail);
=======
      setDetail(data);
      if (mode === "review") {
        const drafts = data.items.reduce<Record<number, ReviewDecision>>((result, item) => {
          if (item.reviewStatus === "APPROVED" || item.reviewStatus === "REJECTED") {
            result[item.fieldId] = {
              reviewStatus: item.reviewStatus,
              issueReason: item.issueReason || undefined,
            };
          }
          return result;
        }, {});
        setReviewDrafts(drafts);
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : "璧勬枡璇︽儏鍔犺浇澶辫触");
    } finally {
      setDetailLoading(false);
    }
  }

  useEffect(() => {
    if (!modalOpen || !detail?.items.length) return;
    const imageFiles = detail.items
      .flatMap((item) => (item.fileItems || []) as FileAsset[])
      .filter((file) => isImageFile(file) && file.key && !file.previewUrl && !file.url);
    if (!imageFiles.length) return;
    let cancelled = false;
    Promise.allSettled(
      imageFiles.map(async (file) => {
        const result = await fetchFileAccessUrl({
          key: file.key,
          visibility: file.visibility,
          bizType: "education/student-material",
          bizId: detail.orderId,
        });
        return [fileIdentity(file), result.url] as const;
      }),
    ).then((results) => {
      if (cancelled) return;
      const nextUrls: Record<string, string> = {};
      results.forEach((result) => {
        if (result.status === "fulfilled") {
          nextUrls[result.value[0]] = result.value[1];
        }
      });
      setThumbUrls((value) => ({ ...value, ...nextUrls }));
    });
    return () => {
      cancelled = true;
    };
  }, [detail, modalOpen]);

  async function submitReview() {
    if (!currentRecord || !detail) return;
    const values = await reviewForm.validateFields();
    if (!reviewableItems.length) {
      message.warning("褰撳墠娌℃湁鍙鏍哥殑璧勬枡椤?);
      return;
    }
    const missingItems = reviewableItems.filter((item) => !reviewDrafts[item.fieldId]);
    if (missingItems.length) {
      message.warning(`杩樻湁 ${missingItems.length} 椤硅祫鏂欐湭閫夋嫨瀹℃牳缁撹`);
      return;
    }
    const rejectedWithoutReason = reviewableItems.filter((item) => {
      const draft = reviewDrafts[item.fieldId];
      return draft?.reviewStatus === "REJECTED" && !draft.issueReason?.trim();
    });
    if (rejectedWithoutReason.length) {
      message.warning("宸叉爣璁伴€€鍥炵殑璧勬枡椤瑰繀椤诲～鍐欓€€鍥炲師鍥?);
      return;
    }
    setReviewing(true);
    try {
      await reviewMaterialSubmissions(currentRecord.orderId, {
        items: reviewableItems.map((item) => ({
          fieldId: item.fieldId,
          reviewStatus: reviewDrafts[item.fieldId].reviewStatus,
          issueReason: reviewDrafts[item.fieldId].reviewStatus === "REJECTED" ? reviewDrafts[item.fieldId].issueReason?.trim() : undefined,
        })),
        remark: values.remark?.trim() || undefined,
      });
      message.success(reviewProgress.rejectedCount > 0 ? "璧勬枡宸查€€鍥炲鍛樿ˉ鍏? : "璧勬枡瀹℃牳宸查€氳繃");
      setModalOpen(false);
      setDetail(null);
      setReviewDrafts({});
      await loadReviews(page, pageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "璧勬枡瀹℃牳鎻愪氦澶辫触");
    } finally {
      setReviewing(false);
    }
  }

  function setReviewDecision(item: MaterialDetail["items"][number], reviewStatus: ReviewDecision["reviewStatus"]) {
    setReviewDrafts((value) => ({
      ...value,
      [item.fieldId]: {
        reviewStatus,
        issueReason: reviewStatus === "REJECTED" ? value[item.fieldId]?.issueReason : undefined,
      },
    }));
  }

  function updateRejectReason(fieldId: number, issueReason: string) {
    setReviewDrafts((value) => ({
      ...value,
      [fieldId]: {
        reviewStatus: "REJECTED",
        issueReason,
      },
    }));
  }

  function markUnreviewedItemsApproved() {
    if (!reviewableItems.length) {
      message.warning("褰撳墠娌℃湁鍙爣璁扮殑璧勬枡椤?);
      return;
    }
    setReviewDrafts((value) => {
      const nextDrafts = { ...value };
      reviewableItems.forEach((item) => {
        if (!nextDrafts[item.fieldId]) {
          nextDrafts[item.fieldId] = { reviewStatus: "APPROVED" };
        }
      });
      return nextDrafts;
    });
    message.success("宸插皢鏈爣璁拌祫鏂欓」璁剧疆涓洪€氳繃锛屽凡鏍囪閫€鍥炵殑淇℃伅涓嶅彈褰卞搷");
  }

  function exportCurrentPage() {
    if (!items.length) {
      message.info("褰撳墠娌℃湁鍙鍑虹殑璧勬枡瀹℃牳璁板綍");
      return;
    }
    const headers = ["瀛﹀憳", "鎵嬫満鍙?, "璁㈠崟鍙?, "宸ョ", "浜у搧", "鐘舵€?, "闂璇存槑", "鍋滅暀鏃堕暱", "璐熻矗浜?, "鎻愪氦鏃堕棿"];
    const rows = items.map((item) => [
      item.studentName,
      item.phone,
      item.orderNo,
      item.workTypeName || item.certificateName || "",
      item.productName || "",
      item.reviewStatusName,
      item.issueReason || "",
      stayText(item.stayHours),
      item.teacherName || "",
      formatDateTime(item.submittedAt),
    ]);
    const csv = [headers, ...rows].map((row) => row.map(csvCell).join(",")).join("\r\n");
    const blob = new Blob([`\uFEFF${csv}`], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `璧勬枡瀹℃牳_${new Date().toISOString().slice(0, 10)}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  function renderMaterialFiles(files?: Array<Record<string, unknown>>) {
    const fileAssets = (files || []) as FileAsset[];
    if (!fileAssets.length) {
      return <div className="rounded-md border border-dashed border-slate-200 bg-slate-50 px-3 py-4 text-center text-sm text-slate-400">鏆傛棤闄勪欢</div>;
    }
    return (
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {fileAssets.map((file, index) => {
          const image = isImageFile(file);
          const visibleUrl = fileVisibleUrl(file, thumbUrls);
          return (
            <button
              key={fileIdentity(file) || index}
              type="button"
              className="group overflow-hidden rounded-lg border border-slate-200 bg-white text-left transition hover:border-blue-300 hover:shadow-sm"
              onClick={() => setPreviewFile(visibleUrl ? { ...file, previewUrl: visibleUrl } : file)}
            >
              {image ? (
                <div className="flex h-40 items-center justify-center bg-slate-100">
                  {visibleUrl ? (
                    <Image
                      src={visibleUrl}
                      alt={file.name}
                      width="100%"
                      height={160}
                      preview={false}
                      className="h-40 w-full object-contain"
                      fallback="data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs="
                    />
                  ) : (
                    <div className="flex flex-col items-center gap-2 text-slate-400">
                      <ImageIcon className="h-8 w-8" />
                      <span className="text-xs">鐐瑰嚮棰勮鍥剧墖</span>
                    </div>
                  )}
                </div>
              ) : (
                <div className="flex h-24 items-center justify-center bg-slate-50 text-slate-500">
                  <FileText className="h-9 w-9" />
                </div>
              )}
              <div className="space-y-1 px-3 py-2">
                <div className="truncate text-sm font-medium text-slate-800 group-hover:text-blue-700">{file.name || `闄勪欢${index + 1}`}</div>
                <div className="text-xs text-slate-400">{image ? "鍥剧墖璧勬枡" : fileExtension(file).toUpperCase() || "鏂囦欢璧勬枡"} 路 鐐瑰嚮鏌ョ湅鍘熶欢</div>
              </div>
            </button>
          );
        })}
      </div>
    );
  }

  function renderMaterialCards() {
    if (detailLoading) {
      return <div className="flex min-h-[300px] items-center justify-center"><Spin tip="姝ｅ湪鍔犺浇璧勬枡" /></div>;
    }
    if (!detail?.items.length) {
      return <Empty description="鏆傛棤鎻愪氦璧勬枡" />;
    }
    return (
      <div className="space-y-3">
        {detail.items.map((item, index) => {
          const config = fieldConfig(detail, item.fieldId);
          const draft = reviewDrafts[item.fieldId];
          return (
            <div key={item.fieldId} className={`rounded-lg border bg-white p-4 ${draft?.reviewStatus === "REJECTED" ? "border-rose-200" : draft?.reviewStatus === "APPROVED" ? "border-emerald-200" : "border-slate-200"}`}>
              <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="flex h-6 w-6 items-center justify-center rounded-full bg-blue-50 text-xs font-semibold text-blue-600">{index + 1}</span>
                    <span className="font-semibold text-slate-900">{config?.fieldName || item.fieldName}</span>
                    {config?.isRequired ? <Tag color="red" className="m-0">蹇呭～</Tag> : null}
                    {config?.needReview ? <Tag color="blue" className="m-0">闇€瀹℃牳</Tag> : null}
                  </div>
                  {item.submittedAt ? <div className="mt-1 text-xs text-slate-400">鎻愪氦鏃堕棿锛歿formatDateTime(item.submittedAt)}</div> : null}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {draft ? (
                    <Tag color={draft.reviewStatus === "APPROVED" ? "success" : "error"} className="m-0">
                      寰呮彁浜わ細{draft.reviewStatus === "APPROVED" ? "閫氳繃" : "閫€鍥?}
                    </Tag>
                  ) : statusTag(item.reviewStatus)}
                  {modalMode === "review" && valueText(item) !== "-" ? (
                    <PermissionControl permission="education:student-material-review:review">
                      <Button
                        size="small"
                        color={draft?.reviewStatus === "APPROVED" ? "primary" : "default"}
                        variant={draft?.reviewStatus === "APPROVED" ? "solid" : "filled"}
                        icon={<Check className="h-3.5 w-3.5" />}
                        onClick={() => setReviewDecision(item, "APPROVED")}
                      >
                        閫氳繃
                      </Button>
                      <Button
                        size="small"
                        color={draft?.reviewStatus === "REJECTED" ? "danger" : "default"}
                        variant="filled"
                        icon={<X className="h-3.5 w-3.5" />}
                        onClick={() => setReviewDecision(item, "REJECTED")}
                      >
                        鏍囪閫€鍥?
                      </Button>
                    </PermissionControl>
                  ) : null}
                </div>
              </div>
              <div className="grid grid-cols-1 gap-3 2xl:grid-cols-[minmax(260px,0.8fr)_minmax(0,1.2fr)]">
                <div className="rounded-md bg-slate-50 p-3">
                  <div className="mb-1 text-xs text-slate-400">濉啓鍐呭</div>
                  <div className="whitespace-pre-wrap break-words text-sm text-slate-800">{valueText(item)}</div>
                  {item.issueReason ? <div className="mt-2 rounded bg-rose-50 px-2 py-1 text-xs text-rose-600">闂璇存槑锛歿item.issueReason}</div> : null}
                  {modalMode === "review" && draft?.reviewStatus === "REJECTED" ? (
                    <div className="mt-3">
                      <div className="mb-1 text-xs text-rose-600">閫€鍥炲師鍥?/div>
                      <Input.TextArea
                        rows={3}
                        value={draft.issueReason}
                        maxLength={500}
                        showCount
                        placeholder="璇存槑璇ヨ祫鏂欓渶瑕佸鍛樹慨姝ｇ殑鍏蜂綋闂"
                        onChange={(event) => updateRejectReason(item.fieldId, event.target.value)}
                      />
                    </div>
                  ) : null}
                </div>
                <div>{renderMaterialFiles(item.fileItems)}</div>
              </div>
            </div>
          );
        })}
      </div>
    );
  }

  const columns: TableColumnsType<MaterialReviewListItem> = [
    {
      title: "瀛﹀憳淇℃伅",
      dataIndex: "studentName",
      width: 180,
      render: (_, record) => (
        <div>
          <StudentProfilePopover studentId={record.studentId} name={record.studentName} phone={record.phone} maskPhone idCardNo={record.idCardNo} certificateName={record.certificateName} />
          <div className="mt-1 text-xs text-slate-400">{record.orderNo}</div>
        </div>
      ),
    },
    {
      title: "宸ョ/浜у搧",
      dataIndex: "workTypeName",
      width: 230,
      render: (_, record) => (
        <div className="max-w-[240px]">
          <div className="truncate font-medium text-slate-800">{record.workTypeName || record.certificateName || "-"}</div>
          <div className="truncate text-xs text-slate-400">{record.productName || "-"}</div>
        </div>
      ),
    },
    {
      title: "璧勬枡椤?,
      dataIndex: "materialItems",
      width: 260,
      render: (_, record) => (
        <div className="flex max-w-[260px] flex-wrap gap-1">
          {record.materialItems.slice(0, 4).map((item) => (
            <Tag key={item.fieldId} color={item.reviewStatus === "APPROVED" ? "success" : item.reviewStatus === "REJECTED" ? "error" : "warning"} className="m-0">
              {item.fieldName}
            </Tag>
          ))}
          {record.materialItems.length > 4 ? <Tag className="m-0">+{record.materialItems.length - 4}</Tag> : null}
          {!record.materialItems.length ? <span className="text-slate-400">鏆傛棤鎻愪氦</span> : null}
        </div>
      ),
    },
    { title: "褰撳墠鐘舵€?, dataIndex: "reviewStatus", width: 110, render: (value) => statusTag(value) },
    {
      title: "渚濇嵁/闂",
      dataIndex: "issueReason",
      width: 260,
      render: (value, record) => <div className="max-w-[260px] truncate">{value || (record.reviewStatus === "APPROVED" ? "璧勬枡榻愬叏锛屽凡閫氳繃瀹℃牳" : "寰呮牳瀵硅祫鏂欏畬鏁存€?)}</div>,
    },
    { title: "鍋滅暀鏃堕暱", dataIndex: "stayHours", width: 110, render: (value, record) => <span className={record.warningStatus === "TIMEOUT" ? "text-rose-600" : undefined}>{stayText(value)}</span> },
    { title: "璐熻矗浜?, dataIndex: "teacherName", width: 110, render: (value) => value || "-" },
    {
      title: "鎻愪氦鏃堕棿",
      dataIndex: "submittedAt",
      width: 170,
      render: (value) => formatDateTime(value),
    },
    {
      title: "鎿嶄綔",
      key: "actions",
      width: 150,
      render: (_, record) => (
        <div className="prototype-table-actions">
          {record.reviewStatus === "PENDING_REVIEW" ? (
            <PermissionControl permission="education:student-material-review:review">
              <Button size="small" color="default" variant="filled" onClick={() => openModal(record, "review")}>瀹℃牳</Button>
            </PermissionControl>
          ) : null}
          <Button size="small" color="default" variant="filled" onClick={() => openModal(record, "detail")}>璇︽儏</Button>
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="璧勬枡瀹℃牳"
        actions={
          <Space>
            <PermissionControl permission="education:student-material-review:export">
              <Button icon={<Download className="h-4 w-4" />} onClick={exportCurrentPage}>瀵煎嚭</Button>
            </PermissionControl>
            <Button icon={<RefreshCw className="h-4 w-4" />} onClick={() => loadReviews(1, pageSize)}>鍒锋柊</Button>
          </Space>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-4">
        <div className="rounded-lg bg-white p-4 shadow-sm"><Statistic title="璧勬枡璁板綍" value={stats.total} /></div>
        <div className="rounded-lg bg-white p-4 shadow-sm"><Statistic title="寰呭鏍? value={stats.pendingReview} /></div>
        <div className="rounded-lg bg-white p-4 shadow-sm"><Statistic title="寰呭鍛樿ˉ鍏? value={stats.waitSupplement + stats.rejected} /></div>
        <div className="rounded-lg bg-white p-4 shadow-sm"><Statistic title="瓒呮椂棰勮" value={stats.timeout} /></div>
      </div>

      <div className="crm-project-stage-tabs">
        {REVIEW_STATUS_OPTIONS.map((item) => (
          <button
            key={item.key}
            type="button"
            className={`crm-project-stage-tab ${activeStatus === item.key ? "active" : ""}`}
            onClick={() => {
              setActiveStatus(item.key);
              void loadReviews(1, pageSize, item.key);
            }}
          >
            <span>{item.label}</span>
            <span className="crm-project-stage-count">{stats[item.countKey]}</span>
          </button>
        ))}
      </div>

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" onFinish={() => loadReviews(1, pageSize)} onKeyDown={submitOnEnter(() => loadReviews(1, pageSize))}>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <Form.Item label="鍏抽敭璇? name="keyword" className="mb-0">
              <Input allowClear placeholder="瀛﹀憳/鎵嬫満鍙?韬唤璇?璁㈠崟鍙? />
            </Form.Item>
            <Form.Item label="宸ョ" name="workTypeId" className="mb-0">
              <Select allowClear showSearch optionFilterProp="label" options={workTypeOptions} placeholder="鍏ㄩ儴宸ョ" />
            </Form.Item>
            <Form.Item label="鐘舵€? name="reviewStatus" className="mb-0">
              <Select allowClear options={REVIEW_STATUS_OPTIONS.filter((item) => !["ALL", "TIMEOUT"].includes(item.key)).map((item) => ({ value: item.key, label: item.label }))} placeholder="鍏ㄩ儴鐘舵€? />
            </Form.Item>
          </div>
          <div className="mt-3 flex justify-end gap-2">
            <Button icon={<Search className="h-4 w-4" />} type="primary" htmlType="submit">鏌ヨ</Button>
            <Button onClick={() => { form.resetFields(); void loadReviews(1, pageSize); }}>閲嶇疆</Button>
          </div>
        </Form>
      </div>

      <div className="prototype-table-card">
        <DataTable<MaterialReviewListItem>
          rowKey="orderId"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            onChange: (nextPage, nextPageSize) => loadReviews(nextPage, nextPageSize),
          }}
        />
      </div>

      <Modal
        title={modalMode === "review" ? "璧勬枡瀹℃牳" : "璧勬枡璇︽儏"}
        open={modalOpen}
        width={1180}
        confirmLoading={reviewing}
        onCancel={() => {
          setModalOpen(false);
          setReviewDrafts({});
        }}
        onOk={modalMode === "review" ? submitReview : () => setModalOpen(false)}
        okText={modalMode === "review" ? "鎻愪氦瀹℃牳" : "鍏抽棴"}
        cancelText="鍙栨秷"
      >
        <div className="max-h-[72vh] overflow-y-auto pr-1">
          <div className="mb-4 grid grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4 md:grid-cols-4">
            <div>
              <div className="text-xs text-slate-400">瀛﹀憳</div>
              <div className="font-medium">
                {currentRecord ? (
                  <StudentProfilePopover studentId={currentRecord.studentId} name={currentRecord.studentName} phone={currentRecord.phone} maskPhone idCardNo={currentRecord.idCardNo} certificateName={currentRecord.certificateName} />
                ) : "-"}
              </div>
            </div>
            <div><div className="text-xs text-slate-400">鎵嬫満鍙?/div><div className="font-medium">{currentRecord?.phone || "-"}</div></div>
            <div><div className="text-xs text-slate-400">璁㈠崟鍙?/div><div className="font-medium">{currentRecord?.orderNo || "-"}</div></div>
            <div><div className="text-xs text-slate-400">褰撳墠鐘舵€?/div><div>{statusTag(currentRecord?.reviewStatus)}</div></div>
          </div>

          {modalMode === "review" ? (
            <Alert
              className="mb-4"
              type="info"
              showIcon
              message="瀹℃牳椤瑰彧鏄湪褰撳墠寮圭獥鍐呮殏瀛橈紝鐐瑰嚮搴曢儴鈥滄彁浜ゅ鏍糕€濆悗鎵嶄細鍚屾鍒版暟鎹簱骞堕€氱煡瀛﹀憳琛ュ厖銆?
            />
          ) : null}

          <div className={modalMode === "review" ? "grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_320px]" : ""}>
            <div>{renderMaterialCards()}</div>
            {modalMode === "review" ? (
              <div className="xl:sticky xl:top-0">
                <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="mb-3 flex items-center justify-between">
                    <div className="font-semibold text-slate-900">寰呮彁浜ょ粨璁?/div>
                    <Tag color={reviewProgress.reviewedCount === reviewProgress.total && reviewProgress.total > 0 ? "success" : "warning"} className="m-0">
                      {reviewProgress.reviewedCount}/{reviewProgress.total}
                    </Tag>
                  </div>
                  <div className="grid grid-cols-3 gap-2 text-center">
                    <div className="rounded-md bg-slate-50 px-2 py-3">
                      <div className="text-lg font-semibold text-slate-900">{reviewProgress.total}</div>
                      <div className="text-xs text-slate-500">闇€瀹℃牳</div>
                    </div>
                    <div className="rounded-md bg-emerald-50 px-2 py-3">
                      <div className="text-lg font-semibold text-emerald-700">{reviewProgress.approvedCount}</div>
                      <div className="text-xs text-emerald-700">閫氳繃</div>
                    </div>
                    <div className="rounded-md bg-rose-50 px-2 py-3">
                      <div className="text-lg font-semibold text-rose-700">{reviewProgress.rejectedCount}</div>
                      <div className="text-xs text-rose-700">閫€鍥?/div>
                    </div>
                  </div>
                  <div className="mt-3 rounded-md bg-slate-50 px-3 py-2 text-xs leading-5 text-slate-500">
                    鍗曢」鈥滄爣璁伴€€鍥炩€濆彧鐢ㄤ簬濉啓鏈瀹℃牳鎰忚锛屼笉浼氱珛鍗抽┏鍥炪€傚瓨鍦ㄩ€€鍥為」鏃讹紝鎻愪氦鍚庤璁㈠崟璧勬枡浼氳繘鍏ュ緟瀛﹀憳琛ュ厖銆?
                  </div>
                  <Form form={reviewForm} layout="vertical">
                    <Form.Item className="mb-0 mt-3" label="瀹℃牳澶囨敞" name="remark" rules={[{ max: 500, message: "瀹℃牳澶囨敞涓嶈兘瓒呰繃 500 瀛? }]}>
                      <Input.TextArea rows={4} placeholder="鍙ˉ鍏呮湰娆″鏍歌鏄庯紝闈炲繀濉? />
                    </Form.Item>
                  </Form>
                  <div className="mt-3 rounded-md bg-amber-50 px-3 py-2 text-xs leading-5 text-amber-700">
                    涓€閿爣璁伴€氳繃鍙細澶勭悊灏氭湭閫夋嫨缁撹鐨勮祫鏂欓」锛屼笉浼氳鐩栧凡鏍囪閫€鍥炵殑淇℃伅鍜岄€€鍥炲師鍥犮€?
                  </div>
                  <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <Button icon={<Check className="h-4 w-4" />} onClick={markUnreviewedItemsApproved}>
                      涓€閿爣璁伴€氳繃
                    </Button>
                    <Button type="primary" loading={reviewing} onClick={submitReview}>
                      鎻愪氦瀹℃牳
                    </Button>
                  </div>
                </div>
              </div>
            ) : null}
          </div>
        </div>
      </Modal>
      <FilePreviewModal
        open={Boolean(previewFile)}
        file={previewFile}
        files={detail?.items.flatMap((item) => (item.fileItems || []) as FileAsset[]) || []}
        bizType="education/student-material"
        bizId={detail?.orderId}
        onClose={() => setPreviewFile(null)}
      />
    </div>
  );
}

export default StudentMaterialReviewPage;

