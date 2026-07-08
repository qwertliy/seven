import { useEffect, useMemo, useState } from "react";
import { Text, View } from "@tarojs/components";
import AppPage from "@/components/AppPage";
import StudentPageHeader from "@/components/StudentPageHeader";
import StudentTabBar from "@/components/StudentTabBar";
import Toast from "@/components/Toast";
import { fetchStudentBookingSchedules, fetchStudentBookings, type StudentBookingRecord, type StudentBookingSchedule } from "@/api/service";
import { formatDateTime } from "@/utils/date";
import { getStorageText, showToast, STUDENT_PORTAL_SELECTED_ORDER_ID_KEY } from "@/utils/platform";

const COURSE_TYPE_LABELS: Record<string, string> = {
  OFFLINE: "线下实操",
  LIVE: "直播课",
  ONE_TO_ONE: "一对一辅导",
};

const STATUS_LABELS: Record<string, string> = {
  PENDING: "待确认",
  CONFIRMED: "已确认",
  COMPLETED: "已完成",
  CANCELLED: "已取消",
};

function formatScheduleTime(item: { startTime?: string; endTime?: string }) {
  if (!item.startTime) return "时间待更新";
  const start = formatDateTime(item.startTime);
  const end = item.endTime ? formatDateTime(item.endTime).slice(11, 16) : "";
  return `${start.slice(0, 10)} ${start.slice(11, 16)}${end ? ` - ${end}` : ""}`;
}

/** Render the student booking cards page. */
function BookingPage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");
  const [schedules, setSchedules] = useState<StudentBookingSchedule[]>([]);
  const [bookings, setBookings] = useState<StudentBookingRecord[]>([]);
  const orderId = useMemo(() => Number(getStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY) || ""), []);

  useEffect(() => {
    let mounted = true;
    const validOrderId = Number.isFinite(orderId) && orderId > 0 ? orderId : 0;
    if (!validOrderId) {
      setLoading(false);
      setError("请先选择当前报名服务");
      return;
    }
    setLoading(true);
    Promise.all([fetchStudentBookingSchedules(validOrderId), fetchStudentBookings(validOrderId)])
      .then(([scheduleData, bookingData]) => {
        if (!mounted) return;
        setSchedules(scheduleData.items || []);
        setBookings(bookingData.items || []);
        setError("");
      })
      .catch((err: Error) => {
        if (!mounted) return;
        setError(err.message || "约课数据加载失败");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [orderId]);

  function unavailable(message: string) {
    setToast(message);
    showToast(message);
  }

  return (
    <AppPage className="booking-page" showBack={false} title="约课">
      <Toast message={toast} />
      <View className="booking-shell">
        <View className="booking-hero">
          <StudentPageHeader title="约课" />
          <Text className="booking-desc">按原型展示可约课节、我的预约与权益说明</Text>
          <View className="booking-stat-row">
            <View className="booking-stat">
              <Text className="booking-stat-value">{schedules.length}</Text>
              <Text className="booking-stat-label">可约课节</Text>
            </View>
            <View className="booking-stat">
              <Text className="booking-stat-value">{bookings.length}</Text>
              <Text className="booking-stat-label">我的预约</Text>
            </View>
            <View className="booking-stat">
              <Text className="booking-stat-value">{bookings.filter((item) => item.status === "CONFIRMED").length}</Text>
              <Text className="booking-stat-label">已确认</Text>
            </View>
          </View>
        </View>

        <View className="booking-content">
          {loading ? <View className="student-empty">约课数据加载中...</View> : null}
          {!loading && error ? <View className="student-empty error">{error}</View> : null}

          <View className="booking-section">
            <View className="booking-section-head">
              <Text className="booking-section-title">可约课程</Text>
              <Text className="booking-section-sub">卡片展示与原型一致</Text>
            </View>
            {(schedules || []).map((item) => (
              <View key={item.id} className="booking-card">
                <View className="booking-card-head">
                  <View className={`booking-type ${item.courseType === "OFFLINE" ? "prac" : item.courseType === "LIVE" ? "live" : "other"}`}>
                    {COURSE_TYPE_LABELS[item.courseType] || item.courseType || "课程"}
                  </View>
                  <Text className="booking-card-title">{item.courseName}</Text>
                </View>
                <View className="booking-meta">
                  <Text className="booking-meta-line">时间：{formatScheduleTime(item)}</Text>
                  <Text className="booking-meta-line">地点：{item.siteName || "待更新"}</Text>
                  <Text className="booking-meta-line">讲师：{item.teacherName || item.teacherNames?.join("、") || "待更新"}</Text>
                </View>
                <View className="booking-footer">
                  <View>
                    <Text className="booking-capacity">
                      剩余名额 {Math.max(0, (item.capacity || 0) - item.bookedCount)} / {item.capacity ?? "不限"}
                    </Text>
                    <Text className="booking-rights">权益充足 · 可预约</Text>
                  </View>
                  <View className="booking-action" onClick={() => unavailable("约课提交能力待接入")}>
                    <Text>预约</Text>
                  </View>
                </View>
              </View>
            ))}
            {!loading && schedules.length === 0 ? <View className="student-empty"><Text className="student-empty-title">暂无可约课程</Text></View> : null}
          </View>

          <View className="booking-section">
            <View className="booking-section-head">
              <Text className="booking-section-title">我的预约</Text>
              <Text className="booking-section-sub">预约记录按最新在前</Text>
            </View>
            {(bookings || []).map((item) => (
              <View key={item.id} className="booking-card mine">
                <View className="booking-card-head">
                  <Text className="booking-card-title">{item.courseName}</Text>
                  <View className="booking-status">{STATUS_LABELS[item.status] || item.status}</View>
                </View>
                <View className="booking-meta">
                  <Text className="booking-meta-line">时间：{formatScheduleTime(item)}</Text>
                  <Text className="booking-meta-line">讲师：{item.teacherName || item.teacherNames?.join("、") || "待更新"}</Text>
                  <Text className="booking-meta-line">提交：{formatDateTime(item.submittedAt) || "待更新"}</Text>
                </View>
              </View>
            ))}
            {!loading && bookings.length === 0 ? <View className="student-empty"><Text className="student-empty-title">暂无预约记录</Text></View> : null}
          </View>
        </View>
      </View>
      <StudentTabBar active="mine" />
    </AppPage>
  );
}

export default BookingPage;
