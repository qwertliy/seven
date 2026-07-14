import { useEffect, useMemo, useState } from "react";
import { Text, View } from "@tarojs/components";
import AppPage from "@/components/AppPage";
import StudentPageHeader from "@/components/StudentPageHeader";
import StudentTabBar from "@/components/StudentTabBar";
import Toast from "@/components/Toast";
import {
  cancelStudentBooking,
  createStudentBooking,
  fetchStudentBookingSchedulesWithFilters,
  fetchStudentBookings,
  type StudentBookingRecord,
  type StudentBookingRightsSummary,
  type StudentBookingSchedule,
} from "@/api/service";
import { formatDateTime } from "@/utils/date";
import { getStorageText, showToast, STUDENT_PORTAL_SELECTED_ORDER_ID_KEY } from "@/utils/platform";

const COURSE_TYPE_LABELS: Record<string, string> = {
  OFFLINE: "实操",
  PRACTICE: "实操",
  THEORY: "理论",
  LIVE: "理论",
  TRAINING: "集训",
  REVIEW: "复习",
  ONE_TO_ONE: "辅导",
};

const STATUS_LABELS: Record<string, string> = {
  PENDING: "待确认",
  CONFIRMED: "已预约",
  COMPLETED: "已完成",
  CANCELLED: "已取消",
  REJECTED: "已拒绝",
  SCHEDULE_CANCELLED: "排课已取消",
};

type FilterState = {
  date?: string;
  siteId?: number;
  courseType?: string;
};

function formatLocalDate(date: Date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function bookingDateOptions() {
  const today = new Date();
  const tomorrow = new Date(today);
  tomorrow.setDate(today.getDate() + 1);
  const todayValue = formatLocalDate(today);
  const tomorrowValue = formatLocalDate(tomorrow);
  return [
    { label: "今天", value: todayValue, text: `今天 (${todayValue})` },
    { label: "明天", value: tomorrowValue, text: `明天 (${tomorrowValue})` },
  ];
}

function typeText(value?: string) {
  return COURSE_TYPE_LABELS[value || ""] || value || "课程";
}

function typeClass(value?: string) {
  const label = typeText(value);
  if (label.includes("实操")) return "practice";
  if (label.includes("理论")) return "theory";
  if (label.includes("集训")) return "training";
  if (label.includes("复习")) return "review";
  return "other";
}

function shortDateLabel(value?: string) {
  if (!value) return "时间待更新";
  const formatted = formatDateTime(value);
  return formatted ? `${formatted.slice(5, 10)} ${formatted.slice(11, 16)}` : "时间待更新";
}

function formatScheduleTime(item: { startTime?: string; endTime?: string }) {
  if (!item.startTime) return "时间待更新";
  const start = formatDateTime(item.startTime);
  const end = item.endTime ? formatDateTime(item.endTime).slice(11, 16) : "";
  return `${start.slice(5, 10)} ${start.slice(11, 16)}${end ? `-${end}` : ""}`;
}

function capacityText(item: StudentBookingSchedule) {
  if (!item.capacity) return "名额不限";
  const remaining = item.remainingCapacity ?? Math.max(0, item.capacity - (item.bookedCount || 0));
  return `剩余名额 ${remaining} / ${item.capacity}`;
}

function rightsLabel(rights?: StudentBookingRightsSummary | null) {
  if (!rights?.hasBookingRight) return "暂无约课权益";
  if (rights.isUnlimited) return "约课权益不限次";
  return `剩余 ${rights.remainingCount ?? 0} / ${rights.totalCount ?? 0} 次`;
}

type BookingRecordCardProps = {
  item: StudentBookingRecord;
  onCancel: (item: StudentBookingRecord) => void;
  onPlaceholder: (message: string) => void;
};

/** Render one student booking record card. */
function BookingRecordCard({ item, onCancel, onPlaceholder }: BookingRecordCardProps) {
  const isCancelled = item.status === "CANCELLED";

  return (
    <View className="booking-card booking-mine-card">
      <View className="booking-mine-head">
        <Text className="booking-mine-title">{item.courseName}</Text>
        <Text className={`booking-status ${item.status.toLowerCase()}`}>{item.statusText || STATUS_LABELS[item.status] || item.status}</Text>
      </View>
      <View className="booking-meta booking-mine-meta">
        <View className="booking-meta-line"><Text className="iconfont icon-shijian booking-meta-icon" /><Text>{formatScheduleTime(item)}</Text></View>
        <View className="booking-meta-line"><Text className="iconfont icon-_didian booking-meta-icon" /><Text>{item.siteName || "地点待更新"}</Text></View>
        <View className="booking-meta-line"><Text className="iconfont icon-shouke booking-meta-icon" /><Text>{item.teacherName || item.teacherNames?.join("、") || "老师待更新"}</Text></View>
      </View>
      {item.rejectReason ? <Text className="booking-note warn">拒绝原因：{item.rejectReason}</Text> : null}
      {!isCancelled ? (
        <>
          <View className="booking-mine-actions">
            <View className="booking-mine-action ghost" onClick={() => onPlaceholder("课节详情待接入")}>
              <Text>课节详情</Text>
            </View>
            {item.canCancel ? (
              <View className="booking-mine-action danger" onClick={() => onCancel(item)}>
                <Text>取消预约</Text>
              </View>
            ) : (
              <View className="booking-mine-action disabled">
                <Text>不可取消</Text>
              </View>
            )}
            <View className="booking-mine-action primary" onClick={() => onPlaceholder("扫码签到待接入")}>
              <Text>扫码签到</Text>
            </View>
          </View>
          <View className="booking-sign-tip">
            <Text className="iconfont icon-zhuyi booking-sign-tip-icon" />
            <Text>签到通道将于开课前 30 分钟开放，请到店后点扫码签到</Text>
          </View>
        </>
      ) : null}
    </View>
  );
}

/** Render the student booking page with tabs, filters and bottom detail sheet. */
function BookingPage() {
  const [initialLoading, setInitialLoading] = useState(true);
  const [listRefreshing, setListRefreshing] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");
  const [activeTab, setActiveTab] = useState<"available" | "mine">("available");
  const [filters, setFilters] = useState<FilterState>({});
  const [schedules, setSchedules] = useState<StudentBookingSchedule[]>([]);
  const [bookings, setBookings] = useState<StudentBookingRecord[]>([]);
  const [rights, setRights] = useState<StudentBookingRightsSummary | null>(null);
  const [filterOptions, setFilterOptions] = useState<{
    sites: Array<{ label: string; value: number }>;
    courseTypes: Array<{ label: string; value: string }>;
  }>({ sites: [], courseTypes: [] });
  const [selectedSchedule, setSelectedSchedule] = useState<StudentBookingSchedule | null>(null);
  const orderId = useMemo(() => Number(getStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY) || ""), []);
  const dateOptions = useMemo(() => bookingDateOptions(), []);

  function notify(message: string) {
    setToast(message);
    showToast(message);
  }

  function loadData(nextFilters = filters, options: { refreshFilterOptions?: boolean; showInitialLoading?: boolean } = {}) {
    const validOrderId = Number.isFinite(orderId) && orderId > 0 ? orderId : 0;
    if (!validOrderId) {
      setInitialLoading(false);
      setListRefreshing(false);
      setError("请先选择当前报名服务");
      return Promise.resolve();
    }
    if (options.showInitialLoading) {
      setInitialLoading(true);
    } else {
      setListRefreshing(true);
    }
    return Promise.all([fetchStudentBookingSchedulesWithFilters(validOrderId, nextFilters), fetchStudentBookings(validOrderId)])
      .then(([scheduleData, bookingData]) => {
        setSchedules(scheduleData.items || []);
        setRights(scheduleData.rightsSummary || scheduleData.rights || null);
        if (options.refreshFilterOptions) {
          setFilterOptions({
            sites: scheduleData.filters?.sites || [],
            courseTypes: scheduleData.filters?.courseTypes || [],
          });
        }
        setBookings(bookingData.items || []);
        setError("");
      })
      .catch((err: Error) => {
        setError(err.message || "约课数据加载失败");
      })
      .finally(() => {
        setInitialLoading(false);
        setListRefreshing(false);
      });
  }

  useEffect(() => {
    void loadData(filters, { refreshFilterOptions: true, showInitialLoading: true });
  }, []);

  function pickFilter(next: FilterState) {
    const merged = { ...filters, ...next };
    setFilters(merged);
    void loadData(merged);
  }

  function clearFilter(key: keyof FilterState) {
    const merged = { ...filters };
    delete merged[key];
    setFilters(merged);
    void loadData(merged);
  }

  function openDetail(item: StudentBookingSchedule) {
    if (!item.canBook) {
      notify(item.bookBlockReason || "当前课节不可预约");
      return;
    }
    setSelectedSchedule(item);
  }

  function submitBooking() {
    if (!selectedSchedule || submitting) return;
    setSubmitting(true);
    createStudentBooking(orderId, selectedSchedule.id)
      .then(() => {
        setSelectedSchedule(null);
        notify("预约已提交，等待教务确认");
        return loadData(filters);
      })
      .catch((err: Error) => notify(err.message || "预约提交失败"))
      .finally(() => setSubmitting(false));
  }

  function cancelBooking(item: StudentBookingRecord) {
    if (!item.canCancel || submitting) {
      notify(item.cancelTip || "当前预约不可取消");
      return;
    }
    setSubmitting(true);
    cancelStudentBooking(orderId, item.id, "学员端自主取消")
      .then(() => {
        notify(item.cancelWillRelease ? "已取消预约，约课权益已释放" : "已取消预约，本次约课权益已按规则消耗");
        return loadData(filters);
      })
      .catch((err: Error) => notify(err.message || "取消预约失败"))
      .finally(() => setSubmitting(false));
  }

  function showComingSoon(message: string) {
    notify(message);
  }

  const activeBookingCount = bookings.filter((item) => ["PENDING", "CONFIRMED"].includes(item.status)).length;
  const hasActiveFilters = Boolean(filters.date || filters.siteId || filters.courseType);

  return (
    <AppPage className="booking-page" showBack={false} title="约课">
      <Toast message={toast} />
      <View className="booking-shell">
        <View className="booking-top">
          <StudentPageHeader title="约课" />
        </View>

        <View className="booking-right-bar">
          <Text className="booking-right-name">约课权益</Text>
          <Text className="booking-right-summary">{rightsLabel(rights)}</Text>
        </View>

        <View className="booking-tabs">
          <View className={`booking-tab ${activeTab === "available" ? "active" : ""}`} onClick={() => setActiveTab("available")}>
            <Text>可约课程</Text>
          </View>
          <View className={`booking-tab ${activeTab === "mine" ? "active" : ""}`} onClick={() => setActiveTab("mine")}>
            <Text>我的预约</Text>
            {activeBookingCount ? <Text className="booking-tab-badge">{activeBookingCount}</Text> : null}
          </View>
        </View>

        {initialLoading ? <View className="student-empty">约课数据加载中...</View> : null}
        {!initialLoading && error ? <View className="student-empty error">{error}</View> : null}

        {!initialLoading && !error && activeTab === "available" ? (
          <View className="booking-pane">
            <View className="booking-filter-card">
              <View className="booking-filter-head">
                <View>
                  <Text className="booking-filter-title">筛选条件</Text>
                  <Text className="booking-filter-sub">快速找到合适课节</Text>
                </View>
                {hasActiveFilters ? (
                  <View className="booking-filter-reset" onClick={() => { setFilters({}); void loadData({}); }}>
                    <Text>重置</Text>
                  </View>
                ) : null}
              </View>

              <View className="booking-filter-row first">
                <Text className="booking-filter-label">日期</Text>
                <View className="booking-chip-row">
                  <View className={`booking-chip ${!filters.date ? "active" : ""}`} onClick={() => clearFilter("date")}>
                    <Text>全部</Text>
                  </View>
                  {dateOptions.map((item) => (
                    <View key={item.value} className={`booking-chip ${filters.date === item.value ? "active" : ""}`} onClick={() => pickFilter({ date: item.value })}>
                      <Text>{item.text}</Text>
                    </View>
                  ))}
                </View>
              </View>

              <View className="booking-filter-row">
                <Text className="booking-filter-label">校区</Text>
                <View className="booking-chip-row">
                  <View className={`booking-chip ${!filters.siteId ? "active" : ""}`} onClick={() => clearFilter("siteId")}>
                    <Text>全部校区</Text>
                  </View>
                  {filterOptions.sites.map((item) => (
                    <View key={item.value} className={`booking-chip ${filters.siteId === item.value ? "active" : ""}`} onClick={() => pickFilter({ siteId: item.value })}>
                      <Text>{item.label}</Text>
                    </View>
                  ))}
                </View>
              </View>

              <View className="booking-filter-row">
                <Text className="booking-filter-label">类型</Text>
                <View className="booking-chip-row">
                  <View className={`booking-chip ${!filters.courseType ? "active" : ""}`} onClick={() => clearFilter("courseType")}>
                    <Text>全部</Text>
                  </View>
                  {filterOptions.courseTypes.map((item) => (
                    <View key={item.value} className={`booking-chip ${filters.courseType === item.value ? "active" : ""}`} onClick={() => pickFilter({ courseType: item.value })}>
                      <Text>{typeText(item.value)}</Text>
                    </View>
                  ))}
                </View>
              </View>
            </View>

            <View className="booking-list">
              {listRefreshing ? <View className="booking-list-refreshing"><Text>课程更新中...</Text></View> : null}
              {schedules.map((item) => (
                <View key={item.id} className="booking-card booking-schedule-card">
                  <View className="booking-schedule-main">
                    <View className="booking-schedule-info">
                      <Text className={`booking-type ${typeClass(item.courseType)}`}>{typeText(item.courseType)}</Text>
                      <Text className="booking-card-title">{item.courseName}</Text>
                    </View>
                    <View className="booking-course-cover">
                      <View className="booking-cover-board">
                        <View className="booking-cover-line long" />
                        <View className="booking-cover-line" />
                        <View className="booking-cover-dot-row">
                          <View />
                          <View />
                          <View />
                        </View>
                      </View>
                    </View>
                  </View>

                  <View className="booking-meta">
                    <View className="booking-meta-line"><Text className="iconfont icon-shijian booking-meta-icon" /><Text>{formatScheduleTime(item)}</Text></View>
                    <View className="booking-meta-line"><Text className="iconfont icon-_didian booking-meta-icon" /><Text>{item.siteName || "地点待更新"}</Text></View>
                    <View className="booking-meta-line"><Text className="iconfont icon-shouke booking-meta-icon" /><Text>讲师：{item.teacherName || item.teacherNames?.join("、") || "老师待更新"}</Text></View>
                  </View>
                  <View className="booking-footer">
                    <View className="booking-footer-copy">
                      <Text className="booking-capacity">{capacityText(item)}</Text>
                      <Text className={item.canBook ? "booking-rights ok" : "booking-rights bad"}>{item.canBook ? "权益充足 · 可预约" : item.bookBlockReason || "不可预约"}</Text>
                    </View>
                    <View className={`booking-action ${item.canBook ? "" : "disabled"}`} onClick={() => openDetail(item)}>
                      <Text>{item.canBook ? "预约" : "不可约"}</Text>
                    </View>
                  </View>
                </View>
              ))}
              {schedules.length === 0 ? <View className="student-empty"><Text className="student-empty-title">{rights?.emptyReason || "暂无可约课程"}</Text></View> : null}
            </View>
          </View>
        ) : null}

        {!initialLoading && !error && activeTab === "mine" ? (
          <View className="booking-list mine">
            {bookings.map((item) => (
              <BookingRecordCard key={item.id} item={item} onCancel={cancelBooking} onPlaceholder={showComingSoon} />
            ))}
            {bookings.length === 0 ? <View className="student-empty"><Text className="student-empty-title">暂无预约记录</Text></View> : null}
          </View>
        ) : null}
      </View>

      {selectedSchedule ? (
        <View className="booking-sheet-mask" onClick={() => setSelectedSchedule(null)}>
          <View className="booking-sheet" onClick={(event) => event.stopPropagation()}>
            <View className="booking-sheet-head">
              <Text className="booking-sheet-title">课节详情</Text>
              <Text className="booking-sheet-close" onClick={() => setSelectedSchedule(null)}>×</Text>
            </View>
            <View className="booking-sheet-body">
              <View className="booking-card-head compact">
                <Text className={`booking-type ${typeClass(selectedSchedule.courseType)}`}>{typeText(selectedSchedule.courseType)}</Text>
                <Text className="booking-card-title">{selectedSchedule.courseName}</Text>
              </View>
              <View className="booking-detail-row"><Text>上课时间</Text><Text>{formatScheduleTime(selectedSchedule)}</Text></View>
              <View className="booking-detail-row"><Text>校区地点</Text><Text>{selectedSchedule.siteName || "地点待更新"}</Text></View>
              <View className="booking-detail-row"><Text>授课老师</Text><Text>{selectedSchedule.teacherName || selectedSchedule.teacherNames?.join("、") || "老师待更新"}</Text></View>
              <View className="booking-detail-row"><Text>课节类型</Text><Text>{typeText(selectedSchedule.courseType)}课</Text></View>
              <View className="booking-capacity-block">
                <View className="booking-capacity-head">
                  <Text>课节容量</Text>
                  <Text>{capacityText(selectedSchedule)}</Text>
                </View>
                <View className="booking-progress"><View style={{ width: `${selectedSchedule.capacity ? Math.min(100, ((selectedSchedule.bookedCount || 0) / selectedSchedule.capacity) * 100) : 20}%` }} /></View>
              </View>
              <View className="booking-rule-box">
                <Text className="booking-rule-title">约课规则</Text>
                <Text>· 提交预约后等待教务确认，确认前占用 1 次约课权益</Text>
                <Text>· 开课前 {rights?.freeCancelBeforeHours || 24} 小时及以上取消，将释放本次约课权益</Text>
                <Text>· 不足 {rights?.freeCancelBeforeHours || 24} 小时取消或缺课，将按规则消耗次数</Text>
              </View>
              <View className="booking-rule-box blue">
                <Text className="booking-rule-title">权益校验</Text>
                <Text>✓ {rightsLabel(rights)}</Text>
                <Text>✓ 本次预约将冻结 1 次约课权益</Text>
                <Text>✓ 免费取消截止：{shortDateLabel(selectedSchedule.cancelDeadlineAt || undefined)}</Text>
              </View>
            </View>
            <View className="booking-sheet-foot">
              <View className={`booking-submit ${submitting ? "disabled" : ""}`} onClick={submitBooking}>
                <Text>{submitting ? "提交中..." : "确认预约（占用 1 次约课）"}</Text>
              </View>
            </View>
          </View>
        </View>
      ) : null}

      <StudentTabBar active="mine" />
    </AppPage>
  );
}

export default BookingPage;
