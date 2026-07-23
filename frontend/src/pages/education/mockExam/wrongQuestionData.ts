export type WrongQuestionSource = "PRACTICE" | "PRACTICE_EXAM" | "TRUE_EXAM" | "MOCK_EXAM";
export type WrongQuestionMasteryStatus = "ALL" | "REPEATED" | "MASTERED";
export type WrongQuestionType = "SINGLE" | "MULTIPLE" | "JUDGE";

export type WrongQuestionSourceStat = {
  source: WrongQuestionSource;
  count: number;
};

export type WrongQuestionSummary = {
  id: string;
  questionId: string;
  title: string;
  questionType: WrongQuestionType;
  questionTypeLabel: string;
  knowledgePoint: string;
  module: string;
  direction: string;
  affectedStudentCount: number;
  affectedStudentNames: string[];
  totalWrongCount: number;
  avgWrongCount: number;
  sourceStats: WrongQuestionSourceStat[];
  latestWrongAt: string;
  latestWrongStudentName: string;
  classNames: string[];
  repeatedStudentCount: number;
  masteredCount: number;
  correctAnswer: string;
  latestWrongAnswer: string;
};

export type WrongQuestionStudentRecord = {
  studentId: number;
  studentName: string;
  studentNo: string;
  phone: string;
  className: string;
  direction: string;
  wrongCount: number;
  sourceStats: WrongQuestionSourceStat[];
  latestSource: WrongQuestionSource;
  masteryStatus: Exclude<WrongQuestionMasteryStatus, "ALL">;
  latestWrongAt: string;
};

export type WrongQuestionStudentProfile = {
  studentId: number;
  studentName: string;
  studentNo: string;
  phone: string;
  statusLabel: string;
  direction: string;
  className: string;
  campusName: string;
  teacherName: string;
  latestStudyAt: string;
  stats: {
    answeredCount: number;
    comprehensiveAccuracy: number;
    practiceRecordCount: number;
    examAverageScore: number;
    totalWrongCount: number;
    weakPointCount: number;
  };
  sourceSummary: Array<{
    source: WrongQuestionSource;
    recordCount: number;
    wrongCount: number;
  }>;
};

export const wrongQuestionSourceMeta: Record<
  WrongQuestionSource,
  { label: string; shortLabel: string; className: string }
> = {
  PRACTICE: {
    label: "练习题作答",
    shortLabel: "练习作答",
    className: "source-practice",
  },
  PRACTICE_EXAM: {
    label: "练习考试",
    shortLabel: "练习考试",
    className: "source-practice-exam",
  },
  TRUE_EXAM: {
    label: "真题考试",
    shortLabel: "真题考试",
    className: "source-true-exam",
  },
  MOCK_EXAM: {
    label: "模拟考试",
    shortLabel: "模拟考试",
    className: "source-mock-exam",
  },
};

export const wrongQuestionSummaries: WrongQuestionSummary[] = [
  {
    id: "q-alarm-02",
    questionId: "q-alarm-02",
    title: "手动火灾报警按钮底边距地面的高度宜为多少？",
    questionType: "SINGLE",
    questionTypeLabel: "单选题",
    knowledgePoint: "火灾自动报警",
    module: "消防设施监控",
    direction: "监控",
    affectedStudentCount: 4,
    affectedStudentNames: ["张三", "李四", "王五", "赵六"],
    totalWrongCount: 10,
    avgWrongCount: 2.5,
    sourceStats: [
      { source: "PRACTICE", count: 3 },
      { source: "PRACTICE_EXAM", count: 2 },
      { source: "TRUE_EXAM", count: 3 },
      { source: "MOCK_EXAM", count: 2 },
    ],
    latestWrongAt: "2026-07-14T07:56:00",
    latestWrongStudentName: "赵六",
    classNames: ["7月周末班", "7月晚班"],
    repeatedStudentCount: 3,
    masteredCount: 2,
    correctAnswer: "C · 1.3m~1.5m",
    latestWrongAnswer: "B · 1.0m~1.2m",
  },
  {
    id: "q-water-02",
    questionId: "q-water-02",
    title: "末端试水装置通常不包含以下哪项部件？",
    questionType: "SINGLE",
    questionTypeLabel: "单选题",
    knowledgePoint: "水灭火系统",
    module: "自动喷水灭火系统",
    direction: "维保",
    affectedStudentCount: 3,
    affectedStudentNames: ["张三", "李四", "赵六"],
    totalWrongCount: 10,
    avgWrongCount: 3.3,
    sourceStats: [
      { source: "PRACTICE", count: 3 },
      { source: "PRACTICE_EXAM", count: 1 },
      { source: "TRUE_EXAM", count: 1 },
      { source: "MOCK_EXAM", count: 5 },
    ],
    latestWrongAt: "2026-07-14T10:08:00",
    latestWrongStudentName: "李四",
    classNames: ["7月周末班", "7月晚班"],
    repeatedStudentCount: 3,
    masteredCount: 0,
    correctAnswer: "D · 试水接头",
    latestWrongAnswer: "A · 试水阀",
  },
  {
    id: "q-evac-01",
    questionId: "q-evac-01",
    title: "消防应急照明灯具的设置部位包括哪些？",
    questionType: "MULTIPLE",
    questionTypeLabel: "多选题",
    knowledgePoint: "安全疏散",
    module: "消防安全基础",
    direction: "监控",
    affectedStudentCount: 2,
    affectedStudentNames: ["王五", "赵六"],
    totalWrongCount: 3,
    avgWrongCount: 1.5,
    sourceStats: [
      { source: "PRACTICE", count: 1 },
      { source: "PRACTICE_EXAM", count: 1 },
      { source: "TRUE_EXAM", count: 0 },
      { source: "MOCK_EXAM", count: 1 },
    ],
    latestWrongAt: "2026-07-13T21:02:00",
    latestWrongStudentName: "赵六",
    classNames: ["7月周末班", "7月晚班"],
    repeatedStudentCount: 1,
    masteredCount: 1,
    correctAnswer: "A/B/C · 疏散通道、楼梯间、安全出口",
    latestWrongAnswer: "A/C · 疏散通道、安全出口",
  },
  {
    id: "q-system-11",
    questionId: "q-system-11",
    title: "发生火灾时，消防联动控制器应接收哪些反馈信号？",
    questionType: "MULTIPLE",
    questionTypeLabel: "多选题",
    knowledgePoint: "联动控制",
    module: "消防设施监控",
    direction: "监控",
    affectedStudentCount: 2,
    affectedStudentNames: ["王五", "赵六"],
    totalWrongCount: 3,
    avgWrongCount: 1.5,
    sourceStats: [
      { source: "PRACTICE", count: 1 },
      { source: "PRACTICE_EXAM", count: 0 },
      { source: "TRUE_EXAM", count: 0 },
      { source: "MOCK_EXAM", count: 2 },
    ],
    latestWrongAt: "2026-07-13T20:48:00",
    latestWrongStudentName: "赵六",
    classNames: ["7月周末班", "7月晚班"],
    repeatedStudentCount: 1,
    masteredCount: 0,
    correctAnswer: "启动、反馈、故障、监管信号",
    latestWrongAnswer: "启动、监管信号",
  },
  {
    id: "q-monitor-03",
    questionId: "q-monitor-03",
    title: "现场设备恢复后主机仍显示报警，应优先执行哪项操作？",
    questionType: "SINGLE",
    questionTypeLabel: "单选题",
    knowledgePoint: "消防设施监控",
    module: "消防设施监控",
    direction: "监控",
    affectedStudentCount: 2,
    affectedStudentNames: ["张三", "赵六"],
    totalWrongCount: 3,
    avgWrongCount: 1.5,
    sourceStats: [
      { source: "PRACTICE", count: 1 },
      { source: "PRACTICE_EXAM", count: 1 },
      { source: "TRUE_EXAM", count: 1 },
      { source: "MOCK_EXAM", count: 0 },
    ],
    latestWrongAt: "2026-07-13T20:36:00",
    latestWrongStudentName: "赵六",
    classNames: ["7月周末班", "7月晚班"],
    repeatedStudentCount: 1,
    masteredCount: 0,
    correctAnswer: "B · 查明报警点并确认现场状态",
    latestWrongAnswer: "D · 直接复位主机",
  },
];

export const wrongQuestionStudentRecords: Record<string, WrongQuestionStudentRecord[]> = {
  "q-alarm-02": [
    {
      studentId: 15001,
      studentName: "赵六",
      studentNo: "STU20260528018",
      phone: "136****5432",
      className: "7月晚班",
      direction: "监控",
      wrongCount: 4,
      sourceStats: [
        { source: "PRACTICE", count: 2 },
        { source: "PRACTICE_EXAM", count: 1 },
        { source: "MOCK_EXAM", count: 1 },
      ],
      latestSource: "PRACTICE",
      masteryStatus: "REPEATED",
      latestWrongAt: "2026-07-14T07:56:00",
    },
    {
      studentId: 15002,
      studentName: "张三",
      studentNo: "STU20260315001",
      phone: "138****5601",
      className: "7月周末班",
      direction: "监控",
      wrongCount: 3,
      sourceStats: [
        { source: "PRACTICE", count: 1 },
        { source: "TRUE_EXAM", count: 1 },
        { source: "MOCK_EXAM", count: 1 },
      ],
      latestSource: "MOCK_EXAM",
      masteryStatus: "REPEATED",
      latestWrongAt: "2026-07-13T20:58:00",
    },
    {
      studentId: 15003,
      studentName: "王五",
      studentNo: "STU20260516009",
      phone: "139****5409",
      className: "7月周末班",
      direction: "监控",
      wrongCount: 2,
      sourceStats: [
        { source: "PRACTICE_EXAM", count: 1 },
        { source: "TRUE_EXAM", count: 1 },
      ],
      latestSource: "PRACTICE_EXAM",
      masteryStatus: "MASTERED",
      latestWrongAt: "2026-07-13T19:42:00",
    },
    {
      studentId: 15004,
      studentName: "李四",
      studentNo: "STU20260408012",
      phone: "137****5612",
      className: "7月周末班",
      direction: "维保",
      wrongCount: 1,
      sourceStats: [{ source: "TRUE_EXAM", count: 1 }],
      latestSource: "TRUE_EXAM",
      masteryStatus: "MASTERED",
      latestWrongAt: "2026-07-12T15:06:00",
    },
  ],
};

export const wrongQuestionStudentProfiles: Record<number, WrongQuestionStudentProfile> = {
  15001: {
    studentId: 15001,
    studentName: "赵六",
    studentNo: "STU20260528018",
    phone: "136****5432",
    statusLabel: "在学",
    direction: "消防设施操作员（中级·监控）",
    className: "7月晚班",
    campusName: "江北校区",
    teacherName: "王老师",
    latestStudyAt: "2026-07-13T21:05:00",
    stats: {
      answeredCount: 42,
      comprehensiveAccuracy: 52,
      practiceRecordCount: 0,
      examAverageScore: 61,
      totalWrongCount: 29,
      weakPointCount: 6,
    },
    sourceSummary: [
      { source: "PRACTICE", recordCount: 0, wrongCount: 0 },
      { source: "PRACTICE_EXAM", recordCount: 0, wrongCount: 0 },
      { source: "TRUE_EXAM", recordCount: 0, wrongCount: 0 },
      { source: "MOCK_EXAM", recordCount: 0, wrongCount: 0 },
    ],
  },
};

/** Find a wrong question by route id and provide a stable fallback for prototype links. */
export function getWrongQuestionById(questionId?: string) {
  return (
    wrongQuestionSummaries.find((item) => item.questionId === questionId || item.id === questionId) ??
    wrongQuestionSummaries[0]
  );
}

/** Resolve affected student rows for a question, falling back to the first screenshot question. */
export function getWrongQuestionStudentRecords(questionId?: string) {
  const resolvedQuestion = getWrongQuestionById(questionId);
  return wrongQuestionStudentRecords[resolvedQuestion.questionId] ?? wrongQuestionStudentRecords["q-alarm-02"];
}

/** Resolve the prototype student profile shown from the wrong-question detail page. */
export function getWrongQuestionStudentProfile(studentId?: string | number) {
  const numericId = Number(studentId);
  return wrongQuestionStudentProfiles[numericId] ?? wrongQuestionStudentProfiles[15001];
}
