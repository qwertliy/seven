import { useEffect, useMemo, useState, type ComponentProps, type Key } from "react";
import { Button, Card, DatePicker, Descriptions, Dropdown, Form, Input, Modal, Select, Space, Table, Tabs, Tag, Tooltip, message, type MenuProps, type TableColumnsType, type TableProps } from "antd";
import { ReloadOutlined, SearchOutlined, SyncOutlined } from "@ant-design/icons";
import { UploadCloud } from "lucide-react";
import dayjs from "dayjs";
import DataTable from "@/components/DataTable";
import ExcelImportModal from "@/components/ExcelImportModal";
import FileAssetList from "@/components/FileAssetList";
import FileUploader from "@/components/FileUploader";
import StatusTag from "@/components/StatusTag";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import PermissionControl from "@/components/auth/PermissionControl";
import { hasPermission } from "@/components/auth/permission";
import useAuth from "@/components/auth/useAuth";
import type { FileAsset } from "@/api/storage";
import {
  advanceLifecycle,
  advanceFireOperatorLifecycle,
  createFireOperatorAppraisalFeeAdvancePayment,
  createFireOperatorAppraisalFeeApplication,
  createFireOperatorSyncTask,
  registerFireOperatorPreRegistration,
  fetchLifecycles,
  fetchExamRules,
  importFireOperatorExamTimeShortlist,
  fetchFireOperatorLifecycles,
  fetchLifecycleOverview,
  fetchFireOperatorLifecycleOverview,
  previewFireOperatorAppraisalFeeApplication,
  saveFireOperatorCertificateReceive,
  updateLifecycleExamArrangement,
  updateFireOperatorExamArrangement,
  type FireOperatorExamTimeImportResult,
  type FireOperatorExamTimeImportResultRow,
  type LifecycleOverview,
  type LifecycleListResponse,
  type LifecycleNode,
  type LifecycleStudent,
  type LifecycleFlowType,
  type ExamRuleSitePayload,
} from "@/api/educationLifecycle";
import type { AppraisalFeeAdvancePaymentItem, AppraisalFeeBusinessSubjectGroup, AppraisalFeePreviewResponse } from "@/api/crm";
import { formatDate, formatDateTime } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import AcademicTeacherSelect from "@/components/AcademicTeacherSelect";
import AppraisalFeeAdvancePaymentModal from "@/pages/crm/components/AppraisalFeeAdvancePaymentModal";
import ExamScoreDetailDrawer from "../components/ExamScoreDetailDrawer";
import ScoreImportModal from "../WorkLifecyclePage/ScoreImportModal";
import StudentMaterialModal from "./StudentMaterialModal";
import SyncTaskHistoryDrawer from "./SyncTaskHistoryDrawer";

type FilterValues = {
  keyword?: string;
  materialStatus?: string;
  teacherId?: number;
};

type CertificateReceiveFormValues = {
  receiverType: "SELF" | "DELEGATE";
  receivedAt?: dayjs.Dayjs;
  certificateNumber?: string;
  receiveFile?: FileAsset[];
};

type ExamArrangementFormValues = {
  preselectedExamTime?: dayjs.Dayjs | null;
  admissionExamTime?: dayjs.Dayjs | null;
  admissionTicketNo?: string;
  examSite?: string;
  examAddress?: string;
  paymentMethod?: string;
  remark?: string;
};

type LifecycleScopedFilters = {
  materialStatus?: string;
  examTimeStage?: string;
  appraisalFeeStatus?: string;
  examNextAction?: string;
  certificateStatus?: string;
};

type LifecycleSortField = "stayDays" | "lastSyncedAt" | "preselectedExamTime" | "admissionExamTime";
type LifecycleSortOrder = "ascend" | "descend";

const LEGACY_FILE_BASE_URL = "https://hl.hlxfjy.cn";
const SHOW_STATION_SYNC_FEATURES = false;

type LifecycleSummaryTab = {
  key: string;
  label: string;
  count: number;
  active?: boolean;
  dotClassName: string;
  onClick?: () => void;
};

function getAppraisalSubjectGroups(preview?: AppraisalFeePreviewResponse): AppraisalFeeBusinessSubjectGroup[] {
  if (preview?.businessSubjectGroups?.length) return preview.businessSubjectGroups;
  if (!preview) return [];
  return [
    {
      businessSubjectId: undefined,
      businessSubjectName: "未分组",
      eligibleItems: preview.eligibleItems,
      ineligibleItems: preview.ineligibleItems,
      eligibleCount: preview.eligibleCount,
      ineligibleCount: preview.ineligibleCount,
      totalAmount: preview.totalAmount,
      siteSummaries: preview.siteSummaries || [],
    },
  ];
}

function getAppraisalSubjectGroupKey(group: AppraisalFeeBusinessSubjectGroup, index: number) {
  return String(group.businessSubjectId ?? `unknown-${index}`);
}

const FIRE_NODE_OPTIONS: Array<{ value: LifecycleNode; label: string }> = [
  { value: "MATERIAL_REGISTRATION", label: "资料填写" },
  { value: "PRE_REGISTRATION", label: "预报名" },
  { value: "EXAM_TIME_CONFIRMING", label: "考试时间确认" },
  { value: "MAKEUP_STUDENT", label: "补考学员" },
  { value: "PASSED_STUDENT", label: "考试通过学员" },
];

const SIMPLE_NODE_OPTIONS: Array<{ value: LifecycleNode; label: string }> = [
  { value: "SIMPLE_MATERIAL_REGISTRATION", label: "资料填写报名" },
  { value: "SIMPLE_EXAM_TIME_CONFIRMING", label: "考试时间确认" },
  { value: "SIMPLE_EXAM_FAILED", label: "考试未通过" },
  { value: "SIMPLE_EXAM_PASSED", label: "考试通过" },
];

const MATERIAL_OPTIONS = [
  { value: "NOT_STARTED", label: "未填写资料" },
  { value: "READY_TO_SUBMIT", label: "待提交报名" },
  { value: "REJECTED", label: "资料驳回" },
  { value: "SUBMITTED", label: "已提交审核" },
];

const NODE_DESCRIPTIONS: Record<LifecycleNode, string> = {
  MATERIAL_REGISTRATION: "资料收集、补充与提交审核",
  PRE_REGISTRATION: "报名通过后生成预报名信息",
  EXAM_TIME_CONFIRMING: "确认考试时间并等待成绩",
  MAKEUP_STUDENT: "未通过学员的补考处理",
  PASSED_STUDENT: "考试通过后的归档与领证",
  SIMPLE_MATERIAL_REGISTRATION: "资料填写并提交考试报名",
  SIMPLE_EXAM_TIME_CONFIRMING: "确认考试时间并等待成绩",
  SIMPLE_EXAM_FAILED: "未通过后重新报名考试",
  SIMPLE_EXAM_PASSED: "考试通过后的记录归档",
};

function formatScoreSummary(record: LifecycleStudent) {
  const summary = record.scoreSummary;
  if (!summary || !summary.subjectCount) {
    return "-";
  }
  return summary.subjects.length ? (
    <Space wrap size={[4, 4]}>
      {summary.subjects.map((subject) => (
        <Tag
          key={subject.subjectType}
          color={subject.passStatus === "PASSED" ? "green" : subject.passStatus === "FAILED" ? "red" : "default"}
        >
          {subject.subjectName}: {subject.passStatus === "ABSENT" ? "缺考" : subject.score ?? "待考"}
        </Tag>
      ))}
    </Space>
  ) : (
    "-"
  );
}

function normalizeLegacyFileUrl(file: FileAsset) {
  const source = file.url || file.key;
  if (!source) return file;
  if (source.startsWith("http://") || source.startsWith("https://")) return { ...file, url: source };
  const url = source.startsWith("/") ? `${LEGACY_FILE_BASE_URL}${source}` : `${LEGACY_FILE_BASE_URL}/${source}`;
  return { ...file, url };
}

function normalizeLegacyFiles(files?: FileAsset[]) {
  return (files || []).map((file) => normalizeLegacyFileUrl(file));
}

const DEFAULT_OVERVIEW: LifecycleOverview = {
  total: 0,
  flowType: "FIRE_OPERATOR",
  nodeCounts: FIRE_NODE_OPTIONS.map((item) => ({ node: item.value, nodeName: item.label, count: 0 })),
    cards: {
      materialUnfilled: 0,
      materialReadyToSubmit: 0,
      materialRejected: 0,
      materialSubmitted: 0,
      shortlistPending: 0,
      unselectedExamTime: 0,
      examTimeSelected: 0,
      appraisalFeePending: 0,
      makeupPending: 0,
      makeupSingle: 0,
      makeupReapply: 0,
      makeupFreeRetake: 0,
      passedUnreceived: 0,
      passedReceived: 0,
      warningCount: 0,
      archivedPassed: 0,
  },
};

type FireOperatorLifecyclePanelProps = {
  workTypeId?: number;
  workTypeName?: string;
  flowType?: LifecycleFlowType;
  nodes?: Array<{ node: LifecycleNode; nodeName: string }>;
};

function examStatusTag(record: LifecycleStudent) {
  if (!record.examStatus || !record.examStatusName) return "-";
  if (record.examStatus === "PASSED") return <StatusTag variant="success" label={record.examStatusName} />;
  if (record.examStatus === "FAILED") return <StatusTag variant="danger" label={record.examStatusName} />;
  if (record.examStatus === "PARTIAL_FAILED") return <StatusTag variant="warning" label={record.examStatusName} />;
  return <StatusTag variant="info" label={record.examStatusName} />;
}

/** Render one exam time value with unified datetime formatting. */
function examTimeText(value?: string | null) {
  return value ? formatDateTime(value) : "-";
}

/** Render compact dropdown entry for table operation columns. */
function moreActionDropdown(items: MenuProps["items"], onClick: MenuProps["onClick"], loading = false) {
  if (!items?.length) return null;
  return (
    <Dropdown menu={{ items, onClick }} trigger={["hover"]}>
      <Button
        aria-label="更多操作"
        title="更多操作"
        size="small"
        color="default"
        variant="filled"
        loading={loading}
        icon={<i className="bi bi-three-dots" />}
      >
        <span className="sr-only">更多操作</span>
      </Button>
    </Dropdown>
  );
}

function isMaterialNode(node: LifecycleNode) {
  return node === "MATERIAL_REGISTRATION" || node === "SIMPLE_MATERIAL_REGISTRATION";
}

function isExamTimeNode(node: LifecycleNode) {
  return node === "EXAM_TIME_CONFIRMING" || node === "SIMPLE_EXAM_TIME_CONFIRMING";
}

function isFailedNode(node: LifecycleNode) {
  return node === "MAKEUP_STUDENT" || node === "SIMPLE_EXAM_FAILED";
}

function isPassedNode(node: LifecycleNode) {
  return node === "PASSED_STUDENT" || node === "SIMPLE_EXAM_PASSED";
}

function FireOperatorLifecyclePanel({
  workTypeId,
  workTypeName = "消防设施操作员",
  flowType = "FIRE_OPERATOR",
  nodes,
}: FireOperatorLifecyclePanelProps) {
  const isFireOperator = flowType === "FIRE_OPERATOR";
  const nodeOptions = useMemo(
    () => (nodes?.length ? nodes.map((item) => ({ value: item.node, label: item.nodeName })) : isFireOperator ? FIRE_NODE_OPTIONS : SIMPLE_NODE_OPTIONS),
    [isFireOperator, nodes],
  );
  const initialNode = nodeOptions[0]?.value || (isFireOperator ? "MATERIAL_REGISTRATION" : "SIMPLE_MATERIAL_REGISTRATION");
  const { user } = useAuth();
  const [form] = Form.useForm<FilterValues>();
  const [data, setData] = useState<LifecycleListResponse>({
    items: [],
    page: 1,
    pageSize: 10,
    total: 0,
  });
  const [overview, setOverview] = useState<LifecycleOverview>(DEFAULT_OVERVIEW);
  const [loading, setLoading] = useState(false);
  const [overviewLoading, setOverviewLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [activeNode, setActiveNode] = useState<LifecycleNode>(initialNode);
  const [activeMaterialStatus, setActiveMaterialStatus] = useState<string | undefined>();
  const [activeExamTimeStage, setActiveExamTimeStage] = useState<string | undefined>();
  const [activeAppraisalFeeStatus, setActiveAppraisalFeeStatus] = useState<string | undefined>();
  const [activeExamNextAction, setActiveExamNextAction] = useState<string | undefined>();
  const [activeCertificateStatus, setActiveCertificateStatus] = useState<string | undefined>();
  const [activeSummaryKey, setActiveSummaryKey] = useState<string>("all");
  const [teacherId, setTeacherId] = useState<number | undefined>();
  const [sortField, setSortField] = useState<LifecycleSortField>();
  const [sortOrder, setSortOrder] = useState<LifecycleSortOrder>();
  const [materialDrawerOpen, setMaterialDrawerOpen] = useState(false);
  const [materialDrawerMode, setMaterialDrawerMode] = useState<"fill" | "view">("fill");
  const [materialDrawerRecord, setMaterialDrawerRecord] = useState<LifecycleStudent | null>(null);
  const [examDrawerOpen, setExamDrawerOpen] = useState(false);
  const [examDrawerOrderId, setExamDrawerOrderId] = useState<number>();
  const [examImportOpen, setExamImportOpen] = useState(false);
  const [examImportResult, setExamImportResult] = useState<FireOperatorExamTimeImportResult>();
  const [examImportResultOpen, setExamImportResultOpen] = useState(false);
  const [scoreImportOpen, setScoreImportOpen] = useState(false);
  const [certificateReceiveForm] = Form.useForm<CertificateReceiveFormValues>();
  const [certificateReceiveOpen, setCertificateReceiveOpen] = useState(false);
  const [certificateReceiveMode, setCertificateReceiveMode] = useState<"view" | "edit">("edit");
  const [certificateReceiveRecord, setCertificateReceiveRecord] = useState<LifecycleStudent | null>(null);
  const [examArrangementForm] = Form.useForm<ExamArrangementFormValues>();
  const [examArrangementOpen, setExamArrangementOpen] = useState(false);
  const [examArrangementSaving, setExamArrangementSaving] = useState(false);
  const [examArrangementRecord, setExamArrangementRecord] = useState<LifecycleStudent | null>(null);
  const [examSiteOptions, setExamSiteOptions] = useState<Array<{ value: string; label: string }>>([]);
  const [examSiteLoading, setExamSiteLoading] = useState(false);
  const [preRegistrationOpen, setPreRegistrationOpen] = useState(false);
  const [preRegistrationSaving, setPreRegistrationSaving] = useState(false);
  const [preRegistrationRecord, setPreRegistrationRecord] = useState<LifecycleStudent | null>(null);
  const [preRegistrationForm] = Form.useForm<{ preRegistrationNo: string; remark?: string }>();
  const [syncLoadingKey, setSyncLoadingKey] = useState<string | null>(null);
  const [syncHistoryOpen, setSyncHistoryOpen] = useState(false);
  const [syncHistoryRecord, setSyncHistoryRecord] = useState<LifecycleStudent | null>(null);
  const [appraisalPreviewOpen, setAppraisalPreviewOpen] = useState(false);
  const [appraisalPreview, setAppraisalPreview] = useState<AppraisalFeePreviewResponse>();
  const [selectedAppraisalOrderIds, setSelectedAppraisalOrderIds] = useState<number[]>([]);
  const [visibleAppraisalSubjectKeys, setVisibleAppraisalSubjectKeys] = useState<string[]>([]);
  const [activeAppraisalSubjectKey, setActiveAppraisalSubjectKey] = useState<string>();
  const [appraisalApplyReason, setAppraisalApplyReason] = useState("");
  const [appraisalSubmitting, setAppraisalSubmitting] = useState(false);
  const [advancePaymentLoadingId, setAdvancePaymentLoadingId] = useState<number | null>(null);
  const [advancePayment, setAdvancePayment] = useState<AppraisalFeeAdvancePaymentItem | null>(null);
  const appraisalSubjectGroups = useMemo(() => getAppraisalSubjectGroups(appraisalPreview), [appraisalPreview]);
  const keyedAppraisalSubjectGroups = useMemo(
    () =>
      appraisalSubjectGroups.map((group, index) => ({
        key: getAppraisalSubjectGroupKey(group, index),
        group,
      })),
    [appraisalSubjectGroups],
  );
  const visibleAppraisalSubjectGroups = useMemo(() => {
    const visibleKeySet = new Set(visibleAppraisalSubjectKeys);
    return keyedAppraisalSubjectGroups.filter((item) => visibleKeySet.has(item.key));
  }, [keyedAppraisalSubjectGroups, visibleAppraisalSubjectKeys]);
  const visibleAppraisalEligibleItems = useMemo(
    () => visibleAppraisalSubjectGroups.flatMap((item) => item.group.eligibleItems),
    [visibleAppraisalSubjectGroups],
  );
  const visibleAppraisalIneligibleItems = useMemo(
    () => visibleAppraisalSubjectGroups.flatMap((item) => item.group.ineligibleItems),
    [visibleAppraisalSubjectGroups],
  );
  const visibleAppraisalTotalAmount = useMemo(
    () => visibleAppraisalSubjectGroups.reduce((total, item) => total + item.group.totalAmount, 0),
    [visibleAppraisalSubjectGroups],
  );

  async function loadExamSiteOptions(nextWorkTypeId?: number, fallbackSite?: string | null) {
    const normalizedFallback = fallbackSite?.trim();
    if (!nextWorkTypeId) {
      setExamSiteOptions(normalizedFallback ? [{ value: normalizedFallback, label: normalizedFallback }] : []);
      return;
    }
    setExamSiteLoading(true);
    try {
      const result = await fetchExamRules({ workTypeId: nextWorkTypeId, status: "ACTIVE", page: 1, pageSize: 1 });
      const options = (result.items[0]?.sites || []).map((item: ExamRuleSitePayload & { id: number }) => ({
        value: item.siteName,
        label: item.siteName,
      }));
      if (normalizedFallback && !options.some((item) => item.value === normalizedFallback)) {
        options.unshift({ value: normalizedFallback, label: normalizedFallback });
      }
      setExamSiteOptions(options);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "考试站点加载失败");
      setExamSiteOptions(normalizedFallback ? [{ value: normalizedFallback, label: normalizedFallback }] : []);
    } finally {
      setExamSiteLoading(false);
    }
  }

  async function loadData(
    nextPage = page,
    nextPageSize = pageSize,
    node = activeNode,
    scopedFilters?: LifecycleScopedFilters,
    nextSortField: LifecycleSortField | null | undefined = sortField,
    nextSortOrder: LifecycleSortOrder | null | undefined = sortOrder,
  ) {
    const values = form.getFieldsValue();
    const filters = scopedFilters ?? {
      materialStatus: activeMaterialStatus ?? values.materialStatus,
      examTimeStage: activeExamTimeStage,
      appraisalFeeStatus: activeAppraisalFeeStatus,
      examNextAction: activeExamNextAction,
      certificateStatus: activeCertificateStatus,
    };
    const currentMaterialStatus = isMaterialNode(node) ? filters.materialStatus : undefined;
    const currentExamTimeStage = isFireOperator && isExamTimeNode(node) ? filters.examTimeStage : undefined;
    const currentAppraisalFeeStatus = isFireOperator && isExamTimeNode(node) ? filters.appraisalFeeStatus : undefined;
    const currentExamNextAction = isFireOperator && isFailedNode(node) ? filters.examNextAction : undefined;
    const currentCertificateStatus = isFireOperator && isPassedNode(node) ? filters.certificateStatus : undefined;
    setLoading(true);
    try {
      const fetcher = isFireOperator ? fetchFireOperatorLifecycles : fetchLifecycles;
      const result = await fetcher({
        keyword: values.keyword?.trim(),
        currentNode: node,
        teacherId,
        examTimeStage: currentExamTimeStage,
        appraisalFeeStatus: currentAppraisalFeeStatus,
        examNextAction: currentExamNextAction,
        certificateStatus: currentCertificateStatus,
        materialStatus: currentMaterialStatus,
        sortField: nextSortField ?? undefined,
        sortOrder: nextSortOrder ?? undefined,
        workTypeId,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setData(result);
      setPage(result.page);
      setPageSize(result.pageSize);
      setSelectedAppraisalOrderIds([]);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "生命周期数据加载失败");
    } finally {
      setLoading(false);
    }
  }

  async function loadOverview() {
    setOverviewLoading(true);
    try {
      const result = isFireOperator
        ? await fetchFireOperatorLifecycleOverview({ workTypeId })
        : await fetchLifecycleOverview({ workTypeId });
      setOverview(result);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "生命周期统计加载失败");
    } finally {
      setOverviewLoading(false);
    }
  }

  useEffect(() => {
    setActiveNode(initialNode);
    setActiveSummaryKey("all");
    setActiveMaterialStatus(undefined);
    setActiveExamTimeStage(undefined);
    setActiveAppraisalFeeStatus(undefined);
    setActiveExamNextAction(undefined);
    setActiveCertificateStatus(undefined);
    form.resetFields();
    setPage(1);
    setData({ items: [], page: 1, pageSize, total: 0 });
  }, [initialNode, workTypeId]);

  useEffect(() => {
    loadData(1, pageSize);
  }, [workTypeId, flowType, activeNode]);

  useEffect(() => {
    loadOverview();
  }, [workTypeId, flowType]);

  useEffect(() => {
    loadExamSiteOptions(workTypeId);
  }, [workTypeId]);

  function currentScopedFilters(): LifecycleScopedFilters {
    const values = form.getFieldsValue();
    return {
      materialStatus: isMaterialNode(activeNode) ? activeMaterialStatus ?? values.materialStatus : undefined,
      examTimeStage: isFireOperator && isExamTimeNode(activeNode) ? activeExamTimeStage : undefined,
      appraisalFeeStatus: isFireOperator && isExamTimeNode(activeNode) ? activeAppraisalFeeStatus : undefined,
      examNextAction: isFireOperator && isFailedNode(activeNode) ? activeExamNextAction : undefined,
      certificateStatus: isFireOperator && isPassedNode(activeNode) ? activeCertificateStatus : undefined,
    };
  }

  const handleTableChange: TableProps<LifecycleStudent>["onChange"] = (_pagination, _filters, sorter, extra) => {
    if (extra.action !== "sort") return;
    const currentSorter = Array.isArray(sorter) ? sorter[0] : sorter;
    const field = typeof currentSorter?.field === "string" ? currentSorter.field : undefined;
    const order = currentSorter?.order === "ascend" || currentSorter?.order === "descend" ? currentSorter.order : undefined;
    if (
      (field === "stayDays" ||
        (SHOW_STATION_SYNC_FEATURES && field === "lastSyncedAt") ||
        field === "preselectedExamTime" ||
        field === "admissionExamTime") &&
      order
    ) {
      setSortField(field);
      setSortOrder(order);
      void loadData(1, pageSize, activeNode, currentScopedFilters(), field, order);
      return;
    }
    setSortField(undefined);
    setSortOrder(undefined);
    void loadData(1, pageSize, activeNode, currentScopedFilters(), null, null);
  };

  const activeNodeLabel = nodeOptions.find((item) => item.value === activeNode)?.label || workTypeName;
  const activeNodeCount = overview.nodeCounts.find((item) => item.node === activeNode)?.count ?? 0;
  const summaryTabs = useMemo<LifecycleSummaryTab[]>(() => {
    if (isMaterialNode(activeNode)) {
      return [
        {
          key: "all",
          label: "全部",
          count: activeNodeCount,
          active: activeSummaryKey === "all",
          dotClassName: "bg-slate-500",
          onClick: () => handleSummaryTabClick("all"),
        },
        {
          key: "material-unfilled",
          label: "未填写资料",
          count: overview.cards.materialUnfilled,
          active: activeSummaryKey === "material-unfilled",
          dotClassName: "bg-slate-500",
          onClick: () => handleSummaryTabClick("material-unfilled", "NOT_STARTED"),
        },
        {
          key: "material-ready",
          label: "待提交报名",
          count: overview.cards.materialReadyToSubmit,
          active: activeSummaryKey === "material-ready",
          dotClassName: "bg-blue-500",
          onClick: () => handleSummaryTabClick("material-ready", "READY_TO_SUBMIT"),
        },
        {
          key: "material-rejected",
          label: "资料驳回",
          count: overview.cards.materialRejected,
          active: activeSummaryKey === "material-rejected",
          dotClassName: "bg-rose-500",
          onClick: () => handleSummaryTabClick("material-rejected", "REJECTED"),
        },
        {
          key: "material-submitted",
          label: "已提交审核",
          count: overview.cards.materialSubmitted,
          active: activeSummaryKey === "material-submitted",
          dotClassName: "bg-emerald-500",
          onClick: () => handleSummaryTabClick("material-submitted", "SUBMITTED"),
        },
      ];
    }
    if (activeNode === "PRE_REGISTRATION") {
      return [
        { key: "all", label: "全部", count: activeNodeCount, active: activeSummaryKey === "all", dotClassName: "bg-slate-500", onClick: () => handleSummaryTabClick("all") },
      ];
    }
    if (isFireOperator && isExamTimeNode(activeNode)) {
      return [
        { key: "all", label: "全部", count: activeNodeCount, active: activeSummaryKey === "all", dotClassName: "bg-slate-500", onClick: () => handleSummaryTabClick("all") },
        { key: "to-select", label: "待选择考试时间", count: overview.cards.unselectedExamTime, active: activeSummaryKey === "to-select", dotClassName: "bg-amber-500", onClick: () => handleSummaryTabClick("to-select", undefined, "TO_SELECT") },
        { key: "to-confirm", label: "已选择考试时间", count: overview.cards.examTimeSelected, active: activeSummaryKey === "to-confirm", dotClassName: "bg-violet-500", onClick: () => handleSummaryTabClick("to-confirm", undefined, "TO_CONFIRM") },
        { key: "appraisal-pending", label: "待支出鉴定费", count: overview.cards.appraisalFeePending ?? 0, active: activeSummaryKey === "appraisal-pending", dotClassName: "bg-emerald-500", onClick: () => handleSummaryTabClick("appraisal-pending", undefined, undefined, "PENDING_PAYOUT") },
      ];
    }
    if (isFireOperator && isFailedNode(activeNode)) {
      return [
        { key: "all", label: "全部", count: activeNodeCount, active: activeSummaryKey === "all", dotClassName: "bg-slate-500", onClick: () => handleSummaryTabClick("all") },
        { key: "makeup", label: "单科补考", count: overview.cards.makeupSingle, active: activeSummaryKey === "makeup", dotClassName: "bg-orange-500", onClick: () => handleSummaryTabClick("makeup", undefined, undefined, undefined, "MAKEUP") },
        { key: "reapply", label: "重新缴费报名", count: overview.cards.makeupReapply, active: activeSummaryKey === "reapply", dotClassName: "bg-amber-500", onClick: () => handleSummaryTabClick("reapply", undefined, undefined, undefined, "REAPPLY") },
        { key: "free-retake", label: "双科免费重考", count: overview.cards.makeupFreeRetake, active: activeSummaryKey === "free-retake", dotClassName: "bg-violet-500", onClick: () => handleSummaryTabClick("free-retake", undefined, undefined, undefined, "FREE_RETAKE") },
      ];
    }
    if (!isPassedNode(activeNode)) {
      return [
        { key: "all", label: "全部", count: activeNodeCount, active: activeSummaryKey === "all", dotClassName: "bg-slate-500", onClick: () => handleSummaryTabClick("all") },
      ];
    }
    return [
      { key: "all", label: "全部", count: activeNodeCount, active: activeSummaryKey === "all", dotClassName: "bg-slate-500", onClick: () => handleSummaryTabClick("all") },
      { key: "wait-certificate", label: "未领证", count: overview.cards.passedUnreceived, active: activeSummaryKey === "wait-certificate", dotClassName: "bg-amber-500", onClick: () => handleSummaryTabClick("wait-certificate", undefined, undefined, undefined, undefined, "WAIT_CERTIFICATE") },
      { key: "certificate-received", label: "已领证", count: overview.cards.passedReceived, active: activeSummaryKey === "certificate-received", dotClassName: "bg-emerald-500", onClick: () => handleSummaryTabClick("certificate-received", undefined, undefined, undefined, undefined, "CERTIFICATE_RECEIVED") },
    ];
  }, [activeMaterialStatus, activeNode, activeNodeCount, activeSummaryKey, overview.cards]);

  function handleNodeClick(node: LifecycleNode) {
    setActiveNode(node);
    setActiveSummaryKey("all");
    if (!isMaterialNode(node)) {
      setActiveMaterialStatus(undefined);
      form.setFieldValue("materialStatus", undefined);
    }
    if (!isExamTimeNode(node)) {
      setActiveExamTimeStage(undefined);
      setActiveAppraisalFeeStatus(undefined);
    }
    setSelectedAppraisalOrderIds([]);
    if (!isFailedNode(node)) {
      setActiveExamNextAction(undefined);
    }
    if (!isPassedNode(node)) {
      setActiveCertificateStatus(undefined);
    }
    loadData(1, pageSize, node, {});
  }

  function handleMaterialCardClick(status?: string) {
    const materialNode = isFireOperator ? "MATERIAL_REGISTRATION" : "SIMPLE_MATERIAL_REGISTRATION";
    setActiveNode(materialNode);
    setActiveSummaryKey(status ? {
      READY_TO_SUBMIT: "material-ready",
      REJECTED: "material-rejected",
      SUBMITTED: "material-submitted",
    }[status] || "material-unfilled" : "all");
    setActiveMaterialStatus(status);
    form.setFieldValue("materialStatus", status);
    loadData(1, pageSize, materialNode, { materialStatus: status });
  }

  function openPreRegistrationModal(record: LifecycleStudent) {
    setPreRegistrationRecord(record);
    preRegistrationForm.setFieldsValue({
      preRegistrationNo: record.preRegistrationNo || "",
      remark: undefined,
    });
    setPreRegistrationOpen(true);
  }

  async function submitPreRegistration() {
    if (!preRegistrationRecord) return;
    const values = await preRegistrationForm.validateFields();
    setPreRegistrationSaving(true);
    try {
      await registerFireOperatorPreRegistration(preRegistrationRecord.orderId || preRegistrationRecord.id, {
        preRegistrationNo: values.preRegistrationNo.trim(),
        remark: values.remark?.trim() || undefined,
      });
      message.success("预报名编号已登记");
      setPreRegistrationOpen(false);
      setPreRegistrationRecord(null);
      loadData(page, pageSize, activeNode, currentScopedFilters());
      loadOverview();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "预报名编号登记失败");
    } finally {
      setPreRegistrationSaving(false);
    }
  }

  function handleSummaryTabClick(key: string, materialStatus?: string, examTimeStage?: string, appraisalFeeStatus?: string, examNextAction?: string, certificateStatus?: string) {
    setActiveSummaryKey(key);
    if (isMaterialNode(activeNode)) {
      handleMaterialCardClick(materialStatus);
      return;
    }
    if (activeNode === "PRE_REGISTRATION") {
      loadData(1, pageSize, activeNode, {});
      return;
    }
    if (isFireOperator && isExamTimeNode(activeNode)) {
      setActiveExamTimeStage(examTimeStage);
      setActiveAppraisalFeeStatus(appraisalFeeStatus);
      setSelectedAppraisalOrderIds([]);
      loadData(1, pageSize, activeNode, { examTimeStage, appraisalFeeStatus });
      return;
    }
    if (isFireOperator && isFailedNode(activeNode)) {
      setActiveExamNextAction(examNextAction);
      loadData(1, pageSize, activeNode, { examNextAction });
      return;
    }
    if (isFireOperator && isPassedNode(activeNode)) {
      setActiveCertificateStatus(certificateStatus);
      loadData(1, pageSize, activeNode, { certificateStatus });
      return;
    }
    loadData(1, pageSize, activeNode, {});
  }

  function handleSubmitReview(record: LifecycleStudent) {
    Modal.confirm({
      title: "提交审核",
      content: `确认将 ${record.studentName} 的资料提交审核吗？`,
      okText: "提交审核",
      cancelText: "取消",
      onOk: async () => {
        await (isFireOperator ? advanceFireOperatorLifecycle : advanceLifecycle)(record.id, {
          toNode: isFireOperator ? "MATERIAL_REGISTRATION" : "SIMPLE_MATERIAL_REGISTRATION",
        });
        message.success("已提交审核");
        loadData();
        loadOverview();
      },
    });
  }

  function openMaterialDrawer(record: LifecycleStudent, mode: "fill" | "view") {
    setMaterialDrawerRecord(record);
    setMaterialDrawerMode(mode);
    setMaterialDrawerOpen(true);
  }

  function openExamDrawer(record: LifecycleStudent) {
    setExamDrawerOrderId(record.orderId || record.id);
    setExamDrawerOpen(true);
  }

  function openSyncHistory(record: LifecycleStudent) {
    setSyncHistoryRecord(record);
    setSyncHistoryOpen(true);
  }

  function openCertificateReceiveModal(record: LifecycleStudent) {
    const mode = record.certificateStatus === "CERTIFICATE_RECEIVED" ? "view" : "edit";
    setCertificateReceiveRecord(record);
    setCertificateReceiveMode(mode);
    certificateReceiveForm.setFieldsValue({
      receiverType: record.certificateReceiverType || "SELF",
      receivedAt: record.certificateReceivedAt ? dayjs(record.certificateReceivedAt) : dayjs(),
      certificateNumber: record.certificateNumber || undefined,
      receiveFile: record.certificateReceiveFile || [],
    });
    setCertificateReceiveOpen(true);
  }

  function openExamArrangementModal(record: LifecycleStudent) {
    setExamArrangementRecord(record);
    loadExamSiteOptions(workTypeId || record.workTypeId, record.examSite);
    examArrangementForm.setFieldsValue({
      preselectedExamTime: record.preselectedExamTime ? dayjs(record.preselectedExamTime) : null,
      admissionExamTime: record.admissionExamTime ? dayjs(record.admissionExamTime) : null,
      admissionTicketNo: record.admissionTicketNo || undefined,
      examSite: record.examSite || undefined,
      examAddress: record.examAddress || undefined,
      paymentMethod: record.paymentMethod || undefined,
      remark: record.examArrangementRemark || undefined,
    });
    setExamArrangementOpen(true);
  }

  async function submitCertificateReceive() {
    if (!certificateReceiveRecord) return;
    const values = await certificateReceiveForm.validateFields();
    if (!values.receivedAt) return;
    await saveFireOperatorCertificateReceive(certificateReceiveRecord.orderId || certificateReceiveRecord.id, {
      receiverType: values.receiverType,
      receivedAt: values.receivedAt.format("YYYY-MM-DD"),
      certificateNumber: values.certificateNumber?.trim(),
      receiveFile: values.receiveFile || [],
    });
    message.success("领证信息已保存");
    setCertificateReceiveOpen(false);
    loadData(page, pageSize, activeNode);
    loadOverview();
  }

  async function submitExamArrangement() {
    if (!examArrangementRecord) return;
    const values = await examArrangementForm.validateFields();
    setExamArrangementSaving(true);
    try {
      await (isFireOperator ? updateFireOperatorExamArrangement : updateLifecycleExamArrangement)(examArrangementRecord.orderId || examArrangementRecord.id, {
        preselectedExamTime: values.preselectedExamTime ? values.preselectedExamTime.toISOString() : null,
        admissionExamTime: values.admissionExamTime ? values.admissionExamTime.toISOString() : null,
        admissionTicketNo: values.admissionTicketNo?.trim() || null,
        examSite: values.examSite?.trim() || null,
        examAddress: values.examAddress?.trim() || null,
        paymentMethod: values.paymentMethod?.trim() || null,
        remark: values.remark?.trim() || null,
      });
      message.success("考试时间已保存");
      setExamArrangementOpen(false);
      loadData(page, pageSize, activeNode, currentScopedFilters());
      loadOverview();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "考试时间保存失败");
    } finally {
      setExamArrangementSaving(false);
    }
  }

  function handleAdvance(record: LifecycleStudent) {
    const currentIndex = nodeOptions.findIndex((item) => item.value === record.currentNode);
    const nextNode = nodeOptions[Math.min(currentIndex + 1, nodeOptions.length - 1)];
    if (!nextNode || nextNode.value === record.currentNode) return;
    const isMakeupArrangement = record.currentNode === "MAKEUP_STUDENT" || record.currentNode === "SIMPLE_EXAM_FAILED";
    Modal.confirm({
      title: isMakeupArrangement ? (isFireOperator ? "安排补考" : "重新报名考试") : "推进生命周期节点",
      content: isMakeupArrangement
        ? `确认给 ${record.studentName} 创建下一轮考试报名，并标记为已提交审核吗？`
        : `确认将 ${record.studentName} 推进到「${nextNode.label}」吗？`,
      okText: isMakeupArrangement ? (isFireOperator ? "安排补考" : "重新报名") : "确认推进",
      cancelText: "取消",
    onOk: async () => {
      await (isFireOperator ? advanceFireOperatorLifecycle : advanceLifecycle)(record.id, {
        toNode: isMakeupArrangement ? (isFireOperator ? "MATERIAL_REGISTRATION" : "SIMPLE_MATERIAL_REGISTRATION") : nextNode.value,
      });
      message.success(isMakeupArrangement ? "已创建下一轮考试报名" : "节点已推进");
      loadData(page, pageSize, activeNode, currentScopedFilters());
      loadOverview();
    },
    });
  }

  function getSyncLoadingKey(record: LifecycleStudent, taskType: string) {
    return `${record.id}:${taskType}`;
  }

  async function handleSync(record: LifecycleStudent, taskType: string) {
    const loadingKey = getSyncLoadingKey(record, taskType);
    setSyncLoadingKey(loadingKey);
    try {
      const result = await createFireOperatorSyncTask(record.id, taskType);
      message.success(result.remark || "鉴定站同步完成");
      loadData();
      loadOverview();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "鉴定站同步失败");
    } finally {
      setSyncLoadingKey((current) => (current === loadingKey ? null : current));
    }
  }

  async function handleImportExamTimeShortlist(items: Array<Record<string, unknown>>) {
    const result = await importFireOperatorExamTimeShortlist(items);
    message.success(`匹配成功 ${result.matchedCount} 人，未匹配 ${result.unmatchedCount} 人`);
    setExamImportOpen(false);
    setExamImportResult(result);
    setExamImportResultOpen(true);
    loadData(1, pageSize, isFireOperator ? "EXAM_TIME_CONFIRMING" : "SIMPLE_EXAM_TIME_CONFIRMING", currentScopedFilters());
    loadOverview();
  }

  function closeExamImportResult() {
    setExamImportResultOpen(false);
    setExamImportResult(undefined);
  }

  function handleScoreImported() {
    loadData(1, pageSize, activeNode, currentScopedFilters());
    loadOverview();
  }

  async function continueExamImportAppraisalPreview() {
    const orderIds = examImportResult?.matchedOrderIds ?? [];
    closeExamImportResult();
    await openAppraisalPreview(orderIds);
  }

  async function openAppraisalPreview(orderIds: number[]) {
    const uniqueIds = Array.from(new Set(orderIds)).filter(Boolean);
    if (!uniqueIds.length) {
      message.warning("请选择可申请鉴定费支出的学员");
      return;
    }
    const preview = await previewFireOperatorAppraisalFeeApplication({
      orderIds: uniqueIds,
    });
    setAppraisalPreview(preview);
    const subjectKeys = getAppraisalSubjectGroups(preview).map((group, index) => getAppraisalSubjectGroupKey(group, index));
    setVisibleAppraisalSubjectKeys(subjectKeys);
    setActiveAppraisalSubjectKey(subjectKeys[0]);
    setAppraisalPreviewOpen(true);
  }

  function closeAppraisalPreview() {
    setAppraisalPreviewOpen(false);
    setVisibleAppraisalSubjectKeys([]);
    setActiveAppraisalSubjectKey(undefined);
  }

  const handleAppraisalSubjectTabEdit: NonNullable<ComponentProps<typeof Tabs>["onEdit"]> = (targetKey, action) => {
    if (action !== "remove") return;
    const removingKey = String(targetKey);
    setVisibleAppraisalSubjectKeys((previousKeys) => {
      if (previousKeys.length <= 1) return previousKeys;
      const remainingKeys = previousKeys.filter((key) => key !== removingKey);
      if (activeAppraisalSubjectKey === removingKey) {
        const removingIndex = previousKeys.indexOf(removingKey);
        setActiveAppraisalSubjectKey(remainingKeys[Math.min(removingIndex, remainingKeys.length - 1)]);
      }
      return remainingKeys;
    });
  };

  async function submitAppraisalFeeApplication() {
    const orderIds = Array.from(
      new Set(
        visibleAppraisalEligibleItems
          .map((item) => item.orderId)
          .filter((orderId): orderId is number => typeof orderId === "number" && orderId > 0),
      ),
    );
    if (!orderIds.length) {
      message.warning("请至少保留一个可申请的支出主体");
      return;
    }
    setAppraisalSubmitting(true);
    try {
      const result = await createFireOperatorAppraisalFeeApplication({
        orderIds,
        applyReason: appraisalApplyReason || undefined,
      });
      const applicationNos = result.applications.map((item) => item.applicationNo).join("、");
      message.success(`已按支付主体发起 ${result.applicationCount} 张鉴定费支出申请：${applicationNos}`);
      closeAppraisalPreview();
      setAppraisalApplyReason("");
      loadData(page, pageSize, activeNode, currentScopedFilters());
      loadOverview();
    } finally {
      setAppraisalSubmitting(false);
    }
  }

  async function handleAdvancePayment(record: LifecycleStudent) {
    const orderId = record.orderId || record.id;
    setAdvancePaymentLoadingId(orderId);
    try {
      const result = await createFireOperatorAppraisalFeeAdvancePayment(orderId);
      setAdvancePayment(result);
      message.success(result.reused ? "已打开未支付的代缴单据" : "代缴鉴定费单据已创建");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "发起代缴鉴定费失败");
    } finally {
      setAdvancePaymentLoadingId(null);
    }
  }

  function canCreateAdvancePayment(record: LifecycleStudent) {
    return (
      isFireOperator &&
      record.canCreateAppraisalFeeAdvancePayment === true &&
      record.appraisalFeeStatus === "NO_FEE" &&
      !["MAKEUP", "FREE_RETAKE"].includes(record.makeupType || "")
    );
  }

  function canAdvanceLifecycle(record: LifecycleStudent) {
    return isFireOperator
      ? record.canAdvanceLifecycle === true
      : hasPermission(user, "education:lifecycle:advance");
  }

  function canUpdateMaterial(record: LifecycleStudent) {
    return isFireOperator
      ? record.canUpdateMaterial === true
      : hasPermission(user, "education:lifecycle:material:update");
  }

  function canRegisterPreRegistration(record: LifecycleStudent) {
    return isFireOperator && record.canRegisterPreRegistration === true;
  }

  function canUpdateExamTime(record: LifecycleStudent) {
    return isFireOperator
      ? record.canUpdateExamTime === true
      : hasPermission(user, "education:lifecycle:exam-time:update");
  }

  function canSyncStation(record: LifecycleStudent) {
    return SHOW_STATION_SYNC_FEATURES && isFireOperator && record.canSyncStation === true;
  }

  function canApplyAppraisalFee(record: LifecycleStudent) {
    return isFireOperator && record.canApplyAppraisalFee === true;
  }

  function canReceiveCertificate(record: LifecycleStudent) {
    return isFireOperator && record.canReceiveCertificate === true;
  }

  function appraisalFeeStatusTag(record: LifecycleStudent) {
    const status = record.appraisalFeeStatus || "NO_FEE";
    const variant = status === "PAID"
      ? "success"
      : status === "PENDING_PAYOUT"
        ? "warning"
      : status === "APPROVING" || status === "PENDING_PAYMENT"
        ? "info"
          : "info";
    const limit = record.appraisalFeePayoutLimit;
    const count = record.appraisalFeePayoutCount;
    const roundText = typeof limit === "number" && limit > 1 ? ` ${count ?? 0}/${limit}` : "";
    const amountText = typeof record.appraisalFeeAmount === "number" && record.appraisalFeeAmount > 0 ? ` ¥${record.appraisalFeeAmount.toFixed(2)}` : "";
    const label = `${record.appraisalFeeStatusName || "自行缴费"}${roundText}${status === "PENDING_PAYOUT" ? amountText : ""}`;
    const tag = <StatusTag variant={variant} label={label} />;
    return record.appraisalFeeApplyReason ? <Tooltip title={record.appraisalFeeApplyReason}>{tag}</Tooltip> : tag;
  }

  function studentColumns(): TableColumnsType<LifecycleStudent> {
    return [
      {
        title: "学员姓名",
        dataIndex: "studentName",
        width: 150,
        fixed: "left",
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
      { title: "身份证号", dataIndex: "idCardNo", width: 190, render: (value) => value || "-" },
      { title: "证书名称", dataIndex: "certificateName", width: 220, render: (value) => value || "-" },
    ];
  }

  function syncColumns(): TableColumnsType<LifecycleStudent> {
    if (!SHOW_STATION_SYNC_FEATURES) return [];
    return [
      {
        title: "最近同步",
        dataIndex: "lastSyncedAt",
        width: 160,
        sorter: true,
        sortOrder: sortField === "lastSyncedAt" ? sortOrder : null,
        render: (value) => formatDateTime(value),
      },
      {
        title: "同步消息",
        dataIndex: "latestSyncMessage",
        width: 280,
        render: (value?: string | null) =>
          value ? (
            <Tooltip title={value}>
              <span className="block max-w-[260px] truncate text-slate-700">{value}</span>
            </Tooltip>
          ) : (
            "-"
          ),
      },
    ];
  }

  const stayDaysColumn = {
    title: "滞留天数",
    dataIndex: "stayDays",
    width: 100,
    sorter: true,
    sortOrder: sortField === "stayDays" ? sortOrder : null,
    render: (value: number) => `${value || 0} 天`,
  };

  const preselectedExamTimeColumn = {
    title: "预选时间",
    dataIndex: "preselectedExamTime",
    width: 170,
    sorter: true,
    sortOrder: sortField === "preselectedExamTime" ? sortOrder : null,
    render: (value: string | null | undefined) => examTimeText(value),
  };

  const admissionExamTimeColumn = {
    title: "准考证时间",
    dataIndex: "admissionExamTime",
    width: 190,
    sorter: true,
    sortOrder: sortField === "admissionExamTime" ? sortOrder : null,
    render: (value: string | null | undefined, record: LifecycleStudent) => (
      <Space size={4} wrap>
        <span>{examTimeText(value)}</span>
        {value ? <Tag color="green">最终</Tag> : null}
        {record.timeMismatch ? (
          <Tooltip title={`预选时间：${examTimeText(record.preselectedExamTime)}；准考证时间：${examTimeText(record.admissionExamTime)}。最终以准考证时间为准。`}>
            <Tag color="warning">时间变更</Tag>
          </Tooltip>
        ) : null}
      </Space>
    ),
  };

  const columns: TableColumnsType<LifecycleStudent> = useMemo(() => {
    if (isMaterialNode(activeNode)) {
      return [
        ...studentColumns(),
        { title: "资料状态", dataIndex: "materialStatusName", width: 140, render: (value) => <StatusTag variant="warning" label={value} /> },
        { title: "驳回原因", dataIndex: "materialIssueReason", width: 260, render: (value) => value || "-" },
        stayDaysColumn,
        { title: "下一步操作", dataIndex: "nextAction", width: 220, render: (value) => value || "-" },
        {
          title: "教务老师",
          dataIndex: "teacherName",
          width: 140,
          render: (value, record) => <UserProfilePopover userId={record.teacherId} name={value || "未分配"} />,
        },
        ...syncColumns(),
        {
          title: "操作",
          key: "actions",
          width: 150,
          fixed: "right",
          render: (_, record) => {
            const auditSyncKey = getSyncLoadingKey(record, "AUDIT_STATUS_SYNC");
            const moreItems: MenuProps["items"] = [{ key: "exam-info", label: "考试信息" }];
            if (SHOW_STATION_SYNC_FEATURES && isFireOperator) {
              moreItems.push({ key: "sync-history", label: "同步记录" });
            }
            if (record.materialStatus !== "SUBMITTED" && canAdvanceLifecycle(record)) {
              moreItems.push({ key: "submit-review", label: "提交审核" });
            }
            if (isFireOperator && record.materialStatus === "SUBMITTED" && canSyncStation(record)) {
              moreItems.push({ key: "audit-sync", label: "同步审核信息", disabled: syncLoadingKey === auditSyncKey });
            }
            const onMoreClick: MenuProps["onClick"] = ({ key }) => {
              if (key === "exam-info") openExamDrawer(record);
              if (key === "sync-history") openSyncHistory(record);
              if (key === "submit-review") handleSubmitReview(record);
              if (key === "audit-sync") void handleSync(record, "AUDIT_STATUS_SYNC");
            };
            return (
              <div className="prototype-table-actions pr-2">
                {canUpdateMaterial(record) ? (
                  <Button size="small" color="primary" variant="filled" onClick={() => openMaterialDrawer(record, "fill")}>填写</Button>
                ) : null}
                {canRegisterPreRegistration(record) ? (
                  <Button size="small" color="default" variant="filled" onClick={() => openPreRegistrationModal(record)}>
                    登记预报名编号
                  </Button>
                ) : null}
                {moreActionDropdown(moreItems, onMoreClick, syncLoadingKey === auditSyncKey)}
              </div>
            );
          },
        },
      ];
    }

    if (activeNode === "PRE_REGISTRATION") {
      return [
        ...studentColumns(),
        { title: "预报名编号", dataIndex: "preRegistrationNo", width: 160, render: (value) => value || "-" },
        stayDaysColumn,
        { title: "下一步操作", dataIndex: "nextAction", width: 180, render: (value) => value || "-" },
        ...syncColumns(),
        {
          title: "操作",
          key: "actions",
          width: 150,
          fixed: "right",
          render: (_, record) => {
            const examTimeSyncKey = getSyncLoadingKey(record, "EXAM_TIME_SYNC");
            const moreItems: MenuProps["items"] = SHOW_STATION_SYNC_FEATURES ? [{ key: "sync-history", label: "同步记录" }] : [];
            if (canSyncStation(record)) {
              moreItems.push({ key: "exam-time-sync", label: "同步考试时间", disabled: syncLoadingKey === examTimeSyncKey });
            }
            const onMoreClick: MenuProps["onClick"] = ({ key }) => {
              if (key === "sync-history") openSyncHistory(record);
              if (key === "exam-time-sync") void handleSync(record, "EXAM_TIME_SYNC");
            };
            return (
              <div className="prototype-table-actions pr-2">
                <Button size="small" color="default" variant="filled" onClick={() => openExamDrawer(record)}>考试信息</Button>
                {moreActionDropdown(moreItems, onMoreClick, syncLoadingKey === examTimeSyncKey)}
              </div>
            );
          },
        },
      ];
    }

    if (isExamTimeNode(activeNode)) {
      return [
        ...studentColumns(),
        { title: "考试批次", dataIndex: "roundNo", width: 90 },
        {
          title: "考试类型",
          dataIndex: "makeupTypeName",
          width: 100,
          render: (value, record) => (
            <StatusTag
              variant={record.makeupType === "NORMAL" ? "info" : record.makeupType === "MAKEUP" ? "warning" : "success"}
              label={value || "-"}
            />
          ),
        },
        { title: "预报名号", dataIndex: "preRegistrationNo", width: 160, render: (value) => value || "-" },
        preselectedExamTimeColumn,
        admissionExamTimeColumn,
        {
          title: "鉴定费",
          dataIndex: "appraisalFeeStatusName",
          width: 180,
          render: (_, record) => appraisalFeeStatusTag(record),
        },
        {
          title: "考试时间状态",
          dataIndex: "examTimeStageName",
          width: 160,
          render: (value, record) =>
            record.examTimeStage === "TO_CONFIRM" && record.timeMismatch ? (
              <Tooltip title={`预选时间：${examTimeText(record.preselectedExamTime)}；准考证时间：${examTimeText(record.admissionExamTime)}`}>
                <StatusTag variant="warning" label={value || "-"} />
              </Tooltip>
            ) : (
              <StatusTag variant="info" label={value || "-"} />
            ),
        },
        stayDaysColumn,
        { title: "下一步操作", dataIndex: "nextAction", width: 180, render: (value) => value || "-" },
        ...syncColumns(),
        {
          title: "操作",
          key: "actions",
          width: 150,
          fixed: "right",
          render: (_, record) => {
            const admissionSyncKey = getSyncLoadingKey(record, "ADMISSION_TICKET_SYNC");
            const scoreSyncKey = getSyncLoadingKey(record, "SCORE_SYNC");
            const advancePaymentKey = record.orderId || record.id;
            const canUpdateExamTimeForRow = canUpdateExamTime(record);
            const primaryLabel = canUpdateExamTimeForRow ? "维护时间" : "考试信息";
            const moreItems: MenuProps["items"] = [];
            if (isFireOperator && record.appraisalFeeCanApply && canApplyAppraisalFee(record)) {
              moreItems.push({ key: "appraisal-apply", label: "申请支出" });
            }
            if (isFireOperator && canCreateAdvancePayment(record)) {
              moreItems.push({ key: "advance-payment", label: "代缴鉴定费", disabled: advancePaymentLoadingId === advancePaymentKey });
            }
            if (canUpdateExamTimeForRow) {
              moreItems.push({ key: "exam-info", label: "考试信息" });
            }
            if (SHOW_STATION_SYNC_FEATURES && isFireOperator) {
              moreItems.push({ key: "sync-history", label: "同步记录" });
              if (canSyncStation(record)) {
                moreItems.push(
                  { key: "admission-ticket-sync", label: "同步准考证", disabled: syncLoadingKey === admissionSyncKey },
                  { key: "score-sync", label: "同步成绩", disabled: syncLoadingKey === scoreSyncKey },
                );
              }
            }
            const onMoreClick: MenuProps["onClick"] = ({ key }) => {
              if (key === "appraisal-apply") void openAppraisalPreview([record.orderId || record.id]);
              if (key === "advance-payment") void handleAdvancePayment(record);
              if (key === "exam-info") openExamDrawer(record);
              if (key === "sync-history") openSyncHistory(record);
              if (key === "admission-ticket-sync") void handleSync(record, "ADMISSION_TICKET_SYNC");
              if (key === "score-sync") void handleSync(record, "SCORE_SYNC");
            };
            return (
              <div className="prototype-table-actions pr-2">
                <Button
                  size="small"
                  color={canUpdateExamTimeForRow ? "primary" : "default"}
                  variant="filled"
                  onClick={() => (canUpdateExamTimeForRow ? openExamArrangementModal(record) : openExamDrawer(record))}
                >
                  {primaryLabel}
                </Button>
                {moreActionDropdown(
                  moreItems,
                  onMoreClick,
                  syncLoadingKey === admissionSyncKey || syncLoadingKey === scoreSyncKey || advancePaymentLoadingId === advancePaymentKey,
                )}
              </div>
            );
          },
        },
      ];
    }

    if (isFailedNode(activeNode)) {
      return [
        ...studentColumns(),
        { title: "轮次", dataIndex: "roundNo", width: 90 },
        { title: "下一步", dataIndex: "examNextActionName", width: 160, render: (value) => value ? <StatusTag variant="info" label={isFireOperator ? value : "重新报名考试"} /> : "重新报名考试" },
        { title: "最新成绩", key: "scoreSummary", width: 260, render: (_, record) => formatScoreSummary(record) },
        stayDaysColumn,
        ...syncColumns(),
        {
          title: "操作",
          key: "actions",
          width: 150,
          fixed: "right",
          render: (_, record) => {
            const examTimeSyncKey = getSyncLoadingKey(record, "EXAM_TIME_SYNC");
            const moreItems: MenuProps["items"] = [{ key: "exam-info", label: "考试信息" }];
            if (SHOW_STATION_SYNC_FEATURES && isFireOperator) {
              moreItems.push({ key: "sync-history", label: "同步记录" });
              if (canSyncStation(record)) {
                moreItems.push({ key: "exam-time-sync", label: "同步补考时间", disabled: syncLoadingKey === examTimeSyncKey });
              }
            }
            const onMoreClick: MenuProps["onClick"] = ({ key }) => {
              if (key === "exam-info") openExamDrawer(record);
              if (key === "sync-history") openSyncHistory(record);
              if (key === "exam-time-sync") void handleSync(record, "EXAM_TIME_SYNC");
            };
            return (
              <div className="prototype-table-actions pr-2">
                {canAdvanceLifecycle(record) ? (
                  <Button size="small" color="primary" variant="filled" onClick={() => handleAdvance(record)}>{isFireOperator ? "安排补考" : "重新报名"}</Button>
                ) : null}
                {moreActionDropdown(moreItems, onMoreClick, syncLoadingKey === examTimeSyncKey)}
              </div>
            );
          },
        },
      ];
    }

    return [
      ...studentColumns(),
      { title: "考试状态", dataIndex: "examStatusName", width: 150, render: (_, record) => examStatusTag(record) },
      { title: "最新成绩", key: "scoreSummary", width: 260, render: (_, record) => formatScoreSummary(record) },
      { title: "领证状态", dataIndex: "certificateStatusName", width: 120, render: (value, record) => <StatusTag variant={record.certificateStatus === "CERTIFICATE_RECEIVED" ? "success" : "warning"} label={value || "未领证"} /> },
      stayDaysColumn,
      { title: "领取人", dataIndex: "certificateReceiverTypeName", width: 100, render: (value) => value || "-" },
      { title: "领证时间", dataIndex: "certificateReceivedAt", width: 120, render: (value) => (value ? formatDate(value) : "-") },
      { title: "证书编号", dataIndex: "certificateNumber", width: 160, render: (value) => value || "-" },
      { title: "教务老师", dataIndex: "teacherName", width: 140, render: (value, record) => <UserProfilePopover userId={record.teacherId} name={value || "未分配"} /> },
      ...syncColumns(),
      {
        title: "操作",
        key: "actions",
        width: 150,
        fixed: "right",
        render: (_, record) => {
          const moreItems: MenuProps["items"] = [{ key: "exam-info", label: "考试信息" }];
          if (SHOW_STATION_SYNC_FEATURES && isFireOperator) {
            moreItems.push({ key: "sync-history", label: "同步记录" });
          }
          const onMoreClick: MenuProps["onClick"] = ({ key }) => {
            if (key === "exam-info") openExamDrawer(record);
            if (key === "sync-history") openSyncHistory(record);
          };
          return (
            <div className="prototype-table-actions pr-2">
              {canReceiveCertificate(record) ? (
                <Button size="small" color="primary" variant="filled" onClick={() => openCertificateReceiveModal(record)}>领证</Button>
              ) : null}
              {moreActionDropdown(moreItems, onMoreClick)}
            </div>
          );
        },
      },
    ];
    }, [activeNode, syncLoadingKey, advancePaymentLoadingId, user, sortField, sortOrder]);

  return (
    <div>
      <div className="mb-4 rounded-[12px] border border-slate-200 bg-white p-4">
        <div className="mb-6 flex flex-wrap items-center gap-3">
          <span className="text-xs font-semibold text-slate-400">当前阶段</span>
          <span className="text-lg font-semibold text-slate-900">
            {activeNodeLabel}
          </span>
          <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-600">
            {overviewLoading ? "统计中" : `${activeNodeCount} 人`}
          </span>
        </div>
        <div className="flex flex-wrap gap-3 md:flex-nowrap">
          {overview.nodeCounts.map((item) => {
            const isCurrent = activeNode === item.node;
            return (
              <button
                key={item.node}
                type="button"
                className={`min-w-[calc(50%-6px)] flex-1 rounded-[12px] border px-4 py-3 text-left transition md:min-w-0 ${
                  isCurrent
                    ? "border-blue-200 bg-blue-50 shadow-[0_4px_12px_rgba(74,144,226,0.12)]"
                    : "border-slate-200 bg-white hover:border-blue-100 hover:bg-slate-50"
                }`}
                onClick={() => handleNodeClick(item.node)}
              >
                <div className="flex items-center justify-between gap-3">
                  <span
                    className={`inline-flex h-8 w-8 items-center justify-center rounded-full text-sm font-semibold ${
                      isCurrent ? "bg-blue-600 text-white" : "bg-slate-100 text-slate-500"
                    }`}
                  >
                    {nodeOptions.findIndex((node) => node.value === item.node) + 1}
                  </span>
                  <span
                    className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-semibold ${
                      isCurrent ? "bg-blue-100 text-blue-700" : "bg-slate-100 text-slate-500"
                    }`}
                  >
                    {item.count}
                  </span>
                </div>
                <div className="mt-4 truncate text-sm font-semibold text-slate-900 md:text-[13px]">
                  {item.nodeName}
                </div>
                <div className="mt-2 text-xs leading-5 text-slate-500">
                  {NODE_DESCRIPTIONS[item.node]}
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {summaryTabs.length > 1 ? (
        <div className="crm-project-stage-tabs">
          {summaryTabs.map((item) => (
            <button
              key={item.key}
              type="button"
              className={`crm-project-stage-tab ${item.active ? "active" : ""}`}
              onClick={item.onClick}
            >
              <span className={`h-2 w-2 rounded-full ${item.dotClassName}`} />
              <span>{item.label}</span>
              <span className="crm-project-stage-count">{item.count}</span>
            </button>
          ))}
        </div>
      ) : null}

      <Card className="mb-4">
        <Form form={form} layout="vertical" onKeyDown={submitOnEnter(() => loadData(1, pageSize, activeNode, currentScopedFilters()))}>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-[minmax(260px,1fr)_minmax(180px,240px)_minmax(180px,240px)_auto] md:items-end">
            <Form.Item name="keyword" label="学员姓名/电话/身份证" className="mb-0"><Input allowClear placeholder="输入关键字" /></Form.Item>
            <Form.Item name="teacherId" label="教务老师" className="mb-0">
              <AcademicTeacherSelect
                allowClear
                includeInactive
                placeholder="全部教务老师"
                onChange={(value) => setTeacherId(typeof value === "number" ? value : undefined)}
              />
            </Form.Item>
            {isMaterialNode(activeNode) ? (
              <Form.Item name="materialStatus" label="资料状态" className="mb-0">
                <Select
                  allowClear
                  showSearch
                  options={MATERIAL_OPTIONS}
                  placeholder="全部状态"
                  onChange={(value) => setActiveMaterialStatus(value)}
                />
              </Form.Item>
            ) : null}
            <Space className="md:pb-0">
              <Button type="primary" icon={<SearchOutlined />} onClick={() => loadData(1, pageSize, activeNode, currentScopedFilters())}>查询</Button>
              <Button
                icon={<ReloadOutlined />}
                onClick={() => {
                  setTeacherId(undefined);
                  form.resetFields();
                  setActiveMaterialStatus(undefined);
                  setActiveExamTimeStage(undefined);
                  setActiveAppraisalFeeStatus(undefined);
                  setActiveExamNextAction(undefined);
                  setActiveCertificateStatus(undefined);
                  loadData(1, pageSize, activeNode, {});
                }}
              >
                重置
              </Button>
              <Button icon={<SyncOutlined />} onClick={() => { loadData(page, pageSize, activeNode, currentScopedFilters()); loadOverview(); }}>刷新</Button>
            </Space>
          </div>
        </Form>
      </Card>

      <Card title={activeNodeLabel}>
        {isFireOperator && isExamTimeNode(activeNode) ? (
          <div className="mb-3 flex flex-wrap items-end justify-end gap-3">
            <PermissionControl permission="education:lifecycle:fire-operator:appraisal-fee:apply">
              <Button
                disabled={selectedAppraisalOrderIds.length === 0}
                onClick={() => void openAppraisalPreview(selectedAppraisalOrderIds)}
              >
                批量申请支出
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:lifecycle:fire-operator:appraisal-fee:apply">
              <Button type="primary" onClick={() => setExamImportOpen(true)}>导入鉴定站名单</Button>
            </PermissionControl>
          </div>
        ) : null}
        {!isFireOperator && workTypeId ? (
          <div className="mb-3 flex flex-wrap items-end justify-end gap-3">
            <PermissionControl permission="education:lifecycle:score:import">
              <Button type="primary" icon={<UploadCloud size={16} />} onClick={() => setScoreImportOpen(true)}>
                导入成绩
              </Button>
            </PermissionControl>
          </div>
        ) : null}
        <DataTable<LifecycleStudent>
          rowKey="id"
          loading={loading}
          columns={columns}
          dataSource={data.items}
          onChange={handleTableChange}
          rowSelection={isFireOperator && isExamTimeNode(activeNode) ? {
            selectedRowKeys: selectedAppraisalOrderIds,
            preserveSelectedRowKeys: false,
            getCheckboxProps: (record) => ({
              disabled: !record.appraisalFeeCanApply || !canApplyAppraisalFee(record),
              title:
                record.appraisalFeeCanApply && canApplyAppraisalFee(record)
                  ? "选择申请鉴定费支出"
                  : record.appraisalFeeApplyReason || "不在鉴定费申请权限范围内",
            }),
            onChange: (_keys: Key[], rows: LifecycleStudent[]) => setSelectedAppraisalOrderIds(rows.map((row) => row.orderId || row.id)),
          } : undefined}
          pagination={{
            current: page,
            pageSize,
            total: data.total,
            showSizeChanger: true,
            showTotal: (total) => `共 ${total} 条`,
            onChange: (nextPage, nextPageSize) => loadData(nextPage, nextPageSize, activeNode, currentScopedFilters()),
          }}
        />
      </Card>

      <StudentMaterialModal
        open={materialDrawerOpen}
        mode={materialDrawerMode}
        record={materialDrawerRecord}
        flowType={flowType}
        canSave={materialDrawerRecord ? canUpdateMaterial(materialDrawerRecord) : false}
        onClose={() => setMaterialDrawerOpen(false)}
      />
      <ExamScoreDetailDrawer
        open={examDrawerOpen}
        orderId={examDrawerOrderId}
        flowType={flowType}
        onClose={() => setExamDrawerOpen(false)}
        onSaved={() => {
          loadData(page, pageSize, activeNode, currentScopedFilters());
          loadOverview();
        }}
      />
      {SHOW_STATION_SYNC_FEATURES ? (
        <SyncTaskHistoryDrawer
          open={syncHistoryOpen}
          record={syncHistoryRecord}
          onClose={() => setSyncHistoryOpen(false)}
        />
      ) : null}
      <Modal
        title="维护考试时间"
        open={examArrangementOpen}
        okText="保存"
        cancelText="取消"
        confirmLoading={examArrangementSaving}
        onOk={submitExamArrangement}
        onCancel={() => setExamArrangementOpen(false)}
        destroyOnClose
      >
        <div className="mb-4 rounded border border-blue-100 bg-blue-50 px-3 py-2 text-sm text-blue-700">
          准考证时间为最终考试时间；未取得准考证时间时，系统使用预选时间作为临时展示。
        </div>
        <Form form={examArrangementForm} layout="vertical">
          <Form.Item name="preselectedExamTime" label="预选时间">
            <DatePicker showTime className="w-full" placeholder="选择预选时间" />
          </Form.Item>
          <Form.Item name="admissionExamTime" label="准考证时间">
            <DatePicker showTime className="w-full" placeholder="选择准考证时间" />
          </Form.Item>
          <Form.Item name="admissionTicketNo" label="准考证号" rules={[{ max: 100, message: "准考证号不能超过 100 个字符" }]}>
            <Input placeholder="请输入准考证号" />
          </Form.Item>
          <Form.Item name="examSite" label="考试站点" rules={[{ max: 255, message: "考试站点不能超过 255 个字符" }]}>
            <Select
              allowClear
              showSearch
              loading={examSiteLoading}
              optionFilterProp="label"
              options={examSiteOptions}
              placeholder="请选择考试站点"
              notFoundContent={examSiteLoading ? "正在加载考试站点" : "暂无可选考试站点"}
            />
          </Form.Item>
          <Form.Item name="examAddress" label="考试地址" rules={[{ max: 500, message: "考试地址不能超过 500 个字符" }]}>
            <Input.TextArea rows={2} placeholder="请输入考试地址" />
          </Form.Item>
          <Form.Item name="paymentMethod" label="缴费方式" rules={[{ max: 32, message: "缴费方式不能超过 32 个字符" }]}>
            <Input placeholder="请输入缴费方式" />
          </Form.Item>
          <Form.Item name="remark" label="备注" rules={[{ max: 500, message: "备注不能超过 500 个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>
      <ExcelImportModal
        open={examImportOpen}
        title="导入鉴定站名单"
        description="请上传鉴定站返回的入围名单 Excel，系统会按身份证号、职业方向、鉴定级别自动匹配学员并标记为已入围待选择考试时间。"
        sampleColumns={["身份证号", "职业方向", "鉴定级别"]}
        onClose={() => setExamImportOpen(false)}
        onImport={handleImportExamTimeShortlist}
      />
      {workTypeId ? (
        <ScoreImportModal
          open={scoreImportOpen}
          workTypeId={workTypeId}
          workTypeName={workTypeName}
          onClose={() => setScoreImportOpen(false)}
          onImported={handleScoreImported}
        />
      ) : null}
      <Modal
        title="登记预报名编号"
        open={preRegistrationOpen}
        okText="保存"
        cancelText="取消"
        confirmLoading={preRegistrationSaving}
        onOk={submitPreRegistration}
        onCancel={() => setPreRegistrationOpen(false)}
        destroyOnClose
      >
        <div className="mb-4 rounded border border-amber-100 bg-amber-50 px-3 py-2 text-sm text-amber-700">
          仅需填写预报名编号，批次信息由系统自动计算。
        </div>
        <Form form={preRegistrationForm} layout="vertical" preserve={false}>
          <Form.Item
            name="preRegistrationNo"
            label="预报名编号"
            rules={[{ required: true, message: "请输入预报名编号" }, { max: 100, message: "预报名编号不能超过 100 个字符" }]}
          >
            <Input allowClear placeholder="请输入预报名编号" />
          </Form.Item>
          <Form.Item name="remark" label="备注" rules={[{ max: 500, message: "备注不能超过 500 个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>
      <Modal
        title="鉴定站名单导入结果"
        open={examImportResultOpen}
        width={980}
        okText="继续申请鉴定费"
        cancelText="关闭"
        okButtonProps={{ disabled: !examImportResult?.matchedOrderIds.length }}
        onOk={continueExamImportAppraisalPreview}
        onCancel={closeExamImportResult}
        destroyOnClose
      >
        <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="rounded-md bg-slate-50 px-3 py-2">
            <div className="text-xs text-slate-600">导入总数</div>
            <div className="mt-1 text-lg font-semibold text-slate-900">{examImportResult?.resultRows.length ?? 0}</div>
          </div>
          <div className="rounded-md bg-emerald-50 px-3 py-2">
            <div className="text-xs text-emerald-700">成功数量</div>
            <div className="mt-1 text-lg font-semibold text-emerald-900">{examImportResult?.matchedCount ?? 0}</div>
          </div>
          <div className="rounded-md bg-rose-50 px-3 py-2">
            <div className="text-xs text-rose-700">失败数量</div>
            <div className="mt-1 text-lg font-semibold text-rose-900">{examImportResult?.unmatchedCount ?? 0}</div>
          </div>
        </div>
        <DataTable<FireOperatorExamTimeImportResultRow>
          size="small"
          rowKey={(record) => `${record.rowNo}-${record.idCardNo ?? ""}-${record.workDirection ?? ""}-${record.workLevel ?? ""}`}
          pagination={{ defaultPageSize: 10, showSizeChanger: false }}
          scroll={{ x: 880, y: 420 }}
          columns={[
            { title: "行号", dataIndex: "rowNo", width: 80 },
            { title: "身份证号", dataIndex: "idCardNo", width: 190, render: (value?: string) => value || "-" },
            { title: "职业方向", dataIndex: "workDirection", width: 180, render: (value?: string) => value || "-" },
            { title: "鉴定级别", dataIndex: "workLevel", width: 140, render: (value?: string) => value || "-" },
            {
              title: "导入状态",
              dataIndex: "status",
              width: 110,
              render: (value: FireOperatorExamTimeImportResultRow["status"]) => (
                <StatusTag variant={value === "SUCCESS" ? "success" : "danger"} label={value === "SUCCESS" ? "导入成功" : "导入失败"} />
              ),
            },
            { title: "结果说明", dataIndex: "reason", width: 300, render: (value?: string) => value || "-" },
          ]}
          dataSource={examImportResult?.resultRows ?? []}
        />
      </Modal>
      <Modal
        title="批量申请鉴定费支出"
        open={appraisalPreviewOpen}
        width={1040}
        okText="发起申请"
        cancelText="稍后处理"
        confirmLoading={appraisalSubmitting}
        okButtonProps={{ disabled: !visibleAppraisalEligibleItems.length }}
        onOk={submitAppraisalFeeApplication}
        onCancel={closeAppraisalPreview}
        destroyOnClose
      >
        <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-3">
          <div className="rounded-md bg-emerald-50 px-3 py-2">
            <div className="text-xs text-emerald-700">可申请人数</div>
            <div className="mt-1 text-lg font-semibold text-emerald-900">{visibleAppraisalEligibleItems.length}</div>
          </div>
          <div className="rounded-md bg-rose-50 px-3 py-2">
            <div className="text-xs text-rose-700">不可申请人数</div>
            <div className="mt-1 text-lg font-semibold text-rose-900">{visibleAppraisalIneligibleItems.length}</div>
          </div>
          <div className="rounded-md bg-slate-50 px-3 py-2">
            <div className="text-xs text-slate-600">申请金额</div>
            <div className="mt-1 text-lg font-semibold text-slate-900">¥{visibleAppraisalTotalAmount.toFixed(2)}</div>
          </div>
        </div>
        <div className="mb-4 grid grid-cols-1 gap-3">
          <Input value={appraisalApplyReason} maxLength={500} placeholder="申请原因，可选" onChange={(event) => setAppraisalApplyReason(event.target.value)} />
        </div>
        <Tabs
          type="editable-card"
          hideAdd
          activeKey={activeAppraisalSubjectKey}
          onChange={setActiveAppraisalSubjectKey}
          onEdit={handleAppraisalSubjectTabEdit}
          items={visibleAppraisalSubjectGroups.map(({ key, group }) => {
            const rows = group.eligibleItems;
            return {
              key,
              closable: visibleAppraisalSubjectGroups.length > 1,
              label: `${group.businessSubjectName}（${group.eligibleCount}人 / ¥${group.totalAmount.toFixed(2)}）`,
              children: (
                <div>
                  <div className="mb-3 grid grid-cols-1 gap-3 md:grid-cols-3">
                    <div className="rounded-md bg-slate-50 px-3 py-2">
                      <div className="text-xs text-slate-600">支出主体</div>
                      <div className="mt-1 font-semibold text-slate-900">{group.businessSubjectName}</div>
                    </div>
                    <div className="rounded-md bg-emerald-50 px-3 py-2">
                      <div className="text-xs text-emerald-700">主体申请金额</div>
                      <div className="mt-1 font-semibold text-emerald-900">¥{group.totalAmount.toFixed(2)}</div>
                    </div>
                    <div className="rounded-md bg-blue-50 px-3 py-2">
                      <div className="text-xs text-blue-700">主体订单数</div>
                      <div className="mt-1 font-semibold text-blue-900">{group.eligibleCount} 可申请 / {group.ineligibleCount} 不可申请</div>
                    </div>
                  </div>
                  {group.siteSummaries.length ? (
                    <div className="mb-3 flex flex-wrap gap-2">
                      {group.siteSummaries.map((site) => (
                        <Tag key={site.examSite} color="cyan">
                          {site.examSite}：¥{site.totalAmount.toFixed(2)} / {site.itemCount}人
                        </Tag>
                      ))}
                    </div>
                  ) : null}
                  <Table
                    size="small"
                    rowKey={(record) => `${record.orderId}-${record.orderFeeItemId ?? record.advancePaymentId ?? record.reason}`}
                    pagination={false}
                    scroll={{ x: 900, y: 360 }}
                    columns={[
                      { title: "订单号", dataIndex: "orderNo", width: 150 },
                      { title: "学员", dataIndex: "studentName", width: 120 },
                      { title: "身份证号", dataIndex: "idCardNo", width: 180, render: (value?: string) => value || "-" },
                      { title: "产品", dataIndex: "productName", width: 160 },
                      { title: "考试站点", dataIndex: "examSite", width: 160, render: (value?: string) => value || "-" },
                      { title: "金额", dataIndex: "feeAmount", width: 100, render: (value?: number) => `¥${(value ?? 0).toFixed(2)}` },
                      { title: "次数", dataIndex: "payoutRoundNo", width: 90, render: (value?: number) => (value ? `第${value}次` : "-") },
                    ]}
                    dataSource={rows}
                  />
                </div>
              ),
            };
          })}
        />
      </Modal>
      <AppraisalFeeAdvancePaymentModal
        open={Boolean(advancePayment)}
        item={advancePayment}
        onClose={() => setAdvancePayment(null)}
        onPaid={() => {
          setAdvancePayment(null);
          loadData(page, pageSize, activeNode, currentScopedFilters());
          loadOverview();
        }}
      />
      <Modal
        title={certificateReceiveMode === "view" ? "领证信息" : "登记领证信息"}
        open={certificateReceiveOpen}
        okText={certificateReceiveMode === "view" ? undefined : "保存"}
        cancelText="取消"
        onOk={certificateReceiveMode === "view" ? undefined : submitCertificateReceive}
        onCancel={() => setCertificateReceiveOpen(false)}
        footer={
          certificateReceiveMode === "view"
            ? [
                <Button key="close" onClick={() => setCertificateReceiveOpen(false)}>
                  关闭
                </Button>,
              ]
            : undefined
        }
        destroyOnClose
      >
        {certificateReceiveMode === "view" ? (
          <Descriptions column={1} size="small" bordered>
            <Descriptions.Item label="学员">{certificateReceiveRecord?.studentName || "-"}</Descriptions.Item>
            <Descriptions.Item label="领取人">{certificateReceiveRecord?.certificateReceiverTypeName || "-"}</Descriptions.Item>
            <Descriptions.Item label="领证时间">{formatDate(certificateReceiveRecord?.certificateReceivedAt)}</Descriptions.Item>
            <Descriptions.Item label="证书编号">{certificateReceiveRecord?.certificateNumber || "-"}</Descriptions.Item>
            <Descriptions.Item label="委托文件">
              <FileAssetList files={normalizeLegacyFiles(certificateReceiveRecord?.certificateReceiveFile)} size="small" emptyText="暂无委托文件" />
            </Descriptions.Item>
          </Descriptions>
        ) : (
          <Form form={certificateReceiveForm} layout="vertical" preserve={false} initialValues={{ receiverType: "SELF" }}>
            <Form.Item
              name="receiverType"
              label="领取人"
              rules={[{ required: true, message: "请选择领取人" }]}
            >
              <Select
                options={[
                  { value: "SELF", label: "本人" },
                  { value: "DELEGATE", label: "委托" },
                ]}
              />
            </Form.Item>
            <Form.Item
              name="receivedAt"
              label="领证时间"
              rules={[{ required: true, message: "请选择领证时间" }]}
            >
              <DatePicker className="w-full" />
            </Form.Item>
            <Form.Item
              name="certificateNumber"
              label="证书编号"
              rules={[{ max: 100, message: "证书编号不能超过100个字符" }]}
            >
              <Input allowClear placeholder="选填" />
            </Form.Item>
            <Form.Item noStyle shouldUpdate={(prev, next) => prev.receiverType !== next.receiverType}>
              {({ getFieldValue }) =>
                getFieldValue("receiverType") === "DELEGATE" ? (
                  <Form.Item
                    name="receiveFile"
                    label="委托文件"
                    rules={[
                      {
                        validator: (_, value) =>
                          Array.isArray(value) && value.length > 0
                            ? Promise.resolve()
                            : Promise.reject(new Error("请上传委托文件")),
                      },
                    ]}
                  >
                    <FileUploader
                      bizType="education-certificate-receive"
                      maxCount={1}
                      accept="image/*"
                      buttonText="上传委托图片"
                    />
                  </Form.Item>
                ) : null
              }
            </Form.Item>
          </Form>
        )}
      </Modal>
    </div>
  );
}

export default FireOperatorLifecyclePanel;
