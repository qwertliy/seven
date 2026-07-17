import { useEffect, useMemo, useState } from "react";
import { Text, View } from "@tarojs/components";
import { useRouter } from "@tarojs/taro";
import AppPage from "@/components/AppPage";
import StudentPageHeader from "@/components/StudentPageHeader";
import StudentTabBar from "@/components/StudentTabBar";
import Toast from "@/components/Toast";
import { fetchStudentOrders, type StudentOrderItem, type StudentOrderStatus } from "@/api/order";
import { formatDateTime } from "@/utils/date";
import {
  buildUrlWithQuery,
  navigateTo,
  replaceTo,
  ROUTES,
  showToast,
} from "@/utils/platform";

type OrderFilter = "all" | "unpaid" | "paid" | "closed";

const orderTabs: Array<{ key: OrderFilter; label: string }> = [
  { key: "all", label: "全部" },
  { key: "unpaid", label: "待支付" },
  { key: "paid", label: "已支付" },
  { key: "closed", label: "已关闭" },
];

const statusTextMap: Record<StudentOrderStatus, string> = {
  PAID: "已支付",
  UNPAID: "待支付",
  CLOSED: "已关闭",
};

const statusFilterMap: Record<StudentOrderStatus, OrderFilter> = {
  PAID: "paid",
  UNPAID: "unpaid",
  CLOSED: "closed",
};

const paymentMethodTextMap: Record<string, string> = {
  ONLINE: "在线支付",
  SCAN_PAY: "扫码支付",
  BANK_TRANSFER: "银行转账",
  CASH: "现金",
  POS: "POS机",
  WECHAT: "微信支付",
  ALIPAY: "支付宝",
  FREE_SERVICE: "免费服务",
};

function money(value?: number | string | null) {
  const amount = Number(value || 0);
  return `¥${Number.isFinite(amount) ? amount.toFixed(2) : "0.00"}`;
}

function paymentMethodText(value?: string | null) {
  if (!value) return "-";
  const normalized = value.trim();
  return paymentMethodTextMap[normalized.toUpperCase()] || normalized;
}

function statusClass(status: StudentOrderStatus) {
  return statusFilterMap[status];
}

function normalizeOrderTab(value?: string): OrderFilter {
  return value === "unpaid" || value === "paid" || value === "closed" ? value : "all";
}

/** Render the learner-side order center with status filters and detail sheet. */
function OrderPage() {
  const router = useRouter();
  const [loading, setLoading] = useState(true);
  const [toast, setToast] = useState("");
  const [notice, setNotice] = useState("");
  const [activeTab, setActiveTab] = useState<OrderFilter>(() => normalizeOrderTab(router.params.tab));
  const [orders, setOrders] = useState<StudentOrderItem[]>([]);
  const [selectedOrder, setSelectedOrder] = useState<StudentOrderItem | null>(null);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    fetchStudentOrders()
      .then((data) => {
        if (!mounted) return;
        setOrders(data.items || []);
        setNotice("");
      })
      .catch((err: Error) => {
        if (!mounted) return;
        setOrders([]);
        setNotice(err.message || "订单数据加载失败");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, []);

  function emitToast(message: string) {
    setToast(message);
    showToast(message);
  }

  function handlePrimaryAction(order: StudentOrderItem) {
    if (order.status === "UNPAID") {
      emitToast("支付能力待接入");
      return;
    }
    if (order.status === "PAID") {
      void replaceTo(buildUrlWithQuery(ROUTES.studentService, { orderId: order.id }));
      return;
    }
    void replaceTo(ROUTES.courseLearn);
  }

  function handleInvoice(order: StudentOrderItem) {
    if (order.status !== "PAID") {
      emitToast("支付后才可申请开票");
      return;
    }
    void navigateTo(buildUrlWithQuery(ROUTES.myInvoice, { orderId: order.id, apply: 1 }));
  }

  const filteredOrders = useMemo(
    () => orders.filter((item) => activeTab === "all" || statusFilterMap[item.status] === activeTab),
    [activeTab, orders],
  );

  const orderStats = useMemo(() => ({
    total: orders.length,
    unpaid: orders.filter((item) => item.status === "UNPAID").length,
    paid: orders.filter((item) => item.status === "PAID").length,
  }), [orders]);

  return (
    <AppPage className="order-page" showBack={false} title="我的订单">
      <Toast message={toast} />
      <View className="order-shell">
        <View className="order-hero">
          <StudentPageHeader title="我的订单" backFallbackUrl={ROUTES.mine} />
          <View className="order-summary-card">
            <View className="order-summary-item">
              <Text className="order-summary-value">{loading ? "-" : orderStats.total}</Text>
              <Text className="order-summary-label">全部订单</Text>
            </View>
            <View className="order-summary-item">
              <Text className="order-summary-value">{loading ? "-" : orderStats.unpaid}</Text>
              <Text className="order-summary-label">待支付</Text>
            </View>
            <View className="order-summary-item">
              <Text className="order-summary-value">{loading ? "-" : orderStats.paid}</Text>
              <Text className="order-summary-label">已支付</Text>
            </View>
          </View>
        </View>

        <View className="order-tabs">
          {orderTabs.map((tab) => (
            <View key={tab.key} className={`order-tab ${activeTab === tab.key ? "active" : ""}`} onClick={() => setActiveTab(tab.key)}>
              <Text>{tab.label}</Text>
            </View>
          ))}
        </View>

        <View className="order-list">
          {notice ? <View className="order-notice">{notice}</View> : null}
          {loading ? (
            <View className="order-empty-card">
              <Text className="order-empty-title">订单数据加载中...</Text>
              <Text className="order-empty-desc">正在同步您的报名与支付记录</Text>
            </View>
          ) : null}
          {!loading && filteredOrders.map((item) => {
            const title = item.certificateName || item.productName || "报名服务";
            const paidAmount = item.paidAmount || item.amount || 0;
            return (
              <View key={item.id || item.orderNo} className="order-card" onClick={() => setSelectedOrder(item)}>
                <View className="order-card-head">
                  <Text className="order-no">订单号 {item.orderNo || "-"}</Text>
                  <Text className={`order-status ${statusClass(item.status)}`}>{item.statusText || statusTextMap[item.status]}</Text>
                </View>
                <Text className="order-card-title">{title}</Text>
                <Text className="order-card-meta">
                  下单时间 {formatDateTime(item.createdAt) || "-"} · {item.serviceStatus || "服务状态待更新"}
                </Text>
                <View className="order-card-foot">
                  <Text className="order-card-pay-label">{item.status === "UNPAID" ? "应付" : "实付"}</Text>
                  <Text className="order-card-amount">{money(paidAmount)}</Text>
                  <Text className="order-card-arrow">›</Text>
                </View>
              </View>
            );
          })}
          {!loading && filteredOrders.length === 0 ? (
            <View className="order-empty-card">
              <Text className="order-empty-icon">□</Text>
              <Text className="order-empty-title">暂无对应订单</Text>
              <Text className="order-empty-desc">切换订单状态后可查看不同阶段的支付记录</Text>
            </View>
          ) : null}
        </View>
      </View>

      {selectedOrder ? (
        <View className="order-sheet-mask" onClick={() => setSelectedOrder(null)}>
          <View className="order-sheet" onClick={(event) => event.stopPropagation()}>
            <View className="order-sheet-head">
              <View className="order-sheet-top">
                <Text className={`order-status ${statusClass(selectedOrder.status)}`}>{selectedOrder.statusText || statusTextMap[selectedOrder.status]}</Text>
                <Text className="order-sheet-close" onClick={() => setSelectedOrder(null)}>×</Text>
              </View>
              <Text className="order-sheet-title">{selectedOrder.certificateName || selectedOrder.productName || "报名服务"}</Text>
              <Text className="order-sheet-sub">订单号 {selectedOrder.orderNo || "-"}</Text>
            </View>
            <View className="order-sheet-body">
              <View className="order-detail-block">
                <Text className="order-detail-title">订单信息</Text>
                <View className="order-kv-row"><Text>订单金额</Text><Text>{money(selectedOrder.amount)}</Text></View>
                <View className="order-kv-row"><Text>已付金额</Text><Text>{money(selectedOrder.paidAmount)}</Text></View>
                <View className="order-kv-row"><Text>下单时间</Text><Text>{formatDateTime(selectedOrder.createdAt) || "-"}</Text></View>
                <View className="order-kv-row"><Text>支付时间</Text><Text>{formatDateTime(selectedOrder.paidAt) || "-"}</Text></View>
                <View className="order-kv-row"><Text>支付方式</Text><Text>{paymentMethodText(selectedOrder.paymentMethod)}</Text></View>
                <View className="order-kv-row"><Text>关联服务</Text><Text>{selectedOrder.serviceStatus || "-"}</Text></View>
                <View className="order-kv-row"><Text>发票状态</Text><Text>{selectedOrder.invoiceStatus || "-"}</Text></View>
              </View>
              <View className="order-detail-block">
                <Text className="order-detail-title">状态记录</Text>
                <View className="order-timeline">
                  {(selectedOrder.timeline?.length ? selectedOrder.timeline : [{ title: statusTextMap[selectedOrder.status], time: selectedOrder.createdAt }]).map((event, index) => (
                    <View key={`${event.title}-${index}`} className="order-timeline-item">
                      <Text className="order-timeline-title">{event.title}</Text>
                      <Text className="order-timeline-time">{formatDateTime(event.time) || "-"}</Text>
                    </View>
                  ))}
                </View>
              </View>
            </View>
            <View className="order-sheet-actions">
              {selectedOrder.status === "PAID" ? (
                <View className="order-sheet-button ghost" onClick={() => handleInvoice(selectedOrder)}>
                  <Text>发票与开票</Text>
                </View>
              ) : null}
              <View className="order-sheet-button primary" onClick={() => handlePrimaryAction(selectedOrder)}>
                <Text>{selectedOrder.status === "UNPAID" ? "继续支付" : selectedOrder.status === "PAID" ? "查看关联服务" : "重新选课"}</Text>
              </View>
            </View>
          </View>
        </View>
      ) : null}
      <StudentTabBar active="mine" />
    </AppPage>
  );
}

export default OrderPage;
