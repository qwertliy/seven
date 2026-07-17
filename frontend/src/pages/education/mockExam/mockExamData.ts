export type MockExamReviewStatus = "AI_AUTO" | "PENDING" | "REVIEWED";
export type MockExamPassStatus = "PASS" | "FAIL" | "PENDING";
export type MockExamQuestionType = "ORAL" | "ANSWER" | "VIDEO" | "HOTSPOT";
export type MockExamRiskFlag = "NONE" | "BORDERLINE" | "FORBIDDEN_HIT" | "BLOCKED";

export type MockExamScoreRecord = {
  id: string;
  studentId?: number;
  studentName: string;
  studentPhone: string;
  examName: string;
  questionTitle?: string;
  totalScore: number;
  maxScore: number;
  aiConfidence?: number;
  reviewStatus: MockExamReviewStatus;
  passStatus: MockExamPassStatus;
  questionType: MockExamQuestionType;
  riskFlag: MockExamRiskFlag;
  aiScore: number;
  finalScore?: number;
  reviewedAt?: string;
  reviewOpinion?: string;
  qualitySample?: boolean;
  submittedAt: string;
};

export type MockExamReviewItem = MockExamScoreRecord & {
  questionStem: string;
  answerDuration: string;
  transcript: string;
  hitKeywords: string[];
  missedKeywords: string[];
  aiBreakdown: Array<{
    label: string;
    value: string;
    tone: "green" | "amber" | "blue";
  }>;
  aiFindings: Array<{
    type: "ok" | "error" | "warn" | "info";
    text: string;
  }>;
};

export const reviewStatusText: Record<MockExamReviewStatus, string> = {
  AI_AUTO: "AI 自动",
  PENDING: "待复核",
  REVIEWED: "已复核",
};

export const passStatusText: Record<MockExamPassStatus, string> = {
  PASS: "通过",
  FAIL: "不通过",
  PENDING: "待定",
};

export const questionTypeText: Record<MockExamQuestionType, string> = {
  ORAL: "口述题",
  ANSWER: "解答题",
  VIDEO: "视频题",
  HOTSPOT: "图片热点题",
};

export const riskFlagText: Record<MockExamRiskFlag, string> = {
  NONE: "无",
  BORDERLINE: "临界分",
  FORBIDDEN_HIT: "禁止性命中",
  BLOCKED: "阻断",
};

export const mockExamOptions = [
  "消操中级监控理论模拟考试",
  "消操中级监控口述模拟考试",
  "消操中级实操模拟考试",
  "消操中级监控综合模拟考试",
];

export const initialMockExamRecords: MockExamScoreRecord[] = [
  {
    id: "ME202607170001",
    studentId: 1001,
    studentName: "张三",
    studentPhone: "138****5678",
    examName: "消操中级监控理论模拟考试",
    totalScore: 82,
    maxScore: 100,
    reviewStatus: "AI_AUTO",
    passStatus: "PASS",
    questionType: "ANSWER",
    riskFlag: "NONE",
    aiScore: 82,
    submittedAt: "2026-07-17T09:22:00+08:00",
  },
  {
    id: "ME202607170002",
    studentId: 1002,
    studentName: "钱七",
    studentPhone: "135****8765",
    examName: "消操中级监控口述模拟考试",
    questionTitle: "第3题 报警阀组识别",
    totalScore: 48,
    maxScore: 100,
    aiConfidence: 48,
    reviewStatus: "PENDING",
    passStatus: "PENDING",
    questionType: "ORAL",
    riskFlag: "BORDERLINE",
    aiScore: 6,
    submittedAt: "2026-07-17T10:12:00+08:00",
  },
  {
    id: "ME202607170003",
    studentId: 1003,
    studentName: "孙八",
    studentPhone: "136****2233",
    examName: "消操中级实操模拟考试",
    questionTitle: "控制柜面板识别",
    totalScore: 152,
    maxScore: 200,
    aiConfidence: 52,
    reviewStatus: "PENDING",
    passStatus: "PENDING",
    questionType: "ANSWER",
    riskFlag: "NONE",
    aiScore: 12,
    submittedAt: "2026-07-17T10:34:00+08:00",
  },
  {
    id: "ME202607170004",
    studentId: 1004,
    studentName: "王五",
    studentPhone: "137****9876",
    examName: "消操中级监控综合模拟考试",
    totalScore: 238,
    maxScore: 300,
    aiConfidence: 91,
    reviewStatus: "REVIEWED",
    passStatus: "PASS",
    questionType: "VIDEO",
    riskFlag: "NONE",
    aiScore: 18,
    finalScore: 18,
    reviewedAt: "2026-07-17T11:20:00+08:00",
    reviewOpinion: "AI 评分与教师复核一致，计入正式成绩。",
    submittedAt: "2026-07-17T08:46:00+08:00",
  },
  {
    id: "ME202607170005",
    studentId: 1005,
    studentName: "周九",
    studentPhone: "139****6655",
    examName: "消操中级实操模拟考试",
    questionTitle: "主备泵切换",
    totalScore: 0,
    maxScore: 20,
    aiConfidence: 67,
    reviewStatus: "PENDING",
    passStatus: "PENDING",
    questionType: "VIDEO",
    riskFlag: "FORBIDDEN_HIT",
    aiScore: 0,
    submittedAt: "2026-07-17T11:02:00+08:00",
  },
  {
    id: "ME202607170006",
    studentId: 1006,
    studentName: "吴十",
    studentPhone: "132****0198",
    examName: "消操中级监控口述模拟考试",
    questionTitle: "探测器测试流程",
    totalScore: 58,
    maxScore: 100,
    aiConfidence: 74,
    reviewStatus: "PENDING",
    passStatus: "PENDING",
    questionType: "ORAL",
    riskFlag: "NONE",
    aiScore: 8,
    submittedAt: "2026-07-17T11:18:00+08:00",
  },
  {
    id: "ME202607170007",
    studentId: 1007,
    studentName: "郑十一",
    studentPhone: "131****7788",
    examName: "消操中级实操模拟考试",
    questionTitle: "控制柜部件指认",
    totalScore: 76,
    maxScore: 100,
    aiConfidence: 85,
    reviewStatus: "PENDING",
    passStatus: "PENDING",
    questionType: "HOTSPOT",
    riskFlag: "NONE",
    aiScore: 9,
    submittedAt: "2026-07-17T11:42:00+08:00",
  },
];

export const reviewDetails: Record<string, MockExamReviewItem> = {
  ME202607170002: {
    ...initialMockExamRecords[1],
    questionStem:
      "请观看湿式报警阀组视频，口述说明该阀组的主要组成部件，以及末端试水时的正确操作顺序。",
    answerDuration: "1分12秒",
    transcript:
      "这个报警阀组主要有湿式报警阀、压力开关、水力警铃，还有延迟器。末端试水的时候，先打开末端试水阀，看压力表，然后听水力警铃响不响。报警阀那个信号蝶阀我不太记得了。",
    hitKeywords: ["湿式报警阀", "压力开关", "水力警铃", "延迟器", "末端试水阀"],
    missedKeywords: ["信号蝶阀", "记录压力值", "关闭试水阀复位"],
    aiBreakdown: [
      { label: "部件识别", value: "3/4", tone: "green" },
      { label: "操作顺序", value: "2/4", tone: "amber" },
      { label: "表达完整性", value: "1/2", tone: "green" },
      { label: "AI 总分", value: "6/10", tone: "blue" },
    ],
    aiFindings: [
      { type: "ok", text: "识别出湿式报警阀、压力开关、水力警铃、延迟器，部件命中较完整。" },
      { type: "error", text: "遗漏信号蝶阀，扣 1 分。" },
      { type: "warn", text: "末端试水操作顺序表述不完整，未提到记录压力值、关闭试水阀复位。" },
      { type: "info", text: "AI 置信度低：口语化表达和中途停顿较多，建议教师确认。" },
    ],
  },
};

export function getReviewDetail(record: MockExamScoreRecord): MockExamReviewItem {
  return reviewDetails[record.id] ?? {
    ...record,
    questionStem: record.questionTitle || "请根据现场模拟任务完成作答，并说明关键步骤与注意事项。",
    answerDuration: "1分05秒",
    transcript: "学员完成了主要步骤，但部分关键动作描述不够完整，需要教师根据现场记录确认。",
    hitKeywords: ["主要步骤", "关键动作"],
    missedKeywords: ["复位", "记录结果"],
    aiBreakdown: [
      { label: "关键步骤", value: `${Math.min(record.aiScore, 8)}/10`, tone: "amber" },
      { label: "表达完整性", value: "3/5", tone: "green" },
      { label: "风险识别", value: record.riskFlag === "FORBIDDEN_HIT" ? "0/5" : "4/5", tone: record.riskFlag === "FORBIDDEN_HIT" ? "amber" : "green" },
      { label: "AI 总分", value: `${record.aiScore}`, tone: "blue" },
    ],
    aiFindings: [
      { type: record.riskFlag === "FORBIDDEN_HIT" ? "error" : "ok", text: record.riskFlag === "FORBIDDEN_HIT" ? "命中禁止性规则，建议教师重点复核。" : "主要步骤已覆盖，建议核对细节。" },
      { type: "warn", text: "部分表述存在缺项，需结合评分规则确认最终得分。" },
    ],
  };
}
