import { useEffect, useMemo, useState } from "react";
import { Button, Text, View } from "@tarojs/components";
import AppPage from "@/components/AppPage";
import StudentTabBar from "@/components/StudentTabBar";
import Toast from "@/components/Toast";
import {
  cancelStudentBooking,
  createStudentBooking,
  fetchStudentBookingSchedules,
  fetchStudentBookings,
  fetchStudentInvoiceOverview,
  fetchStudentServicesOverview,
  type StudentBookingRecord,
  type StudentBookingSchedule,
  type StudentInvoiceOverview,
  type StudentServiceItem,
  type StudentServiceOverview,
} from "@/api/service";
import { formatDate, formatDateTime } from "@/utils/date";
import { replaceTo, ROUTES, setStorageText, showToast, STUDENT_PORTAL_SELECTED_ORDER_ID_KEY } from "@/utils/platform";

type ServiceFilter = "ALL" | "ACTIVE" | "COMPLETED" | "INACTIVE";

const filters: Array<{ key: ServiceFilter; label: string }> = [
  { key: "ALL", label: "全部" },
  { key: "ACTIVE", label: "进行中" },
  { key: "COMPLETED", label: "已完成" },
  { key: "INACTIVE", label: "取消/过期" },
];

const rightIconMap: Record<string, string> = {
  COURSE: "icon-yueke",
  QUIZ: "icon-tiku",
  MATERIAL: "icon-bianji",
};

function getStatusTone(statusCode: StudentServiceItem["statusCode"]) {
  if (statusCode === "ACTIVE") return "active";
  if (statusCode === "COMPLETED") return "completed";
  return "muted";
}

function formatServiceExpireText(expireAt?: string | null) {
  const expireText = formatDate(expireAt);
  return expireText ? `有效期 ${expireText}` : "有效期待更新";
}

/** Render current student's service list and detail modal. */
function StudentServicePage() {
  const [payload, setPayload] = useState<StudentServiceOverview | null>(null);
  const [activeFilter, setActiveFilter] = useState<ServiceFilter>("ALL");
  const [selected, setSelected] = useState<StudentServiceItem | null>(null);
  const [bookingSchedules, setBookingSchedules] = useState<StudentBookingSchedule[]>([]);
  const [bookings, setBookings] = useState<StudentBookingRecord[]>([]);
  const [bookingEmpty, setBookingEmpty] = useState("");
  const [invoiceOverview, setInvoiceOverview] = useState<StudentInvoiceOverview | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    fetchStudentServicesOverview()
      .then((data) => {
        if (!mounted) return;
        setPayload(data);
        setError("");
      })
      .catch((err: Error) => {
        if (!mounted) return;
        setError(err.message || "服务数据加载失败");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    if (!selected) return;
    let mounted = true;
    setDetailLoading(true);
    Promise.all([
      fetchStudentBookingSchedules(selected.id),
      fetchStudentBookings(selected.id),
      fetchStudentInvoiceOverview(selected.id),
    ])
      .then(([scheduleData, bookingData, invoiceData]) => {
        if (!mounted) return;
        setBookingSchedules(scheduleData.items);
        setBookingEmpty(scheduleData.rights.emptyReason || "");
        setBookings(bookingData.items);
        setInvoiceOverview(invoiceData);
      })
      .catch((err: Error) => {
        if (!mounted) return;
        setToast(err.message || "服务详情加载失败");
        showToast(err.message || "服务详情加载失败");
      })
      .finally(() => {
        if (mounted) setDetailLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [selected]);

  const services = useMemo(() => {
    const rows = payload?.services || [];
    if (activeFilter === "ALL") return rows;
    if (activeFilter === "INACTIVE") return rows.filter((item) => item.statusCode === "CANCELED" || item.statusCode === "EXPIRED");
    return rows.filter((item) => item.statusCode === activeFilter);
  }, [activeFilter, payload]);

  function goAction(service: StudentServiceItem, code: string) {
    setStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY, String(service.id));
    if (code === "COURSE") {
      void replaceTo(ROUTES.courseLearn);
      return;
    }
    if (code === "QUIZ") {
      void replaceTo(ROUTES.quizHome);
      return;
    }
    if (code === "MATERIAL") {
      void replaceTo(ROUTES.materialProfile);
      return;
    }
    setToast("该能力后续阶段开放");
    showToast("该能力后续阶段开放");
  }

  async function submitBooking(schedule: StudentBookingSchedule) {
    if (!selected) return;
    try {
      await createStudentBooking(selected.id, schedule.id, "学员端自主约课");
      showToast("约课已提交，等待教务确认");
      setToast("约课已提交，等待教务确认");
      const bookingData = await fetchStudentBookings(selected.id);
      const scheduleData = await fetchStudentBookingSchedules(selected.id);
      setBookings(bookingData.items);
      setBookingSchedules(scheduleData.items);
      setBookingEmpty(scheduleData.rights.emptyReason || "");
    } catch (err) {
      const message = err instanceof Error ? err.message : "提交约课失败";
      setToast(message);
      showToast(message);
    }
  }

  async function cancelBooking(booking: StudentBookingRecord) {
    if (!selected) return;
    try {
      await cancelStudentBooking(selected.id, booking.id, "学员端自主取消");
      showToast("预约已取消");
      setToast("预约已取消");
      const bookingData = await fetchStudentBookings(selected.id);
      const scheduleData = await fetchStudentBookingSchedules(selected.id);
      setBookings(bookingData.items);
      setBookingSchedules(scheduleData.items);
      setBookingEmpty(scheduleData.rights.emptyReason || "");
    } catch (err) {
      const message = err instanceof Error ? err.message : "取消预约失败";
      setToast(message);
      showToast(message);
    }
  }

  function openInvoice(url?: string) {
    if (!url) {
      showToast("暂无电子发票链接");
      return;
    }
    window.open(url, "_blank", "noopener,noreferrer");
  }

  return (
    <AppPage className="service-page" showBack={false} title="服务">
      <Toast message={toast} />
      <View className="service-shell">
        <View className="service-hero">
          <Text className="service-eyebrow">我的服务</Text>
          <Text className="service-title">{payload?.displayName || "学员"} 的报名服务</Text>
          <View className="service-stat-row">
            <View className="service-stat">
              <Text className="service-stat-value">{payload?.stats.total || 0}</Text>
              <Text className="service-stat-label">全部</Text>
            </View>
            <View className="service-stat">
              <Text className="service-stat-value">{payload?.stats.active || 0}</Text>
              <Text className="service-stat-label">进行中</Text>
            </View>
            <View className="service-stat">
              <Text className="service-stat-value">{payload?.stats.completed || 0}</Text>
              <Text className="service-stat-label">已完成</Text>
            </View>
          </View>
        </View>

        <View className="service-content">
          <View className="service-filter-row">
            {filters.map((item) => (
              <View key={item.key} className={`service-filter ${activeFilter === item.key ? "active" : ""}`} onClick={() => setActiveFilter(item.key)}>
                {item.label}
              </View>
            ))}
          </View>

          {loading ? <View className="student-empty">服务加载中...</View> : null}
          {!loading && error ? <View className="student-empty error">{error}</View> : null}
          {!loading && !error && services.length === 0 ? (
            <View className="student-empty">
              <Text className="student-empty-title">暂无服务</Text>
              <Text className="student-empty-desc">报名服务生成后会在这里展示</Text>
            </View>
          ) : null}

          {services.map((service) => (
            <View key={service.id} className={`service-card ${getStatusTone(service.statusCode)}`} onClick={() => setSelected(service)}>
              <View className="service-card-top">
                <Text className="service-card-title">{service.serviceName}</Text>
                <Text className={`service-status ${getStatusTone(service.statusCode)}`}>{service.statusText}</Text>
              </View>

              <View className="service-card-tags">
                {service.classTag ? <Text className="service-card-tag">{service.classTag}</Text> : null}
              </View>

              <View className="service-card-meta-row">
                <Text className="iconfont icon-shijian service-card-meta-icon" />
                <Text className="service-card-meta">{formatServiceExpireText(service.expireAt)}</Text>
              </View>

              <View className="service-rights">
                {service.rights.map((right) => (
                  <View key={right.code} className={`service-right ${right.enabled ? "enabled" : ""}`}>
                    <View className="service-right-head">
                      <Text className={`iconfont ${rightIconMap[right.code] || "icon-fuwu"} service-right-icon`} />
                      <Text className="service-right-title">{right.title}</Text>
                    </View>
                    <Text className="service-right-summary">{right.summary}</Text>
                  </View>
                ))}
              </View>

              <View className="service-card-footer">
                <View className="service-card-link">
                  <Text className="service-card-link-text">查看服务详情</Text>
                  <Text className="service-card-link-arrow">›</Text>
                </View>
              </View>
            </View>
          ))}
        </View>

        {selected ? (
          <View className="service-modal-mask" onClick={() => setSelected(null)}>
            <View className="service-modal" onClick={(event) => event.stopPropagation()}>
              <Text className="service-modal-title">{selected.serviceName}</Text>
              <Text className="service-modal-sub">{selected.orderNo} · {selected.statusText}</Text>
              <View className="service-modal-info">
                <View className="quiz-list-row">
                  <Text className="quiz-list-label">证书</Text>
                  <Text className="quiz-list-value">{selected.certificateName || "-"}</Text>
                </View>
                <View className="quiz-list-row">
                  <Text className="quiz-list-label">有效期</Text>
                  <Text className="quiz-list-value">{formatDate(selected.expireAt) || "待更新"}</Text>
                </View>
                <View className="quiz-list-row">
                  <Text className="quiz-list-label">资料状态</Text>
                  <Text className="quiz-list-value">{selected.materialStatus}</Text>
                </View>
              </View>
              {detailLoading ? <View className="service-panel-empty">服务详情加载中...</View> : null}
              <View className="service-panel">
                <View className="service-panel-head">
                  <Text className="service-panel-title">约课与上课记录</Text>
                </View>
                <Text className="service-panel-sub">可约课节</Text>
                {bookingSchedules.length ? null : <Text className="service-panel-empty">{bookingEmpty || "暂无可预约课节"}</Text>}
                {bookingSchedules.map((schedule) => (
                  <View key={schedule.id} className="service-mini-card">
                    <View className="service-mini-main">
                      <Text className="service-mini-title">{schedule.courseName}</Text>
                      <Text className="service-mini-desc">{formatDateTime(schedule.startTime)} · {schedule.siteName || "地点待更新"} · {schedule.teacherName || schedule.teacherNames?.join("、") || "老师待更新"}</Text>
                      <Text className="service-mini-desc">容量 {schedule.bookedCount}/{schedule.capacity ?? "不限"}</Text>
                    </View>
                    <Button className="service-mini-btn" onClick={() => void submitBooking(schedule)}>约课</Button>
                  </View>
                ))}
                <Text className="service-panel-sub">我的预约</Text>
                {bookings.length ? null : <Text className="service-panel-empty">暂无预约记录</Text>}
                {bookings.map((booking) => (
                  <View key={booking.id} className="service-mini-card">
                    <View className="service-mini-main">
                      <Text className="service-mini-title">{booking.courseName}</Text>
                      <Text className="service-mini-desc">{formatDateTime(booking.startTime)} · {booking.siteName || "地点待更新"}</Text>
                      <Text className="service-mini-desc">状态：{booking.status} · {booking.capacityStatus || ""}</Text>
                    </View>
                    {booking.status === "PENDING" || booking.status === "CONFIRMED" ? (
                      <Button className="service-mini-btn danger" onClick={() => void cancelBooking(booking)}>取消</Button>
                    ) : null}
                  </View>
                ))}
              </View>
              <View className="service-panel">
                <View className="service-panel-head">
                  <Text className="service-panel-title">订单与发票</Text>
                </View>
                <View className="service-invoice-summary">
                  <View className="service-invoice-stat">
                    <Text className="service-invoice-value">¥{invoiceOverview?.summary.paidAmount.toFixed(2) || "0.00"}</Text>
                    <Text className="service-invoice-label">实收</Text>
                  </View>
                  <View className="service-invoice-stat">
                    <Text className="service-invoice-value">¥{invoiceOverview?.summary.availableInvoiceAmount.toFixed(2) || "0.00"}</Text>
                    <Text className="service-invoice-label">可开</Text>
                  </View>
                  <View className="service-invoice-stat">
                    <Text className="service-invoice-value">¥{invoiceOverview?.summary.approvingInvoiceAmount.toFixed(2) || "0.00"}</Text>
                    <Text className="service-invoice-label">审批中</Text>
                  </View>
                </View>
                <Text className="service-panel-empty">{invoiceOverview?.summary.applyMessage || "发票数据加载中"}</Text>
                {invoiceOverview?.items.length ? null : <Text className="service-panel-empty">暂无发票记录</Text>}
                {invoiceOverview?.items.map((invoice) => (
                  <View key={invoice.id} className="service-mini-card">
                    <View className="service-mini-main">
                      <Text className="service-mini-title">{invoice.invoiceTitle || invoice.applicationNo}</Text>
                      <Text className="service-mini-desc">金额 ¥{invoice.invoiceAmount.toFixed(2)} · 状态 {invoice.status}</Text>
                      <Text className="service-mini-desc">开票日期 {formatDate(invoice.issuedAt) || "待开票"}</Text>
                    </View>
                    <Button className="service-mini-btn" onClick={() => openInvoice(invoice.eInvoiceUrl)}>查看</Button>
                  </View>
                ))}
              </View>
              <View className="service-modal-actions">
                {selected.actions.map((action) => (
                  <Button key={action.code} className={action.enabled ? "primary-button" : "secondary-button"} onClick={() => action.enabled ? goAction(selected, action.code) : showToast("当前服务暂不可操作")}>
                    {action.title}
                  </Button>
                ))}
              </View>
              <Button className="secondary-button" onClick={() => setSelected(null)}>关闭</Button>
            </View>
          </View>
        ) : null}
      </View>
      <StudentTabBar active="service" />
    </AppPage>
  );
}

export default StudentServicePage;
