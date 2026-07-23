from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.core.exceptions import AppError
from app.schemas.mock_exam import MockExamPadSaveRequest
from app.services.mock_exam import get_mock_exam_pad_workbench, save_mock_exam_pad_score


def _payload(**overrides) -> MockExamPadSaveRequest:
    """Build one valid teacher PAD score payload."""
    values = {
        "studentId": 1,
        "questionIndex": 2,
        "teacherScore": 6,
        "teacherComment": "遗漏压力值记录和主机复位确认。",
        "checklistResults": {"alarm": "HIT", "pressure": "MISS"},
        "riskResults": {"reset_before_verify": "SAFE"},
    }
    values.update(overrides)
    return MockExamPadSaveRequest.model_validate(values)


def test_workbench_contains_complete_scoring_context() -> None:
    """Return candidates, questions, checklist, risks and AI review together."""
    data = get_mock_exam_pad_workbench(Mock())

    assert len(data["students"]) == 5
    assert len(data["questions"]) == 5
    assert sum(item["score"] for item in data["checklist"]) == 8
    assert data["risks"]
    assert "64%" in data["aiReview"]


def test_save_score_commits_and_returns_confirmation() -> None:
    """Commit a valid teacher score confirmation."""
    database = Mock()

    result = save_mock_exam_pad_score(database, _payload(), operator_id=9)

    database.commit.assert_called_once_with()
    assert result == {"saved": True, "studentId": 1, "questionIndex": 2, "teacherScore": 6}


def test_save_score_rejects_unknown_student() -> None:
    """Reject score writes for a candidate outside the workbench queue."""
    with pytest.raises(AppError) as error:
        save_mock_exam_pad_score(Mock(), _payload(studentId=999), operator_id=9)

    assert error.value.code == "EDU-MOCK-EXAM-STUDENT-NOT-FOUND-001"


def test_score_payload_rejects_out_of_range_score() -> None:
    """Reject teacher scores outside the eight-point question range."""
    with pytest.raises(ValidationError):
        _payload(teacherScore=9)
