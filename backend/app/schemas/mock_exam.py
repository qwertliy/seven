from typing import Literal

from pydantic import BaseModel, Field


class MockExamPadSaveRequest(BaseModel):
    """Store one teacher confirmation for the PAD mock-exam workbench."""

    student_id: int = Field(alias="studentId", gt=0)
    question_index: int = Field(alias="questionIndex", ge=0)
    teacher_score: int = Field(alias="teacherScore", ge=0, le=8)
    teacher_comment: str = Field(alias="teacherComment", min_length=1, max_length=500)
    checklist_results: dict[str, Literal["HIT", "MISS", "ERROR"]] = Field(alias="checklistResults")
    risk_results: dict[str, Literal["SAFE", "ERROR"]] = Field(alias="riskResults")

