import { useEffect, useMemo, useState, type Key, type ReactNode } from "react";
import {
  Button,
  DatePicker,
  Descriptions,
  Drawer,
  Empty,
  Form,
  Input,
  Modal,
  Progress,
  QRCode,
  Segmented,
  Space,
  Tabs,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import {
  BookOutlined,
  CheckCircleOutlined,
  EyeOutlined,
  MoreOutlined,
  PieChartOutlined,
  PrinterOutlined,
  QrcodeOutlined,
  ReloadOutlined,
  SearchOutlined,
  TeamOutlined,
  UploadOutlined,
  UserAddOutlined,
} from "@ant-design/icons";
import type { Dayjs } from "dayjs";
import dayjs from "dayjs";
import DataTable from "@/components/DataTable";
import AcademicTeacherSelect from "@/components/AcademicTeacherSelect";
import FileUploader from "@/components/FileUploader";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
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
  saveTeachingPlanPaperSheet,
  updateTeachingPlanStudentAttendance,
  type EducationSiteOption,
  type ScheduleCourseType,
  type ScheduleStatus,
  type TeachingPlanCategory,
  type TeachingPlanDetail,
  type TeachingPlanItem,
  type TeachingPlanPrintStudent,
  type TeachingPlanStudent,
  type TeachingPlanStudentAttendanceStatus,
} from "@/api/booking";
import type { OperationLogItem } from "@/api/operationLogs";
import type { StudentListItem, StudentStatus } from "@/api/students";
import type { FileAsset } from "@/api/storage";
import { formatDate, formatDateTime, formatDateTimeSecond, formatPrintDate, formatPrintDateTimeMinute, formatPrintTime, formatTime } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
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

type TeachingPlanTabKey = TeachingPlanCategory;
type DateQuickFilter = "all" | "day" | "week" | "month";

type StudentFilterValues = {
  keyword?: string;
  studentStatus?: StudentStatus;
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

const STUDENT_STATUS_OPTIONS = [
  { label: "在学", value: "ACTIVE" },
  { label: "待确认", value: "PENDING" },
  { label: "已完成", value: "COMPLETED" },
  { label: "已退费", value: "REFUNDED" },
];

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

function courseTypeTag(value: ScheduleCourseType) {
  const color = value === "LIVE" ? "gold" : value === "ONE_TO_ONE" ? "cyan" : "green";
  return <Tag color={color}>{COURSE_TYPE_LABELS[value]}</Tag>;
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
  const [messageApi, contextHolder] = message.useMessage();
  const [filterForm] = Form.useForm<FilterValues>();
  const [studentFilterForm] = Form.useForm<StudentFilterValues>();
  const [attendanceForm] = Form.useForm<AttendanceFormValues>();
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
  const [viewerOpen, setViewerOpen] = useState(false);
  const [viewerPlan, setViewerPlan] = useState<TeachingPlanDetail | null>(null);
  const [viewerKeyword, setViewerKeyword] = useState("");
  const [viewerAttendance, setViewerAttendance] = useState<"ALL" | "Y" | "N">("ALL");
  const [viewerProduct, setViewerProduct] = useState("");
  const [viewerClassName, setViewerClassName] = useState("");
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
  const [paperSaving, setPaperSaving] = useState(false);
  const [attendanceOpen, setAttendanceOpen] = useState(false);
  const [editingStudent, setEditingStudent] = useState<TeachingPlanStudent | null>(null);
  const [attendanceSaving, setAttendanceSaving] = useState(false);
  const [printPreviewOpen, setPrintPreviewOpen] = useState(false);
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
    setDetailOpen(true);
    await loadPlanDetail(record.id);
  }

  async function openViewer(record: TeachingPlanItem) {
    const detail = activePlan?.id === record.id ? activePlan : await loadPlanDetail(record.id);
    if (!detail) {
      return;
    }
    setViewerPlan(detail);
    setViewerKeyword("");
    setViewerAttendance("ALL");
    setViewerProduct("");
    setViewerClassName("");
    setViewerOpen(true);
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

  function openPaperSheetModal(record: TeachingPlanItem | TeachingPlanDetail) {
    setActivePlan((current) => (current?.id === record.id ? current : ({ ...record, students: [] } as TeachingPlanDetail)));
    setPaperFiles(record.paperSignSheetFiles || []);
    setPaperSheetOpen(true);
  }

  async function submitPaperSheet() {
    if (!activePlan) {
      return;
    }
    setPaperSaving(true);
    try {
      await saveTeachingPlanPaperSheet(activePlan.id, paperFiles);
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
    setPrintLoadingId(record.id);
    try {
      const detail = await fetchTeachingPlanPrintPreview(record.id);
      setActivePlan(detail);
      setPrintPreviewOpen(true);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "打印预览加载失败");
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

  function printSignSheet() {
    window.print();
  }

  function getSignUrl(record: TeachingPlanItem | TeachingPlanDetail) {
    const value = record.signUrl;
    if (value && /^https?:\/\//.test(value) && !/^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?\//.test(value)) {
      return value;
    }
    return publicScheduleSignUrl(record.id);
  }

  const columns: TableColumnsType<TeachingPlanItem> = [
    {
      title: "课程名称",
      dataIndex: "courseName",
      width: 200,
      render: (value: string, record) => (
        <div>
          <button type="button" className="prototype-link border-0 bg-transparent p-0 text-left font-medium" onClick={() => openDetail(record)}>
            {value}
          </button>
          <div className="mt-1">{courseTypeTag(record.courseType)}</div>
        </div>
      ),
    },
    { title: "讲师", dataIndex: "teacherName", width: 120, render: (value) => value || "-" },
    { title: "站点", dataIndex: "siteName", width: 150, render: (value) => value || "-" },
    {
      title: "上课时间",
      key: "timeRange",
      width: 210,
      render: (_, record) => (
        <div>
          <div>{formatDate(record.startTime)}</div>
          <div className="text-xs text-slate-500">
            {formatTime(record.startTime)} - {formatTime(record.endTime)}
          </div>
        </div>
      ),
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
      width: 120,
      render: (value?: FileAsset[]) => (value?.length ? <Tag color="green">{value.length}份</Tag> : <Tag>未上传</Tag>),
    },
    { title: "状态", dataIndex: "status", width: 100, render: (value: ScheduleStatus) => scheduleStatusTag(value) },
    { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value) => formatDateTime(value) },
    {
      title: "操作",
      key: "actions",
      width: 380,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <Button size="small" color="default" variant="filled" icon={<EyeOutlined />} onClick={() => openDetail(record)}>
            详情
          </Button>
          <Button size="small" color="default" variant="filled" icon={<EyeOutlined />} onClick={() => openViewer(record)}>
            查看学员
          </Button>
          <PermissionControl anyOf={["education:teaching-plan:pull-students", "education:teaching-service-plan:pull-students"]}>
            <Button size="small" color="default" variant="filled" icon={<UserAddOutlined />} onClick={() => openPullStudentModal(record)}>
              拉取学员
            </Button>
          </PermissionControl>
          <Button size="small" color="default" variant="filled" icon={<QrcodeOutlined />} onClick={() => setQrPlan(record)}>
            二维码
          </Button>
          <PermissionControl anyOf={["education:teaching-plan:upload-sheet", "education:teaching-service-plan:upload-sheet"]}>
            <Button size="small" color="default" variant="filled" icon={<UploadOutlined />} onClick={() => openPaperSheetModal(record)}>
              上传
            </Button>
          </PermissionControl>
          <PermissionControl anyOf={["education:teaching-plan:print", "education:teaching-service-plan:print"]}>
            <Button size="small" color="default" variant="filled" icon={<PrinterOutlined />} loading={printLoadingId === record.id} onClick={() => openPrintPreview(record)}>
              打印
            </Button>
          </PermissionControl>
          <Button size="small" color="default" variant="filled" icon={<MoreOutlined />} title="操作日志" onClick={() => openOperationLogs(record)} />
        </div>
      ),
    },
  ];

  const detailStudentColumns: TableColumnsType<TeachingPlanStudent> = [
    {
      title: "学员",
      dataIndex: "studentName",
      width: 180,
      render: (_, record) => (
        <StudentProfilePopover studentId={record.studentId} name={record.studentName} phone={record.phone} />
      ),
    },
    { title: "学员编号", dataIndex: "studentNo", width: 130, render: (value) => value || "-" },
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
        </div>
      ),
    },
  ];

  const viewerStudents = useMemo(() => {
    const students = viewerPlan?.students || [];
    const keyword = viewerKeyword.trim();
    const productKeyword = viewerProduct.trim();
    const classKeyword = viewerClassName.trim();
    return students.filter((item) => {
      if (keyword && !`${item.studentName || ""}`.includes(keyword)) {
        return false;
      }
      if (productKeyword && !`${item.purchaseProduct || ""}`.includes(productKeyword)) {
        return false;
      }
      if (classKeyword && !`${item.className || ""}`.includes(classKeyword)) {
        return false;
      }
      const hasAttendance = Boolean(item.morningSignTime || item.afternoonSignTime);
      if (viewerAttendance === "Y" && !hasAttendance) {
        return false;
      }
      if (viewerAttendance === "N" && hasAttendance) {
        return false;
      }
      return true;
    });
  }, [viewerAttendance, viewerClassName, viewerKeyword, viewerPlan?.students, viewerProduct]);

  const viewerColumns: TableColumnsType<TeachingPlanStudent> = [
    { title: "序号", key: "index", width: 70, render: (_, __, index) => index + 1 },
    {
      title: "姓名",
      dataIndex: "studentName",
      width: 140,
      render: (_, record) => <StudentProfilePopover studentId={record.studentId} name={record.studentName} phone={record.phone} />,
    },
    { title: "学号", dataIndex: "studentNo", width: 140, render: (value) => value || "-" },
    { title: "电话号码", dataIndex: "phone", width: 140, render: (value) => value || "-" },
    { title: "主讲老师", key: "teacher", width: 120, render: () => viewerPlan?.teacherName || "-" },
    {
      title: "教务老师",
      dataIndex: "academicTeacherName",
      width: 120,
      render: (_, record) => (
        record.academicTeacherId || record.academicTeacherName
          ? <UserProfilePopover userId={record.academicTeacherId} name={record.academicTeacherName} />
          : "-"
      ),
    },
    { title: "购买产品", dataIndex: "purchaseProduct", width: 220, render: (value) => value || "-" },
    { title: "所属班级", dataIndex: "className", width: 220, render: (value) => value || "-" },
    { title: "最新实操考试", key: "latestPracticeExam", width: 120, render: () => "-" },
    { title: "最新理论考试", key: "latestTheoryExam", width: 120, render: () => "-" },
    { title: "上午签到时间", dataIndex: "morningSignTime", width: 150, render: (value) => formatDateTimeSecond(value, "-") },
    { title: "下午签到时间", dataIndex: "afternoonSignTime", width: 150, render: (value) => formatDateTimeSecond(value, "-") },
    {
      title: "是否出勤",
      key: "attendance",
      width: 110,
      render: (_, record) => (record.morningSignTime || record.afternoonSignTime ? <Tag color="green">已出勤</Tag> : <Tag>未出勤</Tag>),
    },
  ];

  const pulledStudentIds = useMemo(() => new Set((activePlan?.students || []).map((item) => item.studentId)), [activePlan]);

  const studentColumns: TableColumnsType<StudentListItem> = [
    {
      title: "学员",
      dataIndex: "studentName",
      width: 180,
      render: (_, record) => (
        <StudentProfilePopover studentId={record.id} name={record.studentName} phone={record.phone} idCardNo={record.idCardNo} />
      ),
    },
    { title: "学员编号", dataIndex: "studentNo", width: 130, render: (value) => value || "-" },
    { title: "证书", dataIndex: "latestCertificateName", width: 160, render: (value) => value || "-" },
    { title: "产品", dataIndex: "latestProductName", width: 180, render: (value) => value || "-" },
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

      <Drawer
        title="课程详情"
        width={1040}
        open={detailOpen}
        destroyOnClose
        onClose={() => {
          setDetailOpen(false);
          setActivePlan(null);
        }}
        extra={
          activePlan ? (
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
          ) : null
        }
      >
        {activePlan ? (
          <div className="space-y-5">
            <Descriptions bordered size="small" column={{ xs: 1, md: 2 }}>
              <Descriptions.Item label="课程名称">{activePlan.courseName}</Descriptions.Item>
              <Descriptions.Item label="课程类型">{COURSE_TYPE_LABELS[activePlan.courseType]}</Descriptions.Item>
              <Descriptions.Item label="讲师">{activePlan.teacherName || "-"}</Descriptions.Item>
              <Descriptions.Item label="站点">{activePlan.siteName || "-"}</Descriptions.Item>
              <Descriptions.Item label="上课日期">{formatDate(activePlan.startTime)}</Descriptions.Item>
              <Descriptions.Item label="上课时间">
                {formatTime(activePlan.startTime)} - {formatTime(activePlan.endTime)}
              </Descriptions.Item>
              <Descriptions.Item label="拉取人数">{activePlan.pulledCount || 0}人</Descriptions.Item>
              <Descriptions.Item label="出勤人数">{activePlan.attendedCount || 0}人</Descriptions.Item>
              <Descriptions.Item label="出勤率">{activePlan.attendanceRate || 0}%</Descriptions.Item>
              <Descriptions.Item label="纸质签到表">{activePlan.paperSignSheetFiles?.length ? `${activePlan.paperSignSheetFiles.length}份` : "未上传"}</Descriptions.Item>
              <Descriptions.Item label="备注" span={2}>{activePlan.remark || "-"}</Descriptions.Item>
            </Descriptions>

            <div>
              <div className="mb-3 flex items-center justify-between">
                <div className="text-base font-semibold text-slate-900">上课学员</div>
                <div className="text-sm text-slate-500">上午、下午签到时间分别登记</div>
              </div>
              <DataTable<TeachingPlanStudent>
                rowKey="id"
                columns={detailStudentColumns}
                dataSource={activePlan.students}
                loading={detailLoading}
                pagination={{ pageSize: 10 }}
              />
            </div>
          </div>
        ) : detailLoading ? (
          <div className="py-16 text-center text-slate-500">课程详情加载中</div>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无课程详情" />
        )}
      </Drawer>

      <Modal
        title="查看学员"
        open={viewerOpen}
        width={1360}
        footer={null}
        destroyOnHidden
        onCancel={() => setViewerOpen(false)}
      >
        {viewerPlan ? (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-3 xl:grid-cols-4">
              <Input allowClear placeholder="学员姓名" value={viewerKeyword} onChange={(event) => setViewerKeyword(event.target.value)} />
              <Select allowClear value={viewerAttendance === "ALL" ? undefined : viewerAttendance} onChange={(value) => setViewerAttendance((value as "ALL" | "Y" | "N") || "ALL")} placeholder="是否出勤" options={[{ label: "全部", value: "ALL" }, { label: "已出勤", value: "Y" }, { label: "未出勤", value: "N" }]} />
              <Input allowClear placeholder="购买产品" value={viewerProduct} onChange={(event) => setViewerProduct(event.target.value)} />
              <Input allowClear placeholder="所属班级" value={viewerClassName} onChange={(event) => setViewerClassName(event.target.value)} />
            </div>
            <div className="grid grid-cols-2 gap-3 text-sm text-blue-500 md:grid-cols-4 xl:grid-cols-5">
              <div>总人数：{viewerPlan.students.length}</div>
              <div>出勤人数：{viewerPlan.students.filter((item) => item.morningSignTime || item.afternoonSignTime).length}</div>
              <div>未出勤人数：{viewerPlan.students.filter((item) => !(item.morningSignTime || item.afternoonSignTime)).length}</div>
            </div>
            <DataTable<TeachingPlanStudent>
              rowKey="id"
              columns={viewerColumns}
              dataSource={viewerStudents}
              loading={false}
              pagination={{ pageSize: 10 }}
            />
          </div>
        ) : null}
      </Modal>

      <Modal
        title="拉取上课学员"
        open={studentModalOpen}
        width={980}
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
              <Input allowClear placeholder="姓名 / 手机号 / 学员编号" />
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
            <QRCode value={getSignUrl(qrPlan)} size={220} />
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
        onOk={submitPaperSheet}
        onCancel={() => setPaperSheetOpen(false)}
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
        />
      </Modal>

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

      <Modal
        title={null}
        open={printPreviewOpen}
        width="min(1120px, calc(100vw - 32px))"
        footer={null}
        destroyOnHidden
        onCancel={() => setPrintPreviewOpen(false)}
        className="teaching-plan-print-modal"
      >
        {activePlan ? (
          <div className="teaching-plan-print-preview-wrap">
            <div className="teaching-plan-print-toolbar mb-4 flex items-center justify-between gap-3 pr-10">
              <div>
                <div className="text-base font-semibold text-slate-900">签到表打印预览</div>
                <div className="mt-1 text-xs text-slate-500">预览会按当前纸张宽度自适应，打印时自动切换为横向页面。</div>
              </div>
              <PermissionControl anyOf={["education:teaching-plan:print", "education:teaching-service-plan:print"]}>
                <Button type="primary" icon={<PrinterOutlined />} onClick={printSignSheet}>
                  打印
                </Button>
              </PermissionControl>
            </div>
            <TeachingPlanPrintPreview plan={activePlan} />
          </div>
        ) : null}
      </Modal>
    </div>
  );
}

function printableText(value?: string | number | null) {
  if (value === undefined || value === null || value === "") {
    return "";
  }
  return String(value);
}

function latestPracticeExamText(value?: string | null) {
  if (!value) {
    return "";
  }
  return formatPrintDateTimeMinute(value);
}

function teachingPlanPrintStudents(plan: TeachingPlanDetail) {
  const rows: TeachingPlanPrintStudent[] = plan.printStudents?.length
    ? plan.printStudents
    : plan.students.map((student) => ({ ...student, lessonCount: 0 }));
  return rows.map((row, index) => ({
    ...row,
    displayIndex: index + 1,
    professionalType: row.professionalType || plan.courseName,
  }));
}

function publicScheduleSignUrl(scheduleId: number) {
  return `${window.location.origin}/public/education/schedules/${scheduleId}/sign`;
}

function TeachingPlanPrintPreview({ plan }: { plan: TeachingPlanDetail }) {
  const rows = teachingPlanPrintStudents(plan);
  const signUrl = publicScheduleSignUrl(plan.id);
  return (
    <div className="teaching-plan-print-surface text-slate-900">
      <style>
        {`
          .teaching-plan-print-modal .ant-modal-content {
            background: #f6f8fb;
            padding: 18px;
          }
          .teaching-plan-print-modal .ant-modal-body {
            padding: 0;
          }
          .teaching-plan-print-preview-wrap {
            max-height: calc(100vh - 96px);
            overflow: hidden;
            display: flex;
            flex-direction: column;
          }
          .teaching-plan-print-surface {
            overflow: auto;
            border-radius: 8px;
            background: #eef2f7;
            padding: 16px;
          }
          .teaching-plan-print-sheet {
            width: 100%;
            min-width: 900px;
            position: relative;
            border: 1px solid #e5e7eb;
            border-radius: 8px;
            background: #fff;
            box-shadow: 0 10px 30px rgba(15, 23, 42, 0.08);
            padding: 18px;
          }
          .teaching-plan-print-header {
            display: grid;
            grid-template-columns: 104px 1fr 104px;
            align-items: start;
            gap: 12px;
          }
          .teaching-plan-print-qr {
            width: 92px;
            color: #64748b;
            font-size: 11px;
            line-height: 16px;
            text-align: center;
          }
          .teaching-plan-print-qr .ant-qrcode {
            padding: 4px;
            border-color: #e5e7eb;
            background: #fff;
          }
          .teaching-plan-print-qr svg {
            display: block;
          }
          .teaching-plan-print-meta {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 8px;
            margin: 14px 0 16px;
          }
          .teaching-plan-print-meta-item {
            border: 1px solid #e5e7eb;
            border-radius: 6px;
            background: #f8fafc;
            padding: 8px 10px;
            min-width: 0;
          }
          .teaching-plan-print-meta-label {
            color: #64748b;
            font-size: 12px;
            line-height: 18px;
          }
          .teaching-plan-print-meta-value {
            margin-top: 2px;
            color: #0f172a;
            font-size: 13px;
            font-weight: 600;
            line-height: 20px;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
          }
          .teaching-plan-print-table {
            width: 100%;
            min-width: 860px;
            border-collapse: collapse;
            table-layout: auto;
            font-size: 12px;
          }
          .teaching-plan-print-table th {
            background: #f1f5f9;
            color: #334155;
            font-weight: 600;
            text-align: center;
            border: 1px solid #dbe3ee;
            padding: 9px 8px;
            white-space: nowrap;
          }
          .teaching-plan-print-table td {
            border: 1px solid #e5e7eb;
            padding: 10px 8px;
            text-align: center;
            vertical-align: middle;
            height: 46px;
            word-break: break-all;
          }
          .teaching-plan-print-phone {
            white-space: nowrap;
            word-break: keep-all;
          }
          .teaching-plan-print-nowrap {
            white-space: nowrap;
            word-break: keep-all;
          }
          .teaching-plan-print-table tbody tr:hover td {
            background: #f8fafc;
          }
          .teaching-plan-print-table tbody tr:nth-child(even) td {
            background: #fbfdff;
          }
          .teaching-plan-print-empty-cell {
            min-width: 90px;
            height: 28px;
          }
          @media (max-width: 768px) {
            .teaching-plan-print-modal .ant-modal-content {
              padding: 12px;
            }
            .teaching-plan-print-toolbar {
              align-items: flex-start;
              flex-direction: column;
            }
            .teaching-plan-print-surface {
              padding: 10px;
            }
            .teaching-plan-print-sheet {
              min-width: 780px;
              padding: 14px;
            }
            .teaching-plan-print-header {
              grid-template-columns: 86px 1fr 20px;
            }
            .teaching-plan-print-qr {
              width: 78px;
            }
          }
          @media print {
            body * {
              visibility: hidden !important;
            }
            // .teaching-plan-print-modal,
            // .teaching-plan-print-modal * {
            //   visibility: visible !important;
            // }
            .teaching-plan-print-modal .ant-modal-content,
            .teaching-plan-print-modal .ant-modal-body {
              box-shadow: none !important;
              padding: 0 !important;
            }
            .teaching-plan-print-modal .ant-modal-close,
            .teaching-plan-print-toolbar {
              display: none !important;
            }
            .teaching-plan-print-modal {
              position: absolute !important;
              inset: 0 auto auto 0 !important;
              width: 100% !important;
              max-width: none !important;
              margin: 0 !important;
              padding: 0 !important;
            }
            .teaching-plan-print-surface {
              width: 100% !important;
              overflow: visible !important;
              background: #fff !important;
              padding: 0 !important;
            }
              .teaching-plan-print-sheet  * {
              visibility: visible !important;
              }
            .teaching-plan-print-sheet {
              visibility: visible !important;
              min-width: 0 !important;
              width: 100% !important;
              border: 0 !important;
              border-radius: 0 !important;
              box-shadow: none !important;
              padding: 0 !important;
            }
            .teaching-plan-print-meta-item {
              background: #fff !important;
            }
            .teaching-plan-print-header {
              grid-template-columns: 84px 1fr 84px !important;
            }
            .teaching-plan-print-header .text-xs {
              font-size: 14px !important;
              line-height: 20px !important;
            }
            .teaching-plan-print-header h2 {
              font-size: 24px !important;
              line-height: 32px !important;
            }
            .teaching-plan-print-qr {
              width: 76px !important;
              font-size: 12px !important;
              line-height: 16px !important;
              break-inside: avoid !important;
              -webkit-print-color-adjust: exact !important;
              print-color-adjust: exact !important;
            }
            .teaching-plan-print-qr .ant-qrcode,
            .teaching-plan-print-qr svg {
              width: 76px !important;
              height: 76px !important;
              background: #fff !important;
            }
            .teaching-plan-print-meta-label {
              font-size: 13px !important;
              line-height: 20px !important;
            }
            .teaching-plan-print-meta-value {
              font-size: 15px !important;
              line-height: 24px !important;
            }
            .teaching-plan-print-table {
              min-width: 0 !important;
              table-layout: fixed !important;
              font-size: 12px !important;
            }
            .teaching-plan-print-table th {
              background: #eef2f7 !important;
              color: #0f172a !important;
              padding: 4px 3px !important;
            }
            .teaching-plan-print-table td {
              padding: 4px 3px !important;
              height: 40px !important;
            }
            @page {
              size: A4;
              margin: 10mm;
            }
          }
        `}
      </style>
      <div className="teaching-plan-print-sheet">
        <div className="teaching-plan-print-header">
          <div className="teaching-plan-print-qr">
            <QRCode type="svg" value={signUrl} size={76} bordered />
            <div className="mt-1">课程签到码</div>
          </div>
          <div className="text-center">
            <div className="text-xs font-medium text-slate-500">教学计划签到表</div>
            <h2 className="m-0 mt-1 text-xl font-semibold text-slate-900">
              《{plan.courseName}》
            </h2>
          </div>
          <div />
        </div>
        <div className="teaching-plan-print-meta">
          <div className="teaching-plan-print-meta-item">
            <div className="teaching-plan-print-meta-label">上课日期</div>
            <div className="teaching-plan-print-meta-value">{formatPrintDate(plan.startTime)}</div>
          </div>
          <div className="teaching-plan-print-meta-item">
            <div className="teaching-plan-print-meta-label">上课时间</div>
            <div className="teaching-plan-print-meta-value">{formatPrintTime(plan.startTime)} - {formatPrintTime(plan.endTime)}</div>
          </div>
          <div className="teaching-plan-print-meta-item">
            <div className="teaching-plan-print-meta-label">讲师</div>
            <div className="teaching-plan-print-meta-value">{printableText(plan.teacherName)}</div>
          </div>
          <div className="teaching-plan-print-meta-item">
            <div className="teaching-plan-print-meta-label">站点</div>
            <div className="teaching-plan-print-meta-value">{printableText(plan.siteName)}</div>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="teaching-plan-print-table">
              <colgroup>
                <col style={{ width: "4.5%" }} />
                <col style={{ width: "10%" }} />
                <col style={{ width: "13%" }} />
                <col style={{ width: "11%" }} />
                <col style={{ width: "9%" }} />
                <col style={{ width: "12%" }} />
                <col style={{ width: "6.5%" }} />
                <col style={{ width: "8%" }} />
                <col style={{ width: "9%" }} />
                <col style={{ width: "9%" }} />
                <col style={{ width: "8%" }} />
              </colgroup>
              <thead>
                <tr>
                  <th>序号</th>
                  <th>姓名</th>
                  <th>专业类型</th>
                  <th>联系电话</th>
                  <th>教务老师</th>
                  <th>最新实操考试</th>
                  <th>上课次数</th>
                  <th>签到人</th>
                  <th>上午签到时间</th>
                  <th>下午签到时间</th>
                  <th>备注</th>
                </tr>
              </thead>
              <tbody>
                {rows.length ? (
                  rows.map((row, index) => (
                    <tr key={row.id}>
                      <td className="teaching-plan-print-nowrap">{index + 1}</td>
                      <td className="teaching-plan-print-nowrap">{printableText(row.studentName)}</td>
                      <td className="teaching-plan-print-nowrap">{printableText(row.professionalType || plan.courseName)}</td>
                      <td className="teaching-plan-print-phone">{printableText(row.phone)}</td>
                      <td>{printableText(row.academicTeacherName || plan.teacherName)}</td>
                      <td>{latestPracticeExamText(row.latestPracticeExam)}</td>
                      <td>{row.lessonCount ?? 0}</td>
                      <td><div className="teaching-plan-print-empty-cell" /></td>
                      <td>{formatDateTimeSecond(row.morningSignTime, "")}</td>
                      <td>{formatDateTimeSecond(row.afternoonSignTime, "")}</td>
                      <td>{printableText(row.remark)}</td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={11} className="text-slate-500">
                      暂无学员
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
        </div>
      </div>
    </div>
  );
}

export default TeachingPlanPage;
