export type PadPageStage = "home" | "exam";
export type PadExamMode = "unit" | "module" | "full";
export type ExamAnswerPhase =
  | "idle"
  | "reading"
  | "understood"
  | "prompt"
  | "answering"
  | "judging"
  | "done";

export type PadAssignment = {
  code: string;
  assignmentId: string;
  studentName: string;
  seatNo: string;
  program: string;
  teacher: string;
  taskType: PadExamMode;
  deviceId: string;
};

export type PadModeOption = {
  key: PadExamMode;
  title: string;
  description: string;
};

export type PadTaskConfig = {
  title: string;
  description: string;
  durationMinutes: number;
  questionCount: number;
  requiredCount: number;
  randomPoolCount: number;
  tags: string[];
};

export type PadExamQuestion = {
  id: number;
  title: string;
  category: string;
  kind: "required" | "random";
  targetSeconds: number;
  description: string;
  options: string[];
};
