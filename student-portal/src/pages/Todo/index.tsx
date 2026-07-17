import { useEffect, useMemo, useState } from "react";
import { Button, Text, View } from "@tarojs/components";
import { useRouter } from "@tarojs/taro";
import AppPage from "@/components/AppPage";
import StudentPageHeader from "@/components/StudentPageHeader";
import StudentTabBar from "@/components/StudentTabBar";
import Toast from "@/components/Toast";
import {
  confirmStudentTodo,
  fetchStudentTodoDetail,
  fetchStudentTodos,
  startStudentTodo,
  type StudentTodoStatus,
  type StudentTodoTask,
  type StudentTodoTaskType,
} from "@/api/todo";
import { formatDateTime } from "@/utils/date";
import { buildUrlWithQuery, navigateTo, openExternalUrl, ROUTES, showToast } from "@/utils/platform";
import "./index.css";

type TodoTab = "active" | "done";

const activeStatuses: StudentTodoStatus[] = ["PENDING", "VIEWED", "IN_PROGRESS", "SUBMITTED", "REJECTED"];
const doneStatuses: StudentTodoStatus[] = ["COMPLETED", "CANCELED", "EXPIRED"];

const statusText: Record<StudentTodoStatus, string> = {
  PENDING: "待处理",
  VIEWED: "已查看",
  IN_PROGRESS: "办理中",
  SUBMITTED: "已提交",
  REJECTED: "已驳回",
  COMPLETED: "已完成",
  CANCELED: "已取消",
  EXPIRED: "已过期",
};

const taskTypeText: Record<StudentTodoTaskType, string> = {
  MATERIAL_FILL: "报名资料",
  MATERIAL_REJECTED: "资料补充",
  PAYMENT_PENDING: "订单支付",
  EXAM_NOTICE_CONFIRM: "考试通知",
  EXAM_REGISTRATION_CONFIRM: "考试报名",
  COURSE_BOOKING_CONFIRM: "约课确认",
  INVOICE_RESUBMIT: "发票补充",
  CERTIFICATE_RECEIVE_CONFIRM: "证书领取",
  CUSTOM_NOTICE: "通知确认",
};

function statusClass(status: StudentTodoStatus) {
  if (status === "COMPLETED") return "success";
  if (status === "CANCELED" || status === "EXPIRED") return "muted";
  if (status === "REJECTED") return "danger";
  if (status === "SUBMITTED") return "warn";
  return "primary";
}

function iconClass(taskType: StudentTodoTaskType) {
  if (taskType === "PAYMENT_PENDING") return "pay";
  if (taskType.includes("EXAM")) return "exam";
  if (taskType.includes("MATERIAL")) return "material";
  return "notice";
}

function actionText(task: StudentTodoTask) {
  if (doneStatuses.includes(task.status)) return "查看详情";
  if (task.actionType === "CONFIRM_ONLY" || task.actionType === "CONFIRM_EXAM_NOTICE") return "确认完成";
  if (task.taskType === "PAYMENT_PENDING") return "去支付";
  if (task.taskType === "MATERIAL_FILL" || task.taskType === "MATERIAL_REJECTED") return "去填写";
  return "去办理";
}

function routeForTask(task: StudentTodoTask) {
  if (task.actionUrl) return task.actionUrl;
  if (task.taskType === "MATERIAL_FILL" || task.taskType === "MATERIAL_REJECTED") {
    return buildUrlWithQuery(ROUTES.materialProfile, { orderId: task.orderId || undefined });
  }
  if (task.taskType === "PAYMENT_PENDING") {
    return ROUTES.myOrder;
  }
  return "";
}

/** Render learner-side todo center with active and historical tasks. */
function TodoPage() {
  const router = useRouter();
  const [toast, setToast] = useState("");
  const [activeTab, setActiveTab] = useState<TodoTab>("active");
  const [loading, setLoading] = useState(true);
  const [tasks, setTasks] = useState<StudentTodoTask[]>([]);
  const [detail, setDetail] = useState<StudentTodoTask | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);
  const [openedParamId, setOpenedParamId] = useState(0);

  useEffect(() => {
    const statusParam = String(router.params.status || "");
    if (statusParam === "done") setActiveTab("done");
  }, [router.params.status]);

  function emitToast(message: string) {
    setToast(message);
    showToast(message);
  }

  async function loadTasks() {
    setLoading(true);
    try {
      const data = await fetchStudentTodos({ page: 1, pageSize: 50 });
      setTasks(data.items || []);
    } catch (error) {
      emitToast(error instanceof Error ? error.message : "待办加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadTasks();
  }, []);

  useEffect(() => {
    const id = Number(router.params.id || "");
    if (!Number.isFinite(id) || id <= 0 || !tasks.length || detail || openedParamId === id) return;
    const matched = tasks.find((task) => task.id === id);
    if (matched) {
      setOpenedParamId(id);
      void openDetail(matched);
    }
  }, [detail, openedParamId, router.params.id, tasks]);

  function closeDetail() {
    setDetail(null);
  }

  async function openDetail(task: StudentTodoTask) {
    setDetail(task);
    setDetailLoading(true);
    try {
      setDetail(await fetchStudentTodoDetail(task.id));
      await loadTasks();
    } catch (error) {
      emitToast(error instanceof Error ? error.message : "待办详情加载失败");
    } finally {
      setDetailLoading(false);
    }
  }

  async function handleTaskAction(task: StudentTodoTask) {
    if (doneStatuses.includes(task.status)) {
      await openDetail(task);
      return;
    }
    setActionLoading(true);
    try {
      if (task.actionType === "CONFIRM_ONLY" || task.actionType === "CONFIRM_EXAM_NOTICE") {
        const updated = await confirmStudentTodo(task.id, "学员端确认完成");
        setDetail(updated);
        emitToast("已确认完成");
        await loadTasks();
        return;
      }
      await startStudentTodo(task.id);
      const url = routeForTask(task);
      if (!url) {
        emitToast("该待办暂无办理入口");
        await loadTasks();
        return;
      }
      if (/^https?:\/\//.test(url)) {
        openExternalUrl(url);
      } else {
        await navigateTo(url);
      }
    } catch (error) {
      emitToast(error instanceof Error ? error.message : "办理失败");
    } finally {
      setActionLoading(false);
    }
  }

  const activeTasks = useMemo(() => tasks.filter((task) => activeStatuses.includes(task.status)), [tasks]);
  const doneTasks = useMemo(() => tasks.filter((task) => doneStatuses.includes(task.status)), [tasks]);
  const visibleTasks = activeTab === "active" ? activeTasks : doneTasks;

  return (
    <AppPage className="todo-page" showBack={false} title="待办中心">
      <Toast message={toast} />
      <View className="todo-hero">
        <StudentPageHeader title="待办中心" backFallbackUrl={ROUTES.home} />
        <View className="todo-summary-card">
          <View className="todo-summary-item">
            <Text className="todo-summary-value">{loading ? "-" : activeTasks.length}</Text>
            <Text className="todo-summary-label">待处理</Text>
          </View>
          <View className="todo-summary-item">
            <Text className="todo-summary-value">{loading ? "-" : doneTasks.length}</Text>
            <Text className="todo-summary-label">已结束</Text>
          </View>
          <View className="todo-summary-item">
            <Text className="todo-summary-value">{loading ? "-" : tasks.length}</Text>
            <Text className="todo-summary-label">全部</Text>
          </View>
        </View>
      </View>

      <View className="todo-tabs">
        <View className={`todo-tab ${activeTab === "active" ? "active" : ""}`} onClick={() => setActiveTab("active")}>
          <Text>待处理</Text>
          {activeTasks.length ? <Text className="todo-tab-badge">{activeTasks.length}</Text> : null}
        </View>
        <View className={`todo-tab ${activeTab === "done" ? "active" : ""}`} onClick={() => setActiveTab("done")}>
          <Text>历史记录</Text>
        </View>
      </View>

      <View className="todo-list">
        {loading ? (
          <View className="todo-empty-card">
            <Text className="todo-empty-title">待办加载中...</Text>
            <Text className="todo-empty-desc">正在同步需要处理的事项</Text>
          </View>
        ) : null}
        {!loading && visibleTasks.map((task) => (
          <View key={task.id} className="todo-card" onClick={() => void openDetail(task)}>
            <View className={`todo-card-icon ${iconClass(task.taskType)}`}>
              <Text>{taskTypeText[task.taskType].slice(0, 1)}</Text>
            </View>
            <View className="todo-card-main">
              <View className="todo-card-head">
                <Text className="todo-card-title">{task.title}</Text>
                <Text className={`todo-status ${statusClass(task.status)}`}>{statusText[task.status]}</Text>
              </View>
              <Text className="todo-card-desc">{task.content}</Text>
              <View className="todo-card-meta">
                <Text>{taskTypeText[task.taskType]}</Text>
                <Text>{task.dueAt ? `截止 ${formatDateTime(task.dueAt)}` : `创建 ${formatDateTime(task.createdAt)}`}</Text>
              </View>
            </View>
            <Text className="todo-card-arrow">›</Text>
          </View>
        ))}
        {!loading && visibleTasks.length === 0 ? (
          <View className="todo-empty-card">
            <Text className="todo-empty-icon">✓</Text>
            <Text className="todo-empty-title">{activeTab === "active" ? "暂无待处理事项" : "暂无历史记录"}</Text>
            <Text className="todo-empty-desc">{activeTab === "active" ? "有新的报名、支付或考试事项时会在这里展示" : "已完成、已取消或已过期的待办会归档在这里"}</Text>
          </View>
        ) : null}
      </View>

      {detail ? (
        <View className="todo-sheet-mask" onClick={closeDetail}>
          <View className="todo-sheet" onClick={(event) => event.stopPropagation()}>
            <View className="todo-sheet-head">
              <View className="todo-sheet-top">
                <Text className={`todo-status ${statusClass(detail.status)}`}>{statusText[detail.status]}</Text>
                <Text className="todo-sheet-close" onClick={closeDetail}>×</Text>
              </View>
              <Text className="todo-sheet-title">{detail.title}</Text>
              <Text className="todo-sheet-sub">{detail.taskNo} · {taskTypeText[detail.taskType]}</Text>
            </View>
            <View className="todo-sheet-body">
              {detailLoading ? <View className="todo-detail-loading">详情加载中...</View> : null}
              <View className="todo-detail-block">
                <Text className="todo-detail-title">待办内容</Text>
                <Text className="todo-detail-content">{detail.content}</Text>
                <View className="todo-kv-row"><Text>创建时间</Text><Text>{formatDateTime(detail.createdAt)}</Text></View>
                <View className="todo-kv-row"><Text>截止时间</Text><Text>{formatDateTime(detail.dueAt)}</Text></View>
                <View className="todo-kv-row"><Text>催办次数</Text><Text>{detail.urgeCount || 0}</Text></View>
              </View>
              <View className="todo-detail-block">
                <Text className="todo-detail-title">处理记录</Text>
                {(detail.events?.length ? detail.events : []).map((event) => (
                  <View key={event.id} className="todo-timeline-item">
                    <Text className="todo-timeline-title">{event.content}</Text>
                    <Text className="todo-timeline-time">{event.actorName || event.actorType} · {formatDateTime(event.createdAt)}</Text>
                  </View>
                ))}
                {!detail.events?.length ? <Text className="todo-detail-empty">暂无处理记录</Text> : null}
              </View>
            </View>
            <View className="todo-sheet-actions">
              <Button className="todo-sheet-button ghost" onClick={closeDetail}>返回</Button>
              <Button className="todo-sheet-button primary" disabled={actionLoading} onClick={() => void handleTaskAction(detail)}>
                {actionLoading ? "处理中" : actionText(detail)}
              </Button>
            </View>
          </View>
        </View>
      ) : null}
      <StudentTabBar active="home" />
    </AppPage>
  );
}

export default TodoPage;
