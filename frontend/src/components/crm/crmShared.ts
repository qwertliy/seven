import type { StageOption } from "../../api/crm";

export const DEFAULT_OPPORTUNITY_STAGE_SUMMARY = [
  { stageCode: "all", label: "全部", count: 0 },
  { stageCode: "initial_contact", label: "初步接触", count: 0 },
  { stageCode: "requirement_analysis", label: "需求确认", count: 0 },
  { stageCode: "proposal_quote", label: "方案报价", count: 0 },
  { stageCode: "bidding", label: "招投标", count: 0 },
  { stageCode: "commercial_negotiation", label: "商务谈判", count: 0 },
  { stageCode: "won", label: "赢单", count: 0 },
  { stageCode: "lost", label: "输单", count: 0 },
];

export const DEFAULT_PROJECT_STAGE_SUMMARY = [
  { stageCode: "all", label: "全部", count: 0 },
  { stageCode: "project_init", label: "项目立项", count: 0 },
  { stageCode: "preparation", label: "启动准备", count: 0 },
  { stageCode: "delivery_execution", label: "交付执行", count: 0 },
  { stageCode: "stage_acceptance", label: "阶段验收", count: 0 },
  { stageCode: "project_closure", label: "项目结项", count: 0 },
  { stageCode: "terminated", label: "已终止", count: 0 },
];

const enterpriseStatusLabelMap: Record<string, string> = {
  ACTIVE: "合作中",
  INACTIVE: "已停用",
  DISABLED: "已停用",
};

const opportunityStageLabelMap: Record<string, string> = {
  initial_contact: "初步接触",
  requirement_analysis: "需求确认",
  proposal_quote: "方案报价",
  bidding: "招投标",
  commercial_negotiation: "商务谈判",
  won: "赢单",
  lost: "输单",
};

const projectStageLabelMap: Record<string, string> = {
  project_init: "项目立项",
  preparation: "启动准备",
  delivery_execution: "交付执行",
  stage_acceptance: "阶段验收",
  project_closure: "项目结项",
  terminated: "已终止",
};

export function formatCurrency(value?: number | null) {
  if (value === undefined || value === null) {
    return "-";
  }

  return new Intl.NumberFormat("zh-CN", {
    style: "currency",
    currency: "CNY",
    maximumFractionDigits: 0,
  }).format(value);
}

export function formatPercent(value?: number | null) {
  if (value === undefined || value === null) {
    return "-";
  }

  return `${value}%`;
}

export function buildStageMap(items: StageOption[]) {
  return items.reduce<Record<string, string>>((acc, item) => {
    acc[item.code] = item.label;
    return acc;
  }, {});
}

export function getOpportunityStageTone(stage: string) {
  if (stage === "won") {
    return "success" as const;
  }
  if (stage === "lost") {
    return "danger" as const;
  }
  if (stage === "proposal_quote" || stage === "bidding") {
    return "warning" as const;
  }
  if (stage === "initial_contact") {
    return "neutral" as const;
  }
  return "info" as const;
}

export function getProjectStageTone(stage: string) {
  if (stage === "project_closure") {
    return "success" as const;
  }
  if (stage === "terminated") {
    return "danger" as const;
  }
  if (stage === "delivery_execution" || stage === "stage_acceptance") {
    return "warning" as const;
  }
  if (stage === "project_init") {
    return "neutral" as const;
  }
  return "info" as const;
}

export function formatDateTime(value?: string | null) {
  if (!value) {
    return "-";
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value.replace("T", " ").replace("Z", "");
  }
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(parsed);
}

export function getEnterpriseStatusLabel(status?: string | null) {
  if (!status) {
    return "-";
  }
  return enterpriseStatusLabelMap[status] || status;
}

export function getCrmStageLabel(
  stageCode?: string | null,
  bizType?: "opportunity" | "project",
) {
  if (!stageCode) {
    return "-";
  }
  if (bizType === "project") {
    return projectStageLabelMap[stageCode] || stageCode;
  }
  return opportunityStageLabelMap[stageCode] || projectStageLabelMap[stageCode] || stageCode;
}

export function getNameAvatarText(name?: string | null) {
  if (!name) {
    return "系统";
  }
  return name.trim().slice(0, 1) || "系";
}
