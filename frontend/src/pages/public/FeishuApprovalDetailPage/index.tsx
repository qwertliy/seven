import { useCallback, useEffect, useMemo, useState } from "react";
import { Alert, Button, Input, Spin, message } from "antd";
import { CheckOutlined, CloseOutlined, ReloadOutlined } from "@ant-design/icons";
import {
  fetchPublicFeishuApprovalDetail,
  submitPublicFeishuApprovalAction,
  type ApprovalTaskItem,
  type PublicFeishuApprovalDetail,
} from "@/api/approval";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import ApprovalTimeline from "@/components/approval/ApprovalTimeline";
import { buildApprovalSnapshotDisplayItems } from "@/components/approval/approvalSnapshot";
import { formatDateTime } from "@/utils/date";

const taskStatusLabelMap: Record<string, string> = {
  PENDING: "待处理",
  APPROVED: "已通过",
  REJECTED: "已驳回",
  TRANSFERRED: "已转交",
  CANCELED: "已取消",
  SKIPPED: "已跳过",
};

function taskStatusLabel(status?: string) {
  return taskStatusLabelMap[status || ""] || status || "-";
}

function readableText(value?: string | number | null) {
  return value === undefined || value === null || value === "" ? "-" : String(value);
}

function taskTime(task: ApprovalTaskItem) {
  return formatDateTime(task.actedAt || task.updatedAt || task.createdAt);
}

/**
 * Render the public Feishu approval detail page from backend JSON payload.
 */
function FeishuApprovalDetailPage() {
  const token = useMemo(() => new URLSearchParams(window.location.search).get("token") || "", []);
  const [detail, setDetail] = useState<PublicFeishuApprovalDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [submittingAction, setSubmittingAction] = useState<"APPROVE" | "REJECT" | "">("");
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [messageApi, contextHolder] = message.useMessage();

  const loadDetail = useCallback(async () => {
    if (!token) {
      setError("请从飞书审批待办或消息卡片中打开当前单据。");
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      setDetail(await fetchPublicFeishuApprovalDetail(token));
    } catch (err) {
      setDetail(null);
      setError(err instanceof Error ? err.message : "审批详情加载失败");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  const instance = detail?.instance;
  const snapshotItems = useMemo(
    () => buildApprovalSnapshotDisplayItems(instance),
    [instance],
  );
  const metaItems = useMemo(
    () => [
      { label: "审批编号", value: readableText(instance?.instanceNo) },
      { label: "业务编号", value: readableText(instance?.bizCode) },
      { label: "提交人", value: readableText(instance?.applicantName) },
      { label: "当前节点", value: readableText(instance?.currentNodeName) },
      { label: "提交时间", value: formatDateTime(instance?.submittedAt) },
      { label: "最近更新", value: formatDateTime(instance?.updatedAt) },
    ],
    [instance],
  );

  async function submitAction(action: "APPROVE" | "REJECT") {
    const actionToken = detail?.currentAction?.actionToken;
    if (!actionToken) {
      messageApi.warning("当前没有可处理的审批任务");
      return;
    }
    setSubmittingAction(action);
    try {
      await submitPublicFeishuApprovalAction({
        token: actionToken,
        action,
        comment: comment.trim() || undefined,
      });
      messageApi.success(action === "APPROVE" ? "审批已通过" : "审批已驳回");
      setComment("");
      await loadDetail();
    } catch (err) {
      messageApi.error(err instanceof Error ? err.message : "审批操作失败");
    } finally {
      setSubmittingAction("");
    }
  }

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
        <Spin tip="正在加载审批详情" />
      </div>
    );
  }

  if (error || !detail || !instance) {
    return (
      <div className="min-h-screen bg-slate-50 px-4 py-10">
        {contextHolder}
        <main className="mx-auto max-w-[560px]">
          <Alert
            type="error"
            showIcon
            message="审批详情不可用"
            description={error || "审批单不存在"}
          />
          <Button
            className="mt-4"
            icon={<ReloadOutlined />}
            onClick={() => void loadDetail()}
          >
            重新加载
          </Button>
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#eef3f8] px-3 py-4 text-slate-900 sm:px-5 sm:py-6">
      {contextHolder}
      <main className="mx-auto max-w-[860px] space-y-4">
        <section className="rounded-[8px] border border-slate-200 bg-white px-4 py-4 shadow-[0_10px_32px_rgba(15,23,42,0.08)] sm:px-5 sm:py-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="text-xs font-medium text-slate-500">飞书审批详情</div>
              <h1 className="m-0 mt-2 break-words text-xl font-semibold leading-7 text-slate-950 sm:text-2xl">
                {instance.title}
              </h1>
              <div className="mt-2 text-sm text-slate-500">
                {instance.bizTypeLabel || instance.bizType || "-"}
              </div>
            </div>
            <ApprovalStatusTag status={instance.status} />
          </div>
          <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2">
            {metaItems.map((item) => (
              <div
                key={item.label}
                className="rounded-[8px] border border-slate-100 bg-slate-50 px-3 py-2"
              >
                <div className="text-xs text-slate-500">{item.label}</div>
                <div className="mt-1 break-words text-sm font-medium leading-6 text-slate-800">
                  {item.value}
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="rounded-[8px] border border-slate-200 bg-white px-4 py-4 shadow-[0_8px_26px_rgba(15,23,42,0.06)] sm:px-5">
          <div className="mb-3 flex items-center justify-between gap-3">
            <h2 className="m-0 text-base font-semibold text-slate-950">审批数据</h2>
            <span className="text-xs text-slate-400">{snapshotItems.length ? `${snapshotItems.length} 项` : "暂无数据"}</span>
          </div>
          {snapshotItems.length ? (
            <div className="grid grid-cols-1 gap-x-6 sm:grid-cols-2">
              {snapshotItems.map((item) => (
                <div key={item.key} className="border-b border-slate-100 py-2.5">
                  <div className="text-xs text-slate-500">{item.label}</div>
                  <div className="mt-1 whitespace-pre-wrap break-words text-sm leading-6 text-slate-800">
                    {item.value}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="rounded-[8px] border border-dashed border-slate-200 bg-slate-50 px-4 py-6 text-center text-sm text-slate-500">
              暂无审批数据
            </div>
          )}
        </section>

        {detail.currentAction ? (
          <section className="rounded-[8px] border border-amber-200 bg-amber-50 px-4 py-4 shadow-[0_8px_26px_rgba(146,64,14,0.08)] sm:px-5">
            <div className="mb-3">
              <h2 className="m-0 text-base font-semibold text-slate-950">审批操作</h2>
              <div className="mt-1 text-sm text-slate-600">
                当前待处理节点：{detail.currentAction.nodeName || "-"}
              </div>
            </div>
            <Input.TextArea
              value={comment}
              rows={4}
              maxLength={500}
              showCount
              placeholder="请输入审批意见（选填）"
              onChange={(event) => setComment(event.target.value)}
            />
            <div className="mt-3 flex justify-end gap-2">
              <Button
                danger
                icon={<CloseOutlined />}
                loading={submittingAction === "REJECT"}
                disabled={Boolean(submittingAction && submittingAction !== "REJECT")}
                onClick={() => void submitAction("REJECT")}
              >
                驳回
              </Button>
              <Button
                type="primary"
                icon={<CheckOutlined />}
                loading={submittingAction === "APPROVE"}
                disabled={Boolean(submittingAction && submittingAction !== "APPROVE")}
                onClick={() => void submitAction("APPROVE")}
              >
                同意
              </Button>
            </div>
          </section>
        ) : null}

        <section className="rounded-[8px] border border-slate-200 bg-white px-4 py-4 shadow-[0_8px_26px_rgba(15,23,42,0.06)] sm:px-5">
          <h2 className="m-0 mb-3 text-base font-semibold text-slate-950">审批节点</h2>
          {detail.tasks.length ? (
            <div className="space-y-2">
              {detail.tasks.map((task) => (
                <div
                  key={task.id}
                  className="flex flex-wrap items-start justify-between gap-3 rounded-[8px] border border-slate-100 bg-slate-50 px-3 py-3"
                >
                  <div className="min-w-0">
                    <div className="break-words text-sm font-semibold text-slate-900">{task.nodeName}</div>
                    <div className="mt-1 text-xs leading-5 text-slate-500">
                      审批人：{task.assigneeName || "-"} · {taskStatusLabel(task.status)} · {taskTime(task)}
                    </div>
                  </div>
                  <ApprovalStatusTag status={task.status} />
                </div>
              ))}
            </div>
          ) : (
            <div className="rounded-[8px] border border-dashed border-slate-200 bg-slate-50 px-4 py-6 text-center text-sm text-slate-500">
              暂无审批节点
            </div>
          )}
        </section>

        <section className="rounded-[8px] border border-slate-200 bg-white px-4 py-4 shadow-[0_8px_26px_rgba(15,23,42,0.06)] sm:px-5">
          <h2 className="m-0 mb-3 text-base font-semibold text-slate-950">审批轨迹</h2>
          <ApprovalTimeline items={detail.logs} />
        </section>
      </main>
    </div>
  );
}

export default FeishuApprovalDetailPage;
