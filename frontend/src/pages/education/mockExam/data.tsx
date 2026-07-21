import type { ReactNode } from "react";
import type { FileAsset } from "@/api/storage";
import {
  BookOpenText,
  CircleAlert,
  Clock3,
  FileImage,
  Grid3X3,
  MonitorSmartphone,
  Tablet,
  Video,
} from "lucide-react";

export type MockExamTaskStatus = "DRAFT" | "PENDING" | "RUNNING" | "PENDING_REVIEW" | "FINISHED";
export type MockExamReviewState = "WAIT" | "LOW_CONFIDENCE" | "NONE" | "UNEXECUTED";
export type MockExamMode = "ALL" | "PRACTICAL" | "THEORY" | "REVIEW";
export type MockExamType = "RANDOM_THEORY" | "OFFLINE_UNIT_PRACTICAL" | "OFFLINE_COMPREHENSIVE_PRACTICAL";

export type MockExamTask = {
  id: number;
  name: string;
  code: string;
  durationText: string;
  examType: MockExamType;
  mode: "TEACHER_PAD" | "STUDENT_PAPER";
  modeLabel: string;
  materialTags: string[];
  scope: string;
  progressText: string;
  reviewState: MockExamReviewState;
  reviewText: string;
  status: MockExamTaskStatus;
  statusText: string;
  nextStep: string;
  syncText?: string;
  syncVariant?: "success" | "warning" | "danger";
  teacher?: string;
  confidenceText?: string;
};

export type SceneType = "PANEL_2D" | "IMAGE_HOTSPOT" | "VIDEO" | "MODEL_3D";
export type SceneStatus = "PUBLISHED" | "DRAFT" | "CALLBACK_ONLY";

export type MockExamScene = {
  id: number;
  name: string;
  code: string;
  type: SceneType;
  typeLabel: string;
  systemCategory: string;
  direction: string;
  questionCount: number;
  hotspotCount?: number;
  version: string;
  status: SceneStatus;
  statusText: string;
  maintainer: string;
  assets?: FileAsset[];
  hotspots?: MockExamHotspot[];
};

export type MockExamHotspot = {
  id: number;
  name: string;
  x: number;
  y: number;
  radius: number;
  forbidden: "NO" | "CLEAR_QUESTION" | "BLOCK_UNTIL_CORRECT";
};

export const mockExamStats = [
  {
    value: "2",
    label: "进行中任务",
    description: "随机理论 1 · 现场实操 1",
  },
  {
    value: "2",
    label: "待执行任务",
    description: "按班级、方向或指定学员开放",
  },
  {
    value: "17",
    label: "异常待复核题",
    description: "普通系统判定不进入复核队列",
    descriptionClassName: "text-red-500",
  },
  {
    value: "71%",
    label: "近 30 天通过率",
    description: "普通理论 78% · 实操口述 62%",
  },
];

export const sceneStats = [
  {
    value: "56",
    label: "场景素材",
    description: "图片 38 · 视频 12 · 面板 6",
  },
  {
    value: "214",
    label: "热点点位",
    description: "平均每场景 3.8 个",
  },
  {
    value: "128",
    label: "关联题目",
    description: "指认/口述/步骤题",
  },
  {
    value: "24",
    label: "PAD 任务引用",
    description: "本周新增 6 个",
    descriptionClassName: "text-emerald-600",
  },
];

export const mockExamModeTabs: Array<{
  key: MockExamMode;
  label: string;
  icon: ReactNode;
}> = [
  { key: "ALL", label: "全部模考", icon: <Grid3X3 size={15} /> },
  { key: "PRACTICAL", label: "现场实操模考", icon: <Tablet size={15} /> },
  { key: "THEORY", label: "随机理论模考", icon: <BookOpenText size={15} /> },
  { key: "REVIEW", label: "异常待复核", icon: <Clock3 size={15} /> },
];

export const sceneTabs = [
  { key: "ALL", label: "全部", count: 56 },
  { key: "IMAGE_HOTSPOT", label: "图片热点", count: 38 },
  { key: "PANEL_2D", label: "2D 面板", count: 6 },
  { key: "VIDEO", label: "视频", count: 12 },
  { key: "DRAFT", label: "草稿", count: 4 },
];

export const mockExamTasks: MockExamTask[] = [
  {
    id: 1,
    name: "消操中级监控 · 系统随机理论模考",
    code: "RM20260714006",
    durationText: "100 题",
    examType: "RANDOM_THEORY",
    mode: "STUDENT_PAPER",
    modeLabel: "学员小程序随机组卷",
    materialTags: ["练习题库", "规则 R-MON-07", "100题"],
    scope: "监控方向全部学员 · 182 人",
    progressText: "124/182 已完成 68%",
    reviewState: "NONE",
    reviewText: "系统直接判定",
    status: "RUNNING",
    statusText: "进行中",
    nextStep: "查看未交卷学员",
    syncText: "121 人三端一致 · 3 人同步异常",
    syncVariant: "success",
  },
  {
    id: 2,
    name: "消操中级监控实操模拟 · 末端试水",
    code: "ME20260624018",
    durationText: "45 分钟",
    examType: "OFFLINE_UNIT_PRACTICAL",
    mode: "TEACHER_PAD",
    modeLabel: "老师 + 学员 Pad",
    materialTags: ["2D 场景图", "热点指认", "语音口述"],
    scope: "7月周末班 · 28 人",
    progressText: "16/28 已完成 57%",
    reviewState: "LOW_CONFIDENCE",
    reviewText: "异常待复核 6",
    status: "RUNNING",
    statusText: "进行中",
    nextStep: "继续考试",
    syncText: "系统初评已同步 · 6题待复核",
    syncVariant: "success",
    confidenceText: "AI 初评需复核",
  },
  {
    id: 3,
    name: "消操中级监控口述模拟 · 报警阀组识别",
    code: "ME20260624011",
    durationText: "30 分钟",
    examType: "OFFLINE_UNIT_PRACTICAL",
    mode: "TEACHER_PAD",
    modeLabel: "老师 + 学员 Pad",
    materialTags: ["图片热点", "语音转写", "系统初评"],
    scope: "8月考前班 · 36 人",
    progressText: "36/36 已完成 100%",
    reviewState: "LOW_CONFIDENCE",
    reviewText: "异常待复核 11",
    status: "PENDING_REVIEW",
    statusText: "异常待复核",
    nextStep: "仅确认异常题",
    syncText: "初评已同步 · 待复核后更新",
    syncVariant: "success",
  },
  {
    id: 4,
    name: "消操中级维保 · 周度随机理论模考",
    code: "RM20260710003",
    durationText: "100 题",
    examType: "RANDOM_THEORY",
    mode: "STUDENT_PAPER",
    modeLabel: "学员小程序随机组卷",
    materialTags: ["练习题库", "规则 R-MTN-04", "100题"],
    scope: "维保冲刺班 · 46 人",
    progressText: "46/46 已完成 100%",
    reviewState: "NONE",
    reviewText: "系统直接判定",
    status: "FINISHED",
    statusText: "已结束",
    nextStep: "查看成绩分析",
    syncText: "三端已同步 46 人",
    syncVariant: "success",
  },
  {
    id: 5,
    name: "消操中级监控 · 月度随机理论模考",
    code: "RM20260718009",
    durationText: "100 题",
    examType: "RANDOM_THEORY",
    mode: "STUDENT_PAPER",
    modeLabel: "学员小程序随机组卷",
    materialTags: ["练习题库", "规则 R-MON-08", "100题"],
    scope: "7月周末班 · 28 人",
    progressText: "0/28 已完成 0%",
    reviewState: "NONE",
    reviewText: "系统直接判定",
    status: "PENDING",
    statusText: "待执行",
    nextStep: "提醒参加",
    syncText: "等待交卷后同步",
    syncVariant: "warning",
  },
  {
    id: 6,
    name: "消操中级监控 · 现场实操综合模拟",
    code: "ME20260715002",
    durationText: "40 分钟",
    examType: "OFFLINE_COMPREHENSIVE_PRACTICAL",
    mode: "TEACHER_PAD",
    modeLabel: "老师 + 学员 Pad",
    materialTags: ["2D 场景图", "热点指认", "语音口述"],
    scope: "监控方向重点班 · 32 人",
    progressText: "22/32 已完成 69%",
    reviewState: "WAIT",
    reviewText: "异常待复核 4",
    status: "RUNNING",
    statusText: "进行中",
    nextStep: "继续现场评分",
    syncText: "系统初评已同步 · 4题待复核",
    syncVariant: "success",
  },
  {
    id: 7,
    name: "消操中级监控 · 月度实操模拟",
    code: "ME20260712007",
    durationText: "35 分钟",
    examType: "OFFLINE_COMPREHENSIVE_PRACTICAL",
    mode: "TEACHER_PAD",
    modeLabel: "老师 + 学员 Pad",
    materialTags: ["图片热点", "语音转写", "系统初评"],
    scope: "8月考前班 · 24 人",
    progressText: "24/24 已完成 100%",
    reviewState: "LOW_CONFIDENCE",
    reviewText: "异常待复核 7",
    status: "PENDING_REVIEW",
    statusText: "异常待复核",
    nextStep: "仅确认异常题",
    syncText: "初评已同步 · 待复核后更新",
    syncVariant: "success",
  },
  {
    id: 8,
    name: "消操中级维保 · 课后随机理论模考",
    code: "RM20260708005",
    durationText: "100 题",
    examType: "RANDOM_THEORY",
    mode: "STUDENT_PAPER",
    modeLabel: "学员小程序随机组卷",
    materialTags: ["练习题库", "规则 R-MTN-05", "100题"],
    scope: "维保冲刺班 · 40 人",
    progressText: "40/40 已完成 100%",
    reviewState: "NONE",
    reviewText: "系统直接判定",
    status: "DRAFT",
    statusText: "草稿",
    nextStep: "配置开放范围",
    syncText: "等待发布后同步",
    syncVariant: "success",
  },
];

export const mockExamScenes: MockExamScene[] = [
  {
    id: 1,
    name: "火灾报警控制器 + 末端试水阀组",
    code: "SCENE2D031",
    type: "PANEL_2D",
    typeLabel: "2D 面板",
    systemCategory: "火灾自动报警系统",
    direction: "消操中级 · 监控",
    questionCount: 8,
    hotspotCount: 5,
    version: "v3",
    status: "PUBLISHED",
    statusText: "已发布",
    maintainer: "张老师",
  },
  {
    id: 2,
    name: "湿式报警阀组识别",
    code: "SCENEIMG018",
    type: "IMAGE_HOTSPOT",
    typeLabel: "图片热点",
    systemCategory: "自动喷水灭火系统",
    direction: "消操中级 · 维保",
    questionCount: 12,
    hotspotCount: 6,
    version: "v2",
    status: "PUBLISHED",
    statusText: "已发布",
    maintainer: "李老师",
  },
  {
    id: 3,
    name: "消防水泵控制柜面板",
    code: "SCENE2D024",
    type: "PANEL_2D",
    typeLabel: "2D 面板",
    systemCategory: "自动喷水灭火系统",
    direction: "消操中级 · 维保",
    questionCount: 5,
    hotspotCount: 9,
    version: "v1",
    status: "PUBLISHED",
    statusText: "已发布",
    maintainer: "李老师",
  },
  {
    id: 4,
    name: "主备泵切换流程视频",
    code: "SCENEVID007",
    type: "VIDEO",
    typeLabel: "视频",
    systemCategory: "自动喷水灭火系统",
    direction: "消操中级 · 维保",
    questionCount: 4,
    version: "v1",
    status: "PUBLISHED",
    statusText: "已发布",
    maintainer: "题库运营",
  },
  {
    id: 5,
    name: "防火卷帘联动检查",
    code: "SCENEIMG042",
    type: "IMAGE_HOTSPOT",
    typeLabel: "图片热点",
    systemCategory: "防排烟及防火分隔设施",
    direction: "消操中级 · 监控",
    questionCount: 0,
    hotspotCount: 4,
    version: "v1",
    status: "DRAFT",
    statusText: "草稿",
    maintainer: "题库运营",
  },
  {
    id: 6,
    name: "厨房油锅灭火（虚拟灭火）",
    code: "SCENE3D101",
    type: "MODEL_3D",
    typeLabel: "3D 预留",
    systemCategory: "灭火器实操",
    direction: "消操中级 · 通用",
    questionCount: 1,
    version: "v1",
    status: "CALLBACK_ONLY",
    statusText: "仅回传",
    maintainer: "系统预留",
  },
];

export const typeIconMap: Record<SceneType, ReactNode> = {
  PANEL_2D: <Grid3X3 size={13} />,
  IMAGE_HOTSPOT: <FileImage size={13} />,
  VIDEO: <Video size={13} />,
  MODEL_3D: <MonitorSmartphone size={13} />,
};

export const typeClassMap: Record<SceneType, string> = {
  PANEL_2D: "bg-emerald-100 text-emerald-700",
  IMAGE_HOTSPOT: "bg-blue-100 text-blue-700",
  VIDEO: "bg-violet-100 text-violet-700",
  MODEL_3D: "bg-slate-100 text-slate-600",
};

export const statusVariantMap: Record<
  MockExamTaskStatus | SceneStatus,
  "info" | "success" | "warning" | "danger"
> = {
  RUNNING: "success",
  PENDING: "warning",
  PENDING_REVIEW: "warning",
  FINISHED: "info",
  DRAFT: "warning",
  PUBLISHED: "success",
  CALLBACK_ONLY: "info",
};

export const reviewVariantMap: Record<MockExamReviewState, "info" | "success" | "warning" | "danger"> = {
  WAIT: "warning",
  LOW_CONFIDENCE: "warning",
  NONE: "success",
  UNEXECUTED: "info",
};

export const warningIcon = <CircleAlert size={14} />;
