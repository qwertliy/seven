import { useEffect, useMemo, useState, type Key } from "react";
import { Button, DatePicker, Descriptions, Form, Input, Modal, Statistic, Tag, message, type TableColumnsType } from "antd";
import type { Dayjs } from "dayjs";
import { Bell, CheckCircle2, RefreshCw, Search, XCircle } from "lucide-react";
import {
  batchConfirmEducationBookings,
  cancelEducationBooking,
  confirmEducationBooking,
  fetchEducationBookings,
  fetchEducationSiteOptions,
  sendEducationBookingRescheduleNotice,
  type BookingRecordStatus,
  type EducationBookingRecord,
  type EducationBookingStats,
  type EducationSiteOption,
  type ScheduleCourseType,
} from "@/api/booking";
import DataTable from "@/components/DataTable";
import MaskedCopyText from "@/components/MaskedCopyText";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import { formatDateTimeSecond, formatTime } from "@/utils/date";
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

function buildBookingTime(record: EducationBookingRecord) {
  return `${formatDateTimeSecond(record.startTime, "")} - ${formatTime(record.endTime)}`;
}

function statusTag(value: BookingRecordStatus) {
  return <Tag color={BOOKING_STATUS_COLORS[value]}>{BOOKING_STATUS_LABELS[value] || value}</Tag>;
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
  const [items, setItems] = useState<EducationBookingRecord[]>([]);
  const [stats, setStats] = useState<EducationBookingStats>(EMPTY_STATS);
  const [siteOptions, setSiteOptions] = useState<EducationSiteOption[]>([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [selectedRowKeys, setSelectedRowKeys] = useState<Key[]>([]);
  const [detailRecord, setDetailRecord] = useState<EducationBookingRecord | null>(null);
  const [handleTarget, setHandleTarget] = useState<{ action: HandleAction; record?: EducationBookingRecord; batch?: boolean } | null>(null);
  const [handleSubmitting, setHandleSubmitting] = useState(false);

  const siteSelectOptions = useMemo(
    () => siteOptions.map((item) => ({ label: item.siteName, value: item.id })),
    [siteOptions],
  );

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

  async function submitHandle() {
    if (!handleTarget) {
      return;
    }
    const values = await handleForm.validateFields();
    setHandleSubmitting(true);
    try {
      if (handleTarget.batch) {
        await batchConfirmEducationBookings(selectedRowKeys.map(Number), values.handleRemark);
        messageApi.success("批量确认完成");
      } else if (handleTarget.record && handleTarget.action === "confirm") {
        await confirmEducationBooking(handleTarget.record.id, values.handleRemark);
        messageApi.success("预约已确认");
      } else if (handleTarget.record && handleTarget.action === "cancel") {
        await cancelEducationBooking(handleTarget.record.id, values.handleRemark);
        messageApi.success("预约已取消");
      } else if (handleTarget.record && handleTarget.action === "reschedule") {
        await sendEducationBookingRescheduleNotice(handleTarget.record.id, values.handleRemark);
        messageApi.success("改约通知已记录");
      }
      setHandleTarget(null);
      setSelectedRowKeys([]);
      void loadItems(page, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "预约处理失败");
    } finally {
      setHandleSubmitting(false);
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
    { title: "预约课程", dataIndex: "courseName", width: 210 },
    { title: "预约类型", dataIndex: "courseType", width: 110, render: (value: ScheduleCourseType) => COURSE_TYPE_LABELS[value] || value },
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
              <Button size="small" color="default" variant="filled" onClick={() => openHandleModal("reschedule", record)}>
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

      <Modal title="预约详情" width={760} open={!!detailRecord} destroyOnClose footer={null} onCancel={() => setDetailRecord(null)}>
        {detailRecord ? (
          <Descriptions column={2} bordered size="small">
            <Descriptions.Item label="学员姓名">{detailRecord.studentName}</Descriptions.Item>
            <Descriptions.Item label="联系电话">
              <MaskedCopyText value={detailRecord.phone} masked maskType="phone" tooltipTitle="点击复制联系电话" copySuccessMessage="联系电话已复制" />
            </Descriptions.Item>
            <Descriptions.Item label="预约状态">{statusTag(detailRecord.status)}</Descriptions.Item>
            <Descriptions.Item label="预约类型">{COURSE_TYPE_LABELS[detailRecord.courseType] || detailRecord.courseType}</Descriptions.Item>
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
        ) : null}
      </Modal>

      <Modal
        title={handleTarget ? handleTitleMap[handleTarget.action] : "处理预约"}
        width={560}
        open={!!handleTarget}
        destroyOnClose
        confirmLoading={handleSubmitting}
        okText="确认"
        cancelText="关闭"
        okButtonProps={{
          icon: handleTarget?.action === "cancel" ? <XCircle size={16} /> : handleTarget?.action === "reschedule" ? <Bell size={16} /> : <CheckCircle2 size={16} />,
        }}
        onOk={() => void submitHandle()}
        onCancel={() => setHandleTarget(null)}
      >
        {handleTarget?.record ? (
          <div className="mb-4 grid grid-cols-1 gap-3 rounded-[8px] border border-slate-100 bg-slate-50 p-3 text-sm md:grid-cols-3">
            <div>
              <div className="text-xs text-slate-500">学员</div>
              <div className="mt-1 font-medium text-slate-900">{handleTarget.record.studentName}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">预约课程</div>
              <div className="mt-1 font-medium text-slate-900">{handleTarget.record.courseName}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">预约状态</div>
              <div className="mt-1">{statusTag(handleTarget.record.status)}</div>
            </div>
          </div>
        ) : null}
        <Form form={handleForm} layout="vertical">
          <Form.Item name="handleRemark" label="处理备注" rules={[{ max: 1000, message: "处理备注不能超过1000字" }]}>
            <Input.TextArea rows={4} placeholder="记录确认、取消或改约原因" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

export default BookingRecordPage;
