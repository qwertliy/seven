import { useEffect, useMemo, useState, type CSSProperties } from "react";
import {
  Button,
  Calendar,
  DatePicker,
  Descriptions,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Popover,
  Segmented,
  Space,
  Spin,
  Statistic,
  Tag,
  TimePicker,
  message,
  type TableColumnsType,
} from "antd";
import { LeftOutlined, PlusOutlined, ReloadOutlined, RightOutlined, SearchOutlined } from "@ant-design/icons";
import type { Dayjs } from "dayjs";
import dayjs from "dayjs";
import "dayjs/locale/zh-cn";
import weekday from "dayjs/plugin/weekday";
import localeData from "dayjs/plugin/localeData";
import customParseFormat from "dayjs/plugin/customParseFormat";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import {
  createEducationSchedule,
  deleteEducationSchedule,
  fetchEducationScheduleStats,
  fetchEducationSchedules,
  fetchEducationSiteOptions,
  fetchEducationTeachers,
  updateEducationSchedule,
  type EducationScheduleItem,
  type EducationSchedulePayload,
  type EducationSiteOption,
  type EducationTeacherItem,
  type ScheduleCourseType,
  type ScheduleStats,
  type ScheduleStatus,
} from "@/api/booking";
import { fetchCertificateOptions, type CertificateOptionItem } from "@/api/certificates";
import { formatDate, formatDateTime, formatTime } from "@/utils/date";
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

type ScheduleFormValues = Omit<EducationSchedulePayload, "startTime" | "endTime"> & {
  teacherKey?: string;
  classDate?: Dayjs;
  dailyTimeRange?: [Dayjs, Dayjs];
  morningSignRange?: [Dayjs, Dayjs];
  afternoonSignRange?: [Dayjs, Dayjs];
};

type ViewMode = "calendar" | "list";
type DateQuickFilter = "all" | "day" | "week" | "month";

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

const DEFAULT_STATS: ScheduleStats = {
  todayCount: 0,
  totalCount: 0,
  pendingCount: 0,
  activeSiteCount: 0,
};

const CALENDAR_PAGE_SIZE = 100;
const DEFAULT_MORNING_SIGN_RANGE: [Dayjs, Dayjs] = [dayjs("07:30:00", "HH:mm:ss"), dayjs("12:00:00", "HH:mm:ss")];
const DEFAULT_AFTERNOON_SIGN_RANGE: [Dayjs, Dayjs] = [dayjs("12:01:00", "HH:mm:ss"), dayjs("19:00:00", "HH:mm:ss")];
const DEFAULT_DAILY_TIME_RANGE: [Dayjs, Dayjs] = [dayjs("09:00", "HH:mm"), dayjs("17:00", "HH:mm")];

const DATE_QUICK_FILTER_OPTIONS = [
  { label: "全部", value: "all" },
  { label: "日", value: "day" },
  { label: "周", value: "week" },
  { label: "月", value: "month" },
];

const COURSE_DATE_SUFFIX_PATTERN = /-\d{8}$/;

const COURSE_NAME_COLOR_PALETTE = [
  { bg: "#e0f2fe", text: "#075985", border: "#bae6fd", hover: "#bae6fd" },
  { bg: "#dcfce7", text: "#166534", border: "#bbf7d0", hover: "#bbf7d0" },
  { bg: "#fef3c7", text: "#92400e", border: "#fde68a", hover: "#fde68a" },
  { bg: "#fee2e2", text: "#991b1b", border: "#fecaca", hover: "#fecaca" },
  { bg: "#ede9fe", text: "#5b21b6", border: "#ddd6fe", hover: "#ddd6fe" },
  { bg: "#ccfbf1", text: "#115e59", border: "#99f6e4", hover: "#99f6e4" },
  { bg: "#fce7f3", text: "#9d174d", border: "#fbcfe8", hover: "#fbcfe8" },
  { bg: "#e2e8f0", text: "#334155", border: "#cbd5e1", hover: "#cbd5e1" },
];

dayjs.extend(weekday);
dayjs.extend(localeData);
dayjs.extend(customParseFormat);
dayjs.locale("zh-cn");

function courseTypeTag(value: ScheduleCourseType) {
  const color = value === "LIVE" ? "gold" : value === "ONE_TO_ONE" ? "cyan" : "green";
  return <Tag color={color}>{COURSE_TYPE_LABELS[value]}</Tag>;
}

function statusTag(value: ScheduleStatus) {
  const colorMap: Record<ScheduleStatus, string> = {
    PENDING: "orange",
    CONFIRMED: "blue",
    COMPLETED: "green",
    CANCELLED: "default",
  };
  return <Tag color={colorMap[value]}>{SCHEDULE_STATUS_LABELS[value]}</Tag>;
}

function hashText(value: string) {
  return Array.from(value).reduce((total, char) => total + char.charCodeAt(0), 0);
}

function getCourseNameColorStyle(courseName?: string | null): CSSProperties {
  const normalized = courseName?.trim() || "未命名课程";
  const color = COURSE_NAME_COLOR_PALETTE[hashText(normalized) % COURSE_NAME_COLOR_PALETTE.length];
  return {
    "--schedule-course-bg": color.bg,
    "--schedule-course-text": color.text,
    "--schedule-course-border": color.border,
    "--schedule-course-hover": color.hover,
  } as CSSProperties;
}

function getCalendarCourseTitle(item: EducationScheduleItem) {
  return `${item.certificateShortName || stripCourseDateSuffix(item.courseName) || "未命名课程"}-${item.siteName || "未设置站点"}-${item.teacherName || "未分配"}`;
}

function parseClockTime(value?: string) {
  return value ? dayjs(value, "HH:mm:ss") : undefined;
}

function signRangeFromRecord(start?: string, end?: string, fallback?: [Dayjs, Dayjs]): [Dayjs, Dayjs] | undefined {
  const startValue = parseClockTime(start);
  const endValue = parseClockTime(end);
  return startValue?.isValid() && endValue?.isValid() ? [startValue, endValue] : fallback;
}

function formatClockText(value?: string | null) {
  return value ? value.slice(0, 5) : "";
}

function stripCourseDateSuffix(value?: string | null) {
  return (value || "").replace(COURSE_DATE_SUFFIX_PATTERN, "");
}

function buildGeneratedCourseName(certificateShortName?: string, siteName?: string, classDate?: Dayjs) {
  const dateText = classDate?.isValid() ? classDate.format("YYYYMMDD") : "yyyymmdd";
  return [certificateShortName || "证书简称", siteName || "站点", dateText].join("-");
}

function mergeDateAndTime(classDate: Dayjs, clockTime: Dayjs) {
  return classDate.hour(clockTime.hour()).minute(clockTime.minute()).second(0).millisecond(0);
}

/**
 * Render the education schedule management page based on the P0 schedule prototype.
 */
function ScheduleManagementPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [filterForm] = Form.useForm<FilterValues>();
  const [scheduleForm] = Form.useForm<ScheduleFormValues>();
  const [items, setItems] = useState<EducationScheduleItem[]>([]);
  const [siteOptions, setSiteOptions] = useState<EducationSiteOption[]>([]);
  const [teacherItems, setTeacherItems] = useState<EducationTeacherItem[]>([]);
  const [certificateOptions, setCertificateOptions] = useState<CertificateOptionItem[]>([]);
  const [stats, setStats] = useState<ScheduleStats>(DEFAULT_STATS);
  const [loading, setLoading] = useState(false);
  const [calendarLoading, setCalendarLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingItem, setEditingItem] = useState<EducationScheduleItem | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [viewMode, setViewMode] = useState<ViewMode>("calendar");
  const [calendarDate, setCalendarDate] = useState(() => dayjs());
  const [calendarItems, setCalendarItems] = useState<EducationScheduleItem[]>([]);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [dateQuickFilter, setDateQuickFilter] = useState<DateQuickFilter | undefined>("all");

  const siteSelectOptions = useMemo(
    () => siteOptions.map((item) => ({ label: item.siteName, value: item.id })),
    [siteOptions],
  );

  const teacherSelectOptions = useMemo(
    () => teacherItems.map((item) => ({ label: item.teacherName, value: String(item.id) })),
    [teacherItems],
  );

  const certificateSelectOptions = useMemo(
    () => certificateOptions.map((item) => {
      const shortName = item.certificateShortName || item.certificateName;
      return { label: `${shortName}（${item.certificateName}）`, value: shortName };
    }),
    [certificateOptions],
  );
  const watchedCertificateShortName = Form.useWatch("certificateShortName", scheduleForm);
  const watchedSiteId = Form.useWatch("siteId", scheduleForm);
  const watchedClassDate = Form.useWatch("classDate", scheduleForm);
  const watchedSiteName = useMemo(
    () => siteOptions.find((item) => item.id === watchedSiteId)?.siteName,
    [siteOptions, watchedSiteId],
  );
  const generatedCourseName = buildGeneratedCourseName(watchedCertificateShortName, watchedSiteName, watchedClassDate);

  const calendarItemsByDate = useMemo(() => {
    const grouped = new Map<string, EducationScheduleItem[]>();
    calendarItems.forEach((item) => {
      const key = dayjs(item.startTime).format("YYYY-MM-DD");
      const rows = grouped.get(key) || [];
      rows.push(item);
      grouped.set(key, rows);
    });
    grouped.forEach((rows) => rows.sort((a, b) => dayjs(a.startTime).valueOf() - dayjs(b.startTime).valueOf()));
    return grouped;
  }, [calendarItems]);

  function buildScheduleQuery(values: FilterValues, options?: { dateRange?: [Dayjs, Dayjs]; page?: number; pageSize?: number }) {
    const dateRange = options?.dateRange ?? values.dateRange;
    return {
      keyword: values.keyword?.trim(),
      courseType: values.courseType,
      teacherName: values.teacherName?.trim(),
      siteId: values.siteId,
      status: values.status,
      startDate: dateRange?.[0]?.format("YYYY-MM-DD"),
      endDate: dateRange?.[1]?.format("YYYY-MM-DD"),
      page: options?.page ?? 1,
      pageSize: options?.pageSize ?? pageSize,
    };
  }

  function buildCalendarDateRange(values: FilterValues, targetMonth: Dayjs): [Dayjs, Dayjs] {
    const monthRange: [Dayjs, Dayjs] = [targetMonth.startOf("month").startOf("week"), targetMonth.endOf("month").endOf("week")];
    if (!values.dateRange) {
      return monthRange;
    }
    const start = values.dateRange[0].isAfter(monthRange[0]) ? values.dateRange[0] : monthRange[0];
    const end = values.dateRange[1].isBefore(monthRange[1]) ? values.dateRange[1] : monthRange[1];
    return [start, end];
  }

  async function loadSiteOptions() {
    try {
      const data = await fetchEducationSiteOptions();
      setSiteOptions(data);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "站点选项加载失败");
    }
  }

  async function loadTeacherOptions() {
    try {
      const data = await fetchEducationTeachers({ status: "ACTIVE", page: 1, pageSize: 100 });
      setTeacherItems(data.items);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "讲师选项加载失败");
    }
  }

  async function loadCertificateOptions() {
    try {
      setCertificateOptions(await fetchCertificateOptions());
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "证书选项加载失败");
    }
  }

  async function loadStats() {
    try {
      setStats(await fetchEducationScheduleStats());
    } catch {
      setStats(DEFAULT_STATS);
    }
  }

  async function loadSchedules(nextPage = page, nextPageSize = pageSize) {
    const values = filterForm.getFieldsValue();
    setLoading(true);
    try {
      const data = await fetchEducationSchedules(buildScheduleQuery(values, { page: nextPage, pageSize: nextPageSize }));
      setItems(data.items);
      setPage(data.page);
      setPageSize(data.pageSize);
      setTotal(data.total);
      void loadStats();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "排课列表加载失败");
    } finally {
      setLoading(false);
    }
  }

  async function loadCalendarSchedules(targetMonth = calendarDate) {
    const values = filterForm.getFieldsValue();
    const dateRange = buildCalendarDateRange(values, targetMonth);
    setCalendarLoading(true);
    try {
      const firstPage = await fetchEducationSchedules(buildScheduleQuery(values, { dateRange, page: 1, pageSize: CALENDAR_PAGE_SIZE }));
      let allItems = firstPage.items;
      const maxPage = Math.ceil(firstPage.total / CALENDAR_PAGE_SIZE);
      if (maxPage > 1) {
        const restPages = await Promise.all(
          Array.from({ length: maxPage - 1 }, (_, index) =>
            fetchEducationSchedules(buildScheduleQuery(values, { dateRange, page: index + 2, pageSize: CALENDAR_PAGE_SIZE })),
          ),
        );
        allItems = allItems.concat(restPages.flatMap((item) => item.items));
      }
      setCalendarItems(allItems);
      void loadStats();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "排课日历加载失败");
    } finally {
      setCalendarLoading(false);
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
      void loadSchedules(1, pageSize);
      void loadCalendarSchedules(calendarDate);
      return;
    }
    const dateRange = getQuickDateRange(nextFilter);
    filterForm.setFieldsValue({ dateRange });
    setDateQuickFilter(nextFilter);
    setCalendarDate(dateRange[0]);
    void loadSchedules(1, pageSize);
    void loadCalendarSchedules(dateRange[0]);
  }

  useEffect(() => {
    void loadSiteOptions();
    void loadTeacherOptions();
    void loadCertificateOptions();
    void loadStats();
    void loadSchedules(1, pageSize);
    void loadCalendarSchedules(calendarDate);
  }, []);

  function getTeacherByKey(teacherKey?: string) {
    return teacherItems.find((item) => String(item.id) === teacherKey);
  }

  function getTeacherKey(record: EducationScheduleItem) {
    const matched = teacherItems.find((item) => {
      if (record.teacherId && item.userId === record.teacherId) {
        return true;
      }
      return !record.teacherId && record.teacherName && item.teacherName === record.teacherName;
    });
    return matched ? String(matched.id) : undefined;
  }

  function openCreateModal(date?: Dayjs) {
    const defaultRange = date
      ? [date.hour(9).minute(0).second(0).millisecond(0), date.hour(17).minute(30).second(0).millisecond(0)]
      : undefined;
    setEditingItem(null);
    scheduleForm.resetFields();
    scheduleForm.setFieldsValue({
      courseType: "OFFLINE",
      certificateShortName: undefined,
      teacherKey: undefined,
      teacherId: undefined,
      teacherName: undefined,
      classDate: date,
      dailyTimeRange: defaultRange ? [defaultRange[0], defaultRange[1]] : DEFAULT_DAILY_TIME_RANGE,
      morningSignRange: DEFAULT_MORNING_SIGN_RANGE,
      afternoonSignRange: DEFAULT_AFTERNOON_SIGN_RANGE,
      status: "CONFIRMED",
      bookedCount: 0,
    });
    setModalOpen(true);
  }

  function openEditModal(record: EducationScheduleItem) {
    const matchedTeacherKey = getTeacherKey(record);
    setEditingItem(record);
    scheduleForm.setFieldsValue({
      courseName: record.courseName,
      certificateShortName: record.certificateShortName || stripCourseDateSuffix(record.courseName),
      courseType: record.courseType,
      teacherKey: matchedTeacherKey,
      teacherId: record.teacherId,
      teacherName: matchedTeacherKey ? record.teacherName : undefined,
      siteId: record.siteId,
      classDate: dayjs(record.startTime),
      dailyTimeRange: [dayjs(record.startTime), dayjs(record.endTime)],
      morningSignRange: signRangeFromRecord(record.morningSignStartTime, record.morningSignEndTime, DEFAULT_MORNING_SIGN_RANGE),
      afternoonSignRange: signRangeFromRecord(record.afternoonSignStartTime, record.afternoonSignEndTime, DEFAULT_AFTERNOON_SIGN_RANGE),
      capacity: record.capacity,
      bookedCount: record.bookedCount,
      status: record.status,
      remark: record.remark,
    });
    setModalOpen(true);
  }

  async function submitSchedule() {
    setSaving(true);
    try {
      const values = await scheduleForm.validateFields();
      const selectedTeacher = getTeacherByKey(values.teacherKey);
      const startAt = mergeDateAndTime(values.classDate!, values.dailyTimeRange![0]);
      const endAt = mergeDateAndTime(values.classDate!, values.dailyTimeRange![1]);
      const siteName = siteOptions.find((item) => item.id === values.siteId)?.siteName;
      const payload: EducationSchedulePayload = {
        courseName: buildGeneratedCourseName(values.certificateShortName, siteName, values.classDate),
        certificateShortName: values.certificateShortName,
        courseType: values.courseType,
        teacherId: selectedTeacher?.userId,
        teacherName: selectedTeacher?.teacherName ?? values.teacherName,
        siteId: values.siteId,
        startTime: startAt.toISOString(),
        endTime: endAt.toISOString(),
        morningSignStartTime: values.morningSignRange![0].format("HH:mm:ss"),
        morningSignEndTime: values.morningSignRange![1].format("HH:mm:ss"),
        afternoonSignStartTime: values.afternoonSignRange![0].format("HH:mm:ss"),
        afternoonSignEndTime: values.afternoonSignRange![1].format("HH:mm:ss"),
        capacity: values.capacity,
        bookedCount: values.bookedCount ?? 0,
        status: values.status,
        remark: values.remark,
      };
      if (editingItem) {
        await updateEducationSchedule(editingItem.id, payload);
      } else {
        await createEducationSchedule(payload);
      }
      messageApi.success("排课已保存");
      setModalOpen(false);
      setEditingItem(null);
      void loadSchedules(editingItem ? page : 1, pageSize);
      void loadCalendarSchedules(calendarDate);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存排课失败");
    } finally {
      setSaving(false);
    }
  }

  async function removeSchedule(record: EducationScheduleItem) {
    try {
      await deleteEducationSchedule(record.id);
      messageApi.success("排课已删除");
      void loadSchedules(1, pageSize);
      void loadCalendarSchedules(calendarDate);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "删除排课失败");
    }
  }

  function renderScheduleDetail(record: EducationScheduleItem) {
    return (
      <div className="w-[320px]">
        <div className="mb-3 flex items-start justify-between gap-3">
          <div>
            <div className="text-base font-semibold text-slate-900">{record.courseName}</div>
            <div className="mt-1 text-xs text-slate-500">{formatDate(record.startTime)}</div>
          </div>
          {statusTag(record.status)}
        </div>
        <Descriptions size="small" column={1} labelStyle={{ width: 76 }} contentStyle={{ color: "#0f172a" }}>
          <Descriptions.Item label="课程类型">{COURSE_TYPE_LABELS[record.courseType]}</Descriptions.Item>
          <Descriptions.Item label="上课时间">
            {formatTime(record.startTime)} - {formatTime(record.endTime)}
          </Descriptions.Item>
          <Descriptions.Item label="上午签到">
            {formatClockText(record.morningSignStartTime)} - {formatClockText(record.morningSignEndTime)}
          </Descriptions.Item>
          <Descriptions.Item label="下午签到">
            {formatClockText(record.afternoonSignStartTime)} - {formatClockText(record.afternoonSignEndTime)}
          </Descriptions.Item>
          <Descriptions.Item label="讲师">{record.teacherName || "-"}</Descriptions.Item>
          <Descriptions.Item label="站点">{record.siteName || "-"}</Descriptions.Item>
          <Descriptions.Item label="预约人数">
            {record.bookedCount ?? 0}/{record.capacity ?? "-"}
          </Descriptions.Item>
          <Descriptions.Item label="备注">{record.remark || "-"}</Descriptions.Item>
        </Descriptions>
        <div className="mt-3 flex justify-end gap-2">
          <PermissionControl permission="education:schedule:update">
            <Button size="small" color="default" variant="filled" onClick={() => openEditModal(record)}>
              修改
            </Button>
          </PermissionControl>
        </div>
      </div>
    );
  }

  function renderCalendarCell(date: Dayjs) {
    const dateKey = date.format("YYYY-MM-DD");
    const dayItems = calendarItemsByDate.get(dateKey) || [];
    const isCurrentMonth = date.month() === calendarDate.month();
    const isToday = date.isSame(dayjs(), "day");
    return (
      <div
        className={`min-h-[118px] cursor-pointer px-2 py-2 transition hover:bg-sky-50 ${isCurrentMonth ? "bg-white" : "bg-slate-50"}`}
        onClick={() => openCreateModal(date)}
      >
        <div className="mb-2 flex items-center justify-between">
          <span className={`text-sm ${isCurrentMonth ? "text-slate-900" : "text-slate-400"}`}>{date.date()}</span>
          {isToday ? <Tag color="blue" className="mr-0">今天</Tag> : null}
        </div>
        <div className="space-y-1">
          {dayItems.slice(0, 4).map((item) => (
            <Popover key={item.id} trigger={["hover", "focus"]} placement="rightTop" content={renderScheduleDetail(item)}>
              <button
                type="button"
                className="schedule-calendar-course block h-7 w-full truncate rounded-[4px] border px-2 text-left text-xs transition"
                style={getCourseNameColorStyle(item.courseName)}
                onClick={(event) => {
                  event.stopPropagation();
                  openEditModal(item);
                }}
              >
                {getCalendarCourseTitle(item)}
              </button>
            </Popover>
          ))}
          {dayItems.length > 4 ? <div className="text-xs text-slate-500">还有 {dayItems.length - 4} 节课程</div> : null}
        </div>
      </div>
    );
  }

  const columns: TableColumnsType<EducationScheduleItem> = [
    { title: "课程名称", dataIndex: "courseName", width: 190 },
    {
      title: "课程类型",
      dataIndex: "courseType",
      width: 110,
      render: (value: ScheduleCourseType) => courseTypeTag(value),
    },
    { title: "讲师", dataIndex: "teacherName", width: 100, render: (value) => value || "-" },
    { title: "站点", dataIndex: "siteName", width: 150, render: (value) => value || "-" },
    { title: "开始时间", dataIndex: "startTime", width: 170, render: (value) => formatDateTime(value) },
    { title: "结束时间", dataIndex: "endTime", width: 170, render: (value) => formatDateTime(value) },
    {
      title: "预约人数",
      key: "bookingCapacity",
      width: 120,
      render: (_, record) => `${record.bookedCount ?? 0}/${record.capacity ?? "-"}`,
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: ScheduleStatus) => statusTag(value),
    },
    { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value) => formatDateTime(value) },
    {
      title: "操作",
      key: "actions",
      width: 150,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="education:schedule:update">
            <Button size="small" color="default" variant="filled" onClick={() => openEditModal(record)}>
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl permission="education:schedule:delete">
            <Popconfirm title="确认删除该排课？" onConfirm={() => removeSchedule(record)}>
              <Button size="small" color="danger" variant="filled">
                删除
              </Button>
            </Popconfirm>
          </PermissionControl>
        </div>
      ),
    },
  ];

  function search() {
    void loadSchedules(1, pageSize);
    void loadCalendarSchedules(calendarDate);
  }

  function resetSearch() {
    filterForm.resetFields();
    setDateQuickFilter("all");
    void loadSchedules(1, pageSize);
    void loadCalendarSchedules(calendarDate);
  }

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="排课管理"
        actions={
          <PermissionControl permission="education:schedule:create">
            <Button type="primary" icon={<PlusOutlined />} onClick={() => openCreateModal()}>
              新增排课
            </Button>
          </PermissionControl>
        }
      />

      <div className="mb-5 grid grid-cols-1 gap-4 md:grid-cols-4">
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="今日课程" value={stats.todayCount} />
        </div>
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="全部课程" value={stats.totalCount} />
        </div>
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="待确认" value={stats.pendingCount} />
        </div>
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="启用站点" value={stats.activeSiteCount} />
        </div>
      </div>

      <Form form={filterForm} className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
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
          <Form.Item name="dateRange" label="排课日期" className="mb-0">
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

      <div className="prototype-table-card">
        <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <Segmented
            value={viewMode}
            onChange={(value) => {
              const nextMode = value as ViewMode;
              setViewMode(nextMode);
              if (nextMode === "calendar") {
                void loadCalendarSchedules(calendarDate);
              }
            }}
            options={[
              { label: "日历视图", value: "calendar" },
              { label: "列表视图", value: "list" },
            ]}
          />
          {viewMode === "calendar" ? (
            <Space wrap>
              <Button
                icon={<LeftOutlined />}
                onClick={() => {
                  const nextDate = calendarDate.subtract(1, "month");
                  setCalendarDate(nextDate);
                  void loadCalendarSchedules(nextDate);
                }}
              />
              <div className="min-w-[120px] text-center text-base font-semibold text-slate-900">
                {calendarDate.format("YYYY年M月")}
              </div>
              <Button
                icon={<RightOutlined />}
                onClick={() => {
                  const nextDate = calendarDate.add(1, "month");
                  setCalendarDate(nextDate);
                  void loadCalendarSchedules(nextDate);
                }}
              />
              <Button
                onClick={() => {
                  const nextDate = dayjs();
                  setCalendarDate(nextDate);
                  void loadCalendarSchedules(nextDate);
                }}
              >
                今天
              </Button>
            </Space>
          ) : null}
        </div>

        {viewMode === "calendar" ? (
          <Spin spinning={calendarLoading}>
            <Calendar
              className="schedule-calendar"
              value={calendarDate}
              mode="month"
              fullscreen
              headerRender={() => null}
              fullCellRender={(date) => renderCalendarCell(date)}
              onSelect={(date, info) => {
                if (info.source === "date") {
                  setCalendarDate(date);
                }
              }}
              onPanelChange={(date) => {
                setCalendarDate(date);
                void loadCalendarSchedules(date);
              }}
            />
          </Spin>
        ) : (
          <DataTable<EducationScheduleItem>
            rowKey="id"
            columns={columns}
            dataSource={items}
            loading={loading || calendarLoading}
            pagination={{ current: page, pageSize, total, showSizeChanger: true }}
            onChange={(pagination) => {
              void loadSchedules(pagination.current || 1, pagination.pageSize || 10);
            }}
          />
        )}
      </div>

      <Modal
        title={editingItem ? "编辑排课" : "新增排课"}
        open={modalOpen}
        confirmLoading={saving}
        onOk={submitSchedule}
        onCancel={() => {
          setModalOpen(false);
          setEditingItem(null);
        }}
        destroyOnHidden
        width={680}
      >
        <Form
          form={scheduleForm}
          layout="vertical"
          initialValues={{
            courseType: "OFFLINE",
            morningSignRange: DEFAULT_MORNING_SIGN_RANGE,
            afternoonSignRange: DEFAULT_AFTERNOON_SIGN_RANGE,
            dailyTimeRange: DEFAULT_DAILY_TIME_RANGE,
            status: "CONFIRMED",
            bookedCount: 0,
          }}
          onKeyDown={submitOnEnter(submitSchedule)}
        >
          <Form.Item name="certificateShortName" label="证书简称" rules={[{ required: true, message: "请选择证书简称" }, { max: 64, message: "证书简称不能超过64个字符" }]}>
            <Select
              allowClear
              options={certificateSelectOptions}
              placeholder="请选择证书简称"
              onChange={(value) => {
                scheduleForm.setFieldValue("courseName", buildGeneratedCourseName(value as string | undefined, watchedSiteName, watchedClassDate));
              }}
            />
          </Form.Item>
          <Form.Item label="课程名称">
            <Input value={generatedCourseName} disabled />
          </Form.Item>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Form.Item name="courseType" label="课程类型" rules={[{ required: true, message: "请选择课程类型" }]}>
              <Select options={COURSE_TYPE_OPTIONS} />
            </Form.Item>
            <Form.Item name="teacherKey" label="讲师" rules={[{ required: true, message: "请选择讲师" }]}>
              <Select
                allowClear
                options={teacherSelectOptions}
                placeholder="请选择讲师"
                onChange={(value) => {
                  const teacher = getTeacherByKey(value as string | undefined);
                  scheduleForm.setFieldsValue({
                    teacherId: teacher?.userId,
                    teacherName: teacher?.teacherName,
                  });
                }}
              />
            </Form.Item>
            <Form.Item name="teacherId" hidden>
              <Input />
            </Form.Item>
            <Form.Item name="teacherName" hidden rules={[{ max: 64, message: "讲师不能超过64个字符" }]}>
              <Input />
            </Form.Item>
          </div>
          <Form.Item name="siteId" label="站点" rules={[{ required: true, message: "请选择站点" }]}>
            <Select allowClear options={siteSelectOptions} placeholder="请选择站点" />
          </Form.Item>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Form.Item name="classDate" label="上课日期" rules={[{ required: true, message: "请选择上课日期" }]}>
              <DatePicker className="w-full" />
            </Form.Item>
            <Form.Item name="dailyTimeRange" label="每日上课时间" rules={[{ required: true, message: "请选择每日上课时间" }]}>
              <TimePicker.RangePicker format="HH:mm" className="w-full" />
            </Form.Item>
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Form.Item name="morningSignRange" label="上午签到时间段" rules={[{ required: true, message: "请选择上午签到时间段" }]}>
              <TimePicker.RangePicker format="HH:mm:ss" className="w-full" />
            </Form.Item>
            <Form.Item name="afternoonSignRange" label="下午签到时间段" rules={[{ required: true, message: "请选择下午签到时间段" }]}>
              <TimePicker.RangePicker format="HH:mm:ss" className="w-full" />
            </Form.Item>
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <Form.Item name="capacity" label="容量">
              <InputNumber min={0} max={100000} className="w-full" />
            </Form.Item>
            <Form.Item name="bookedCount" label="已预约人数" rules={[{ required: true, message: "请输入已预约人数" }]}>
              <InputNumber min={0} max={100000} className="w-full" />
            </Form.Item>
            <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
              <Select options={SCHEDULE_STATUS_OPTIONS} />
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

export default ScheduleManagementPage;
