import { useEffect, useMemo, useState, type Key } from "react";
import { Button, DatePicker, Descriptions, Drawer, Form, Input, Modal, Statistic, Tag, message, type TableColumnsType } from "antd";
import type { Dayjs } from "dayjs";
import { Bell, CalendarPlus, CheckCircle2, RefreshCw, Search, XCircle } from "lucide-react";
import {
  batchConfirmEducationBookings,
  cancelEducationBooking,
  confirmEducationBooking,
  createEducationBooking,
  fetchEducationBookings,
  fetchEducationBookingScheduleOptions,
  fetchEducationBookingStudentOptions,
  fetchEducationSiteOptions,
  sendEducationBookingRescheduleNotice,
  type BookingRecordStatus,
  type EducationBookingRecord,
  type EducationBookingStudentOption,
  type EducationBookingStats,
  type EducationScheduleItem,
  type EducationSiteOption,
  type ScheduleCourseType,
} from "@/api/booking";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import { formatDateTimeSecond, formatPrintDate, formatPrintTime } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  courseType?: ScheduleCourseType;
  teacherName?: string;
  siteId?: number;
  status?: BookingRecordStatus;
  dateRange?: [Dayjs, Dayjs];
  submittedRange?: [Dayjs, Dayjs];
};

type HandleAction = "confirm" | "cancel" | "reschedule";

type ManualBookingFormValues = {
  studentId: number;
  scheduleId: number;
  remark?: string;
};

type RescheduleFormValues = {
  targetScheduleId?: number;
  handleRemark?: string;
};

const COURSE_TYPE_LABELS: Record<ScheduleCourseType, string> = {
  OFFLINE: "线下实操",
  LIVE: "直播课",
  ONE_TO_ONE: "一对一辅导",
};

const BOOKING_STATUS_LABELS: Record<BookingRecordStatus, string> = {
  PENDING: "待确认",
  CONFIRMED: "已确认",
  COMPLETED: "已完成",
  CANCELLED: "已取消",
};

const BOOKING_STATUS_COLORS: Record<BookingRecordStatus, string> = {
  PENDING: "warning",
  CONFIRMED: "success",
  COMPLETED: "processing",
  CANCELLED: "default",
};

const COURSE_TYPE_OPTIONS = [
  { label: "线下实操", value: "OFFLINE" },
  { label: "直播课", value: "LIVE" },
  { label: "一对一辅导", value: "ONE_TO_ONE" },
];

const COURSE_TYPE_COLORS: Record<ScheduleCourseType, string> = {
  OFFLINE: "blue",
  LIVE: "green",
  ONE_TO_ONE: "purple",
};

const BOOKING_STATUS_OPTIONS = [
  { label: "待确认", value: "PENDING" },
  { label: "已确认", value: "CONFIRMED" },
  { label: "已完成", value: "COMPLETED" },
  { label: "已取消", value: "CANCELLED" },
];

const EMPTY_STATS: EducationBookingStats = {
  todayCount: 0,
  pendingCount: 0,
  confirmedCount: 0,
  completedCount: 0,
  cancelledCount: 0,
};

function textOrEmpty(value?: string | number | null) {
  return value === undefined || value === null ? "" : String(value);
}

function normalizeCompareText(value?: string | null) {
  return (value || "").trim();
}

function buildBookingTime(record: EducationBookingRecord) {
  return `${formatPrintDate(record.startTime)} ${formatPrintTime(record.startTime)} - ${formatPrintTime(record.endTime)}`;
}

function buildTimeRange(startTime?: string, endTime?: string) {
  if (!startTime || !endTime) {
    return "";
  }
  return `${formatPrintDate(startTime)} ${formatPrintTime(startTime)} - ${formatPrintTime(endTime)}`;
}

function buildScheduleTime(record: EducationScheduleItem) {
  return `${formatPrintDate(record.startTime)} ${formatPrintTime(record.startTime)} - ${formatPrintTime(record.endTime)}`;
}

function buildTeacherText(record: { teacherName?: string; teacherNames?: string[] }) {
  return record.teacherNames?.length ? record.teacherNames.join("、") : textOrEmpty(record.teacherName) || "未指定讲师";
}

function buildScheduleOptionLabel(record: EducationScheduleItem) {
  const teacherText = buildTeacherText(record);
  const capacityText = record.capacity === undefined || record.capacity === null ? "不限容量" : `${record.bookedCount}/${record.capacity}`;
  return `${record.courseName}｜${formatPrintDate(record.startTime)} ${formatPrintTime(record.startTime)} - ${formatPrintTime(record.endTime)}｜${record.siteName || "未指定站点"}｜${teacherText}｜${capacityText}`;
}

function statusTag(value: BookingRecordStatus) {
  return <Tag color={BOOKING_STATUS_COLORS[value]}>{BOOKING_STATUS_LABELS[value] || value}</Tag>;
}

function courseTypeTag(value: ScheduleCourseType) {
  return <Tag color={COURSE_TYPE_COLORS[value]}>{COURSE_TYPE_LABELS[value] || value}</Tag>;
}

function buildQuery(values: FilterValues, nextPage: number, nextPageSize: number) {
  return {
    keyword: values.keyword,
    courseType: values.courseType,
    teacherName: values.teacherName,
    siteId: values.siteId,
    status: values.status,
    startDate: values.dateRange?.[0]?.format("YYYY-MM-DD"),
    endDate: values.dateRange?.[1]?.format("YYYY-MM-DD"),
    submittedStartDate: values.submittedRange?.[0]?.format("YYYY-MM-DD"),
    submittedEndDate: values.submittedRange?.[1]?.format("YYYY-MM-DD"),
    page: nextPage,
    pageSize: nextPageSize,
  };
}

function BookingRecordPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [filterForm] = Form.useForm<FilterValues>();
  const [handleForm] = Form.useForm<{ handleRemark?: string }>();
  const [manualBookingForm] = Form.useForm<ManualBookingFormValues>();
  const [rescheduleForm] = Form.useForm<RescheduleFormValues>();
  const [items, setItems] = useState<EducationBookingRecord[]>([]);
  const [stats, setStats] = useState<EducationBookingStats>(EMPTY_STATS);
  const [siteOptions, setSiteOptions] = useState<EducationSiteOption[]>([]);
  const [studentOptions, setStudentOptions] = useState<EducationBookingStudentOption[]>([]);
  const [scheduleOptions, setScheduleOptions] = useState<EducationScheduleItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [studentOptionsLoading, setStudentOptionsLoading] = useState(false);
  const [scheduleOptionsLoading, setScheduleOptionsLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [selectedRowKeys, setSelectedRowKeys] = useState<Key[]>([]);
  const [detailRecord, setDetailRecord] = useState<EducationBookingRecord | null>(null);
  const [manualBookingOpen, setManualBookingOpen] = useState(false);
  const [manualBookingSubmitting, setManualBookingSubmitting] = useState(false);
  const [handleTarget, setHandleTarget] = useState<{ action: HandleAction; record?: EducationBookingRecord; batch?: boolean } | null>(null);
  const [rescheduleTarget, setRescheduleTarget] = useState<EducationBookingRecord | null>(null);
  const [handleSubmitting, setHandleSubmitting] = useState(false);
  const [rescheduleSubmitting, setRescheduleSubmitting] = useState(false);
  const selectedRescheduleScheduleId = Form.useWatch("targetScheduleId", rescheduleForm);
  const selectedRescheduleSchedule = useMemo(
    () => scheduleOptions.find((item) => item.id === selectedRescheduleScheduleId),
    [scheduleOptions, selectedRescheduleScheduleId],
  );

  const siteSelectOptions = useMemo(
    () => siteOptions.map((item) => ({ label: item.siteName, value: item.id })),
    [siteOptions],
  );

  const studentSelectOptions = useMemo(
    () => studentOptions.map((item) => ({ label: `${item.studentName}｜${item.phone || "无手机号"}｜${item.studentNo}`, value: item.id })),
    [studentOptions],
  );

  const scheduleSelectOptions = useMemo(
    () => scheduleOptions.map((item) => ({ label: buildScheduleOptionLabel(item), value: item.id })),
    [scheduleOptions],
  );

  const rescheduleScheduleSelectOptions = useMemo(() => {
    if (!rescheduleTarget) {
      return [];
    }
    const currentStartTime = new Date(rescheduleTarget.startTime).getTime();
    const currentCourseName = normalizeCompareText(rescheduleTarget.courseName);
    return scheduleOptions
      .filter((item) => {
        const itemStartTime = new Date(item.startTime).getTime();
        const hasCapacity = item.capacity === undefined || item.capacity === null || item.bookedCount < item.capacity;
        const isSameCourse = normalizeCompareText(item.courseName) === currentCourseName;
        return item.id !== rescheduleTarget.scheduleId && itemStartTime > currentStartTime && hasCapacity && isSameCourse;
      })
      .map((item) => ({ label: buildScheduleOptionLabel(item), value: item.id }));
  }, [rescheduleTarget, scheduleOptions]);

  async function loadItems(nextPage = page, nextPageSize = pageSize) {
    setLoading(true);
    try {
      const data = await fetchEducationBookings(buildQuery(filterForm.getFieldsValue(), nextPage, nextPageSize));
      setItems(data.items);
      setStats(data.stats || EMPTY_STATS);
      setPage(data.page);
      setPageSize(data.pageSize);
      setTotal(data.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "预约记录加载失败");
    } finally {
      setLoading(false);
    }
  }

  async function loadSiteOptions() {
    try {
      setSiteOptions(await fetchEducationSiteOptions());
    } catch (error) {
      messageApi.warning(error instanceof Error ? error.message : "站点选项加载失败");
    }
  }

  async function loadStudentOptions(keyword?: string) {
    setStudentOptionsLoading(true);
    try {
      setStudentOptions(await fetchEducationBookingStudentOptions({ keyword, pageSize: 10 }));
    } catch (error) {
      messageApi.warning(error instanceof Error ? error.message : "学员选项加载失败");
    } finally {
      setStudentOptionsLoading(false);
    }
  }

  async function loadScheduleOptions(keyword?: string, courseName?: string, nextPageSize = 10) {
    setScheduleOptionsLoading(true);
    try {
      setScheduleOptions(await fetchEducationBookingScheduleOptions({ keyword, courseName, pageSize: nextPageSize }));
    } catch (error) {
      messageApi.warning(error instanceof Error ? error.message : "课程选项加载失败");
    } finally {
      setScheduleOptionsLoading(false);
    }
  }

  function search() {
    setSelectedRowKeys([]);
    void loadItems(1, pageSize);
  }

  function resetSearch() {
    filterForm.resetFields();
    setSelectedRowKeys([]);
    void loadItems(1, 10);
  }

  function openHandleModal(action: HandleAction, record?: EducationBookingRecord, batch = false) {
    handleForm.resetFields();
    setHandleTarget({ action, record, batch });
  }

  function openManualBookingModal() {
    manualBookingForm.resetFields();
    setManualBookingOpen(true);
    void loadStudentOptions();
    void loadScheduleOptions();
  }

  function openRescheduleModal(record?: EducationBookingRecord) {
    const target = record || handleTarget?.record;
    if (!target) {
      return;
    }
    rescheduleForm.resetFields();
    setRescheduleTarget(target);
    void loadScheduleOptions(undefined, target.courseName, 50);
  }

  async function submitManualBooking() {
    const values = await manualBookingForm.validateFields();
    setManualBookingSubmitting(true);
    try {
      await createEducationBooking(values);
      messageApi.success("学员预约已提交");
      setManualBookingOpen(false);
      void loadItems(1, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "学员预约失败");
    } finally {
      setManualBookingSubmitting(false);
    }
  }

  async function submitHandle(overrideAction?: HandleAction) {
    if (!handleTarget) {
      return;
    }
    const action = overrideAction || handleTarget.action;
    const values = await handleForm.validateFields();
    if (action === "reschedule") {
      setRescheduleSubmitting(true);
    } else {
      setHandleSubmitting(true);
    }
    try {
      if (handleTarget.batch) {
        await batchConfirmEducationBookings(selectedRowKeys.map(Number), values.handleRemark);
        messageApi.success("批量确认完成");
      } else if (handleTarget.record && action === "confirm") {
        await confirmEducationBooking(handleTarget.record.id, values.handleRemark);
        messageApi.success("预约已确认");
      } else if (handleTarget.record && action === "cancel") {
        await cancelEducationBooking(handleTarget.record.id, values.handleRemark);
        messageApi.success("预约已取消");
      } else if (handleTarget.record && action === "reschedule") {
        openRescheduleModal(handleTarget.record);
        return;
      }
      setHandleTarget(null);
      setSelectedRowKeys([]);
      void loadItems(page, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "预约处理失败");
    } finally {
      if (action === "reschedule") {
        setRescheduleSubmitting(false);
      } else {
        setHandleSubmitting(false);
      }
    }
  }

  async function submitReschedule() {
    if (!rescheduleTarget) {
      return;
    }
    const values = await rescheduleForm.validateFields();
    setRescheduleSubmitting(true);
    try {
      await sendEducationBookingRescheduleNotice(rescheduleTarget.id, values.handleRemark, values.targetScheduleId);
      messageApi.success("改约已完成");
      setRescheduleTarget(null);
      setHandleTarget(null);
      setSelectedRowKeys([]);
      void loadItems(page, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "改约失败");
    } finally {
      setRescheduleSubmitting(false);
    }
  }

  useEffect(() => {
    void loadSiteOptions();
    void loadItems(1, 10);
  }, []);

  const columns: TableColumnsType<EducationBookingRecord> = [
    {
      title: "学员",
      dataIndex: "studentName",
      width: 180,
      render: (_, record) => <StudentProfilePopover studentId={record.studentId} name={record.studentName} phone={record.phone} maskPhone />,
    },
    { title: "预约课程", dataIndex: "courseName", width: 210 },
    { title: "预约类型", dataIndex: "courseType", width: 110, render: (value: ScheduleCourseType) => courseTypeTag(value) },
    { title: "讲师", dataIndex: "teacherName", width: 130, render: textOrEmpty },
    { title: "站点", dataIndex: "siteName", width: 150, render: textOrEmpty },
    { title: "预约时间", key: "bookingTime", width: 230, render: (_, record) => buildBookingTime(record) },
    { title: "状态", dataIndex: "status", width: 100, render: (value: BookingRecordStatus) => statusTag(value) },
    { title: "提交时间", dataIndex: "submittedAt", width: 170, render: (value) => formatDateTimeSecond(value, "") },
    { title: "权益状态", dataIndex: "entitlementStatus", width: 120, render: textOrEmpty },
    { title: "容量状态", dataIndex: "capacityStatus", width: 120, render: textOrEmpty },
    { title: "场地状态", dataIndex: "siteStatus", width: 120, render: textOrEmpty },
    {
      title: "操作",
      key: "actions",
      width: 240,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <Button size="small" color="default" variant="filled" onClick={() => setDetailRecord(record)}>
            详情
          </Button>
          {record.status === "PENDING" ? (
            <PermissionControl permission="education:booking-record:confirm">
              <Button size="small" color="default" variant="filled" onClick={() => openHandleModal("confirm", record)}>
                确认
              </Button>
            </PermissionControl>
          ) : null}
          {record.status === "PENDING" || record.status === "CONFIRMED" ? (
            <PermissionControl permission="education:booking-record:cancel">
              <Button size="small" color="danger" variant="filled" onClick={() => openHandleModal("cancel", record)}>
                取消
              </Button>
            </PermissionControl>
          ) : null}
          {record.status === "PENDING" ? (
            <PermissionControl permission="education:booking-record:reschedule-notice">
              <Button size="small" color="default" variant="filled" onClick={() => openRescheduleModal(record)}>
                改约
              </Button>
            </PermissionControl>
          ) : null}
        </div>
      ),
    },
  ];

  const handleTitleMap: Record<HandleAction, string> = {
    confirm: handleTarget?.batch ? "批量确认预约" : "确认预约",
    cancel: "取消预约",
    reschedule: "发送改约通知",
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="预约记录" />

      <div className="mb-5 grid grid-cols-1 gap-4 md:grid-cols-5">
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="今日预约" value={stats.todayCount} />
        </div>
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="待确认" value={stats.pendingCount} />
        </div>
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="已确认" value={stats.confirmedCount} />
        </div>
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="已完成" value={stats.completedCount} />
        </div>
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="已取消" value={stats.cancelledCount} />
        </div>
      </div>

      <div className="mb-4 flex flex-wrap items-center gap-3 rounded-[8px] bg-white p-4 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
        <Button icon={<RefreshCw size={16} />} onClick={() => loadItems(page, pageSize)}>
          刷新
        </Button>
        <PermissionControl permission="education:booking-record:create">
          <Button type="primary" icon={<CalendarPlus size={16} />} onClick={openManualBookingModal}>
            学员预约
          </Button>
        </PermissionControl>
        <PermissionControl permission="education:booking-record:confirm">
          <Button type="primary" icon={<CheckCircle2 size={16} />} disabled={!selectedRowKeys.length} onClick={() => openHandleModal("confirm", undefined, true)}>
            批量确认
          </Button>
        </PermissionControl>
      </div>

      <Form form={filterForm} className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3 xl:grid-cols-6">
          <Form.Item name="keyword" label="关键词" className="mb-0">
            <Input allowClear placeholder="学员 / 电话 / 课程" />
          </Form.Item>
          <Form.Item name="courseType" label="预约类型" className="mb-0">
            <Select allowClear options={COURSE_TYPE_OPTIONS} placeholder="全部类型" />
          </Form.Item>
          <Form.Item name="status" label="预约状态" className="mb-0">
            <Select allowClear options={BOOKING_STATUS_OPTIONS} placeholder="全部状态" />
          </Form.Item>
          <Form.Item name="siteId" label="站点" className="mb-0">
            <Select allowClear options={siteSelectOptions} placeholder="全部站点" />
          </Form.Item>
          <Form.Item name="teacherName" label="讲师" className="mb-0">
            <Input allowClear placeholder="讲师姓名" />
          </Form.Item>
          <Form.Item name="dateRange" label="预约日期" className="mb-0">
            <DatePicker.RangePicker className="w-full" />
          </Form.Item>
        </div>
        <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-3 xl:grid-cols-6">
          <Form.Item name="submittedRange" label="提交日期" className="mb-0 md:col-span-2">
            <DatePicker.RangePicker className="w-full" />
          </Form.Item>
          <div className="md:col-span-1 xl:col-span-4 flex flex-wrap items-end justify-end gap-3">
            <Button type="primary" icon={<Search size={16} />} onClick={search}>
              查询
            </Button>
            <Button icon={<RefreshCw size={16} />} onClick={resetSearch}>
              重置
            </Button>
          </div>
        </div>
      </Form>

      <div className="prototype-table-card">
        <DataTable<EducationBookingRecord>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          rowSelection={{
            selectedRowKeys,
            getCheckboxProps: (record) => ({ disabled: record.status !== "PENDING" }),
            onChange: setSelectedRowKeys,
          }}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          onChange={(pagination) => {
            void loadItems(pagination.current || 1, pagination.pageSize || 10);
          }}
        />
      </div>

      <Modal
        title="学员预约"
        width={680}
        open={manualBookingOpen}
        destroyOnClose
        confirmLoading={manualBookingSubmitting}
        okText="提交预约"
        cancelText="关闭"
        okButtonProps={{ icon: <CalendarPlus size={16} /> }}
        onOk={() => void submitManualBooking()}
        onCancel={() => setManualBookingOpen(false)}
      >
        <Form form={manualBookingForm} layout="vertical">
          <Form.Item name="studentId" label="预约学员" rules={[{ required: true, message: "请选择预约学员" }]}>
            <Select
              searchMode="remote"
              allowClear
              placeholder="搜索学员姓名 / 手机号 / 学员编号"
              options={studentSelectOptions}
              loading={studentOptionsLoading}
              onSearch={(value) => void loadStudentOptions(value)}
            />
          </Form.Item>
          <Form.Item name="scheduleId" label="预约课程" rules={[{ required: true, message: "请选择预约课程" }]}>
            <Select
              searchMode="remote"
              allowClear
              placeholder="搜索课程 / 站点 / 讲师"
              options={scheduleSelectOptions}
              loading={scheduleOptionsLoading}
              onSearch={(value) => void loadScheduleOptions(value)}
            />
          </Form.Item>
          <Form.Item name="remark" label="预约备注" rules={[{ max: 1000, message: "预约备注不能超过1000字" }]}>
            <Input.TextArea rows={4} placeholder="记录线下沟通、特殊安排或预约说明" />
          </Form.Item>
        </Form>
      </Modal>

      <Drawer
        title="预约详情"
        width={760}
        open={!!detailRecord}
        destroyOnClose
        placement="right"
        onClose={() => setDetailRecord(null)}
      >
        {detailRecord ? (
          <div className="space-y-4">
            <Descriptions column={2} bordered size="small">
              <Descriptions.Item label="学员姓名">{detailRecord.studentName}</Descriptions.Item>
              <Descriptions.Item label="预约类型">{courseTypeTag(detailRecord.courseType)}</Descriptions.Item>
              <Descriptions.Item label="预约状态">{statusTag(detailRecord.status)}</Descriptions.Item>
              <Descriptions.Item label="预约课程" span={2}>{detailRecord.courseName}</Descriptions.Item>
              <Descriptions.Item label="讲师">{textOrEmpty(detailRecord.teacherName)}</Descriptions.Item>
              <Descriptions.Item label="站点">{textOrEmpty(detailRecord.siteName)}</Descriptions.Item>
              <Descriptions.Item label="预约时间" span={2}>{buildBookingTime(detailRecord)}</Descriptions.Item>
              <Descriptions.Item label="提交时间">{formatDateTimeSecond(detailRecord.submittedAt, "")}</Descriptions.Item>
              <Descriptions.Item label="处理时间">{formatDateTimeSecond(detailRecord.handledAt, "")}</Descriptions.Item>
              <Descriptions.Item label="权益状态">{textOrEmpty(detailRecord.entitlementStatus)}</Descriptions.Item>
              <Descriptions.Item label="容量状态">{textOrEmpty(detailRecord.capacityStatus)}</Descriptions.Item>
              <Descriptions.Item label="场地状态">{textOrEmpty(detailRecord.siteStatus)}</Descriptions.Item>
              <Descriptions.Item label="改约通知">{formatDateTimeSecond(detailRecord.rescheduleNoticeSentAt, "")}</Descriptions.Item>
              <Descriptions.Item label="处理备注" span={2}>{textOrEmpty(detailRecord.handleRemark || detailRecord.remark)}</Descriptions.Item>
            </Descriptions>

            {detailRecord.rescheduleSnapshot?.before ? (
              <div className="rounded-[8px] border border-slate-200 bg-white">
                <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
                  <div>
                    <div className="text-base font-semibold text-slate-900">改约前信息</div>
                    <div className="mt-1 text-xs text-slate-500">用于追溯本次预约改约前的课程安排</div>
                  </div>
                  <Tag color="default">改约前</Tag>
                </div>
                <Descriptions column={2} bordered={false} size="small" className="p-4">
                  <Descriptions.Item label="改约操作时间" span={2}>{formatDateTimeSecond(detailRecord.rescheduleSnapshot.rescheduledAt, "")}</Descriptions.Item>
                  <Descriptions.Item label="课程" span={2}>{textOrEmpty(detailRecord.rescheduleSnapshot.before.courseName)}</Descriptions.Item>
                  <Descriptions.Item label="时间" span={2}>{buildTimeRange(detailRecord.rescheduleSnapshot.before.startTime, detailRecord.rescheduleSnapshot.before.endTime)}</Descriptions.Item>
                  <Descriptions.Item label="讲师">{buildTeacherText(detailRecord.rescheduleSnapshot.before)}</Descriptions.Item>
                  <Descriptions.Item label="站点">{textOrEmpty(detailRecord.rescheduleSnapshot.before.siteName) || "未指定站点"}</Descriptions.Item>
                  <Descriptions.Item label="容量状态">{textOrEmpty(detailRecord.rescheduleSnapshot.before.capacityStatus) || "未获取"}</Descriptions.Item>
                  <Descriptions.Item label="场地状态">{textOrEmpty(detailRecord.rescheduleSnapshot.before.siteStatus) || "未获取"}</Descriptions.Item>
                </Descriptions>
              </div>
            ) : null}
          </div>
        ) : null}
      </Drawer>

      <Modal
        title={handleTarget ? handleTitleMap[handleTarget.action] : "处理预约"}
        width={720}
        open={!!handleTarget}
        destroyOnClose
        onCancel={() => {
          if (!handleSubmitting && !rescheduleSubmitting) {
            setHandleTarget(null);
          }
        }}
        footer={[
          <Button key="close" disabled={handleSubmitting || rescheduleSubmitting} onClick={() => setHandleTarget(null)}>
            关闭
          </Button>,
          handleTarget?.record && handleTarget.action === "confirm" ? (
            <PermissionControl key="reschedule" permission="education:booking-record:reschedule-notice">
              <Button
                icon={<Bell size={16} />}
                loading={rescheduleSubmitting}
                className="border-amber-500 bg-amber-500 text-white hover:!border-amber-500 hover:!bg-amber-500 hover:!text-white"
                onClick={() => openRescheduleModal(handleTarget.record)}
              >
                改约通知
              </Button>
            </PermissionControl>
          ) : null,
          <Button
            key="submit"
            type="primary"
            loading={handleSubmitting}
            icon={handleTarget?.action === "cancel" ? <XCircle size={16} /> : handleTarget?.action === "reschedule" ? <Bell size={16} /> : <CheckCircle2 size={16} />}
            onClick={() => void submitHandle()}
          >
            确认处理
          </Button>,
        ]}
      >
        {handleTarget?.record ? (
          <div className="mb-4 space-y-4">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              <div className="rounded-[8px] border border-slate-200 bg-slate-50 p-3">
                <div className="text-xs text-slate-500">学员</div>
                <StudentProfilePopover
                  className="mt-2"
                  studentId={handleTarget.record.studentId}
                  name={handleTarget.record.studentName}
                  phone={handleTarget.record.phone}
                  maskPhone
                />
              </div>
              <div className="rounded-[8px] border border-slate-200 bg-slate-50 p-3">
                <div className="text-xs text-slate-500">预约课程</div>
                <div className="mt-2 font-semibold text-slate-900">{handleTarget.record.courseName}</div>
              </div>
              <div className="rounded-[8px] border border-slate-200 bg-slate-50 p-3">
                <div className="text-xs text-slate-500">预约时间</div>
                <div className="mt-2 font-semibold text-slate-900">{buildBookingTime(handleTarget.record)}</div>
              </div>
            </div>

            <div className="rounded-[8px] border border-slate-200 bg-white">
              <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
                <div className="text-base font-semibold text-slate-900">确认依据</div>
                {statusTag(handleTarget.record.status)}
              </div>
              <div className="grid grid-cols-1 gap-4 px-5 py-5 md:grid-cols-3">
                <div>
                  <div className="text-xs text-slate-500">权益状态</div>
                  <div className="mt-2 font-medium text-slate-900">{textOrEmpty(handleTarget.record.entitlementStatus)}</div>
                </div>
                <div>
                  <div className="text-xs text-slate-500">班级容量</div>
                  <div className="mt-2 font-medium text-slate-900">{textOrEmpty(handleTarget.record.capacityStatus)}</div>
                </div>
                <div>
                  <div className="text-xs text-slate-500">场地状态</div>
                  <div className="mt-2 font-medium text-slate-900">{textOrEmpty(handleTarget.record.siteStatus)}</div>
                </div>
              </div>
            </div>
          </div>
        ) : null}
        <Form form={handleForm} layout="vertical">
          <Form.Item name="handleRemark" label="处理备注" rules={[{ max: 1000, message: "处理备注不能超过1000字" }]}>
            <Input.TextArea rows={4} placeholder="记录确认、取消或改约原因" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="改约课程"
        width={680}
        open={!!rescheduleTarget}
        destroyOnClose
        confirmLoading={rescheduleSubmitting}
        okText="确认改约"
        cancelText="关闭"
        okButtonProps={{ icon: <Bell size={16} />, disabled: !selectedRescheduleScheduleId }}
        onOk={() => void submitReschedule()}
        onCancel={() => {
          if (!rescheduleSubmitting) {
            setRescheduleTarget(null);
          }
        }}
      >
        {rescheduleTarget ? (
          <div className="mb-4 space-y-3">
            <div className="flex items-center justify-between">
              <div className="text-base font-semibold text-slate-900">当前预约信息</div>
              {statusTag(rescheduleTarget.status)}
            </div>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              <div className="rounded-[8px] border border-slate-200 bg-slate-50 p-3">
                <div className="text-xs text-slate-500">学员</div>
                <StudentProfilePopover
                  className="mt-2"
                  studentId={rescheduleTarget.studentId}
                  name={rescheduleTarget.studentName}
                  phone={rescheduleTarget.phone}
                  maskPhone
                />
              </div>
              <div className="rounded-[8px] border border-slate-200 bg-slate-50 p-3">
                <div className="text-xs text-slate-500">当前课程</div>
                <div className="mt-2 font-semibold text-slate-900">{rescheduleTarget.courseName}</div>
              </div>
              <div className="rounded-[8px] border border-slate-200 bg-slate-50 p-3">
                <div className="text-xs text-slate-500">改约前时间</div>
                <div className="mt-2 font-semibold text-slate-900">{buildBookingTime(rescheduleTarget)}</div>
              </div>
            </div>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              <div className="rounded-[8px] border border-slate-200 bg-white p-3">
                <div className="text-xs text-slate-500">当前站点</div>
                <div className="mt-2 font-medium text-slate-900">{textOrEmpty(rescheduleTarget.siteName) || "未指定站点"}</div>
              </div>
              <div className="rounded-[8px] border border-slate-200 bg-white p-3">
                <div className="text-xs text-slate-500">当前讲师</div>
                <div className="mt-2 font-medium text-slate-900">{buildTeacherText(rescheduleTarget)}</div>
              </div>
              <div className="rounded-[8px] border border-slate-200 bg-white p-3">
                <div className="text-xs text-slate-500">容量状态</div>
                <div className="mt-2 font-medium text-slate-900">{textOrEmpty(rescheduleTarget.capacityStatus) || "未获取"}</div>
              </div>
            </div>
          </div>
        ) : null}
        <Form form={rescheduleForm} layout="vertical">
          <Form.Item name="targetScheduleId" label="改约到课程" rules={[{ required: true, message: "请选择改约到课程" }]}>
            <Select
              searchMode="remote"
              allowClear
              placeholder="搜索后续有空的课程 / 站点 / 讲师"
              options={rescheduleScheduleSelectOptions}
              loading={scheduleOptionsLoading}
              notFoundContent="暂无后续可改约课程"
              onSearch={(value) => void loadScheduleOptions(value, rescheduleTarget?.courseName, 50)}
            />
          </Form.Item>
          {rescheduleTarget && selectedRescheduleSchedule ? (
            <div className="mb-4 rounded-[8px] border border-slate-200 bg-white">
              <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
                <div>
                  <div className="text-sm font-semibold text-slate-900">改约后变更确认</div>
                  <div className="mt-1 text-xs text-slate-500">{selectedRescheduleSchedule.courseName}</div>
                </div>
                <Tag color="success">改约后</Tag>
              </div>
              <div className="divide-y divide-slate-100">
                <div className="grid grid-cols-1 gap-3 px-4 py-3 md:grid-cols-[96px_1fr_1.15fr] md:items-center">
                  <div className="text-sm font-medium text-slate-800">改约时间</div>
                  <div>
                    <div className="text-xs text-slate-500">改约前</div>
                    <div className="mt-1 text-sm text-slate-600">{buildBookingTime(rescheduleTarget)}</div>
                  </div>
                  <div className="rounded-[8px] border border-emerald-200 bg-emerald-50 px-3 py-2">
                    <div className="text-xs font-medium text-emerald-700">改约后</div>
                    <div className="mt-1 font-semibold text-emerald-900">{buildScheduleTime(selectedRescheduleSchedule)}</div>
                  </div>
                </div>
                <div className="grid grid-cols-1 gap-3 px-4 py-3 md:grid-cols-[96px_1fr_1.15fr] md:items-center">
                  <div className="text-sm font-medium text-slate-800">讲师</div>
                  <div>
                    <div className="text-xs text-slate-500">改约前</div>
                    <div className="mt-1 text-sm text-slate-600">{buildTeacherText(rescheduleTarget)}</div>
                  </div>
                  <div className="rounded-[8px] border border-emerald-200 bg-emerald-50 px-3 py-2">
                    <div className="text-xs font-medium text-emerald-700">改约后</div>
                    <div className="mt-1 font-semibold text-emerald-900">{buildTeacherText(selectedRescheduleSchedule)}</div>
                  </div>
                </div>
                <div className="grid grid-cols-1 gap-3 px-4 py-3 md:grid-cols-[96px_1fr_1.15fr] md:items-center">
                  <div className="text-sm font-medium text-slate-800">站点</div>
                  <div>
                    <div className="text-xs text-slate-500">改约前</div>
                    <div className="mt-1 text-sm text-slate-600">{textOrEmpty(rescheduleTarget.siteName) || "未指定站点"}</div>
                  </div>
                  <div className="rounded-[8px] border border-emerald-200 bg-emerald-50 px-3 py-2">
                    <div className="text-xs font-medium text-emerald-700">改约后</div>
                    <div className="mt-1 font-semibold text-emerald-900">{textOrEmpty(selectedRescheduleSchedule.siteName) || "未指定站点"}</div>
                  </div>
                </div>
              </div>
            </div>
          ) : null}
          <Form.Item name="handleRemark" label="改约备注" rules={[{ max: 1000, message: "改约备注不能超过1000字" }]}>
            <Input.TextArea rows={4} placeholder="记录改约原因、沟通情况或特殊安排" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

export default BookingRecordPage;
