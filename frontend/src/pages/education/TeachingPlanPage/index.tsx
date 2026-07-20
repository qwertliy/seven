import { useEffect, useMemo, useState, type Key, type ReactNode } from "react";
import {
  Button,
  DatePicker,
  Descriptions,
  Dropdown,
  Empty,
  Form,
  Input,
  Modal,
  Popconfirm,
  Progress,
  QRCode,
  Segmented,
  Space,
  Tabs,
  Tag,
  message,
  type MenuProps,
  type TableColumnsType,
} from "antd";
import {
  BookOutlined,
  CheckCircleOutlined,
  EyeOutlined,
  PieChartOutlined,
  PrinterOutlined,
  QrcodeOutlined,
  ReloadOutlined,
  SearchOutlined,
  TeamOutlined,
  UploadOutlined,
  UserAddOutlined,
} from "@ant-design/icons";
import { Ellipsis } from "lucide-react";
import type { Dayjs } from "dayjs";
import dayjs from "dayjs";
import DataTable from "@/components/DataTable";
import FilePreviewModal from "@/components/FilePreviewModal";
import FileUploader from "@/components/FileUploader";
import MaskedCopyText from "@/components/MaskedCopyText";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import useAuth from "@/components/auth/useAuth";
import { hasAnyPermission } from "@/components/auth/permission";
import Select from "@/components/Select";
import AcademicTeacherSelect from "@/components/AcademicTeacherSelect";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import StudentImportPanel from "./components/StudentImportModal";
import {
  fetchEducationSiteOptions,
  fetchTeachingPlanDetail,
  fetchTeachingPlanEligibleStudents,
  fetchTeachingPlanOperationLogs,
  fetchTeachingPlanPrintPreview,
  fetchTeachingPlans,
  pullTeachingPlanStudents,
  removeTeachingPlanStudent,
  saveTeachingPlanPaperSheet,
  updateTeachingPlanStudentAttendance,
  type EducationSiteOption,
  type ScheduleCourseType,
  type ScheduleStatus,
  type TeachingPlanCategory,
  type TeachingPlanDetail,
  type TeachingPlanItem,
  type TeachingPlanStudent,
  type TeachingPlanStudentAttendanceStatus,
} from "@/api/booking";
import type { OperationLogItem } from "@/api/operationLogs";
import type { StudentListItem, StudentStatus } from "@/api/students";
import { sanitizeFileAssetForSubmit, sanitizeFileAssetsForSubmit, type FileAsset } from "@/api/storage";
import { formatDate, formatDateTime, formatDateTimeSecond, formatTime } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import { openTeachingPlanPrintWindow, renderTeachingPlanPrintWindow } from "./teachingPlanPrint";
import "@/styles/common.css";
import "./index.css";

type FilterValues = {
  keyword?: string;
  courseType?: ScheduleCourseType;
  teacherName?: string;
  siteId?: number;
  status?: ScheduleStatus;
  dateRange?: [Dayjs, Dayjs];
};

function cleanPaperSignSheetFiles(files?: FileAsset[] | null) {
  return sanitizeFileAssetsForSubmit(files || []);
}

type TeachingPlanTabKey = TeachingPlanCategory;
type DateQuickFilter = "all" | "day" | "week" | "month";

type StudentFilterValues = {
  keyword?: string;
  studentStatus?: StudentStatus;
  studentName?: string;
  productName?: string;
  productNameKeyword?: string;
  phone?: string;
  attendanceStatus?: "ALL" | "ATTENDED" | "NOT_ATTENDED";
  attendanceTime?: "ALL" | "MORNING" | "AFTERNOON";
  academicTeacherId?: number;
};

type AttendanceFormValues = {
  attendanceStatus: TeachingPlanStudentAttendanceStatus;
  morningSignTime?: Dayjs;
  afternoonSignTime?: Dayjs;
  remark?: string;
};

const COURSE_TYPE_LABELS: Record<ScheduleCourseType, string> = {
  OFFLINE: "线下实操",
  LIVE: "直播课",
  ONE_TO_ONE: "一对一辅导",
};

const SCHEDULE_STATUS_LABELS: Record<ScheduleStatus, string> = {
  PENDING: "待确认",
  CONFIRMED: "已确认",
  COMPLETED: "已完成",
  CANCELLED: "已取消",
};

const ATTENDANCE_STATUS_LABELS: Record<TeachingPlanStudentAttendanceStatus, string> = {
  PENDING: "待签到",
  ATTENDED: "已出勤",
  ABSENT: "缺勤",
  LEAVE: "请假",
};

const STUDENT_STATUS_LABELS: Record<StudentStatus, string> = {
  ACTIVE: "在学",
  PENDING: "待确认",
  COMPLETED: "已完成",
  REFUNDED: "已退费",
};

const COURSE_TYPE_OPTIONS = [
  { label: "线下实操", value: "OFFLINE" },
  { label: "直播课", value: "LIVE" },
  { label: "一对一辅导", value: "ONE_TO_ONE" },
];

const SCHEDULE_STATUS_OPTIONS = [
  { label: "待确认", value: "PENDING" },
  { label: "已确认", value: "CONFIRMED" },
  { label: "已完成", value: "COMPLETED" },
  { label: "已取消", value: "CANCELLED" },
];

const TEACHING_PLAN_TABS: Array<{ key: TeachingPlanTabKey; label: string }> = [
  { key: "UPCOMING", label: "待进行" },
  { key: "ARCHIVED", label: "已归档" },
];

const DATE_QUICK_FILTER_OPTIONS = [
  { label: "全部", value: "all" },
  { label: "日", value: "day" },
  { label: "周", value: "week" },
  { label: "月", value: "month" },
];

const ATTENDANCE_STATUS_OPTIONS = [
  { label: "待签到", value: "PENDING" },
  { label: "已出勤", value: "ATTENDED" },
  { label: "缺勤", value: "ABSENT" },
  { label: "请假", value: "LEAVE" },
];

const DETAIL_ATTENDANCE_STATUS_OPTIONS = [
  { label: "全部", value: "ALL" },
  { label: "已出勤", value: "ATTENDED" },
  { label: "未出勤", value: "NOT_ATTENDED" },
];

function hasAttendanceInPeriod(
  student: Pick<TeachingPlanStudent, "morningSignTime" | "afternoonSignTime">,
  attendanceTime?: StudentFilterValues["attendanceTime"],
) {
  if (attendanceTime === "MORNING") {
    return Boolean(student.morningSignTime);
  }
  if (attendanceTime === "AFTERNOON") {
    return Boolean(student.afternoonSignTime);
  }
  return Boolean(student.morningSignTime || student.afternoonSignTime);
}

function OperationLogList({ loading, records }: { loading: boolean; records: OperationLogItem[] }) {
  if (loading) {
    return <div className="py-8 text-center text-slate-500">操作日志加载中</div>;
  }
  if (!records.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无操作日志" />;
  }
  return (
    <div className="space-y-3">
      {records.map((record) => (
        <div key={record.id} className="rounded-[8px] border border-slate-100 bg-slate-50 px-3 py-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-medium text-slate-900">{record.content || "操作记录"}</div>
            <Tag color={record.success === false ? "red" : "green"}>{record.success === false ? "失败" : "成功"}</Tag>
          </div>
          <div className="mt-2 grid grid-cols-1 gap-2 text-xs text-slate-500 md:grid-cols-2">
            <span>操作人：{record.operatorName || "系统"}</span>
            <span>操作时间：{formatDateTimeSecond(record.createdAt, "")}</span>
            <span>对象：{record.targetDisplay || record.targetName || record.targetId || ""}</span>
            <span>请求：{record.requestMethod || ""} {record.requestPath || ""}</span>
          </div>
        </div>
      ))}
    </div>
  );
}

function scheduleStatusTag(value: ScheduleStatus) {
  const colorMap: Record<ScheduleStatus, string> = {
    PENDING: "orange",
    CONFIRMED: "blue",
    COMPLETED: "green",
    CANCELLED: "default",
  };
  return <Tag color={colorMap[value]}>{SCHEDULE_STATUS_LABELS[value]}</Tag>;
}

function attendanceStatusTag(value: TeachingPlanStudentAttendanceStatus) {
  const colorMap: Record<TeachingPlanStudentAttendanceStatus, string> = {
    PENDING: "default",
    ATTENDED: "green",
    ABSENT: "red",
    LEAVE: "blue",
  };
  return <Tag color={colorMap[value]}>{ATTENDANCE_STATUS_LABELS[value]}</Tag>;
}

function resolveCourseNameClassName(value?: string | null) {
  const courseName = value || "";
  if (courseName.includes("监控")) return "teaching-plan-course-name teaching-plan-course-name-monitor";
  if (courseName.includes("维保")) return "teaching-plan-course-name teaching-plan-course-name-maintenance";
  return "teaching-plan-course-name";
}

function formatTeacherNames(item?: Pick<TeachingPlanItem, "teacherName" | "teacherNames"> | null) {
  const names = item?.teacherNames?.filter(Boolean);
  if (names?.length) {
    return names.join("、");
  }
  return item?.teacherName || "-";
}

type TeachingPlanStatCardProps = {
  title: string;
  value: string | number;
  icon: ReactNode;
  tone: "blue" | "green" | "violet" | "amber";
  suffix?: string;
  helper: string;
};

function TeachingPlanStatCard({ title, value, icon, tone, suffix, helper }: TeachingPlanStatCardProps) {
  return (
    <div className="teaching-plan-stat-card">
      <div className={`teaching-plan-stat-icon teaching-plan-stat-icon-${tone}`}>{icon}</div>
      <div className="min-w-0">
        <div className="teaching-plan-stat-title">{title}</div>
        <div className="teaching-plan-stat-value">
          {value}
          {suffix ? <span className="teaching-plan-stat-suffix">{suffix}</span> : null}
        </div>
        <div className="teaching-plan-stat-helper">{helper}</div>
      </div>
    </div>
  );
}

/**
 * Render the teaching plan page for schedule-based student pull and attendance management.
 */
function TeachingPlanPage() {
  const { user } = useAuth();
  const [messageApi, contextHolder] = message.useMessage();
  const [filterForm] = Form.useForm<FilterValues>();
  const [studentFilterForm] = Form.useForm<StudentFilterValues>();
  const [attendanceForm] = Form.useForm<AttendanceFormValues>();
  const watchedStudentFilters = Form.useWatch([], studentFilterForm) as StudentFilterValues | undefined;
  const [items, setItems] = useState<TeachingPlanItem[]>([]);
  const [siteOptions, setSiteOptions] = useState<EducationSiteOption[]>([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [activeTab, setActiveTab] = useState<TeachingPlanTabKey>("UPCOMING");
  const [dateQuickFilter, setDateQuickFilter] = useState<DateQuickFilter | undefined>("all");
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [activePlan, setActivePlan] = useState<TeachingPlanDetail | null>(null);
  const [detailLoadingPlanId, setDetailLoadingPlanId] = useState<number | null>(null);
  const [removingStudentId, setRemovingStudentId] = useState<number | null>(null);
  const [studentModalOpen, setStudentModalOpen] = useState(false);
  const [studentItems, setStudentItems] = useState<StudentListItem[]>([]);
  const [studentLoading, setStudentLoading] = useState(false);
  const [studentPage, setStudentPage] = useState(1);
  const [studentPageSize, setStudentPageSize] = useState(10);
  const [studentTotal, setStudentTotal] = useState(0);
  const [selectedStudentIds, setSelectedStudentIds] = useState<Key[]>([]);
  const [pulling, setPulling] = useState(false);
  const [qrPlan, setQrPlan] = useState<TeachingPlanItem | TeachingPlanDetail | null>(null);
  const [paperSheetOpen, setPaperSheetOpen] = useState(false);
  const [paperFiles, setPaperFiles] = useState<FileAsset[]>([]);
  const [paperPreviewFiles, setPaperPreviewFiles] = useState<FileAsset[]>([]);
  const [paperPreviewInitialFile, setPaperPreviewInitialFile] = useState<FileAsset | null>(null);
  const [paperPreviewPlanId, setPaperPreviewPlanId] = useState<number | undefined>();
  const [paperSaving, setPaperSaving] = useState(false);
  const [paperUploading, setPaperUploading] = useState(false);
  const [attendanceOpen, setAttendanceOpen] = useState(false);
  const [editingStudent, setEditingStudent] = useState<TeachingPlanStudent | null>(null);
  const [attendanceSaving, setAttendanceSaving] = useState(false);
  const [printLoadingId, setPrintLoadingId] = useState<number | null>(null);
  const [operationLogOpen, setOperationLogOpen] = useState(false);
  const [operationLogLoading, setOperationLogLoading] = useState(false);
  const [operationLogs, setOperationLogs] = useState<OperationLogItem[]>([]);
  const [operationLogTotal, setOperationLogTotal] = useState(0);

  const siteSelectOptions = useMemo(
    () => siteOptions.map((item) => ({ label: item.siteName, value: item.id })),
    [siteOptions],
  );

  const pageStats = useMemo(() => {
    const pulledCount = items.reduce((sum, item) => sum + (item.pulledCount || 0), 0);
    const attendedCount = items.reduce((sum, item) => sum + (item.attendedCount || 0), 0);
    return {
      courseCount: total,
      pulledCount,
      attendedCount,
      attendanceRate: pulledCount ? Math.round((attendedCount * 1000) / pulledCount) / 10 : 0,
    };
  }, [items, total]);

  const detailProductOptions = useMemo(() => {
    const productNames = Array.from(
      new Set((activePlan?.students || []).map((item) => item.productName?.trim()).filter(Boolean) as string[]),
    );
    return productNames.map((productName) => ({ label: productName, value: productName }));
  }, [activePlan?.students]);

  function buildQuery(values: FilterValues, nextPage = 1, nextPageSize = pageSize, tabKey = activeTab) {
    return {
      keyword: values.keyword?.trim(),
      courseType: values.courseType,
      teacherName: values.teacherName?.trim(),
      siteId: values.siteId,
      status: values.status,
      startDate: values.dateRange?.[0]?.format("YYYY-MM-DD"),
      endDate: values.dateRange?.[1]?.format("YYYY-MM-DD"),
      planCategory: tabKey,
      page: nextPage,
      pageSize: nextPageSize,
    };
  }

  async function loadSiteOptions() {
    try {
      setSiteOptions(await fetchEducationSiteOptions());
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "站点选项加载失败");
    }
  }

  async function loadPlans(nextPage = page, nextPageSize = pageSize, tabKey = activeTab) {
    setLoading(true);
    try {
      const data = await fetchTeachingPlans(buildQuery(filterForm.getFieldsValue(), nextPage, nextPageSize, tabKey));
      setItems(data.items);
      setPage(data.page);
      setPageSize(data.pageSize);
      setTotal(data.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "教学计划加载失败");
    } finally {
      setLoading(false);
    }
  }

  async function loadPlanDetail(planId: number) {
    if (detailLoadingPlanId === planId && activePlan?.id === planId) {
      return activePlan;
    }
    setDetailLoadingPlanId(planId);
    setDetailLoading(true);
    try {
      const detail = await fetchTeachingPlanDetail(planId);
      setActivePlan(detail);
      return detail;
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "课程详情加载失败");
      return null;
    } finally {
      setDetailLoading(false);
      setDetailLoadingPlanId(null);
    }
  }

  async function loadStudents(nextPage = studentPage, nextPageSize = studentPageSize, planId = activePlan?.id) {
    if (!planId) {
      return;
    }
    setStudentLoading(true);
    try {
      const values = studentFilterForm.getFieldsValue();
      const data = await fetchTeachingPlanEligibleStudents(planId, {
        keyword: values.keyword?.trim(),
        studentStatus: values.studentStatus,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setStudentItems(data.items);
      setStudentPage(data.page);
      setStudentPageSize(data.pageSize);
      setStudentTotal(data.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "学员列表加载失败");
    } finally {
      setStudentLoading(false);
    }
  }

  function getQuickDateRange(value: DateQuickFilter): [Dayjs, Dayjs] {
    const today = dayjs();
    if (value === "day") {
      return [today.startOf("day"), today.endOf("day")];
    }
    if (value === "week") {
      return [today.startOf("week"), today.endOf("week")];
    }
    return [today.startOf("month"), today.endOf("month")];
  }

  function applyDateQuickFilter(value: string | number) {
    const nextFilter = value as DateQuickFilter;
    if (nextFilter === "all") {
      filterForm.setFieldsValue({ dateRange: undefined });
      setDateQuickFilter("all");
      void loadPlans(1, pageSize);
      return;
    }
    filterForm.setFieldsValue({ dateRange: getQuickDateRange(nextFilter) });
    setDateQuickFilter(nextFilter);
    void loadPlans(1, pageSize);
  }

  useEffect(() => {
    void loadSiteOptions();
    void loadPlans(1, pageSize);
  }, []);

  function search() {
    void loadPlans(1, pageSize);
  }

  function resetSearch() {
    filterForm.resetFields();
    setDateQuickFilter("all");
    void loadPlans(1, pageSize);
  }

  function switchTab(nextTab: string) {
    const tabKey = nextTab as TeachingPlanTabKey;
    setActiveTab(tabKey);
    void loadPlans(1, pageSize, tabKey);
  }

  async function openDetail(record: TeachingPlanItem) {
    studentFilterForm.resetFields();
    setDetailOpen(true);
    await loadPlanDetail(record.id);
  }

  async function openPullStudentModal(record: TeachingPlanItem | TeachingPlanDetail) {
    const detail = activePlan?.id === record.id ? activePlan : await loadPlanDetail(record.id);
    if (!detail) {
      return;
    }
    setActivePlan(detail);
    setSelectedStudentIds([]);
    studentFilterForm.resetFields();
    setStudentModalOpen(true);
    void loadStudents(1, 10, detail.id);
  }

  function handleStudentsImported(detail: TeachingPlanDetail) {
    setActivePlan(detail);
    void loadPlans(page, pageSize);
  }

  async function submitPullStudents() {
    if (!activePlan) {
      return;
    }
    const studentIds = selectedStudentIds.map(Number).filter(Boolean);
    if (studentIds.length === 0) {
      messageApi.warning("请选择需要拉取的学员");
      return;
    }
    setPulling(true);
    try {
      const detail = await pullTeachingPlanStudents(activePlan.id, studentIds);
      setActivePlan(detail);
      setStudentModalOpen(false);
      setSelectedStudentIds([]);
      messageApi.success("学员已拉取到教学计划");
      void loadPlans(page, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "拉取学员失败");
    } finally {
      setPulling(false);
    }
  }

  async function removeStudent(record: TeachingPlanStudent) {
    if (!activePlan) {
      return;
    }
    setRemovingStudentId(record.id);
    try {
      const detail = await removeTeachingPlanStudent(activePlan.id, record.id);
      setActivePlan(detail);
      messageApi.success("学员已移除，可重新拉取");
      void loadPlans(page, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "移除学员失败");
    } finally {
      setRemovingStudentId(null);
    }
  }

  function openPaperSheetModal(record: TeachingPlanItem | TeachingPlanDetail) {
    setActivePlan((current) => (current?.id === record.id ? current : ({ ...record, students: [] } as TeachingPlanDetail)));
    setPaperFiles(cleanPaperSignSheetFiles(record.paperSignSheetFiles));
    setPaperUploading(false);
    setPaperSheetOpen(true);
  }

  function openPaperSheetPreview(record: TeachingPlanItem | TeachingPlanDetail, initialFile?: FileAsset) {
    const files = cleanPaperSignSheetFiles(record.paperSignSheetFiles);
    if (!files.length) {
      return;
    }
    setPaperPreviewFiles(files);
    setPaperPreviewInitialFile(sanitizeFileAssetForSubmit(initialFile) || files[0]);
    setPaperPreviewPlanId(record.id);
  }

  async function submitPaperSheet() {
    if (!activePlan) {
      return;
    }
    if (paperUploading) {
      messageApi.warning("文件正在上传，请等待传输完成后再确认");
      return;
    }
    setPaperSaving(true);
    try {
      await saveTeachingPlanPaperSheet(activePlan.id, cleanPaperSignSheetFiles(paperFiles));
      messageApi.success("纸质签到表已保存");
      setPaperSheetOpen(false);
      const detail = detailOpen ? await loadPlanDetail(activePlan.id) : null;
      if (!detail) {
        void loadPlans(page, pageSize);
      }
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存纸质签到表失败");
    } finally {
      setPaperSaving(false);
    }
  }

  function closePaperSheetModal() {
    if (paperUploading) {
      messageApi.warning("文件正在上传，请等待传输完成后再关闭");
      return;
    }
    setPaperSheetOpen(false);
  }

  function openAttendanceModal(student: TeachingPlanStudent) {
    setEditingStudent(student);
    attendanceForm.setFieldsValue({
      attendanceStatus: student.attendanceStatus,
      morningSignTime: student.morningSignTime ? dayjs(student.morningSignTime) : undefined,
      afternoonSignTime: student.afternoonSignTime ? dayjs(student.afternoonSignTime) : undefined,
      remark: student.remark,
    });
    setAttendanceOpen(true);
  }

  function mergeSignTime(value?: Dayjs | null) {
    if (!value) {
      return null;
    }
    return value.millisecond(0).toISOString();
  }

  async function submitAttendance() {
    if (!activePlan || !editingStudent) {
      return;
    }
    setAttendanceSaving(true);
    try {
      const values = await attendanceForm.validateFields();
      await updateTeachingPlanStudentAttendance(activePlan.id, editingStudent.id, {
        attendanceStatus: values.attendanceStatus,
        morningSignTime: mergeSignTime(values.morningSignTime),
        afternoonSignTime: mergeSignTime(values.afternoonSignTime),
        remark: values.remark?.trim(),
      });
      messageApi.success("出勤信息已保存");
      setAttendanceOpen(false);
      await loadPlanDetail(activePlan.id);
      void loadPlans(page, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存出勤信息失败");
    } finally {
      setAttendanceSaving(false);
    }
  }

  async function openPrintPreview(record: TeachingPlanItem | TeachingPlanDetail) {
    let printWindow: Window;
    try {
      printWindow = openTeachingPlanPrintWindow();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "打开打印预览失败");
      return;
    }

    setPrintLoadingId(record.id);
    try {
      const detail = await fetchTeachingPlanPrintPreview(record.id);
      renderTeachingPlanPrintWindow(detail, printWindow);
    } catch (error) {
      if (!printWindow.closed) {
        printWindow.close();
      }
      messageApi.error(error instanceof Error ? error.message : "打开打印预览失败");
    } finally {
      setPrintLoadingId(null);
    }
  }

  async function openOperationLogs(record: TeachingPlanItem | TeachingPlanDetail) {
    setOperationLogOpen(true);
    setOperationLogLoading(true);
    try {
      const data = await fetchTeachingPlanOperationLogs(record.id, { page: 1, pageSize: 100 });
      setOperationLogs(data.items);
      setOperationLogTotal(data.total);
    } catch (error) {
      setOperationLogs([]);
      setOperationLogTotal(0);
      messageApi.error(error instanceof Error ? error.message : "操作日志加载失败");
    } finally {
      setOperationLogLoading(false);
    }
  }

  function getSignUrl(record: TeachingPlanItem | TeachingPlanDetail) {
    const value = record.signUrl;
    if (value && /^https?:\/\//.test(value) && !/^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?\//.test(value)) {
      return value;
    }
    return `${window.location.origin}/public/education/schedules/${record.id}/sign`;
  }

  const filteredDetailStudents = useMemo(() => {
    const students = activePlan?.students || [];
    const values = watchedStudentFilters || {};
    const studentName = values.studentName?.trim();
    const productName = values.productName?.trim();
    const productNameKeyword = values.productNameKeyword?.trim();
    const phone = values.phone?.trim();
    const attendanceStatus = values.attendanceStatus;
    const attendanceTime = values.attendanceTime;
    return students.filter((item) => {
      if (studentName && !item.studentName?.includes(studentName)) {
        return false;
      }
      if (productName && item.productName !== productName) {
        return false;
      }
      if (productNameKeyword && !item.productName?.includes(productNameKeyword)) {
        return false;
      }
      if (phone && !item.phone?.includes(phone)) {
        return false;
      }
      if (attendanceStatus && attendanceStatus !== "ALL") {
        const hasAttendance = hasAttendanceInPeriod(item, attendanceTime);
        if (attendanceStatus === "ATTENDED" ? !hasAttendance : hasAttendance) {
          return false;
        }
      }
      if (values.academicTeacherId && item.academicTeacherId !== values.academicTeacherId) {
        return false;
      }
      return true;
    });
  }, [activePlan?.students, watchedStudentFilters]);

  const detailAttendanceStats = useMemo(() => {
    return filteredDetailStudents.reduce(
      (stats, student) => {
        const hasMorningAttendance = Boolean(student.morningSignTime);
        const hasAfternoonAttendance = Boolean(student.afternoonSignTime);
        return {
          reservedCount: stats.reservedCount + 1,
          attendedCount: stats.attendedCount + (hasMorningAttendance || hasAfternoonAttendance ? 1 : 0),
          absentCount: stats.absentCount + (!hasMorningAttendance && !hasAfternoonAttendance ? 1 : 0),
          morningAttendedCount: stats.morningAttendedCount + (hasMorningAttendance ? 1 : 0),
          afternoonAttendedCount: stats.afternoonAttendedCount + (hasAfternoonAttendance ? 1 : 0),
        };
      },
      {
        reservedCount: 0,
        attendedCount: 0,
        absentCount: 0,
        morningAttendedCount: 0,
        afternoonAttendedCount: 0,
      },
    );
  }, [filteredDetailStudents]);

  const columns: TableColumnsType<TeachingPlanItem> = [
    {
      title: "课程名称",
      dataIndex: "courseName",
      width: 140,
      render: (value: string, record) => (
        <button
          type="button"
          className={`prototype-link block w-full truncate whitespace-nowrap border-0 bg-transparent p-0 text-left font-medium ${resolveCourseNameClassName(value)}`}
          title={value || ""}
          onClick={() => openDetail(record)}
        >
          {value}
        </button>
      ),
    },
    {
      title: "讲师",
      dataIndex: "teacherName",
      width: 120,
      render: (_, record) => {
        const teacherNames = formatTeacherNames(record);
        return <span className="block truncate whitespace-nowrap" title={teacherNames}>{teacherNames}</span>;
      },
    },
    { title: "站点", dataIndex: "siteName", width: 150, render: (value) => value || "-" },
    {
      title: "上课时间",
      key: "timeRange",
      width: 130,
      render: (_, record) => formatDate(record.startTime),
    },
    { title: "拉取人数", dataIndex: "pulledCount", width: 100, render: (value) => `${value || 0}人` },
    { title: "出勤人数", dataIndex: "attendedCount", width: 100, render: (value) => `${value || 0}人` },
    {
      title: "出勤率",
      dataIndex: "attendanceRate",
      width: 150,
      render: (value: number) => <Progress className="teaching-plan-rate-progress" percent={value || 0} size="small" />,
    },
    {
      title: "纸质签到表",
      dataIndex: "paperSignSheetFiles",
      width: 150,
      render: (value: FileAsset[] | undefined, record) =>
        value?.length ? (
          <Space size={4}>
            <Tag color="green">{value.length}份</Tag>
            <Button
              type="text"
              size="small"
              icon={<EyeOutlined />}
              title="查看纸质签到表"
              onClick={() => openPaperSheetPreview(record)}
            />
          </Space>
        ) : (
          <Tag>未上传</Tag>
        ),
    },
    { title: "状态", dataIndex: "status", width: 100, render: (value: ScheduleStatus) => scheduleStatusTag(value) },
    { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value) => formatDateTime(value) },
    {
      title: "操作",
      key: "actions",
      width: 130,
      render: (_, record) => {
        const moreItems: MenuProps["items"] = [
          ...(hasAnyPermission(user, ["education:teaching-plan:pull-students", "education:teaching-service-plan:pull-students"])
            ? [{ key: "pull-students", label: "拉取学员", icon: <UserAddOutlined /> }]
            : []),
          { key: "qrcode", label: "二维码", icon: <QrcodeOutlined /> },
          ...(hasAnyPermission(user, ["education:teaching-plan:upload-sheet", "education:teaching-service-plan:upload-sheet"])
            ? [{ key: "upload-sheet", label: "上传纸质签到表", icon: <UploadOutlined /> }]
            : []),
          ...(hasAnyPermission(user, ["education:teaching-plan:print", "education:teaching-service-plan:print"])
            ? [{ key: "print", label: "打印", icon: <PrinterOutlined />, disabled: printLoadingId === record.id }]
            : []),
          { key: "operation-logs", label: "操作日志" },
        ];
        const handleMoreAction: MenuProps["onClick"] = ({ key }) => {
          if (key === "pull-students") void openPullStudentModal(record);
          if (key === "qrcode") setQrPlan(record);
          if (key === "upload-sheet") openPaperSheetModal(record);
          if (key === "print") void openPrintPreview(record);
          if (key === "operation-logs") openOperationLogs(record);
        };
        return (
          <div className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" icon={<EyeOutlined />} onClick={() => openDetail(record)}>
              详情
            </Button>
            <Dropdown menu={{ items: moreItems, onClick: handleMoreAction }} trigger={["hover"]}>
              <Button aria-label="更多操作" title="更多操作" size="small" color="default" variant="filled" icon={<Ellipsis size={15} />} />
            </Dropdown>
          </div>
        );
      },
    },
  ];

  const detailStudentColumns: TableColumnsType<TeachingPlanStudent> = [
    {
      title: "序号",
      key: "index",
      width: 80,
      render: (_, __, index) => index + 1,
    },
    {
      title: "学员",
      dataIndex: "studentName",
      width: 140,
      render: (_, record) => (
        <StudentProfilePopover
          studentId={record.studentId}
          name={record.studentName}
          phone={record.phone}
          idCardNo={record.idCardNo}
          trigger={(openDetail) => (
            <button type="button" className="prototype-link border-0 bg-transparent p-0 text-left font-medium" onClick={openDetail}>
              {record.studentName || "-"}
            </button>
          )}
        />
      ),
    },
    {
      title: "电话号码",
      dataIndex: "phone",
      width: 140,
      render: (value) => (
        <MaskedCopyText
          value={value}
          masked
          maskType="phone"
          tooltipTitle="点击复制手机号"
          copySuccessMessage="手机号已复制"
          copyErrorMessage="复制手机号失败"
        />
      ),
    },
    {
      title: "身份证号",
      dataIndex: "idCardNo",
      width: 190,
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
    { title: "报名产品", dataIndex: "productName", width: 180, render: (value) => value || "-" },
    { title: "分班班级", dataIndex: "className", width: 160, render: (value) => value || "-" },
    {
      title: "班主任",
      dataIndex: "academicTeacherName",
      width: 140,
      render: (_, record) => (
        record.academicTeacherId || record.academicTeacherName
          ? <UserProfilePopover userId={record.academicTeacherId} name={record.academicTeacherName} />
          : "-"
      ),
    },
    { title: "上午签到", dataIndex: "morningSignTime", width: 190, render: (value) => formatDateTimeSecond(value) },
    { title: "下午签到", dataIndex: "afternoonSignTime", width: 190, render: (value) => formatDateTimeSecond(value) },
    { title: "出勤状态", dataIndex: "attendanceStatus", width: 110, render: (value: TeachingPlanStudentAttendanceStatus) => attendanceStatusTag(value) },
    { title: "备注", dataIndex: "remark", width: 160, render: (value) => value || "-" },
    {
      title: "操作",
      key: "actions",
      width: 110,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl anyOf={["education:teaching-plan:attendance", "education:teaching-service-plan:attendance"]}>
            <Button size="small" color="default" variant="filled" onClick={() => openAttendanceModal(record)}>
              登记
            </Button>
          </PermissionControl>
          <PermissionControl anyOf={["education:teaching-plan:delete-student", "education:teaching-service-plan:delete-student"]}>
            <Popconfirm title="确认移除该学员？" okText="移除" cancelText="取消" onConfirm={() => removeStudent(record)}>
              <Button size="small" color="danger" variant="filled" loading={removingStudentId === record.id}>
                删除
              </Button>
            </Popconfirm>
          </PermissionControl>
        </div>
      ),
    },
  ];

  const pulledStudentIds = useMemo(() => new Set((activePlan?.students || []).map((item) => item.studentId)), [activePlan]);

  const studentColumns: TableColumnsType<StudentListItem> = [
    {
      title: "学员",
      dataIndex: "studentName",
      width: 180,
      render: (_, record) => (
        <StudentProfilePopover studentId={record.id} name={record.studentName} phone={record.phone} idCardNo={record.idCardNo} maskPhone />
      ),
    },
    {
      title: "身份证号",
      dataIndex: "idCardNo",
      width: 190,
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
    { title: "证书", dataIndex: "latestCertificateName", width: 160, render: (value) => value || "-" },
    { title: "产品", dataIndex: "latestProductName", width: 180, render: (value) => value || "-" },
    {
      title: "班主任",
      dataIndex: "academicTeacherName",
      width: 140,
      render: (_, record) => (
        record.academicTeacherId || record.academicTeacherName
          ? <UserProfilePopover userId={record.academicTeacherId} name={record.academicTeacherName} />
          : "-"
      ),
    },
    { title: "分配班级", dataIndex: "className", width: 160, render: (value) => value || "-" },
    { title: "状态", dataIndex: "studentStatus", width: 100, render: (value: StudentStatus) => STUDENT_STATUS_LABELS[value] || value },
  ];

  return (
    <div className="prototype-page-shell teaching-plan-page">
      {contextHolder}
      <PageHeader
        title="教学计划"
        actions={
          <Space wrap>
            <Button icon={<ReloadOutlined />} onClick={() => loadPlans(page, pageSize)}>
              刷新
            </Button>
          </Space>
        }
      />

      <div className="teaching-plan-stat-grid">
        <TeachingPlanStatCard title="课程计划" value={pageStats.courseCount} icon={<BookOutlined />} tone="blue" helper="当前结果" />
        <TeachingPlanStatCard title="本页拉取人数" value={pageStats.pulledCount} icon={<TeamOutlined />} tone="green" helper="本页统计" />
        <TeachingPlanStatCard title="本页出勤人数" value={pageStats.attendedCount} icon={<CheckCircleOutlined />} tone="violet" helper="本页统计" />
        <TeachingPlanStatCard title="本页出勤率" value={pageStats.attendanceRate.toFixed(1)} suffix="%" icon={<PieChartOutlined />} tone="amber" helper="本页统计" />
      </div>

      <Form form={filterForm} className="prototype-filter-card teaching-plan-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3 xl:grid-cols-6">
          <Form.Item name="keyword" label="关键词" className="mb-0">
            <Input allowClear placeholder="课程 / 讲师 / 站点" />
          </Form.Item>
          <Form.Item name="courseType" label="课程类型" className="mb-0">
            <Select allowClear options={COURSE_TYPE_OPTIONS} placeholder="全部类型" />
          </Form.Item>
          <Form.Item name="teacherName" label="讲师" className="mb-0">
            <Input allowClear placeholder="讲师姓名" />
          </Form.Item>
          <Form.Item name="siteId" label="站点" className="mb-0">
            <Select allowClear options={siteSelectOptions} placeholder="全部站点" />
          </Form.Item>
          <Form.Item name="status" label="状态" className="mb-0">
            <Select allowClear options={SCHEDULE_STATUS_OPTIONS} placeholder="全部状态" />
          </Form.Item>
          <Form.Item name="dateRange" label="上课日期" className="mb-0">
            <DatePicker.RangePicker className="w-full" onChange={() => setDateQuickFilter(undefined)} />
          </Form.Item>
        </div>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <Segmented value={dateQuickFilter} options={DATE_QUICK_FILTER_OPTIONS} onChange={applyDateQuickFilter} />
          <div className="ml-auto flex flex-wrap items-center gap-3">
            <Button type="primary" icon={<SearchOutlined />} onClick={search}>
              查询
            </Button>
            <Button icon={<ReloadOutlined />} onClick={resetSearch}>
              重置
            </Button>
          </div>
        </div>
      </Form>

      <div className="prototype-table-card teaching-plan-table-card">
        <Tabs
          activeKey={activeTab}
          items={TEACHING_PLAN_TABS.map((item) => ({
            key: item.key,
            label: item.label,
          }))}
          onChange={switchTab}
        />
        <DataTable<TeachingPlanItem>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          onChange={(pagination) => {
            void loadPlans(pagination.current || 1, pagination.pageSize || 10);
          }}
        />
      </div>

      <Modal
        title="课程详情"
        className="teaching-plan-detail-modal"
        width="min(1534px, calc(100vw - 32px))"
        open={detailOpen}
        footer={null}
        destroyOnHidden
        onCancel={() => {
          setDetailOpen(false);
          setActivePlan(null);
        }}
      >
        <div className="teaching-plan-detail-modal-actions">
          {activePlan ? (
            <Space wrap>
              <PermissionControl anyOf={["education:teaching-plan:pull-students", "education:teaching-service-plan:pull-students"]}>
                <Button icon={<UserAddOutlined />} onClick={() => openPullStudentModal(activePlan)}>
                  拉取学员
                </Button>
              </PermissionControl>
              <Button icon={<QrcodeOutlined />} onClick={() => setQrPlan(activePlan)}>
                签到二维码
              </Button>
              <Button onClick={() => openOperationLogs(activePlan)}>
                操作日志
              </Button>
              <PermissionControl anyOf={["education:teaching-plan:upload-sheet", "education:teaching-service-plan:upload-sheet"]}>
                <Button icon={<UploadOutlined />} onClick={() => openPaperSheetModal(activePlan)}>
                  上传纸质签到表
                </Button>
              </PermissionControl>
              <PermissionControl anyOf={["education:teaching-plan:print", "education:teaching-service-plan:print"]}>
                <Button icon={<PrinterOutlined />} loading={printLoadingId === activePlan.id} onClick={() => openPrintPreview(activePlan)}>
                  打印签到表
                </Button>
              </PermissionControl>
            </Space>
          ) : null}
        </div>
        {activePlan ? (
          <div className="teaching-plan-detail-modal-content space-y-5">
            <div className="teaching-plan-detail-summary">
              <Descriptions bordered size="small" column={{ xs: 1, md: 2 }}>
                <Descriptions.Item label="课程名称">{activePlan.courseName}</Descriptions.Item>
                <Descriptions.Item label="课程类型">{COURSE_TYPE_LABELS[activePlan.courseType]}</Descriptions.Item>
                <Descriptions.Item label="讲师">{formatTeacherNames(activePlan)}</Descriptions.Item>
                <Descriptions.Item label="站点">{activePlan.siteName || "-"}</Descriptions.Item>
                <Descriptions.Item label="上课日期">{formatDate(activePlan.startTime)}</Descriptions.Item>
                <Descriptions.Item label="上课时间">
                  {formatTime(activePlan.startTime)} - {formatTime(activePlan.endTime)}
                </Descriptions.Item>
                <Descriptions.Item label="拉取人数">{activePlan.pulledCount || 0}人</Descriptions.Item>
                <Descriptions.Item label="出勤人数">{activePlan.attendedCount || 0}人</Descriptions.Item>
                <Descriptions.Item label="出勤率">{activePlan.attendanceRate || 0}%</Descriptions.Item>
                <Descriptions.Item label="备注">{activePlan.remark || "-"}</Descriptions.Item>
              </Descriptions>
              <div className="teaching-plan-paper-column">
                <div className="teaching-plan-paper-column-header">
                  <span>纸质签到表</span>
                  <Tag color={activePlan.paperSignSheetFiles?.length ? "green" : "default"}>
                    {activePlan.paperSignSheetFiles?.length || 0}份
                  </Tag>
                </div>
                {activePlan.paperSignSheetFiles?.length ? (
                  <div className="teaching-plan-paper-file-list">
                    {activePlan.paperSignSheetFiles.map((file, index) => (
                      <button
                        key={file.key || file.url || `${file.name}-${index}`}
                        type="button"
                        className="teaching-plan-paper-file-item"
                        title={file.name || `签到表${index + 1}`}
                        onClick={() => openPaperSheetPreview(activePlan, file)}
                      >
                        <span className="teaching-plan-paper-file-name">{file.name || `签到表${index + 1}`}</span>
                        <EyeOutlined className="teaching-plan-paper-file-icon" />
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="teaching-plan-paper-empty">未上传</div>
                )}
              </div>
            </div>

            <div>
              <div className="teaching-plan-detail-stats">
                <div className="teaching-plan-detail-stat-item">
                  <span>预约总人数</span>
                  <strong>{detailAttendanceStats.reservedCount}</strong>
                </div>
                <div className="teaching-plan-detail-stat-item">
                  <span>总出勤人数</span>
                  <strong>{detailAttendanceStats.attendedCount}</strong>
                </div>
                <div className="teaching-plan-detail-stat-item">
                  <span>未出勤人数</span>
                  <strong>{detailAttendanceStats.absentCount}</strong>
                </div>
                <div className="teaching-plan-detail-stat-item">
                  <span>上午出勤人数</span>
                  <strong>{detailAttendanceStats.morningAttendedCount}</strong>
                </div>
                <div className="teaching-plan-detail-stat-item">
                  <span>下午出勤人数</span>
                  <strong>{detailAttendanceStats.afternoonAttendedCount}</strong>
                </div>
              </div>
              <div className="teaching-plan-detail-search">
                <Form form={studentFilterForm} layout="vertical" className="teaching-plan-detail-search-form">
                  <div className="teaching-plan-detail-search-grid">
                    <Form.Item name="studentName" label="学员姓名" className="teaching-plan-detail-search-item mb-0">
                      <Input allowClear placeholder="请输入学员姓名" />
                    </Form.Item>
                    <Form.Item name="productName" label="学员报名产品" className="teaching-plan-detail-search-item-wide mb-0">
                      <Select
                        allowClear
                        showSearch
                        options={detailProductOptions}
                        optionFilterProp="label"
                        placeholder="请选择报名产品"
                        popupMatchSelectWidth={false}
                      />
                    </Form.Item>
                    <Form.Item name="productNameKeyword" label="产品名称" className="teaching-plan-detail-search-item-wide mb-0">
                      <Input allowClear placeholder="输入中文模糊匹配产品名称" />
                    </Form.Item>
                    <Form.Item name="phone" label="学员电话" className="teaching-plan-detail-search-item mb-0">
                      <Input allowClear placeholder="请输入学员电话" />
                    </Form.Item>
                    <Form.Item name="attendanceStatus" label="出勤状态" className="teaching-plan-detail-search-item mb-0">
                      <Select allowClear options={DETAIL_ATTENDANCE_STATUS_OPTIONS} placeholder="全部状态" />
                    </Form.Item>
                    <Form.Item name="attendanceTime" label="出勤时间" className="teaching-plan-detail-search-item mb-0">
                      <Select
                        allowClear
                        options={[
                          { label: "全部", value: "ALL" },
                          { label: "上午", value: "MORNING" },
                          { label: "下午", value: "AFTERNOON" },
                        ]}
                        placeholder="全部时间"
                      />
                    </Form.Item>
                    <Form.Item name="academicTeacherId" label="班主任" className="teaching-plan-detail-search-item mb-0">
                      <AcademicTeacherSelect allowClear showSearch placeholder="按班主任筛选" />
                    </Form.Item>
                  </div>
                  <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                    <div className="text-sm text-slate-500">
                      共{activePlan.students.length}人，当前显示{filteredDetailStudents.length}人
                    </div>
                    <div className="ml-auto flex flex-wrap items-center gap-3">
                      <Button
                        icon={<SearchOutlined />}
                        type="primary"
                        onClick={() => studentFilterForm.submit()}
                      >
                        查询
                      </Button>
                      <Button
                        icon={<ReloadOutlined />}
                        onClick={() => {
                          studentFilterForm.resetFields();
                        }}
                      >
                        重置
                      </Button>
                    </div>
                  </div>
                </Form>
              </div>
              <DataTable<TeachingPlanStudent>
                rowKey="id"
                columns={detailStudentColumns}
                dataSource={filteredDetailStudents}
                loading={detailLoading}
                pagination={false}
                scroll={{ y: 420 }}
              />
            </div>
          </div>
        ) : detailLoading ? (
          <div className="py-16 text-center text-slate-500">课程详情加载中</div>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无课程详情" />
        )}
      </Modal>

      <Modal
        title="拉取上课学员"
        open={studentModalOpen}
        width={1280}
        confirmLoading={pulling}
        onOk={submitPullStudents}
        onCancel={() => setStudentModalOpen(false)}
        destroyOnHidden
      >
        <PermissionControl anyOf={["education:teaching-plan:import-students", "education:teaching-service-plan:import-students"]}>
          <StudentImportPanel plan={activePlan} onImported={handleStudentsImported} />
        </PermissionControl>
        <Form form={studentFilterForm} className="mb-4 mt-4" onKeyDown={submitOnEnter(() => loadStudents(1, studentPageSize))}>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-[minmax(0,1fr)_auto]">
            <Form.Item name="keyword" label="关键词" className="mb-0">
              <Input allowClear placeholder="姓名 / 手机号 / 身份证号" />
            </Form.Item>
            <div className="flex items-end gap-3">
              <Button type="primary" icon={<SearchOutlined />} onClick={() => loadStudents(1, studentPageSize)}>
                查询
              </Button>
              <Button
                icon={<ReloadOutlined />}
                onClick={() => {
                  studentFilterForm.resetFields();
                  void loadStudents(1, studentPageSize);
                }}
              >
                重置
              </Button>
            </div>
          </div>
        </Form>
        <DataTable<StudentListItem>
          rowKey="id"
          columns={studentColumns}
          dataSource={studentItems}
          loading={studentLoading}
          rowSelection={{
            selectedRowKeys: selectedStudentIds,
            preserveSelectedRowKeys: true,
            onChange: setSelectedStudentIds,
            getCheckboxProps: (record) => ({
              disabled: pulledStudentIds.has(record.id),
            }),
          }}
          pagination={{ current: studentPage, pageSize: studentPageSize, total: studentTotal, showSizeChanger: true }}
          onChange={(pagination) => {
            void loadStudents(pagination.current || 1, pagination.pageSize || 10);
          }}
        />
      </Modal>

      <Modal title="签到二维码" open={Boolean(qrPlan)} footer={null} destroyOnHidden onCancel={() => setQrPlan(null)}>
        {qrPlan ? (
          <div className="flex flex-col items-center gap-4 py-2">
            <QRCode value={getSignUrl(qrPlan)} size={350} />
            <div className="text-center">
              <div className="font-medium text-slate-900">{qrPlan.courseName}</div>
              <div className="mt-1 text-sm text-slate-500">
                {formatDate(qrPlan.startTime)} {formatTime(qrPlan.startTime)} - {formatTime(qrPlan.endTime)}
              </div>
            </div>
            <Input readOnly value={getSignUrl(qrPlan)} />
          </div>
        ) : null}
      </Modal>

      <Modal
        title="操作日志"
        open={operationLogOpen}
        footer={null}
        width={860}
        destroyOnHidden
        onCancel={() => setOperationLogOpen(false)}
      >
        <div className="mb-3 text-sm text-slate-500">
          共 {operationLogTotal} 条，包含该堂课程新增、修改、自动排课、教学计划和学员签到登记等操作日志
        </div>
        <OperationLogList loading={operationLogLoading} records={operationLogs} />
      </Modal>

      <Modal
        title="上传纸质签到表"
        open={paperSheetOpen}
        width={680}
        confirmLoading={paperSaving}
        okButtonProps={{ disabled: paperUploading }}
        onOk={submitPaperSheet}
        onCancel={closePaperSheetModal}
        destroyOnHidden
      >
        <FileUploader
          value={paperFiles}
          bizType="education/teaching-plan/sign-sheet"
          visibility="PRIVATE"
          maxCount={20}
          accept=".pdf,.jpg,.jpeg,.png,.doc,.docx,.xls,.xlsx"
          buttonText="上传签到表"
          previewBizType="education/teaching-plan/sign-sheet"
          previewBizId={activePlan?.id}
          onChange={setPaperFiles}
          onUploadingChange={setPaperUploading}
        />
      </Modal>

      <FilePreviewModal
        open={paperPreviewFiles.length > 0}
        files={paperPreviewFiles}
        initialFile={paperPreviewInitialFile}
        bizType="education/teaching-plan/sign-sheet"
        bizId={paperPreviewPlanId}
        onClose={() => {
          setPaperPreviewFiles([]);
          setPaperPreviewInitialFile(null);
          setPaperPreviewPlanId(undefined);
        }}
      />

      <Modal
        title="登记出勤"
        open={attendanceOpen}
        confirmLoading={attendanceSaving}
        onOk={submitAttendance}
        onCancel={() => setAttendanceOpen(false)}
        destroyOnHidden
      >
        <Form form={attendanceForm} layout="vertical" onKeyDown={submitOnEnter(submitAttendance)}>
          <Form.Item label="学员">
            <Input value={editingStudent ? `${editingStudent.studentName} ${editingStudent.phone || ""}` : ""} readOnly />
          </Form.Item>
          <Form.Item name="attendanceStatus" label="出勤状态" rules={[{ required: true, message: "请选择出勤状态" }]}>
            <Select options={ATTENDANCE_STATUS_OPTIONS} />
          </Form.Item>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Form.Item name="morningSignTime" label="上午签到时间">
              <DatePicker showTime format="YYYY-MM-DD HH:mm:ss" className="w-full" />
            </Form.Item>
            <Form.Item name="afternoonSignTime" label="下午签到时间">
              <DatePicker showTime format="YYYY-MM-DD HH:mm:ss" className="w-full" />
            </Form.Item>
          </div>
          <Form.Item name="remark" label="备注" rules={[{ max: 1000, message: "备注不能超过1000个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>

    </div>
  );
}

export default TeachingPlanPage;
