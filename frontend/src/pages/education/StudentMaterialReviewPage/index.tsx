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
  { key: "ALL", label: "全部", countKey: "total" },
  { key: "PENDING_REVIEW", label: "待审核", countKey: "pendingReview" },
  { key: "WAIT_SUPPLEMENT", label: "待补充", countKey: "waitSupplement" },
  { key: "APPROVED", label: "已通过", countKey: "approved" },
  { key: "REJECTED", label: "已退回", countKey: "rejected" },
  { key: "TIMEOUT", label: "超时预警", countKey: "timeout" },
] as const;

const REVIEW_STATUS_TAGS: Record<string, { variant: "info" | "success" | "warning" | "danger"; label: string }> = {
  PENDING_REVIEW: { variant: "warning", label: "待审核" },
  WAIT_SUPPLEMENT: { variant: "danger", label: "待补充" },
  APPROVED: { variant: "success", label: "已通过" },
  REJECTED: { variant: "danger", label: "已退回" },
  PENDING: { variant: "warning", label: "待审核" },
};

function statusTag(status?: string) {
  const config = REVIEW_STATUS_TAGS[status || ""] || { variant: "info" as const, label: status || "-" };
  return <StatusTag variant={config.variant} label={config.label} />;
}

function stayText(hours: number) {
  if (hours <= 0) return "不足 1 小时";
  if (hours < 24) return `${hours} 小时`;
  return `${Math.floor(hours / 24)} 天`;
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
  if (item.fileItems?.length) return `${item.fileItems.length} 个附件`;
  if (item.valueText) return item.valueText;
  if (Array.isArray(item.valueJson)) return item.valueJson.join("、") || "-";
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
      message.error(error instanceof Error ? error.message : "资料审核列表加载失败");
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
      message.error(error instanceof Error ? error.message : "资料详情加载失败");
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
      message.warning("当前没有可审核的资料项");
      return;
    }
    const missingItems = reviewableItems.filter((item) => !reviewDrafts[item.fieldId]);
    if (missingItems.length) {
      message.warning(`还有 ${missingItems.length} 项资料未选择审核结论`);
      return;
    }
    const rejectedWithoutReason = reviewableItems.filter((item) => {
      const draft = reviewDrafts[item.fieldId];
      return draft?.reviewStatus === "REJECTED" && !draft.issueReason?.trim();
    });
    if (rejectedWithoutReason.length) {
      message.warning("已标记退回的资料项必须填写退回原因");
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
      message.success(reviewProgress.rejectedCount > 0 ? "资料已退回学员补充" : "资料审核已通过");
      setModalOpen(false);
      setDetail(null);
      setReviewDrafts({});
      await loadReviews(page, pageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "资料审核提交失败");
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
      message.warning("当前没有可标记的资料项");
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
    message.success("已将未标记资料项设置为通过，已标记退回的信息不受影响");
  }

  function exportCurrentPage() {
    if (!items.length) {
      message.info("当前没有可导出的资料审核记录");
      return;
    }
    const headers = ["学员", "手机号", "订单号", "工种", "产品", "状态", "问题说明", "停留时长", "负责人", "提交时间"];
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
    link.download = `资料审核_${new Date().toISOString().slice(0, 10)}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  function renderMaterialFiles(files?: Array<Record<string, unknown>>) {
    const fileAssets = (files || []) as FileAsset[];
    if (!fileAssets.length) {
      return <div className="rounded-md border border-dashed border-slate-200 bg-slate-50 px-3 py-4 text-center text-sm text-slate-400">暂无附件</div>;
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
                      <span className="text-xs">点击预览图片</span>
                    </div>
                  )}
                </div>
              ) : (
                <div className="flex h-24 items-center justify-center bg-slate-50 text-slate-500">
                  <FileText className="h-9 w-9" />
                </div>
              )}
              <div className="space-y-1 px-3 py-2">
                <div className="truncate text-sm font-medium text-slate-800 group-hover:text-blue-700">{file.name || `附件${index + 1}`}</div>
                <div className="text-xs text-slate-400">{image ? "图片资料" : fileExtension(file).toUpperCase() || "文件资料"} · 点击查看原件</div>
              </div>
            </button>
          );
        })}
      </div>
    );
  }

  function renderMaterialCards() {
    if (detailLoading) {
      return <div className="flex min-h-[300px] items-center justify-center"><Spin tip="正在加载资料" /></div>;
    }
    if (!detail?.items.length) {
      return <Empty description="暂无提交资料" />;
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
                    {config?.isRequired ? <Tag color="red" className="m-0">必填</Tag> : null}
                    {config?.needReview ? <Tag color="blue" className="m-0">需审核</Tag> : null}
                  </div>
                  {item.submittedAt ? <div className="mt-1 text-xs text-slate-400">提交时间：{formatDateTime(item.submittedAt)}</div> : null}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {draft ? (
                    <Tag color={draft.reviewStatus === "APPROVED" ? "success" : "error"} className="m-0">
                      待提交：{draft.reviewStatus === "APPROVED" ? "通过" : "退回"}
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
                        通过
                      </Button>
                      <Button
                        size="small"
                        color={draft?.reviewStatus === "REJECTED" ? "danger" : "default"}
                        variant="filled"
                        icon={<X className="h-3.5 w-3.5" />}
                        onClick={() => setReviewDecision(item, "REJECTED")}
                      >
                        标记退回
                      </Button>
                    </PermissionControl>
                  ) : null}
                </div>
              </div>
              <div className="grid grid-cols-1 gap-3 2xl:grid-cols-[minmax(260px,0.8fr)_minmax(0,1.2fr)]">
                <div className="rounded-md bg-slate-50 p-3">
                  <div className="mb-1 text-xs text-slate-400">填写内容</div>
                  <div className="whitespace-pre-wrap break-words text-sm text-slate-800">{valueText(item)}</div>
                  {item.issueReason ? <div className="mt-2 rounded bg-rose-50 px-2 py-1 text-xs text-rose-600">问题说明：{item.issueReason}</div> : null}
                  {modalMode === "review" && draft?.reviewStatus === "REJECTED" ? (
                    <div className="mt-3">
                      <div className="mb-1 text-xs text-rose-600">退回原因</div>
                      <Input.TextArea
                        rows={3}
                        value={draft.issueReason}
                        maxLength={500}
                        showCount
                        placeholder="说明该资料需要学员修正的具体问题"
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
      title: "学员信息",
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
      title: "工种/产品",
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
      title: "资料项",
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
          {!record.materialItems.length ? <span className="text-slate-400">暂无提交</span> : null}
        </div>
      ),
    },
    { title: "当前状态", dataIndex: "reviewStatus", width: 110, render: (value) => statusTag(value) },
    {
      title: "依据/问题",
      dataIndex: "issueReason",
      width: 260,
      render: (value, record) => <div className="max-w-[260px] truncate">{value || (record.reviewStatus === "APPROVED" ? "资料齐全，已通过审核" : "待核对资料完整性")}</div>,
    },
    { title: "停留时长", dataIndex: "stayHours", width: 110, render: (value, record) => <span className={record.warningStatus === "TIMEOUT" ? "text-rose-600" : undefined}>{stayText(value)}</span> },
    { title: "负责人", dataIndex: "teacherName", width: 110, render: (value) => value || "-" },
    {
      title: "提交时间",
      dataIndex: "submittedAt",
      width: 170,
      render: (value) => formatDateTime(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 150,
      render: (_, record) => (
        <div className="prototype-table-actions">
          {record.reviewStatus === "PENDING_REVIEW" ? (
            <PermissionControl permission="education:student-material-review:review">
              <Button size="small" color="default" variant="filled" onClick={() => openModal(record, "review")}>审核</Button>
            </PermissionControl>
          ) : null}
          <Button size="small" color="default" variant="filled" onClick={() => openModal(record, "detail")}>详情</Button>
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="资料审核"
        actions={
          <Space>
            <PermissionControl permission="education:student-material-review:export">
              <Button icon={<Download className="h-4 w-4" />} onClick={exportCurrentPage}>导出</Button>
            </PermissionControl>
            <Button icon={<RefreshCw className="h-4 w-4" />} onClick={() => loadReviews(1, pageSize)}>刷新</Button>
          </Space>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-4">
        <div className="rounded-lg bg-white p-4 shadow-sm"><Statistic title="资料记录" value={stats.total} /></div>
        <div className="rounded-lg bg-white p-4 shadow-sm"><Statistic title="待审核" value={stats.pendingReview} /></div>
        <div className="rounded-lg bg-white p-4 shadow-sm"><Statistic title="待学员补充" value={stats.waitSupplement + stats.rejected} /></div>
        <div className="rounded-lg bg-white p-4 shadow-sm"><Statistic title="超时预警" value={stats.timeout} /></div>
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
            <Form.Item label="关键词" name="keyword" className="mb-0">
              <Input allowClear placeholder="学员/手机号/身份证/订单号" />
            </Form.Item>
            <Form.Item label="工种" name="workTypeId" className="mb-0">
              <Select allowClear showSearch optionFilterProp="label" options={workTypeOptions} placeholder="全部工种" />
            </Form.Item>
            <Form.Item label="状态" name="reviewStatus" className="mb-0">
              <Select allowClear options={REVIEW_STATUS_OPTIONS.filter((item) => !["ALL", "TIMEOUT"].includes(item.key)).map((item) => ({ value: item.key, label: item.label }))} placeholder="全部状态" />
            </Form.Item>
          </div>
          <div className="mt-3 flex justify-end gap-2">
            <Button icon={<Search className="h-4 w-4" />} type="primary" htmlType="submit">查询</Button>
            <Button onClick={() => { form.resetFields(); void loadReviews(1, pageSize); }}>重置</Button>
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
        title={modalMode === "review" ? "资料审核" : "资料详情"}
        open={modalOpen}
        width={1180}
        confirmLoading={reviewing}
        onCancel={() => {
          setModalOpen(false);
          setReviewDrafts({});
        }}
        onOk={modalMode === "review" ? submitReview : () => setModalOpen(false)}
        okText={modalMode === "review" ? "提交审核" : "关闭"}
        cancelText="取消"
      >
        <div className="max-h-[72vh] overflow-y-auto pr-1">
          <div className="mb-4 grid grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4 md:grid-cols-4">
            <div>
              <div className="text-xs text-slate-400">学员</div>
              <div className="font-medium">
                {currentRecord ? (
                  <StudentProfilePopover studentId={currentRecord.studentId} name={currentRecord.studentName} phone={currentRecord.phone} maskPhone idCardNo={currentRecord.idCardNo} certificateName={currentRecord.certificateName} />
                ) : "-"}
              </div>
            </div>
            <div><div className="text-xs text-slate-400">手机号</div><div className="font-medium">{currentRecord?.phone || "-"}</div></div>
            <div><div className="text-xs text-slate-400">订单号</div><div className="font-medium">{currentRecord?.orderNo || "-"}</div></div>
            <div><div className="text-xs text-slate-400">当前状态</div><div>{statusTag(currentRecord?.reviewStatus)}</div></div>
          </div>

          {modalMode === "review" ? (
            <Alert
              className="mb-4"
              type="info"
              showIcon
              message="审核项只是在当前弹窗内暂存，点击底部“提交审核”后才会同步到数据库并通知学员补充。"
            />
          ) : null}

          <div className={modalMode === "review" ? "grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_320px]" : ""}>
            <div>{renderMaterialCards()}</div>
            {modalMode === "review" ? (
              <div className="xl:sticky xl:top-0">
                <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="mb-3 flex items-center justify-between">
                    <div className="font-semibold text-slate-900">待提交结论</div>
                    <Tag color={reviewProgress.reviewedCount === reviewProgress.total && reviewProgress.total > 0 ? "success" : "warning"} className="m-0">
                      {reviewProgress.reviewedCount}/{reviewProgress.total}
                    </Tag>
                  </div>
                  <div className="grid grid-cols-3 gap-2 text-center">
                    <div className="rounded-md bg-slate-50 px-2 py-3">
                      <div className="text-lg font-semibold text-slate-900">{reviewProgress.total}</div>
                      <div className="text-xs text-slate-500">需审核</div>
                    </div>
                    <div className="rounded-md bg-emerald-50 px-2 py-3">
                      <div className="text-lg font-semibold text-emerald-700">{reviewProgress.approvedCount}</div>
                      <div className="text-xs text-emerald-700">通过</div>
                    </div>
                    <div className="rounded-md bg-rose-50 px-2 py-3">
                      <div className="text-lg font-semibold text-rose-700">{reviewProgress.rejectedCount}</div>
                      <div className="text-xs text-rose-700">退回</div>
                    </div>
                  </div>
                  <div className="mt-3 rounded-md bg-slate-50 px-3 py-2 text-xs leading-5 text-slate-500">
                    单项“标记退回”只用于填写本次审核意见，不会立即驳回。存在退回项时，提交后该订单资料会进入待学员补充。
                  </div>
                  <Form form={reviewForm} layout="vertical">
                    <Form.Item className="mb-0 mt-3" label="审核备注" name="remark" rules={[{ max: 500, message: "审核备注不能超过 500 字" }]}>
                      <Input.TextArea rows={4} placeholder="可补充本次审核说明，非必填" />
                    </Form.Item>
                  </Form>
                  <div className="mt-3 rounded-md bg-amber-50 px-3 py-2 text-xs leading-5 text-amber-700">
                    一键标记通过只会处理尚未选择结论的资料项，不会覆盖已标记退回的信息和退回原因。
                  </div>
                  <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <Button icon={<Check className="h-4 w-4" />} onClick={markUnreviewedItemsApproved}>
                      一键标记通过
                    </Button>
                    <Button type="primary" loading={reviewing} onClick={submitReview}>
                      提交审核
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
