import { useEffect, useMemo, useState } from "react";
import { Button, Empty, Form, Image, Input, Modal, Radio, Select, Space, Spin, Statistic, Tag, message, type TableColumnsType } from "antd";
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
  reviewStatus: "APPROVED" | "REJECTED";
  issueReason?: string;
};

type ReviewDecision = {
  reviewStatus: "APPROVED" | "REJECTED";
  issueReason?: string;
};

type SingleReviewFormValues = {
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

function valueText(item: MaterialDetail["items"][number]) {
  if (item.fileItems?.length) return `${item.fileItems.length} 个附件`;
  if (item.valueText) return item.valueText;
  if (Array.isArray(item.valueJson)) return item.valueJson.join("、") || "-";
  if (item.valueJson && typeof item.valueJson === "object") return JSON.stringify(item.valueJson);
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
  const [singleReviewForm] = Form.useForm<SingleReviewFormValues>();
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
  const [singleReviewingFieldId, setSingleReviewingFieldId] = useState<number | null>(null);
  const [singleRejectItem, setSingleRejectItem] = useState<MaterialDetail["items"][number] | null>(null);

  const workTypeOptions = useMemo(
    () => workTypes.map((item) => ({ value: item.id, label: item.name })),
    [workTypes],
  );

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
    reviewForm.setFieldsValue({ reviewStatus: "APPROVED" });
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
    const reviewableItems = detail.items.filter((item) => valueText(item) !== "-");
    setReviewing(true);
    try {
      await reviewMaterialSubmissions(currentRecord.orderId, {
        items: reviewableItems.map((item) => ({
          fieldId: item.fieldId,
          reviewStatus: values.reviewStatus,
          issueReason: values.reviewStatus === "REJECTED" ? values.issueReason : undefined,
        })),
      });
      message.success(values.reviewStatus === "APPROVED" ? "资料审核已通过" : "资料已退回学员补充");
      setModalOpen(false);
      setDetail(null);
      await loadReviews(page, pageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "资料审核提交失败");
    } finally {
      setReviewing(false);
    }
  }

  async function submitSingleReview(
    item: MaterialDetail["items"][number],
    reviewStatus: ReviewDecision["reviewStatus"],
    issueReason?: string,
  ) {
    if (!currentRecord) return;

    setSingleReviewingFieldId(item.fieldId);
    try {
      await reviewMaterialSubmissions(currentRecord.orderId, {
        items: [
          {
            fieldId: item.fieldId,
            reviewStatus,
            issueReason: reviewStatus === "REJECTED" ? issueReason : undefined,
          },
        ],
      });
      setReviewDrafts((value) => ({
        ...value,
        [item.fieldId]: {
          reviewStatus,
          issueReason: reviewStatus === "REJECTED" ? issueReason : undefined,
        },
      }));
      setDetail((current) =>
        current
          ? {
              ...current,
              items: current.items.map((row) =>
                row.fieldId === item.fieldId
                  ? {
                      ...row,
                      reviewStatus,
                      issueReason: reviewStatus === "REJECTED" ? issueReason ?? null : undefined,
                      reviewedAt: new Date().toISOString(),
                    }
                  : row,
              ),
            }
          : current,
      );
      message.success(reviewStatus === "APPROVED" ? "单条资料已通过" : "单条资料已驳回");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "单条资料审核失败");
    } finally {
      setSingleReviewingFieldId(null);
    }
  }

  async function submitSingleReject() {
    if (!singleRejectItem) return;
    const values = await singleReviewForm.validateFields();
    await submitSingleReview(singleRejectItem, "REJECTED", values.issueReason);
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
                      <i className="bi bi-image text-2xl" />
                      <span className="text-xs">点击预览图片</span>
                    </div>
                  )}
                </div>
              ) : (
                <div className="flex h-24 items-center justify-center bg-slate-50 text-slate-500">
                  <i className="bi bi-file-earmark-text text-3xl" />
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
          return (
            <div key={item.fieldId} className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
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
                  {statusTag(reviewDrafts[item.fieldId]?.reviewStatus ?? item.reviewStatus)}
                  {modalMode === "review" && valueText(item) !== "-" ? (
                    <PermissionControl permission="education:student-material-review:review">
                      <Button
                        size="small"
                        type="primary"
                        ghost
                        loading={singleReviewingFieldId === item.fieldId}
                        onClick={() => submitSingleReview(item, "APPROVED")}
                      >
                        通过
                      </Button>
                      <Button
                        size="small"
                        danger
                        loading={singleReviewingFieldId === item.fieldId}
                        onClick={() => {
                          setSingleRejectItem(item);
                          singleReviewForm.resetFields();
                        }}
                      >
                        驳回
                      </Button>
                    </PermissionControl>
                  ) : null}
                </div>
              </div>
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(280px,0.9fr)]">
                <div className="rounded-md bg-slate-50 p-3">
                  <div className="mb-1 text-xs text-slate-400">填写内容</div>
                  <div className="whitespace-pre-wrap break-words text-sm text-slate-800">{valueText(item)}</div>
                  {item.issueReason ? <div className="mt-2 rounded bg-rose-50 px-2 py-1 text-xs text-rose-600">问题说明：{item.issueReason}</div> : null}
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
              <Button icon={<i className="bi bi-download" />} onClick={exportCurrentPage}>导出</Button>
            </PermissionControl>
            <Button icon={<i className="bi bi-arrow-clockwise" />} onClick={() => loadReviews(1, pageSize)}>刷新</Button>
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
            <Button icon={<i className="bi bi-search" />} type="primary" htmlType="submit">查询</Button>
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
        onCancel={() => setModalOpen(false)}
        onOk={modalMode === "review" ? submitReview : () => setModalOpen(false)}
        okText={modalMode === "review" ? "提交审核" : "关闭"}
        cancelText="取消"
      >
        <div className="max-h-[72vh] overflow-y-auto pr-1">
          <div className="mb-4 grid grid-cols-1 gap-3 rounded-lg bg-slate-50 p-4 md:grid-cols-4">
            <div><div className="text-xs text-slate-400">学员</div><div className="font-medium">{currentRecord?.studentName || "-"}</div></div>
            <div><div className="text-xs text-slate-400">手机号</div><div className="font-medium">{currentRecord?.phone || "-"}</div></div>
            <div><div className="text-xs text-slate-400">订单号</div><div className="font-medium">{currentRecord?.orderNo || "-"}</div></div>
            <div><div className="text-xs text-slate-400">当前状态</div><div>{statusTag(currentRecord?.reviewStatus)}</div></div>
          </div>

          <div className={modalMode === "review" ? "grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_300px]" : ""}>
            <div>{renderMaterialCards()}</div>
            {modalMode === "review" ? (
              <div className="xl:sticky xl:top-0">
                <div className="rounded-lg border border-blue-100 bg-blue-50/50 p-4">
                  <div className="mb-3 font-semibold text-slate-900">审核结论</div>
                  <Form form={reviewForm} layout="vertical">
                    <Form.Item label="审核结果" name="reviewStatus" rules={[{ required: true, message: "请选择审核结果" }]}>
                      <Radio.Group className="grid w-full grid-cols-2 gap-2">
                        <Radio.Button value="APPROVED" className="h-10 text-center leading-10">通过</Radio.Button>
                        <Radio.Button value="REJECTED" className="h-10 text-center leading-10">退回</Radio.Button>
                      </Radio.Group>
                    </Form.Item>
                    <Form.Item noStyle shouldUpdate={(prev, next) => prev.reviewStatus !== next.reviewStatus}>
                      {({ getFieldValue }) => getFieldValue("reviewStatus") === "REJECTED" ? (
                        <Form.Item label="退回原因" name="issueReason" rules={[{ required: true, message: "请填写退回原因" }, { max: 500, message: "退回原因不能超过 500 字" }]}>
                          <Input.TextArea rows={5} placeholder="请明确说明需要学员补充或修正的资料，例如照片不清晰、身份证信息不完整等" />
                        </Form.Item>
                      ) : (
                        <div className="rounded-md bg-white px-3 py-2 text-sm text-slate-500">确认所有资料无误后，点击下方“提交审核”即可通过。</div>
                      )}
                    </Form.Item>
                  </Form>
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
      <Modal
        title={`驳回资料：${fieldConfig(detail, singleRejectItem?.fieldId || 0)?.fieldName || singleRejectItem?.fieldName || ""}`}
        open={Boolean(singleRejectItem)}
        confirmLoading={singleReviewingFieldId === singleRejectItem?.fieldId}
        onCancel={() => {
          setSingleRejectItem(null);
          singleReviewForm.resetFields();
        }}
        onOk={submitSingleReject}
        okText="确认驳回"
        cancelText="取消"
      >
        <Form form={singleReviewForm} layout="vertical">
          <Form.Item label="驳回原因" name="issueReason" rules={[{ required: true, message: "请填写驳回原因" }, { max: 500, message: "驳回原因不能超过 500 字" }]}>
            <Input.TextArea rows={4} placeholder="请说明这一项资料需要修正的问题，例如照片不清晰、证件信息不完整等" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

export default StudentMaterialReviewPage;
