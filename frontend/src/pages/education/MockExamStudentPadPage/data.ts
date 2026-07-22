import type {
  PadAssignment,
  PadExamQuestion,
  PadModeOption,
  PadTaskConfig,
} from "./types";

const TASK_CONFIG_SOURCE: Record<PadAssignment["taskType"], PadTaskConfig & {
  modeTitle: string;
}> = {
  unit: {
    modeTitle: "单元模考",
    title: "末端试水系统 · 单元模考",
    description: "共5题，按照逐道完成AI读题、语音作答与即时判定；2道必答题需全部通过。",
    durationMinutes: 35,
    questionCount: 5,
    requiredCount: 2,
    randomPoolCount: 8,
    tags: ["报警阀组识别", "末端试水", "水泵控制", "状态切换"],
  },
  module: {
    modeTitle: "模块模考",
    title: "消防给水设施 · 模块模考",
    description: "共7题，按题逐道完成给水设施联动判断；3道必答题需全部通过。",
    durationMinutes: 50,
    questionCount: 7,
    requiredCount: 3,
    randomPoolCount: 12,
    tags: ["水泵控制柜", "主备泵联动", "末端试水", "故障恢复"],
  },
  full: {
    modeTitle: "考前综合模考",
    title: "中级监控 · 考前综合模考",
    description: "共10题，按照逐道完成AI读题、语音作答与即时判定；4道必答题需全部通过。",
    durationMinutes: 90,
    questionCount: 10,
    requiredCount: 4,
    randomPoolCount: 18,
    tags: ["报警确认", "设备识别", "联动反馈", "口述处置"],
  },
};

export const PAD_ASSIGNMENTS: Record<string, PadAssignment> = {
  "7318": {
    code: "7318",
    assignmentId: "ASG-20260713-B07",
    studentName: "张三",
    seatNo: "B-07",
    program: "消防设施操作员（中级·监控）",
    teacher: "王老师",
    taskType: "unit",
    deviceId: "STUDENT-PAD-07",
  },
  "4826": {
    code: "4826",
    assignmentId: "ASG-20260713-B08",
    studentName: "李四",
    seatNo: "B-08",
    program: "消防设施操作员（中级·维保）",
    teacher: "王老师",
    taskType: "module",
    deviceId: "STUDENT-PAD-07",
  },
  "9053": {
    code: "9053",
    assignmentId: "ASG-20260713-B09",
    studentName: "王五",
    seatNo: "B-09",
    program: "消防设施操作员（中级·监控）",
    teacher: "张老师",
    taskType: "full",
    deviceId: "STUDENT-PAD-07",
  },
};

export const PAD_MODE_OPTIONS: PadModeOption[] = Object.entries(TASK_CONFIG_SOURCE).map(
  ([key, task]) => ({
    key: key as PadAssignment["taskType"],
    title: task.modeTitle,
    description: {
      unit: "针对一个训练单元，完成考点指认、操作和口述。",
      module: "覆盖一个完整业务模块，检验多考点协同操作。",
      full: "按综合场景完成设备确认、联动判断和口述处置。",
    }[key],
  }),
);

export const PAD_TASK_CONFIGS: Record<PadAssignment["taskType"], PadTaskConfig> =
  TASK_CONFIG_SOURCE;

const QUESTION_TITLES = [
  "报警阀组识别",
  "末端试水与压力记录",
  "控制柜手动启停消防水泵",
  "主备泵切换",
  "手动/自动状态切换",
  "控制柜故障复位条件",
  "模块操作结果口述报告",
  "报警与给水联动故障处置",
  "现场设备恢复复核",
  "系统复位与结果确认",
];

const QUESTION_TARGETS = [90, 75, 60, 50, 45, 75, 65, 55, 50, 45];
const QUESTION_OPTIONS = ["信号蝶阀", "湿式报警阀", "压力开关", "水力警铃"];
const QUESTION_CATEGORIES = [
  "报警阀组部件识别",
  "末端试水系统操作",
  "消防水泵控制",
  "消防水泵控制",
  "控制状态切换",
  "防排烟系统联动",
  "火灾报警信息处置",
  "消防联动控制",
  "考试现场恢复",
  "系统复位闭环",
];
const QUESTION_DESCRIPTIONS = [
  "请面向报警阀组，依次指出任务要求的部件，并说明检查这些部件时需要确认的状态。",
  "请完成末端试水操作，观察并口述压力与水流状态，最后说明关闭和复位的确认步骤。",
  "请确认控制柜状态，将消防水泵切换到手动控制并完成启动、停止和状态复核。",
  "请说明主泵故障时备用泵的切换条件，并完成切换后的运行状态确认。",
  "请指出手动与自动状态的位置，完成状态切换，并说明不同状态的适用场景。",
];

export const PAD_EXAM_QUESTIONS: PadExamQuestion[] = QUESTION_TITLES.map(
  (title, index) => ({
    id: index + 1,
    title,
    category: QUESTION_CATEGORIES[index],
    kind: index < 4 ? "required" : "random",
    targetSeconds: QUESTION_TARGETS[index],
    description: QUESTION_DESCRIPTIONS[index]
      ?? `请完成“${title}”对应的现场判断、设备操作与口述反馈。`,
    options: QUESTION_OPTIONS,
  }),
);
