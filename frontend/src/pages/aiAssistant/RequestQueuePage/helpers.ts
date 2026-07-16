import { formatDateTime } from "@/utils/date";
import { statusLabelMap, type AiRequestItem, type AiRequestStatus } from "./data";

/** 判断请求发起人是否为学员。 */
export function isStudentRequest(record: AiRequestItem) {
  return record.initiatorRole === "STUDENT";
}

/** 根据队列状态返回表格标签颜色。 */
export function getStatusColor(status: AiRequestStatus) {
  const colorMap: Record<AiRequestStatus, string> = {
    PENDING: "gold",
    CONFIRMING: "orange",
    PROCESSING: "blue",
    MANUAL: "red",
    DONE: "green",
  };
  return colorMap[status];
}

/** 根据 AI 置信度返回进度条状态。 */
export function getConfidenceStatus(confidence: number) {
  if (confidence < 60) return "exception" as const;
  if (confidence < 80) return "normal" as const;
  return "success" as const;
}

/** 在请求主要字段中进行关键词匹配。 */
export function matchKeyword(record: AiRequestItem, keyword: string) {
  if (!keyword) return true;
  const normalized = keyword.toLowerCase();
  return [
    record.id,
    record.type,
    record.source,
    record.initiator,
    record.summary,
    record.aiSuggestion,
    record.owner,
    record.relatedObject,
  ]
    .join(" ")
    .toLowerCase()
    .includes(normalized);
}

/** 根据用户输入生成当前页面上下文下的模拟 AI 回复。 */
export function buildAiReply(input: string, activeTabLabel: string) {
  if (/退款|退费/.test(input)) {
    return "根据当前 AI 请求队列页面，退款类请求应先标记为「低置信度 / 转人工」。可引用合同、课程交付记录和已产生费用生成摘要，再由财务确认是否执行。";
  }

  if (/预约|约课|实操|直播/.test(input)) {
    return `根据当前「${activeTabLabel}」上下文，线下实操优先校验权益和场地，直播课优先发送确认通知。高风险动作仍需要在处理弹窗里点「采纳并执行」后落地。`;
  }

  if (/资料|身份证|学历|照片/.test(input)) {
    return "资料类请求会先识别缺漏字段、生成补交清单，再进入队列留痕。低清晰度或姓名不一致的记录建议转人工复核。";
  }

  if (/老师|答疑|问题|考试/.test(input)) {
    return "老师答疑会生成「AI参考答复 + 置信度 + 关联学员/科目」。政策、费用承诺和考试通过率类问题建议先复核再发送。";
  }

  return `我已基于当前 AI 请求队列页面和「${activeTabLabel}」上下文生成受控建议卡。你可以继续输入具体请求，或点击上方卡片查看明细。`;
}

/** 将表格数据导出为 CSV 文件。 */
export function exportCsv(rows: AiRequestItem[]) {
  const headers = [
    "请求编号",
    "请求类型",
    "来源",
    "发起人",
    "请求摘要",
    "AI建议",
    "AI置信度",
    "状态",
    "负责人",
    "创建时间",
  ];
  const escapeCell = (value: string | number) =>
    `"${String(value).replace(/"/g, '""')}"`;
  const body = rows.map((item) =>
    [
      item.id,
      item.type,
      item.source,
      item.initiator,
      item.summary,
      item.aiSuggestion,
      `${item.confidence}%`,
      statusLabelMap[item.status],
      item.owner,
      formatDateTime(item.createdAt),
    ]
      .map(escapeCell)
      .join(","),
  );
  const blob = new Blob([`\ufeff${[headers.map(escapeCell).join(","), ...body].join("\n")}`], {
    type: "text/csv;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `AI请求队列_${new Date().toISOString().slice(0, 10)}.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
