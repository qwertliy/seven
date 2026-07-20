from typing import Literal

from pydantic import BaseModel, Field


QuestionStrategyCode = Literal[
    "ANSWER",
    "ORAL",
    "VIDEO",
    "HOTSPOT",
    "PANEL_2D",
    "PRACTICAL_STEP",
]


class QuestionStrategyRequest(BaseModel):
    """AI grading strategy for one subjective question type."""

    questionType: QuestionStrategyCode
    mustReview: bool = True
    autoAdoptHighConfidence: bool = False


class ReviewTriggerRequest(BaseModel):
    """Rules that force an AI grading result into teacher review."""

    criticalScoreEnabled: bool = True
    criticalScoreBandwidth: int = Field(default=5, ge=0, le=20)
    scoreDifferenceEnabled: bool = True
    scoreDifferenceThreshold: int = Field(default=15, ge=1, le=100)
    keyQuestionTypeEnabled: bool = True
    forbiddenPointEnabled: bool = True


class ScorePointWeightsRequest(BaseModel):
    """Default scores for each reusable score-point type."""

    identify: int = Field(default=10, ge=0, le=100)
    oral: int = Field(default=15, ge=0, le=100)
    operate: int = Field(default=10, ge=0, le=100)
    timing: int = Field(default=10, ge=0, le=100)


class ForbiddenEffectsRequest(BaseModel):
    """Default effects applied after a forbidden score point is hit."""

    zeroQuestion: bool = True
    blockUntilCorrected: bool = True
    zeroExam: bool = False


class SampleBackflowRequest(BaseModel):
    """Controls for reviewed sample collection and model training."""

    enabled: bool = True
    trainingEnabled: bool = False
    highConfidenceAdoptedOnly: bool = True


class AiGradingRuleSaveRequest(BaseModel):
    """Save payload for the mock-exam AI grading rules page."""

    lowConfidenceThreshold: int = Field(default=60, ge=40, le=70)
    autoAdoptThreshold: int = Field(default=85, ge=75, le=95)
    questionStrategies: list[QuestionStrategyRequest] = Field(min_length=6, max_length=6)
    reviewTriggers: ReviewTriggerRequest
    scorePointWeights: ScorePointWeightsRequest
    forbiddenEffects: ForbiddenEffectsRequest
    sampleBackflow: SampleBackflowRequest
