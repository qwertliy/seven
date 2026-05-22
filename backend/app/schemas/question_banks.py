from pydantic import BaseModel, Field


class QuestionBankSaveRequest(BaseModel):
    """Create or update one question bank."""

    bank_code: str = Field(alias="bankCode", min_length=1, max_length=64)
    bank_name: str = Field(alias="bankName", min_length=1, max_length=200)
    bank_type: str = Field(default="BASIC", alias="bankType", max_length=32)
    certificate_id: int | None = Field(default=None, alias="certificateId")
    work_type_id: int | None = Field(default=None, alias="workTypeId")
    work_level_id: int | None = Field(default=None, alias="workLevelId")
    work_direction_id: int | None = Field(default=None, alias="workDirectionId")
    status: str = Field(default="ACTIVE", max_length=32)
    legacy_word_class_id: int | None = Field(default=None, alias="legacyWordClassId")
    legacy_card_level_class_id: int | None = Field(default=None, alias="legacyCardLevelClassId")
    legacy_word_direction_class_id: int | None = Field(default=None, alias="legacyWordDirectionClassId")
    legacy_payload: dict | None = Field(default=None, alias="legacyPayload")
    remark: str | None = None


class QuestionBankSubjectSaveRequest(BaseModel):
    """Create or update one subject inside a question bank."""

    subject_name: str = Field(alias="subjectName", min_length=1, max_length=128)
    sort: int = 0
    status: str = Field(default="ACTIVE", max_length=32)
    legacy_id: int | None = Field(default=None, alias="legacyId")
    remark: str | None = None


class QuestionBankChapterSaveRequest(BaseModel):
    """Create or update one chapter inside a subject."""

    subject_id: int = Field(alias="subjectId")
    chapter_name: str = Field(alias="chapterName", min_length=1, max_length=200)
    sort: int = 0
    is_try: bool = Field(default=False, alias="isTry")
    is_sprint: bool = Field(default=False, alias="isSprint")
    status: str = Field(default="ACTIVE", max_length=32)
    legacy_id: int | None = Field(default=None, alias="legacyId")
    remark: str | None = None


class QuestionOptionSaveRequest(BaseModel):
    """Create or update one question option."""

    option_key: str | None = Field(default=None, alias="optionKey", max_length=16)
    option_content: str = Field(alias="optionContent", min_length=1)
    cover_url: str | None = Field(default=None, alias="coverUrl", max_length=2048)
    sort: int = 0
    is_correct: bool = Field(default=False, alias="isCorrect")
    legacy_id: int | None = Field(default=None, alias="legacyId")
    remark: str | None = None


class QuestionSaveRequest(BaseModel):
    """Create or update one question."""

    subject_id: int = Field(alias="subjectId")
    chapter_id: int = Field(alias="chapterId")
    question_type: str = Field(alias="questionType", max_length=32)
    title: str = Field(min_length=1)
    cover_url: str | None = Field(default=None, alias="coverUrl", max_length=2048)
    score: float | None = None
    correct_answer: str | None = Field(default=None, alias="correctAnswer")
    analysis: str | None = None
    difficulty: int | None = Field(default=None, ge=0, le=100)
    is_sprint: bool = Field(default=False, alias="isSprint")
    is_exam_enabled: bool = Field(default=True, alias="isExamEnabled")
    status: str = Field(default="ACTIVE", max_length=32)
    legacy_id: int | None = Field(default=None, alias="legacyId")
    legacy_payload: dict | None = Field(default=None, alias="legacyPayload")
    remark: str | None = None
    options: list[QuestionOptionSaveRequest] = Field(default_factory=list)


class ExamPaperRuleSaveRequest(BaseModel):
    """Create or update one random paper rule."""

    rule_name: str = Field(alias="ruleName", min_length=1, max_length=200)
    bank_id: int = Field(alias="bankId")
    certificate_id: int | None = Field(default=None, alias="certificateId")
    judge_num: int = Field(default=0, alias="judgeNum", ge=0)
    judge_score: float = Field(default=0, alias="judgeScore", ge=0)
    single_num: int = Field(default=0, alias="singleNum", ge=0)
    single_score: float = Field(default=0, alias="singleScore", ge=0)
    multiple_num: int = Field(default=0, alias="multipleNum", ge=0)
    multiple_score: float = Field(default=0, alias="multipleScore", ge=0)
    answer_num: int = Field(default=0, alias="answerNum", ge=0)
    answer_score: float = Field(default=0, alias="answerScore", ge=0)
    pass_score: float = Field(default=0, alias="passScore", ge=0)
    total_score: float = Field(default=0, alias="totalScore", ge=0)
    exam_duration_seconds: int = Field(default=0, alias="examDurationSeconds", ge=0)
    status: str = Field(default="ACTIVE", max_length=32)
    legacy_id: int | None = Field(default=None, alias="legacyId")
    remark: str | None = None


class ExamPaperQuestionSaveRequest(BaseModel):
    """Create or update one question bound to an exam paper."""

    question_id: int = Field(alias="questionId")
    question_type: str = Field(alias="questionType", max_length=32)
    score: float = Field(default=0, ge=0)
    sort: int = 0
    remark: str | None = None


class ExamPaperSaveRequest(BaseModel):
    """Create or update one exam paper."""

    paper_name: str = Field(alias="paperName", min_length=1, max_length=200)
    paper_type: str = Field(default="FIXED", alias="paperType", max_length=32)
    rule_id: int | None = Field(default=None, alias="ruleId")
    bank_id: int = Field(alias="bankId")
    total_score: float = Field(default=0, alias="totalScore", ge=0)
    pass_score: float = Field(default=0, alias="passScore", ge=0)
    exam_duration_seconds: int = Field(default=0, alias="examDurationSeconds", ge=0)
    status: str = Field(default="DRAFT", max_length=32)
    legacy_id: int | None = Field(default=None, alias="legacyId")
    legacy_payload: dict | None = Field(default=None, alias="legacyPayload")
    remark: str | None = None
    questions: list[ExamPaperQuestionSaveRequest] = Field(default_factory=list)
