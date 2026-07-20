import { apiClient } from "./client";

type ApiResponse<T> = {
  data: T;
};

export type AiQuestionType =
  | "ANSWER"
  | "ORAL"
  | "VIDEO"
  | "HOTSPOT"
  | "PANEL_2D"
  | "PRACTICAL_STEP";

export type AiQuestionStrategy = {
  questionType: AiQuestionType;
  mustReview: boolean;
  autoAdoptHighConfidence: boolean;
};

export type AiGradingRules = {
  lowConfidenceThreshold: number;
  autoAdoptThreshold: number;
  questionStrategies: AiQuestionStrategy[];
  reviewTriggers: {
    criticalScoreEnabled: boolean;
    criticalScoreBandwidth: number;
    scoreDifferenceEnabled: boolean;
    scoreDifferenceThreshold: number;
    keyQuestionTypeEnabled: boolean;
    forbiddenPointEnabled: boolean;
  };
  scorePointWeights: {
    identify: number;
    oral: number;
    operate: number;
    timing: number;
  };
  forbiddenEffects: {
    zeroQuestion: boolean;
    blockUntilCorrected: boolean;
    zeroExam: boolean;
  };
  sampleBackflow: {
    enabled: boolean;
    trainingEnabled: boolean;
    highConfidenceAdoptedOnly: boolean;
  };
};

function unwrap<T>(request: Promise<{ data: ApiResponse<T> }>) {
  return request.then((response) => response.data.data);
}

/** Load the global mock-exam AI grading rules. */
export function fetchAiGradingRules() {
  return unwrap<AiGradingRules>(
    apiClient.get("/api/admin/mock-exams/ai-grading-rules"),
  );
}

/** Persist the global mock-exam AI grading rules. */
export function saveAiGradingRules(payload: AiGradingRules) {
  return unwrap<AiGradingRules>(
    apiClient.put("/api/admin/mock-exams/ai-grading-rules", payload),
  );
}
