import { useEffect, useMemo, useState } from "react";
import {
  Avatar,
  Button,
  Card,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Tag,
  message,
} from "antd";
import { Link, useParams } from "react-router-dom";
import {
  fetchBiddingDetail,
  syncBiddingToLibrary,
  updateOpportunityBidding,
  type BiddingDetailResponse,
  type BiddingLibraryFromBiddingPayload,
  type OpportunityBiddingFormPayload,
} from "@/api/crm";
import type { FileAsset } from "@/api/storage";
import PermissionControl from "@/components/auth/PermissionControl";
import FileUploader from "@/components/FileUploader";
import FilePreviewModal from "@/components/FilePreviewModal";
import StageTag from "@/components/crm/StageTag";
import { formatCurrency } from "@/components/crm/crmShared";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";
import BiddingFormModal from "../OpportunityDetailPage/BiddingFormModal";

const statusToneMap = {
  PENDING: "warning",
  SUBMITTED: "info",
  WON: "success",
  LOST: "danger",
  ABANDONED: "danger",
} as const;

function formatFileSize(size?: number) {
  if (!size) {
    return "-";
  }
  if (size < 1024 * 1024) {
    return `${(size / 1024).toFixed(1)} KB`;
  }
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

function getFileExtension(file?: FileAsset | null) {
  const source = file?.name || file?.key || "";
  const match = source.split("?")[0].match(/\.([a-zA-Z0-9]+)$/);
  return match?.[1]?.toLowerCase() || "";
}

function getBiddingFileMeta(file: FileAsset) {
  const extension = getFileExtension(file);
  if (extension === "pdf" || file.type === "application/pdf") {
    return {
      label: "PDF",
      icon: "bi-file-earmark-pdf",
      tone: "bg-rose-50 text-rose-600",
    };
  }
  if (["xls", "xlsx", "csv"].includes(extension)) {
    return {
      label: "表格",
      icon: "bi-file-earmark-spreadsheet",
      tone: "bg-emerald-50 text-emerald-600",
    };
  }
  if (["doc", "docx"].includes(extension)) {
    return {
      label: "Word",
      icon: "bi-file-earmark-word",
      tone: "bg-blue-50 text-blue-600",
    };
  }
  if (["ppt", "pptx"].includes(extension)) {
    return {
      label: "PPT",
      icon: "bi-file-earmark-ppt",
      tone: "bg-orange-50 text-orange-600",
    };
  }
  if (
    ["jpg", "jpeg", "png", "gif", "webp", "bmp"].includes(extension) ||
    file.type?.startsWith("image/")
  ) {
    return {
      label: "图片",
      icon: "bi-file-earmark-image",
      tone: "bg-cyan-50 text-cyan-600",
    };
  }
  if (["zip", "rar", "7z"].includes(extension)) {
    return {
      label: "压缩包",
      icon: "bi-file-earmark-zip",
      tone: "bg-amber-50 text-amber-600",
    };
  }
  return {
    label: extension ? extension.toUpperCase() : "文件",
    icon: "bi-file-earmark-text",
    tone: "bg-slate-100 text-slate-600",
  };
}

function formatUploadedAt(value?: string) {
  if (!value) {
    return "上传时间未知";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "上传时间未知";
  }
  return date.toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function BiddingDetailPage() {
  const { id } = useParams();
  const biddingId = Number(id);
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [detail, setDetail] = useState<BiddingDetailResponse | null>(null);
  const [editOpen, setEditOpen] = useState(false);
  const [syncOpen, setSyncOpen] = useState(false);
  const [previewFile, setPreviewFile] = useState<FileAsset | null>(null);
  const [form] = Form.useForm<BiddingLibraryFromBiddingPayload>();

  const loadData = async () => {
    if (!biddingId) {
      return;
    }
    setLoading(true);
    try {
      const response = await fetchBiddingDetail(biddingId);
      setDetail(response);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载招投标详情失败"
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [biddingId]);

  const progress = useMemo(() => {
    const status = detail?.bidding.status || "PENDING";
    const activeIndex =
      { PENDING: 1, SUBMITTED: 2, WON: 3, LOST: 3, ABANDONED: 1 }[status] ?? 1;
    return [
      { code: "discover", label: "项目发现" },
      { code: "prepare", label: "标书准备" },
      { code: "submit", label: "提交投标" },
      { code: "result", label: status === "WON" ? "中标成交" : "开标复盘" },
    ].map((item, index) => ({
      ...item,
      state:
        index < activeIndex
          ? "done"
          : index === activeIndex
          ? "current"
          : "pending",
    }));
  }, [detail?.bidding.status]);

  const submitEdit = async (payload: OpportunityBiddingFormPayload) => {
    if (!detail) {
      return;
    }
    setSaving(true);
    try {
      await updateOpportunityBidding(detail.bidding.id, payload);
      messageApi.success("招投标已更新");
      setEditOpen(false);
      void loadData();
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "招投标保存失败"
      );
    } finally {
      setSaving(false);
    }
  };

  const openSyncModal = () => {
    if (!detail) {
      return;
    }
    const month = detail.bidding.bidDeadline
      ? Number(detail.bidding.bidDeadline.slice(5, 7))
      : undefined;
    form.setFieldsValue({
      biddingCycle: "yearly",
      historicalBiddingMonths: month ? [month] : [],
      lastWinner: String(
        detail.bidding.lostReview?.winner || detail.bidding.enterpriseName || ""
      ),
      estimatedAmountRange: detail.bidding.budgetAmount
        ? `${Math.round(detail.bidding.budgetAmount / 10000)}万左右`
        : undefined,
      reminderDaysAdvance: 30,
      reminderRecipients: detail.bidding.ownerId
        ? [detail.bidding.ownerId]
        : [],
      remark: detail.bidding.remark,
    });
    setSyncOpen(true);
  };

  const submitSync = async () => {
    const values = await form.validateFields();
    setSyncing(true);
    try {
      await syncBiddingToLibrary(biddingId, values);
      messageApi.success("已同步至招标库");
      setSyncOpen(false);
      void loadData();
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "同步招标库失败"
      );
    } finally {
      setSyncing(false);
    }
  };

  const updateBiddingDocuments = async (files: FileAsset[]) => {
    if (!detail) {
      return;
    }
    const current = detail.bidding;
    try {
      await updateOpportunityBidding(current.id, {
        biddingName: current.biddingName,
        tenderNo: current.tenderNo,
        tenderCompany: current.tenderCompany,
        biddingType: current.biddingType,
        budgetAmount: current.budgetAmount,
        bidDeadline: current.bidDeadline,
        bidAmount: current.bidAmount,
        status: current.status,
        result: current.result,
        tenderRequirements: current.tenderRequirements,
        biddingDocuments: files,
        competitors: current.competitors || [],
        lostReview: current.lostReview,
        isPeriodic: current.isPeriodic,
        nextExpectedBiddingDate: current.nextExpectedBiddingDate,
        remark: current.remark,
      });
      messageApi.success("投标文件已更新");
      void loadData();
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "投标文件保存失败"
      );
    }
  };

  const bidding = detail?.bidding;

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <div className="mb-4">
        <Link
          className="prototype-link inline-flex items-center gap-2"
          to="/crm/biddings"
        >
          <i className="bi bi-arrow-left" />
          返回招投标列表
        </Link>
      </div>

      <div className="mb-4 rounded-[8px] bg-[linear-gradient(135deg,#1e3a5f_0%,#2d5a87_100%)] p-6 text-white shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="text-sm text-blue-100">
              项目编号：
              {bidding?.projectCode ||
                `ZB${String(biddingId).padStart(8, "0")}`}
            </div>
            <div className="mt-2 text-[26px] font-semibold">
              {bidding?.biddingName || "招投标详情"}
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <PermissionControl permission="crm:bidding:update">
              <Button onClick={() => setEditOpen(true)}>编辑投标</Button>
            </PermissionControl>
            {bidding?.status === "WON" ? (
              <>
                <PermissionControl permission="crm:contract:create">
                  <Link
                    to={`/crm/contracts?enterpriseId=${
                      bidding.enterpriseId || ""
                    }&amount=${
                      bidding.bidAmount || bidding.budgetAmount || ""
                    }&name=${encodeURIComponent(bidding.biddingName)}&ownerId=${
                      bidding.ownerId || ""
                    }`}
                  >
                    <Button type="primary">生成合同</Button>
                  </Link>
                </PermissionControl>
                <PermissionControl permission="crm:project:create">
                  <Link
                    to={`/crm/projects?opportunityId=${bidding.opportunityId}`}
                  >
                    <Button>创建项目</Button>
                  </Link>
                </PermissionControl>
              </>
            ) : null}
            {bidding?.isPeriodic ||
            ["LOST", "ABANDONED"].includes(bidding?.status || "") ? (
              <PermissionControl permission="crm:bidding-library:create">
                <Button onClick={openSyncModal}>同步招标库</Button>
              </PermissionControl>
            ) : null}
          </div>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <StageTag
            label={bidding?.statusLabel || bidding?.status || "准备中"}
            tone={
              statusToneMap[bidding?.status as keyof typeof statusToneMap] ||
              "info"
            }
          />
          <span className="text-sm text-blue-100">
            投标截止：{bidding?.bidDeadline || "-"}
          </span>
          {detail?.libraryItem ? <Tag color="gold">已入招标库</Tag> : null}
        </div>
        <div className="mt-4 flex flex-wrap gap-8 text-sm text-slate-100">
          <span>
            {bidding?.enterpriseName || bidding?.tenderCompany || "-"}
          </span>
          <span>来源商机：{bidding?.opportunityName || "-"}</span>
          <span>预算金额：{formatCurrency(bidding?.budgetAmount)}</span>
          <span>负责人：{bidding?.ownerName || "-"}</span>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,2fr)_360px]">
        <div className="space-y-4">
          <div className="rounded-[12px] border border-slate-200 bg-white p-4">
            <div className="mb-4 flex flex-wrap items-center gap-2">
              <span className="text-xs text-slate-400">当前阶段</span>
              <span className="text-lg font-semibold text-slate-900">
                {bidding?.statusLabel || "准备中"}
              </span>
              <StageTag
                label={bidding?.statusLabel || "准备中"}
                tone={
                  statusToneMap[
                    bidding?.status as keyof typeof statusToneMap
                  ] || "info"
                }
              />
            </div>
            <div className="flex flex-wrap gap-3 md:flex-nowrap">
              {progress.map((step, index) => (
                <div
                  key={step.code}
                  className={`min-w-[calc(50%-6px)] flex-1 rounded-[12px] border px-4 py-3 md:min-w-0 ${
                    step.state === "current"
                      ? "border-blue-200 bg-blue-50 shadow-[0_4px_12px_rgba(74,144,226,0.12)]"
                      : step.state === "done"
                      ? "border-emerald-100 bg-emerald-50/70"
                      : "border-slate-200 bg-white"
                  }`}
                >
                  <div className="flex items-center justify-between gap-3">
                    <span
                      className={`inline-flex h-7 w-7 items-center justify-center rounded-full text-xs font-semibold ${
                        step.state === "current"
                          ? "bg-blue-600 text-white"
                          : step.state === "done"
                          ? "bg-emerald-500 text-white"
                          : "bg-slate-100 text-slate-500"
                      }`}
                    >
                      {index + 1}
                    </span>
                    <span
                      className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] ${
                        step.state === "current"
                          ? "bg-blue-100 text-blue-700"
                          : step.state === "done"
                          ? "bg-emerald-100 text-emerald-700"
                          : "bg-slate-100 text-slate-500"
                      }`}
                    >
                      {step.state === "done"
                        ? "已完成"
                        : step.state === "current"
                        ? "当前阶段"
                        : "待推进"}
                    </span>
                  </div>
                  <div className="mt-3 truncate text-sm font-semibold text-slate-900 md:text-[13px]">
                    {step.label}
                  </div>
                  <div className="mt-1 text-xs leading-5 text-slate-500">
                    {step.state === "current"
                      ? "当前正在推进的阶段"
                      : step.state === "done"
                      ? "该阶段已完成"
                      : "后续可推进到该阶段"}
                  </div>
                </div>
              ))}
            </div>
            {loading ? (
              <div className="mt-3 text-xs text-slate-400">
                正在刷新投标进度...
              </div>
            ) : null}
          </div>

          <Card
            title="投标文件"
            extra={
              detail ? (
                <PermissionControl permission="crm:bidding:update">
                  <FileUploader
                    bizType="crm/bidding"
                    value={bidding?.biddingDocuments || []}
                    maxCount={20}
                    buttonText="上传投标文件"
                    showFileList={false}
                    onChange={updateBiddingDocuments}
                  />
                </PermissionControl>
              ) : null
            }
          >
            {bidding?.biddingDocuments?.length ? (
              <div className="space-y-3">
                {bidding.biddingDocuments.map((file: FileAsset) => {
                  const fileMeta = getBiddingFileMeta(file);
                  const uploaderName = file.uploadedBy?.name || "未知上传人";
                  return (
                    <div
                      key={file.key || file.url}
                      className="group flex flex-col gap-3 rounded-[8px] border border-slate-200 bg-white p-4 transition hover:border-blue-300 hover:bg-blue-50/40 md:flex-row md:items-center"
                    >
                      <button
                        type="button"
                        onClick={() => setPreviewFile(file)}
                        className="flex min-w-0 flex-1 items-start gap-3 text-left"
                      >
                        <span
                          className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-[8px] text-xl ${fileMeta.tone}`}
                        >
                          <i className={`bi ${fileMeta.icon}`} />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="flex flex-wrap items-center gap-2">
                            <span className="max-w-full truncate text-sm font-semibold text-slate-900 group-hover:text-blue-700">
                              {file.name || "未命名文件"}
                            </span>
                            <Tag color="blue">{fileMeta.label}</Tag>
                          </span>
                          <span className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
                            <span>{formatFileSize(file.size)}</span>
                            <span>{formatUploadedAt(file.uploadedAt)}</span>
                          </span>
                        </span>
                      </button>
                      <div className="flex items-center justify-between gap-3 border-t border-slate-100 pt-3 md:w-[220px] md:border-l md:border-t-0 md:pl-4 md:pt-0">
                        <div className="flex min-w-0 items-center gap-2">
                          <Avatar size={30} src={file.uploadedBy?.avatar}>
                            {uploaderName.slice(0, 1)}
                          </Avatar>
                          <div className="min-w-0">
                            <div className="truncate text-sm font-medium text-slate-700">
                              {uploaderName}
                            </div>
                            <div className="text-xs text-slate-400">上传人</div>
                          </div>
                        </div>
                        <Button
                          size="small"
                          type="link"
                          onClick={() => setPreviewFile(file)}
                        >
                          <i className="bi bi-eye mr-1" />
                          预览
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="暂无投标文件"
              />
            )}
          </Card>

          <Card title="竞争对手">
            {bidding?.competitors?.length ? (
              <div className="space-y-3">
                {bidding.competitors.map((competitor, index) => (
                  <div
                    key={String(competitor.name || index)}
                    className="rounded-[8px] border border-slate-200 bg-white p-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="flex h-9 w-9 items-center justify-center rounded-[8px] bg-amber-50 text-amber-600">
                          <i className="bi bi-buildings" />
                        </span>
                        <div className="font-semibold text-slate-900">
                          {String(competitor.name || "未命名竞对")}
                        </div>
                      </div>
                      <Tag color="blue">
                        {String(competitor.strategy || "待制定策略")}
                      </Tag>
                    </div>
                    <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
                      <div className="rounded-[8px] bg-emerald-50 px-3 py-2">
                        <div className="text-xs font-medium text-emerald-700">
                          <i className="bi bi-graph-up-arrow mr-1" />
                          对方优势
                        </div>
                        <div className="mt-1 text-sm leading-6 text-slate-700">
                          {String(competitor.advantage || "-")}
                        </div>
                      </div>
                      <div className="rounded-[8px] bg-rose-50 px-3 py-2">
                        <div className="text-xs font-medium text-rose-700">
                          <i className="bi bi-shield-exclamation mr-1" />
                          对方短板
                        </div>
                        <div className="mt-1 text-sm leading-6 text-slate-700">
                          {String(competitor.disadvantage || "-")}
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="暂无竞争对手记录"
              />
            )}
          </Card>

          {["LOST", "ABANDONED"].includes(bidding?.status || "") ? (
            <Card title="流失标复盘分析" className="border border-rose-200">
              {bidding?.lostReview ? (
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div>
                    <div className="text-xs text-slate-400">中标公司</div>
                    <div className="mt-1 font-semibold">
                      {String(bidding.lostReview.winner || "-")}
                    </div>
                  </div>
                  <div>
                    <div className="text-xs text-slate-400">中标金额</div>
                    <div className="mt-1 font-semibold text-emerald-600">
                      {formatCurrency(
                        Number(bidding.lostReview.winningAmount || 0)
                      )}
                    </div>
                  </div>
                  <div className="md:col-span-2">
                    <div className="text-xs text-slate-400">流失原因</div>
                    <div className="mt-1 text-sm text-rose-600">
                      {String(bidding.lostReview.reason || "-")}
                    </div>
                  </div>
                  <div className="md:col-span-2">
                    <div className="text-xs text-slate-400">改进建议</div>
                    <div className="mt-1 text-sm text-blue-600">
                      {String(bidding.lostReview.improvement || "-")}
                    </div>
                  </div>
                </div>
              ) : (
                <Empty
                  image={Empty.PRESENTED_IMAGE_SIMPLE}
                  description="暂无复盘记录"
                />
              )}
            </Card>
          ) : null}
        </div>

        <div className="space-y-4">
          <Card title="项目信息" loading={loading}>
            <div className="space-y-4 text-sm">
              <div>
                <div className="text-xs text-slate-400">项目名称</div>
                <div className="mt-1 font-medium">
                  {bidding?.biddingName || "-"}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-400">招标单位</div>
                <div className="mt-1">
                  {bidding?.enterpriseName || bidding?.tenderCompany || "-"}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-400">项目类型</div>
                <div className="mt-1">{bidding?.biddingType || "-"}</div>
              </div>
              <div>
                <div className="text-xs text-slate-400">投标金额</div>
                <div className="mt-1 font-semibold text-amber-600">
                  {formatCurrency(bidding?.bidAmount)}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-400">招标要求</div>
                <div className="mt-1 whitespace-pre-wrap">
                  {bidding?.tenderRequirements || "-"}
                </div>
              </div>
            </div>
          </Card>

          <Card title="闭环关联">
            <div className="space-y-3 text-sm">
              <div>
                <div className="text-xs text-slate-400">商机</div>
                {bidding?.opportunityId ? (
                  <Link
                    className="prototype-link"
                    to={`/crm/opportunities/${bidding.opportunityId}`}
                  >
                    {bidding?.opportunityName || "-"}
                  </Link>
                ) : (
                  <span>{bidding?.opportunityName || "-"}</span>
                )}
              </div>
              <div>
                <div className="text-xs text-slate-400">合同</div>
                {detail?.relatedContracts.length
                  ? detail.relatedContracts.map((item) => (
                      <div key={item.id}>
                        <Link className="prototype-link" to="/crm/contracts">
                          {item.contractNo}
                        </Link>
                      </div>
                    ))
                  : "-"}
              </div>
              <div>
                <div className="text-xs text-slate-400">项目</div>
                {detail?.relatedProjects.length
                  ? detail.relatedProjects.map((item) => (
                      <div key={item.id}>
                        <Link
                          className="prototype-link"
                          to={`/crm/projects/${item.id}`}
                        >
                          {item.projectName}
                        </Link>
                      </div>
                    ))
                  : "-"}
              </div>
            </div>
          </Card>
        </div>
      </div>

      {detail ? (
        <BiddingFormModal
          open={editOpen}
          initialValues={detail.bidding}
          loading={saving}
          onCancel={() => setEditOpen(false)}
          onSubmit={submitEdit}
        />
      ) : null}

      <Modal
        destroyOnHidden
        open={syncOpen}
        title="同步至招标库"
        confirmLoading={syncing}
        onCancel={() => setSyncOpen(false)}
        onOk={submitSync}
      >
        <Form
          form={form}
          layout="vertical"
          onKeyDown={submitOnEnter(submitSync)}
        >
          <Form.Item label="招标周期" name="biddingCycle">
            <Select
              searchMode="off"
              options={[
                { label: "每年", value: "yearly" },
                { label: "每半年", value: "biyearly" },
                { label: "每两年", value: "every_two_years" },
                { label: "不定期", value: "irregular" },
              ]}
            />
          </Form.Item>
          <Form.Item label="历史招标月份" name="historicalBiddingMonths">
            <Select
              mode="multiple"
              options={Array.from({ length: 12 }, (_, index) => ({
                label: `${index + 1}月`,
                value: index + 1,
              }))}
            />
          </Form.Item>
          <Form.Item label="上次中标方" name="lastWinner">
            <Input />
          </Form.Item>
          <Form.Item label="预估金额范围" name="estimatedAmountRange">
            <Input />
          </Form.Item>
          <Form.Item label="提前提醒天数" name="reminderDaysAdvance">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item label="提醒接收人" name="reminderRecipients">
            <Select
              mode="multiple"
              options={
                detail?.bidding.ownerId
                  ? [
                      {
                        label: detail.bidding.ownerName || "负责人",
                        value: detail.bidding.ownerId,
                      },
                    ]
                  : []
              }
            />
          </Form.Item>
          <Form.Item label="备注" name="remark">
            <Input.TextArea rows={3} />
          </Form.Item>
        </Form>
      </Modal>

      <FilePreviewModal
        open={Boolean(previewFile)}
        file={previewFile}
        bizType="crm/bidding"
        bizId={detail?.bidding.id}
        onClose={() => setPreviewFile(null)}
      />
    </div>
  );
}

export default BiddingDetailPage;
