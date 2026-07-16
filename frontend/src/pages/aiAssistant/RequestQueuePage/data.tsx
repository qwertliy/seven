import type { ReactNode } from "react";
import {
  AlertTriangle,
  Bot,
  CalendarCheck,
  CheckSquare,
  ClipboardCheck,
  FileCheck2,
  FolderOpen,
  GraduationCap,
  IdCard,
  Lightbulb,
  MessageCircleQuestion,
  PhoneCall,
  ReceiptText,
} from "lucide-react";

export type AiRequestStatus =
  | "PENDING"
  | "CONFIRMING"
  | "PROCESSING"
  | "MANUAL"
  | "DONE";

export type AiRequestType =
  | "资料补交"
  | "退款咨询"
  | "约课确认"
  | "老师答疑"
  | "资料审核"
  | "交付异常"
  | "待确认动作";

export type AiRequestSource = "学员端" | "老师端" | "后台" | "系统";

export type AiRequestItem = {
  id: string;
  type: AiRequestType;
  source: AiRequestSource;
  initiator: string;
  initiatorRole: "STUDENT" | "TEACHER" | "SYSTEM" | "ADMIN";
  phone?: string;
  summary: string;
  aiSuggestion: string;
  confidence: number;
  status: AiRequestStatus;
  owner: string;
  createdAt: string;
  relatedObject: string;
};

export type AssistantTabKey =
  | "appointments"
  | "qa"
  | "materials"
  | "exceptions";

export type AssistantCard = {
  icon: ReactNode;
  title: string;
  subtitle: string;
  action: string;
  datasetKey: AssistantDatasetKey;
};

export type AssistantDatasetKey =
  | "requests"
  | "actions"
  | "appointments"
  | "qa"
  | "qaRisk"
  | "qaSuggestions"
  | "materials"
  | "materialReview"
  | "materialDone"
  | "exceptions"
  | "complaints"
  | "refunds";

export const statusLabelMap: Record<AiRequestStatus, string> = {
  PENDING: "待处理",
  CONFIRMING: "待确认",
  PROCESSING: "处理中",
  MANUAL: "已转人工",
  DONE: "已完成",
};

export const statusOptions = Object.entries(statusLabelMap).map(
  ([value, label]) => ({ value, label }),
);

export const requestTypeOptions: AiRequestType[] = [
  "资料补交",
  "退款咨询",
  "约课确认",
  "老师答疑",
  "资料审核",
  "交付异常",
  "待确认动作",
];

export const sourceOptions: AiRequestSource[] = [
  "学员端",
  "老师端",
  "后台",
  "系统",
];

export const assistantTabs: Array<{ key: AssistantTabKey; label: string }> = [
  { key: "appointments", label: "待确认预约" },
  { key: "qa", label: "老师答疑" },
  { key: "materials", label: "资料处理" },
  { key: "exceptions", label: "交付异常" },
];

export const assistantCards: Record<AssistantTabKey, AssistantCard[]> = {
  appointments: [
    {
      icon: <Bot size={18} />,
      title: "待处理请求 18 条",
      subtitle: "超时 4 条，集中在消防设施操作员报名",
      action: "处理",
      datasetKey: "requests",
    },
    {
      icon: <CheckSquare size={18} />,
      title: "待确认动作 14 条",
      subtitle: "高风险 2 条，需人工确认后执行",
      action: "确认",
      datasetKey: "actions",
    },
    {
      icon: <CalendarCheck size={18} />,
      title: "今日预约待确认 28 条",
      subtitle: "线下实操 18 条，直播课 10 条",
      action: "查看",
      datasetKey: "appointments",
    },
  ],
  qa: [
    {
      icon: <MessageCircleQuestion size={18} />,
      title: "老师待答疑 12 条",
      subtitle: "消防理论 7 条，实操考试 5 条",
      action: "答复",
      datasetKey: "qa",
    },
    {
      icon: <AlertTriangle size={18} />,
      title: "低置信度答复 3 条",
      subtitle: "需教研老师复核后再发送",
      action: "复核",
      datasetKey: "qaRisk",
    },
    {
      icon: <Lightbulb size={18} />,
      title: "今日生成建议 26 条",
      subtitle: "平均置信度 84%，已采纳 19 条",
      action: "查看",
      datasetKey: "qaSuggestions",
    },
  ],
  materials: [
    {
      icon: <IdCard size={18} />,
      title: "资料缺漏识别 9 条",
      subtitle: "身份证照片 4 条，学历证明 3 条",
      action: "处理",
      datasetKey: "materials",
    },
    {
      icon: <FolderOpen size={18} />,
      title: "待人工复核 6 条",
      subtitle: "低清晰度证件与姓名不一致需确认",
      action: "复核",
      datasetKey: "materialReview",
    },
    {
      icon: <FileCheck2 size={18} />,
      title: "今日处理完成 31 条",
      subtitle: "AI 自动提醒学员补交 22 条",
      action: "查看",
      datasetKey: "materialDone",
    },
  ],
  exceptions: [
    {
      icon: <AlertTriangle size={18} />,
      title: "交付异常 7 条",
      subtitle: "未按时开课 3 条，进度落后 4 条",
      action: "处理",
      datasetKey: "exceptions",
    },
    {
      icon: <PhoneCall size={18} />,
      title: "高风险投诉 2 条",
      subtitle: "均已建议转人工并建立跟进记录",
      action: "跟进",
      datasetKey: "complaints",
    },
    {
      icon: <ReceiptText size={18} />,
      title: "退款纠纷 4 条",
      subtitle: "涉及服务进度、资料补交和考试延期",
      action: "查看",
      datasetKey: "refunds",
    },
  ],
};

export const detailRows: Record<AssistantDatasetKey, AiRequestItem[]> = {
  requests: [
    {
      id: "AIR2606150018",
      type: "资料补交",
      source: "学员端",
      initiator: "张三",
      initiatorRole: "STUDENT",
      phone: "13800010018",
      summary: "上传了身份证照片，询问还差什么材料",
      aiSuggestion:
        "识别为报名材料补交，缺「学历证明」「2寸白底照」，可生成资料补交单并提醒。",
      confidence: 88,
      status: "PENDING",
      owner: "未分配",
      createdAt: "2026-06-15T09:24:00+08:00",
      relatedObject: "订单 SO2606150018",
    },
    {
      id: "AIR2606150015",
      type: "退款咨询",
      source: "学员端",
      initiator: "李四",
      initiatorRole: "STUDENT",
      phone: "13800010015",
      summary: "报名失败想退全款，情绪较激动",
      aiSuggestion:
        "涉及退款与费用规则，建议转人工，AI 仅提供退款政策摘要参考。",
      confidence: 42,
      status: "MANUAL",
      owner: "财务-赵老师",
      createdAt: "2026-06-15T09:12:00+08:00",
      relatedObject: "费用流水 FL2606150015",
    },
    {
      id: "AIR2606150010",
      type: "约课确认",
      source: "后台",
      initiator: "王五",
      initiatorRole: "STUDENT",
      phone: "13800010010",
      summary: "想约本周六的线下实操课程",
      aiSuggestion: "已匹配最近可预约场次，建议发送确认卡片。",
      confidence: 91,
      status: "PROCESSING",
      owner: "赵老师",
      createdAt: "2026-06-15T08:58:00+08:00",
      relatedObject: "预约 APP2606150010",
    },
  ],
  actions: [
    {
      id: "AIA2606150006",
      type: "待确认动作",
      source: "后台",
      initiator: "张经理",
      initiatorRole: "ADMIN",
      summary: "批量审核 12 名学员的线下实操预约",
      aiSuggestion: "建议仅通过资料完整且无冲突排课的 10 条，2 条需人工复核。",
      confidence: 86,
      status: "CONFIRMING",
      owner: "教务主管",
      createdAt: "2026-06-15T09:40:00+08:00",
      relatedObject: "批量任务 BAT2606150006",
    },
    {
      id: "AIA2606150005",
      type: "待确认动作",
      source: "系统",
      initiator: "系统",
      initiatorRole: "SYSTEM",
      summary: "将 8 条答疑分配给对应科目老师",
      aiSuggestion: "按科目、负载、在线状态推荐分配方案，需确认后执行。",
      confidence: 79,
      status: "CONFIRMING",
      owner: "张经理",
      createdAt: "2026-06-15T09:31:00+08:00",
      relatedObject: "分配任务 DIS2606150005",
    },
  ],
  appointments: [
    {
      id: "APP2606150028",
      type: "约课确认",
      source: "学员端",
      initiator: "陈佳",
      initiatorRole: "STUDENT",
      phone: "13800010028",
      summary: "预约 6 月 18 日 14:00 线下实操",
      aiSuggestion: "课程权益充足，时间未冲突，建议确认预约。",
      confidence: 92,
      status: "CONFIRMING",
      owner: "赵老师",
      createdAt: "2026-06-15T09:43:00+08:00",
      relatedObject: "课程 消防设施操作员线下实操",
    },
    {
      id: "APP2606150027",
      type: "约课确认",
      source: "学员端",
      initiator: "周倩",
      initiatorRole: "STUDENT",
      phone: "13800010027",
      summary: "预约今晚直播理论课，需发送进入链接",
      aiSuggestion: "已匹配班级直播间，可确认并发送通知。",
      confidence: 89,
      status: "CONFIRMING",
      owner: "李老师",
      createdAt: "2026-06-15T09:36:00+08:00",
      relatedObject: "直播课 LIVE2606150027",
    },
  ],
  qa: [
    {
      id: "QA2606150012",
      type: "老师答疑",
      source: "学员端",
      initiator: "唐宁",
      initiatorRole: "STUDENT",
      phone: "13800010012",
      summary: "消防设施操作员报名需要准备哪些材料？",
      aiSuggestion:
        "参考答复：身份证、学历证明、白底证件照等材料，具体以当地鉴定站要求为准。",
      confidence: 91,
      status: "PENDING",
      owner: "王老师",
      createdAt: "2026-06-15T09:44:00+08:00",
      relatedObject: "科目 消防理论",
    },
    {
      id: "QA2606150011",
      type: "老师答疑",
      source: "学员端",
      initiator: "钱浩",
      initiatorRole: "STUDENT",
      phone: "13800010011",
      summary: "中级消防设施操作员考试难不难？",
      aiSuggestion:
        "建议结合通过率、题库练习情况和实操训练安排答复，避免承诺包过。",
      confidence: 82,
      status: "PENDING",
      owner: "陈老师",
      createdAt: "2026-06-15T09:29:00+08:00",
      relatedObject: "科目 实操考试",
    },
  ],
  qaRisk: [
    {
      id: "QAR2606150003",
      type: "老师答疑",
      source: "学员端",
      initiator: "孙悦",
      initiatorRole: "STUDENT",
      phone: "13800010003",
      summary: "今年鉴定站政策是否会调整？",
      aiSuggestion: "政策类问题存在不确定性，建议引用官方口径并转教研复核。",
      confidence: 48,
      status: "MANUAL",
      owner: "教研-周老师",
      createdAt: "2026-06-15T09:22:00+08:00",
      relatedObject: "政策问答 POL2606150003",
    },
  ],
  qaSuggestions: [
    {
      id: "QAS2606150026",
      type: "老师答疑",
      source: "学员端",
      initiator: "吴晴",
      initiatorRole: "STUDENT",
      phone: "13800010026",
      summary: "报名入口在哪里？",
      aiSuggestion: "已生成报名入口说明和材料准备清单。",
      confidence: 90,
      status: "DONE",
      owner: "王老师",
      createdAt: "2026-06-15T09:46:00+08:00",
      relatedObject: "知识点 报名流程",
    },
  ],
  materials: [
    {
      id: "MAT2606150009",
      type: "资料审核",
      source: "学员端",
      initiator: "郑楠",
      initiatorRole: "STUDENT",
      phone: "13800010009",
      summary: "身份证反面未上传",
      aiSuggestion: "识别缺身份证国徽面，建议发起补交提醒。",
      confidence: 94,
      status: "PENDING",
      owner: "资料组-林老师",
      createdAt: "2026-06-15T09:41:00+08:00",
      relatedObject: "报名资料 MAT2606150009",
    },
    {
      id: "MAT2606150008",
      type: "资料审核",
      source: "学员端",
      initiator: "梁晨",
      initiatorRole: "STUDENT",
      phone: "13800010008",
      summary: "学历证明图片模糊，无法识别学校名称",
      aiSuggestion: "建议转人工复核，并提醒重新上传清晰图片。",
      confidence: 58,
      status: "MANUAL",
      owner: "资料组-林老师",
      createdAt: "2026-06-15T09:33:00+08:00",
      relatedObject: "报名资料 MAT2606150008",
    },
  ],
  materialReview: [
    {
      id: "MRV2606150006",
      type: "资料审核",
      source: "系统",
      initiator: "系统",
      initiatorRole: "SYSTEM",
      summary: "身份证姓名与订单学员姓名存在一个字差异",
      aiSuggestion: "建议人工核验是否为录入错误，暂不自动通过。",
      confidence: 51,
      status: "MANUAL",
      owner: "资料主管",
      createdAt: "2026-06-15T09:17:00+08:00",
      relatedObject: "报名资料 MRV2606150006",
    },
  ],
  materialDone: [
    {
      id: "MDN2606150031",
      type: "资料审核",
      source: "学员端",
      initiator: "李娜",
      initiatorRole: "STUDENT",
      phone: "13800010031",
      summary: "学历证明已补交并通过识别",
      aiSuggestion: "已同步报名资料完整状态。",
      confidence: 96,
      status: "DONE",
      owner: "资料组-林老师",
      createdAt: "2026-06-15T09:45:00+08:00",
      relatedObject: "报名资料 MDN2606150031",
    },
  ],
  exceptions: [
    {
      id: "EXP2606150007",
      type: "交付异常",
      source: "系统",
      initiator: "系统",
      initiatorRole: "SYSTEM",
      summary: "线下实操班原定 6 月 15 日开课，场地未确认",
      aiSuggestion: "建议通知班主任跟进场地并同步学员延期说明。",
      confidence: 81,
      status: "PENDING",
      owner: "教务主管",
      createdAt: "2026-06-15T09:35:00+08:00",
      relatedObject: "班级 CLS2606150007",
    },
    {
      id: "EXP2606150006",
      type: "交付异常",
      source: "系统",
      initiator: "系统",
      initiatorRole: "SYSTEM",
      summary: "4 名学员连续 7 天未完成理论课学习",
      aiSuggestion: "建议生成跟进任务并推送学习提醒。",
      confidence: 87,
      status: "PROCESSING",
      owner: "班主任-邱老师",
      createdAt: "2026-06-15T09:19:00+08:00",
      relatedObject: "学习记录 LRN2606150006",
    },
  ],
  complaints: [
    {
      id: "CPL2606150002",
      type: "交付异常",
      source: "学员端",
      initiator: "许薇",
      initiatorRole: "STUDENT",
      phone: "13800010002",
      summary: "反馈老师答疑不及时，要求主管回电",
      aiSuggestion: "建议立即转人工，生成投诉跟进单并设置 2 小时 SLA。",
      confidence: 73,
      status: "MANUAL",
      owner: "张经理",
      createdAt: "2026-06-15T09:11:00+08:00",
      relatedObject: "投诉 CPL2606150002",
    },
  ],
  refunds: [
    {
      id: "RFD2606150004",
      type: "退款咨询",
      source: "学员端",
      initiator: "宋洋",
      initiatorRole: "STUDENT",
      phone: "13800010004",
      summary: "认为未开课应全额退款",
      aiSuggestion:
        "需结合合同、课程交付记录、资料审核进度，建议财务人工处理。",
      confidence: 45,
      status: "MANUAL",
      owner: "财务-赵老师",
      createdAt: "2026-06-15T09:25:00+08:00",
      relatedObject: "退款 RFD2606150004",
    },
  ],
};

const mainRequestSeeds: AiRequestItem[] = [
  ...detailRows.requests,
  {
    id: "AIR2606150012",
    type: "约课确认",
    source: "学员端",
    initiator: "王五",
    initiatorRole: "STUDENT",
    phone: "13800010012",
    summary: "想约本周六的线下实操课",
    aiSuggestion: "权益充足且周六巴南校区有名额，可直接生成预约待确认。",
    confidence: 91,
    status: "PROCESSING",
    owner: "教务-王老师",
    createdAt: "2026-06-15T09:08:00+08:00",
    relatedObject: "剩余实操权益 2 次",
  },
  {
    id: "AIR2606150009",
    type: "老师答疑",
    source: "老师端",
    initiator: "王老师",
    initiatorRole: "TEACHER",
    summary: "消操中级报名材料怎么核对？",
    aiSuggestion: "引用《消操中级报名材料清单 v3》，列出 6 项必交材料与审核要点。",
    confidence: 95,
    status: "DONE",
    owner: "AI 自动",
    createdAt: "2026-06-15T08:56:00+08:00",
    relatedObject: "知识库问答",
  },
  {
    id: "AIR2606150007",
    type: "交付异常",
    source: "老师端",
    initiator: "李老师",
    initiatorRole: "TEACHER",
    summary: "这批 9 个学员资料退回怎么批量催办？",
    aiSuggestion: "生成批量催办，并给出每人缺失材料明细，可一键发送提醒。",
    confidence: 84,
    status: "PENDING",
    owner: "李老师",
    createdAt: "2026-06-15T08:44:00+08:00",
    relatedObject: "同节点学员",
  },
  {
    id: "AIR2606150003",
    type: "资料补交",
    source: "学员端",
    initiator: "钱七",
    initiatorRole: "STUDENT",
    phone: "13800010003",
    summary: "我现在到哪一步了？什么时候考试？",
    aiSuggestion: "当前「入围确认」节点，考试预计 7 月中旬，待鉴定站名单下达后通知。",
    confidence: 93,
    status: "DONE",
    owner: "AI 自动",
    createdAt: "2026-06-15T08:31:00+08:00",
    relatedObject: "进度查询",
  },
];

const generatedStatuses: AiRequestStatus[] = [
  ...Array<AiRequestStatus>(16).fill("PENDING"),
  ...Array<AiRequestStatus>(7).fill("PROCESSING"),
  ...Array<AiRequestStatus>(6).fill("MANUAL"),
  ...Array<AiRequestStatus>(26).fill("DONE"),
];

const generatedTypes: AiRequestType[] = [
  "资料补交",
  "约课确认",
  "老师答疑",
  "交付异常",
  "资料审核",
  "退款咨询",
];

const generatedSources: AiRequestSource[] = ["学员端", "老师端", "后台", "系统"];

const generatedOwners = [
  "未分配",
  "教务-王老师",
  "教务-李老师",
  "财务-赵老师",
  "资料组-林老师",
  "AI 自动",
];

const generatedSummaries = [
  "报名材料缺少学历证明，学员询问是否会影响审核",
  "想把周末线下实操改到巴南校区",
  "老师需要确认标准答复是否可以直接发送",
  "学员连续 7 天未完成理论课学习",
  "证件照片清晰度不足，无法识别人像边界",
  "学员咨询退费规则并要求主管回电",
];

const generatedSuggestions = [
  "识别为资料补交，可生成缺失材料清单并发送提醒。",
  "已匹配可预约场次，建议由教务确认后发送通知。",
  "可引用知识库标准答案，费用和政策类表达需人工复核。",
  "建议生成跟进任务，并推送学习提醒给学员和班主任。",
  "建议转人工复核，同时提醒重新上传清晰图片。",
  "低置信度费用诉求，建议转财务人工处理。",
];

function buildGeneratedRequest(index: number, status: AiRequestStatus): AiRequestItem {
  const type = generatedTypes[index % generatedTypes.length];
  const confidence =
    status === "MANUAL"
      ? 42 + (index % 16)
      : status === "DONE"
      ? 86 + (index % 11)
      : 72 + (index % 22);
  const source = generatedSources[index % generatedSources.length];
  const owner = status === "DONE" ? "AI 自动" : generatedOwners[index % generatedOwners.length];
  const minute = String(Math.max(0, 29 - index)).padStart(2, "0");

  return {
    id: `AIR260615${String(index + 19).padStart(4, "0")}`,
    type,
    source,
    initiator: source === "系统" ? "系统" : `学员${String(index + 8).padStart(2, "0")}`,
    initiatorRole: source === "老师端" ? "TEACHER" : source === "系统" ? "SYSTEM" : "STUDENT",
    phone: source === "学员端" ? `1380001${String(index + 100).slice(-4)}` : undefined,
    summary: generatedSummaries[index % generatedSummaries.length],
    aiSuggestion: generatedSuggestions[index % generatedSuggestions.length],
    confidence: Math.min(confidence, 98),
    status,
    owner,
    createdAt: `2026-06-15T08:${minute}:00+08:00`,
    relatedObject: `${type}任务 AI${String(index + 1).padStart(4, "0")}`,
  };
}

export const mainRequests: AiRequestItem[] = [
  ...mainRequestSeeds,
  ...generatedStatuses.map((status, index) => buildGeneratedRequest(index, status)),
].sort((a, b) => b.createdAt.localeCompare(a.createdAt));

export const metricCards = [
  { label: "今日新增请求", value: "62", hint: "较昨日 +9", tone: "default" },
  { label: "待处理", value: "18", hint: "其中超时 4 条", tone: "warning" },
  { label: "AI 低置信度 / 已转人工", value: "7", hint: "需人工确认", tone: "danger" },
  { label: "AI 自动解决率", value: "71%", hint: "较上周 +5%", tone: "success" },
] as const;

export const tabCounts = [
  { label: "全部", value: "ALL", count: 62, className: "" },
  { label: "待处理", value: "PENDING", count: 18, className: "is-warning" },
  { label: "处理中", value: "PROCESSING", count: 9, className: "is-info" },
  { label: "已转人工", value: "MANUAL", count: 7, className: "is-danger" },
  { label: "已完成", value: "DONE", count: 28, className: "is-success" },
] as const;

export const categoryIconMap: Record<AiRequestType, ReactNode> = {
  资料补交: <IdCard size={14} />,
  退款咨询: <ReceiptText size={14} />,
  约课确认: <CalendarCheck size={14} />,
  老师答疑: <GraduationCap size={14} />,
  资料审核: <ClipboardCheck size={14} />,
  交付异常: <AlertTriangle size={14} />,
  待确认动作: <CheckSquare size={14} />,
};
