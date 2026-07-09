import { useEffect, useMemo, useState } from "react";
import { Text, View } from "@tarojs/components";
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
  type StudentBookingRightsSummary,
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
  COURSE: "icon-kecheng-",
  QUIZ: "icon-tiku",
  BOOKING: "icon-yueke",
  INVOICE: "icon-fapiao",
  MATERIAL: "icon-bianji",
};

const rightRouteMap: Record<string, string | null> = {
  COURSE: ROUTES.courseLearn,
  QUIZ: ROUTES.quizHome,
  BOOKING: ROUTES.myBooking,
  INVOICE: ROUTES.myInvoice,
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

function formatAmountText(value?: string | number | null) {
  const amount = Number(value || 0);
  return `¥${Number.isFinite(amount) ? amount.toFixed(2) : "0.00"}`;
}

function getBookingProgress(bookings: StudentBookingRecord[], schedules: StudentBookingSchedule[]) {
  const signedCount = bookings.filter((item) => item.status === "SIGNED" || item.status === "COMPLETED").length;
  const activeCount = bookings.filter((item) => item.status === "PENDING" || item.status === "CONFIRMED").length;
  return `已约 ${bookings.length} 节 · 已签到 ${signedCount} · 待上课 ${activeCount} · 剩 ${schedules.length} 次可约`;
}

function getInvoiceProgress(invoiceOverview: StudentInvoiceOverview | null) {
  const summary = invoiceOverview?.summary;
  if (!summary) return "发票数据加载中";
  return `实收 ${formatAmountText(summary.paidAmount)} · 可开票基数 ${formatAmountText(summary.availableInvoiceAmount)} · 审批中 ${formatAmountText(summary.approvingInvoiceAmount)}`;
}

function getRightProgressPercent(summary?: string) {
  const match = `${summary || ""}`.match(/(\d+)\s*\/\s*(\d+)/);
  if (!match) return 0;
  const current = Number(match[1]);
  const total = Number(match[2]);
  if (!total) return 0;
  return Math.max(0, Math.min(100, Math.round((current / total) * 100)));
}

function getBookingRightDisplay(rights: StudentBookingRightsSummary | null, fallbackSummary?: string) {
  if (!rights?.hasBookingRight) {
    return { value: fallbackSummary || "暂未开通", percent: 0 };
  }
  if (rights.isUnlimited) {
    return { value: "不限次数", percent: 100 };
  }
  const total = Math.max(0, Number(rights.totalCount || 0));
  const remaining = Math.max(0, Number(rights.remainingCount || 0));
  const percent = total ? Math.round((remaining / total) * 100) : 0;
  return { value: `剩 ${remaining} / ${total} 次`, percent: Math.max(0, Math.min(100, percent)) };
}

/** Render current student's service list and detail modal. */
function StudentServicePage() {
  const [payload, setPayload] = useState<StudentServiceOverview | null>(null);
  const [activeFilter, setActiveFilter] = useState<ServiceFilter>("ALL");
  const [selected, setSelected] = useState<StudentServiceItem | null>(null);
  const [bookingSchedules, setBookingSchedules] = useState<StudentBookingSchedule[]>([]);
  const [bookings, setBookings] = useState<StudentBookingRecord[]>([]);
  const [bookingEmpty, setBookingEmpty] = useState("");
  const [bookingRights, setBookingRights] = useState<StudentBookingRightsSummary | null>(null);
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
        setBookingRights(scheduleData.rights);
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
    const route = rightRouteMap[code];
    if (route) {
      void replaceTo(route);
      return;
    }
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

  function openServiceDetail(service: StudentServiceItem) {
    setSelected(service);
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
            <View key={service.id} className={`service-card ${getStatusTone(service.statusCode)}`}>
              <View className="service-card-top">
                <View className="service-card-head-main">
                  <Text className="service-card-title">{service.serviceName}</Text>
                  <View className="service-card-subline">
                    {service.classTag ? <Text className="service-card-tag">{service.classTag}</Text> : null}
                    <Text className="service-card-meta">{formatServiceExpireText(service.expireAt)}</Text>
                  </View>
                </View>
                <Text className={`service-status ${getStatusTone(service.statusCode)}`}>{service.statusText}</Text>
              </View>

              <View className="service-rights">
                {service.rights.map((right) => (
                  <View
                    key={right.code}
                    className={`service-right-tag ${right.enabled ? "enabled" : "disabled"}`}
                    onClick={(event) => {
                      event.stopPropagation();
                      if (right.enabled) goAction(service, right.code);
                      else showToast("当前服务暂不可操作");
                    }}
                  >
                    <Text className={`iconfont ${rightIconMap[right.code] || "icon-fuwu"} service-right-tag-icon`} />
                    <View className="service-right-tag-body">
                      <Text className="service-right-tag-title">{right.title}</Text>
                      <Text className="service-right-tag-sub">{right.summary || "去查看"}</Text>
                    </View>
                    <Text className="service-right-tag-arrow">›</Text>
                  </View>
                ))}
              </View>

              <View className="service-card-footer">
                <View className="service-card-link" onClick={() => openServiceDetail(service)}>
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
              <View className="service-detail-hero">
                <View className="service-detail-hero-top">
                  <Text className={`service-detail-status ${getStatusTone(selected.statusCode)}`}>{selected.statusText}</Text>
                  <View className="service-detail-close" onClick={() => setSelected(null)}>
                    <Text className="service-detail-close-text">×</Text>
                  </View>
                </View>
                <Text className="service-detail-title">{selected.serviceName}</Text>
                <View className="service-detail-meta-row">
                  {selected.classTag ? (
                    <View className="service-detail-meta">
                      <Text className="iconfont icon-you service-detail-meta-icon" />
                      <Text className="service-detail-meta-text">{selected.classTag}</Text>
                    </View>
                  ) : null}
                  <View className="service-detail-meta">
                    <Text className="iconfont icon-shijian service-detail-meta-icon" />
                    <Text className="service-detail-meta-text">{formatDate(selected.createdAt) || "待更新"} ~ {formatDate(selected.expireAt) || "待更新"}</Text>
                  </View>
                </View>
              </View>

              <View className="service-detail-body">
                {detailLoading ? <View className="service-detail-loading">服务详情加载中...</View> : null}

                <View className="service-detail-card">
                  <View className="service-detail-section-title">
                    <Text className="iconfont icon-chanpin service-detail-section-icon" />
                    <Text className="service-detail-section-text">产品与订单摘要</Text>
                  </View>
                  <View className="service-detail-info-list">
                    <View className="service-detail-info-row">
                      <Text className="service-detail-info-label">产品名称</Text>
                      <Text className="service-detail-info-value">{selected.serviceName}</Text>
                    </View>
                    <View className="service-detail-info-row">
                      <Text className="service-detail-info-label">班型 SKU</Text>
                      <Text className="service-detail-info-value">{selected.classTag || "待更新"}</Text>
                    </View>
                    <View className="service-detail-info-row">
                      <Text className="service-detail-info-label">工种 / 级别</Text>
                      <Text className="service-detail-info-value">{selected.certificateName || "待更新"}</Text>
                    </View>
                    <View className="service-detail-info-row">
                      <Text className="service-detail-info-label">关联订单号</Text>
                      <Text className="service-detail-info-value">{selected.orderNo}</Text>
                    </View>
                    <View className="service-detail-info-row">
                      <Text className="service-detail-info-label">权益生效 / 到期</Text>
                      <Text className="service-detail-info-value">{formatDate(selected.createdAt) || "待更新"} / {formatDate(selected.expireAt) || "待更新"}</Text>
                    </View>
                  </View>
                </View>

                <View className="service-detail-card">
                  <View className="service-detail-section-title">
                    <Text className="iconfont icon-quanyi service-detail-section-icon" />
                    <Text className="service-detail-section-text">交付权益明细</Text>
                  </View>
                  <View className="service-detail-right-grid">
                    {selected.rights.map((right) => {
                      const bookingDisplay = right.code === "BOOKING" ? getBookingRightDisplay(bookingRights, right.summary) : null;
                      const percent = bookingDisplay ? bookingDisplay.percent : getRightProgressPercent(right.summary);
                      return (
                        <View
                          key={right.code}
                          className={`service-detail-right-item ${right.enabled ? "enabled" : "disabled"}`}
                          onClick={() => (right.enabled ? goAction(selected, right.code) : showToast("当前服务暂不可操作"))}
                        >
                          <Text className={`iconfont ${rightIconMap[right.code] || "icon-quanyi"} service-detail-right-icon`} />
                          <Text className="service-detail-right-name">{right.title}</Text>
                          <Text className={`service-detail-right-value ${right.code === "BOOKING" ? "booking" : ""}`}>{bookingDisplay?.value || right.summary || "去查看"}</Text>
                          {percent > 0 ? (
                            <View className="service-detail-progress-bar">
                              <View className="service-detail-progress-fill" style={{ width: `${percent}%` }} />
                            </View>
                          ) : null}
                        </View>
                      );
                    })}
                  </View>
                </View>

                <View className="service-detail-card">
                  <View className="service-detail-section-title spread">
                    <View className="service-detail-title-main">
                      <Text className="iconfont icon-jindu service-detail-section-icon" />
                      <Text className="service-detail-section-text">学习交付进度</Text>
                    </View>
                    <Text className="service-detail-source">来源：教务交付状态</Text>
                  </View>
                  <View className="service-delivery-steps">
                    {["待分班", "已分班", "待约课", "培训中"].map((item, index) => (
                      <View key={item} className={`service-delivery-step ${index <= 3 ? "done" : ""} ${index === 3 ? "current" : ""}`}>
                        <View className="service-delivery-dot" />
                        <Text className="service-delivery-label">{item}</Text>
                      </View>
                    ))}
                  </View>
                </View>

                <View className="service-detail-card">
                  <View className="service-detail-section-title">
                    <Text className="iconfont icon-xitong service-detail-section-icon" />
                    <Text className="service-detail-section-text">学习与报考进度</Text>
                  </View>
                  <View className="service-detail-entry" onClick={() => showToast("学习报考进度待接入")}>
                    <View className="service-detail-entry-icon blue">
                      <Text className="iconfont icon-jindu" />
                    </View>
                    <View className="service-detail-entry-main">
                      <Text className="service-detail-entry-title">生命周期进度</Text>
                      <Text className="service-detail-entry-desc">当前：待安排考试，请确认考试时间</Text>
                    </View>
                    <Text className="service-detail-entry-arrow">›</Text>
                  </View>
                </View>

                <View className="service-detail-card">
                  <View className="service-detail-section-title">
                    <Text className="iconfont icon-danganziliao-guidangziliao service-detail-section-icon" />
                    <Text className="service-detail-section-text">资料与手续</Text>
                  </View>
                  <View className="service-detail-entry" onClick={() => goAction(selected, "MATERIAL")}>
                    <View className="service-detail-entry-icon orange">
                      <Text className="iconfont icon-bianji" />
                    </View>
                    <View className="service-detail-entry-main">
                      <Text className="service-detail-entry-title">资料清单</Text>
                      <Text className="service-detail-entry-desc">{selected.materialStatus || "资料状态待更新"}</Text>
                    </View>
                    <Text className="service-detail-entry-badge">{selected.materialStatus}</Text>
                    <Text className="service-detail-entry-arrow">›</Text>
                  </View>
                </View>

                <View className="service-detail-card">
                  <View className="service-detail-section-title">
                    <Text className="iconfont icon-yueke service-detail-section-icon" />
                    <Text className="service-detail-section-text">约课与上课记录</Text>
                  </View>
                  <View className="service-detail-entry" onClick={() => goAction(selected, "BOOKING")}>
                    <View className="service-detail-entry-icon green">
                      <Text className="iconfont icon-yueke" />
                    </View>
                    <View className="service-detail-entry-main">
                      <Text className="service-detail-entry-title">去约课 / 我的预约</Text>
                      <Text className="service-detail-entry-desc">{getBookingProgress(bookings, bookingSchedules)}</Text>
                    </View>
                    <Text className="service-detail-entry-arrow">›</Text>
                  </View>
                  {bookingSchedules.length ? (
                    <View className="service-detail-mini-list">
                      {bookingSchedules.slice(0, 2).map((schedule) => (
                        <View key={schedule.id} className="service-detail-mini-row">
                          <Text className="service-detail-mini-title">{schedule.courseName}</Text>
                          <Text className="service-detail-mini-desc">{formatDateTime(schedule.startTime)} · {schedule.siteName || "地点待更新"}</Text>
                        </View>
                      ))}
                    </View>
                  ) : (
                    <Text className="service-detail-empty">{bookingEmpty || "暂无可预约课节"}</Text>
                  )}
                </View>

                <View className="service-detail-card">
                  <View className="service-detail-section-title">
                    <Text className="iconfont icon-fapiao service-detail-section-icon" />
                    <Text className="service-detail-section-text">订单与发票</Text>
                  </View>
                  <View className="service-detail-entry" onClick={() => goAction(selected, "INVOICE")}>
                    <View className="service-detail-entry-icon pink">
                      <Text className="iconfont icon-fapiao" />
                    </View>
                    <View className="service-detail-entry-main">
                      <Text className="service-detail-entry-title">申请 / 查看发票</Text>
                      <Text className="service-detail-entry-desc">{getInvoiceProgress(invoiceOverview)}</Text>
                    </View>
                    <Text className="service-detail-entry-arrow">›</Text>
                  </View>
                  {invoiceOverview?.items.length ? (
                    <View className="service-detail-mini-list">
                      {invoiceOverview.items.slice(0, 2).map((invoice) => (
                        <View key={invoice.id} className="service-detail-mini-row" onClick={() => openInvoice(invoice.eInvoiceUrl)}>
                          <Text className="service-detail-mini-title">{invoice.invoiceTitle || invoice.applicationNo}</Text>
                          <Text className="service-detail-mini-desc">金额 {formatAmountText(invoice.invoiceAmount)} · 状态 {invoice.status}</Text>
                        </View>
                      ))}
                    </View>
                  ) : null}
                </View>

              </View>
            </View>
          </View>
        ) : null}
      </View>
      <StudentTabBar active="service" />
    </AppPage>
  );
}

export default StudentServicePage;
