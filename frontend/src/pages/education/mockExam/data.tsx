import type { ReactNode } from "react";
import type { FileAsset } from "@/api/storage";
import {
  BookOpenText,
  CheckCircle2,
  CircleAlert,
  Clock3,
  FileImage,
  Grid3X3,
  MonitorSmartphone,
  Tablet,
  Video,
} from "lucide-react";

export type MockExamTaskStatus = "RUNNING" | "PENDING_REVIEW" | "FINISHED" | "DRAFT";
export type MockExamReviewState = "WAIT" | "LOW_CONFIDENCE" | "NONE" | "UNEXECUTED";
export type MockExamMode = "PAD" | "PAPER" | "REVIEW" | "FINISHED";

export type MockExamTask = {
  id: number;
  name: string;
  code: string;
  durationText: string;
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
    value: "42",
    label: "进行中任务",
    description: "普通理论 18 · 老师/PAD 24",
  },
  {
    value: "126",
    label: "今日待执行",
    description: "按班级和学员排队",
  },
  {
    value: "34",
    label: "待复核",
    description: "低置信度 11 条",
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
  { key: "PAD", label: "老师/PAD 智能模考", icon: <Tablet size={15} /> },
  { key: "PAPER", label: "学员端普通理论模考", icon: <BookOpenText size={15} /> },
  { key: "REVIEW", label: "待复核", icon: <Clock3 size={15} /> },
  { key: "FINISHED", label: "已结束", icon: <CheckCircle2 size={15} /> },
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
    name: "消操中级监控实操模拟 · 末端试水",
    code: "ME20260624018",
    durationText: "45 分钟",
    mode: "TEACHER_PAD",
    modeLabel: "老师/PAD",
    materialTags: ["2D 场景图", "热点指认", "口述"],
    scope: "7月周末班 · 28 人",
    progressText: "16/28 已测",
    reviewState: "WAIT",
    reviewText: "待复核 6",
    status: "RUNNING",
    statusText: "进行中",
    nextStep: "继续现场评分",
    teacher: "王敏",
  },
  {
    id: 2,
    name: "消操中级监控口述模拟 · 报警阀组识别",
    code: "ME20260624011",
    durationText: "老师王敏",
    mode: "TEACHER_PAD",
    modeLabel: "老师/PAD",
    materialTags: ["图片热点", "语音转写", "AI 初评"],
    scope: "8月考前班 · 36 人",
    progressText: "36/36 已测",
    reviewState: "LOW_CONFIDENCE",
    reviewText: "低置信度 11",
    status: "PENDING_REVIEW",
    statusText: "待复核",
    nextStep: "教师确认最终分",
    confidenceText: "AI 初评需复核",
  },
  {
    id: 3,
    name: "消操中级监控理论全真模拟卷一",
    code: "P202606001",
    durationText: "客观题自动评分",
    mode: "STUDENT_PAPER",
    modeLabel: "学员端",
    materialTags: ["单选", "多选", "判断"],
    scope: "基础班/冲刺班 · 182 人",
    progressText: "124/182 已交卷",
    reviewState: "NONE",
    reviewText: "不需复核",
    status: "RUNNING",
    statusText: "进行中",
    nextStep: "等待学员完成",
  },
  {
    id: 4,
    name: "消操中级控制柜 2D 面板题卡",
    code: "SCENE2DV3",
    durationText: "6 道操作点",
    mode: "TEACHER_PAD",
    modeLabel: "老师/PAD",
    materialTags: ["2D 面板", "点击事件", "步骤扣分"],
    scope: "老师端题卡库",
    progressText: "-",
    reviewState: "UNEXECUTED",
    reviewText: "未执行",
    status: "DRAFT",
    statusText: "草稿",
    nextStep: "补齐评分点",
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
  PENDING_REVIEW: "warning",
  FINISHED: "info",
  DRAFT: "warning",
  PUBLISHED: "success",
  CALLBACK_ONLY: "info",
};

export const reviewVariantMap: Record<MockExamReviewState, "info" | "success" | "warning" | "danger"> = {
  WAIT: "warning",
  LOW_CONFIDENCE: "danger",
  NONE: "info",
  UNEXECUTED: "info",
};

export const warningIcon = <CircleAlert size={14} />;
