import { useEffect, useMemo, useState } from "react";
import { Button, DatePicker, Descriptions, Drawer, Empty, Form, Input, Segmented, Spin, Statistic, Tag, message, type TableColumnsType } from "antd";
import { ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import type { Dayjs } from "dayjs";
import dayjs from "dayjs";
import DataTable from "@/components/DataTable";
import MaskedCopyText from "@/components/MaskedCopyText";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import {
  fetchEducationCheckins,
  fetchEducationSiteOptions,
  type EducationCheckinRecord,
  type EducationCheckinStats,
  type EducationSiteOption,
  type ScheduleCourseType,
  type ScheduleStatus,
  type TeachingPlanStudentAttendanceStatus,
} from "@/api/booking";
import { fetchTargetOperationLogs, type OperationLogItem } from "@/api/operationLogs";
import { formatDateTimeSecond, formatTime } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  courseType?: ScheduleCourseType;
  teacherName?: string;
  siteId?: number;
  signSource?: string;
  dateRange?: [Dayjs, Dayjs];
};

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

const ATTENDANCE_STATUS_LABELS: Record<TeachingPlanStudentAttendanceStatus, string> = {
  PENDING: "待签到",
  ATTENDED: "已出勤",
  ABSENT: "缺勤",
  LEAVE: "请假",
};

const SIGN_SOURCE_LABELS: Record<string, string> = {
  QRCODE: "扫码签到",
  MANUAL: "手动登记",
};

const COURSE_TYPE_OPTIONS = [
  { label: "线下实操", value: "OFFLINE" },
  { label: "直播课", value: "LIVE" },
  { label: "一对一辅导", value: "ONE_TO_ONE" },
];

const SIGN_SOURCE_OPTIONS = [
  { label: "扫码签到", value: "QRCODE" },
  { label: "手动登记", value: "MANUAL" },
];

const DATE_QUICK_FILTER_OPTIONS = [
  { label: "全部", value: "all" },
  { label: "日", value: "day" },
  { label: "周", value: "week" },
  { label: "月", value: "month" },
];

const EMPTY_STATS: EducationCheckinStats = {
  recordCount: 0,
  attendedCount: 0,
  qrcodeCount: 0,
  manualCount: 0,
};

function statusTag(value: TeachingPlanStudentAttendanceStatus) {
  const colorMap: Record<TeachingPlanStudentAttendanceStatus, string> = {
    PENDING: "default",
    ATTENDED: "success",
    ABSENT: "error",
    LEAVE: "processing",
  };
  return <Tag color={colorMap[value]}>{ATTENDANCE_STATUS_LABELS[value] || value}</Tag>;
}

function textOrEmpty(value?: string | number | null) {
  return value === undefined || value === null ? "" : String(value);
}

function buildClassTime(record: EducationCheckinRecord) {
  return `${formatDateTimeSecond(record.startTime, "")} - ${formatTime(record.endTime)}`;
}

function buildQuery(values: FilterValues, nextPage: number, nextPageSize: number) {
  return {
    keyword: values.keyword,
    courseType: values.courseType,
    teacherName: values.teacherName,
    siteId: values.siteId,
    signSource: values.signSource,
    startDate: values.dateRange?.[0]?.format("YYYY-MM-DD"),
    endDate: values.dateRange?.[1]?.format("YYYY-MM-DD"),
    page: nextPage,
    pageSize: nextPageSize,
  };
}

function OperationLogList({ loading, records }: { loading: boolean; records: OperationLogItem[] }) {
  if (loading) {
    return (
      <div className="flex justify-center py-6">
        <Spin />
      </div>
    );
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
            <span>操作类型：{record.operationType || ""}</span>
            <span>请求：{record.requestMethod || ""} {record.requestPath || ""}</span>
          </div>
        </div>
      ))}
    </div>
  );
}

function CheckinRecordPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [filterForm] = Form.useForm<FilterValues>();
  const [items, setItems] = useState<EducationCheckinRecord[]>([]);
  const [stats, setStats] = useState<EducationCheckinStats>(EMPTY_STATS);
  const [siteOptions, setSiteOptions] = useState<EducationSiteOption[]>([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [dateQuickFilter, setDateQuickFilter] = useState<DateQuickFilter>("all");
  const [detailRecord, setDetailRecord] = useState<EducationCheckinRecord | null>(null);
  const [operationLogs, setOperationLogs] = useState<OperationLogItem[]>([]);
  const [operationLogsLoading, setOperationLogsLoading] = useState(false);

  const siteSelectOptions = useMemo(
    () => siteOptions.map((item) => ({ label: item.siteName, value: item.id })),
    [siteOptions],
  );

  async function loadItems(nextPage = page, nextPageSize = pageSize) {
    setLoading(true);
    try {
      const data = await fetchEducationCheckins(buildQuery(filterForm.getFieldsValue(), nextPage, nextPageSize));
      setItems(data.items);
      setStats(data.stats || EMPTY_STATS);
      setPage(data.page);
      setPageSize(data.pageSize);
      setTotal(data.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "签到记录加载失败");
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

  function search() {
    void loadItems(1, pageSize);
  }

  function resetSearch() {
    filterForm.resetFields();
    setDateQuickFilter("all");
    void loadItems(1, 10);
  }

  function applyDateQuickFilter(value: string | number) {
    const nextValue = value as DateQuickFilter;
    setDateQuickFilter(nextValue);
    if (nextValue === "all") {
      filterForm.setFieldValue("dateRange", undefined);
      return;
    }
    const now = dayjs();
    const rangeMap: Record<Exclude<DateQuickFilter, "all">, [Dayjs, Dayjs]> = {
      day: [now.startOf("day"), now.endOf("day")],
      week: [now.startOf("week"), now.endOf("week")],
      month: [now.startOf("month"), now.endOf("month")],
    };
    filterForm.setFieldValue("dateRange", rangeMap[nextValue]);
  }

  useEffect(() => {
    void loadSiteOptions();
    void loadItems(1, 10);
  }, []);

  useEffect(() => {
    if (!detailRecord) {
      setOperationLogs([]);
      return;
    }
    setOperationLogsLoading(true);
    fetchTargetOperationLogs({
      targetType: "education_schedule_student",
      targetId: detailRecord.id,
      page: 1,
      pageSize: 20,
    })
      .then((data) => setOperationLogs(data.items))
      .catch((error) => {
        setOperationLogs([]);
        messageApi.warning(error instanceof Error ? error.message : "操作日志加载失败");
      })
      .finally(() => setOperationLogsLoading(false));
  }, [detailRecord, messageApi]);

  const columns: TableColumnsType<EducationCheckinRecord> = [
    { title: "签到ID", dataIndex: "recordNo", width: 150 },
    {
      title: "学员",
      dataIndex: "studentName",
      width: 180,
      render: (_, record) => <StudentProfilePopover studentId={record.studentId} name={record.studentName} phone={record.phone} maskPhone />,
    },
    {
      title: "联系电话",
      dataIndex: "phone",
      width: 140,
      render: (value) => (
        <MaskedCopyText
          value={value}
          masked
          maskType="phone"
          tooltipTitle="点击复制联系电话"
          copySuccessMessage="联系电话已复制"
          copyErrorMessage="复制联系电话失败"
        />
      ),
    },
    { title: "课程名称", dataIndex: "courseName", width: 180 },
    { title: "站点", dataIndex: "siteName", width: 150, render: textOrEmpty },
    { title: "授课老师", dataIndex: "teacherName", width: 120, render: textOrEmpty },
    { title: "课程类型", dataIndex: "courseType", width: 110, render: (value: ScheduleCourseType) => COURSE_TYPE_LABELS[value] || value },
    { title: "上课时间", key: "classTime", width: 230, render: (_, record) => buildClassTime(record) },
    { title: "上午签到时间", dataIndex: "morningSignTime", width: 170, render: (value) => formatDateTimeSecond(value, "") },
    { title: "下午签到时间", dataIndex: "afternoonSignTime", width: 170, render: (value) => formatDateTimeSecond(value, "") },
    { title: "签到方式", dataIndex: "signSource", width: 110, render: (value?: string) => (value ? SIGN_SOURCE_LABELS[value] || value : "") },
    { title: "签到状态", dataIndex: "attendanceStatus", width: 110, render: (value: TeachingPlanStudentAttendanceStatus) => statusTag(value) },
    { title: "课程状态", dataIndex: "scheduleStatus", width: 110, render: (value: ScheduleStatus) => SCHEDULE_STATUS_LABELS[value] || value },
    {
      title: "操作",
      key: "actions",
      width: 90,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <Button size="small" color="default" variant="filled" onClick={() => setDetailRecord(record)}>
            详情
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="签到记录"
        actions={
          <Button icon={<ReloadOutlined />} onClick={() => loadItems(page, pageSize)}>
            刷新
          </Button>
        }
      />

      <div className="mb-5 grid grid-cols-1 gap-4 md:grid-cols-4">
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="签到记录" value={stats.recordCount} />
        </div>
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="已出勤" value={stats.attendedCount} />
        </div>
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="扫码签到" value={stats.qrcodeCount} />
        </div>
        <div className="rounded-[8px] bg-white p-5 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
          <Statistic title="手动登记" value={stats.manualCount} />
        </div>
      </div>

      <Form form={filterForm} className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3 xl:grid-cols-6">
          <Form.Item name="keyword" label="关键词" className="mb-0">
            <Input allowClear placeholder="学员 / 电话 / 课程 / 站点" />
          </Form.Item>
          <Form.Item name="courseType" label="课程类型" className="mb-0">
            <Select allowClear options={COURSE_TYPE_OPTIONS} placeholder="全部类型" />
          </Form.Item>
          <Form.Item name="siteId" label="站点" className="mb-0">
            <Select allowClear options={siteSelectOptions} placeholder="全部站点" />
          </Form.Item>
          <Form.Item name="teacherName" label="授课老师" className="mb-0">
            <Input allowClear placeholder="老师姓名" />
          </Form.Item>
          <Form.Item name="signSource" label="签到方式" className="mb-0">
            <Select allowClear options={SIGN_SOURCE_OPTIONS} placeholder="全部方式" />
          </Form.Item>
          <Form.Item name="dateRange" label="上课日期" className="mb-0">
            <DatePicker.RangePicker className="w-full" onChange={() => setDateQuickFilter("all")} />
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
        <DataTable<EducationCheckinRecord>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          onChange={(pagination) => {
            void loadItems(pagination.current || 1, pagination.pageSize || 10);
          }}
        />
      </div>

      <Drawer title="签到详情" width={720} open={!!detailRecord} destroyOnClose onClose={() => setDetailRecord(null)}>
        {detailRecord ? (
          <div className="space-y-5">
            <Descriptions column={2} bordered size="small">
              <Descriptions.Item label="签到ID">{detailRecord.recordNo}</Descriptions.Item>
              <Descriptions.Item label="签到状态">{statusTag(detailRecord.attendanceStatus)}</Descriptions.Item>
              <Descriptions.Item label="学员姓名">{detailRecord.studentName}</Descriptions.Item>
              <Descriptions.Item label="联系电话">
                <MaskedCopyText
                  value={detailRecord.phone}
                  masked
                  maskType="phone"
                  tooltipTitle="点击复制联系电话"
                  copySuccessMessage="联系电话已复制"
                  copyErrorMessage="复制联系电话失败"
                />
              </Descriptions.Item>
              <Descriptions.Item label="学员编号">{textOrEmpty(detailRecord.studentNo)}</Descriptions.Item>
              <Descriptions.Item label="课程名称">{detailRecord.courseName}</Descriptions.Item>
              <Descriptions.Item label="站点">{textOrEmpty(detailRecord.siteName)}</Descriptions.Item>
              <Descriptions.Item label="授课老师">{textOrEmpty(detailRecord.teacherName)}</Descriptions.Item>
              <Descriptions.Item label="课程类型">{COURSE_TYPE_LABELS[detailRecord.courseType] || detailRecord.courseType}</Descriptions.Item>
              <Descriptions.Item label="课程状态">{SCHEDULE_STATUS_LABELS[detailRecord.scheduleStatus] || detailRecord.scheduleStatus}</Descriptions.Item>
              <Descriptions.Item label="上课时间" span={2}>{buildClassTime(detailRecord)}</Descriptions.Item>
              <Descriptions.Item label="上午签到时间">{formatDateTimeSecond(detailRecord.morningSignTime, "")}</Descriptions.Item>
              <Descriptions.Item label="下午签到时间">{formatDateTimeSecond(detailRecord.afternoonSignTime, "")}</Descriptions.Item>
              <Descriptions.Item label="签到方式">{detailRecord.signSource ? SIGN_SOURCE_LABELS[detailRecord.signSource] || detailRecord.signSource : ""}</Descriptions.Item>
              <Descriptions.Item label="备注">{textOrEmpty(detailRecord.remark)}</Descriptions.Item>
            </Descriptions>
            <div>
              <div className="mb-3 text-base font-semibold text-slate-900">操作日志</div>
              <OperationLogList loading={operationLogsLoading} records={operationLogs} />
            </div>
          </div>
        ) : null}
      </Drawer>
    </div>
  );
}

export default CheckinRecordPage;
