"""Request schemas for the new question bank center."""

from pydantic import BaseModel, Field


class NewBankSaveRequest(BaseModel):
    """Create or update a new question bank and its selected scope."""
    bank_name: str = Field(alias="bankName", min_length=1, max_length=200)
    certificate_id: int | None = Field(default=None, alias="certificateId")
    is_default: bool = Field(default=False, alias="isDefault")
    bank_type: str = Field(default="BASIC", alias="bankType", max_length=32)
    status: str = Field(default="ACTIVE", max_length=32)
    subject_ids: list[int] = Field(default_factory=list, alias="subjectIds")
    chapter_ids: list[int] = Field(default_factory=list, alias="chapterIds")
    remark: str | None = None


class NewSubjectSaveRequest(BaseModel):
    """Create or update one subject."""
    subject_name: str = Field(alias="subjectName", min_length=1, max_length=128)
    certificate_id: int | None = Field(default=None, alias="certificateId")
    sort: int = Field(default=0, ge=0)
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = None


class NewChapterSaveRequest(BaseModel):
    """Create or update one chapter."""
    subject_id: int = Field(alias="subjectId")
    chapter_name: str = Field(alias="chapterName", min_length=1, max_length=200)
    sort: int = Field(default=0, ge=0)
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = None


class NewQuestionOptionRequest(BaseModel):
    """Save a question option."""
    option_key: str = Field(alias="optionKey", min_length=1, max_length=16)
    option_content: str = Field(alias="optionContent", min_length=1)
    cover_url: str | None = Field(default=None, alias="coverUrl", max_length=2048)
    is_correct: bool = Field(default=False, alias="isCorrect")
    sort: int = Field(default=0, ge=0)


class NewQuestionSaveRequest(BaseModel):
    """Create or update a question and options."""
    chapter_id: int = Field(alias="chapterId")
    question_type: str = Field(alias="questionType", max_length=32)
    title: str = Field(min_length=1)
    cover_url: str | None = Field(default=None, alias="coverUrl", max_length=2048)
    score: float | None = Field(default=None, ge=0)
    correct_answer: str | None = Field(default=None, alias="correctAnswer")
    analysis: str | None = None
    difficulty: int | None = Field(default=None, ge=1, le=5)
    is_sprint: bool = Field(default=False, alias="isSprint")
    is_exam_enabled: bool = Field(default=True, alias="isExamEnabled")
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = None
    options: list[NewQuestionOptionRequest] = Field(default_factory=list)


class NewRuleSaveRequest(BaseModel):
    """Create or update an isolated question bank rule."""
    bank_id: int = Field(alias="bankId")
    rule_type: str = Field(alias="ruleType", max_length=32)
    rule_name: str = Field(alias="ruleName", min_length=1, max_length=200)
    scope_config: dict = Field(default_factory=dict, alias="scopeConfig")
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = None
