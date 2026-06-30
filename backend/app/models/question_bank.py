from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import AuditMixin, Base


class QuestionBank(AuditMixin, Base):
    """Store one question bank resource."""

    __tablename__ = "question_banks"
    __table_args__ = (UniqueConstraint("bank_code", name="uq_question_banks_code"),)

    bank_code: Mapped[str] = mapped_column(String(64), nullable=False)
    bank_name: Mapped[str] = mapped_column(String(200), nullable=False)
    bank_type: Mapped[str] = mapped_column(String(32), default="BASIC", nullable=False)
    certificate_id: Mapped[int | None] = mapped_column(ForeignKey("certificates.id"), index=True)
    work_type_id: Mapped[int | None] = mapped_column(ForeignKey("work_types.id"), index=True)
    work_level_id: Mapped[int | None] = mapped_column(ForeignKey("work_levels.id"), index=True)
    work_direction_id: Mapped[int | None] = mapped_column(ForeignKey("work_directions.id"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    legacy_word_class_id: Mapped[int | None] = mapped_column(Integer, index=True)
    legacy_card_level_class_id: Mapped[int | None] = mapped_column(Integer, index=True)
    legacy_word_direction_class_id: Mapped[int | None] = mapped_column(Integer, index=True)
    legacy_payload: Mapped[dict | None] = mapped_column(JSON)
    remark: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class QuestionBankSubject(AuditMixin, Base):
    """Store one subject inside a question bank."""

    __tablename__ = "question_bank_subjects"
    __table_args__ = (UniqueConstraint("bank_id", "subject_name", name="uq_question_bank_subjects_bank_name"),)

    bank_id: Mapped[int] = mapped_column(ForeignKey("question_banks.id"), index=True, nullable=False)
    subject_name: Mapped[str] = mapped_column(String(128), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    remark: Mapped[str | None] = mapped_column(Text)
    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class QuestionBankChapter(AuditMixin, Base):
    """Store one chapter inside a subject."""

    __tablename__ = "question_bank_chapters"
    __table_args__ = (
        UniqueConstraint("bank_id", "subject_id", "chapter_name", name="uq_question_bank_chapters_scope_name"),
    )

    bank_id: Mapped[int] = mapped_column(ForeignKey("question_banks.id"), index=True, nullable=False)
    subject_id: Mapped[int] = mapped_column(ForeignKey("question_bank_subjects.id"), index=True, nullable=False)
    chapter_name: Mapped[str] = mapped_column(String(200), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_try: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_sprint: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    remark: Mapped[str | None] = mapped_column(Text)
    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class Question(AuditMixin, Base):
    """Store one question and its legacy source metadata."""

    __tablename__ = "questions"

    bank_id: Mapped[int] = mapped_column(ForeignKey("question_banks.id"), index=True, nullable=False)
    subject_id: Mapped[int] = mapped_column(ForeignKey("question_bank_subjects.id"), index=True, nullable=False)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("question_bank_chapters.id"), index=True, nullable=False)
    question_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    cover_url: Mapped[str | None] = mapped_column(String(2048))
    score: Mapped[float | None] = mapped_column(Numeric(10, 2))
    correct_answer: Mapped[str | None] = mapped_column(Text)
    analysis: Mapped[str | None] = mapped_column(Text)
    difficulty: Mapped[int | None] = mapped_column(Integer)
    is_sprint: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_exam_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    practice_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    correct_rate: Mapped[float | None] = mapped_column(Numeric(10, 2))
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    legacy_payload: Mapped[dict | None] = mapped_column(JSON)
    remark: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class QuestionOption(AuditMixin, Base):
    """Store one question option."""

    __tablename__ = "question_options"
    __table_args__ = (UniqueConstraint("question_id", "option_key", name="uq_question_options_question_key"),)

    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"), index=True, nullable=False)
    option_key: Mapped[str] = mapped_column(String(16), nullable=False)
    option_content: Mapped[str] = mapped_column(Text, nullable=False)
    cover_url: Mapped[str | None] = mapped_column(String(2048))
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    remark: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class ExamPaperRule(AuditMixin, Base):
    """Store one random paper rule."""

    __tablename__ = "exam_paper_rules"
    __table_args__ = (UniqueConstraint("legacy_id", name="uq_exam_paper_rules_legacy_id"),)

    rule_name: Mapped[str] = mapped_column(String(200), nullable=False)
    bank_id: Mapped[int] = mapped_column(ForeignKey("question_banks.id"), index=True, nullable=False)
    certificate_id: Mapped[int | None] = mapped_column(ForeignKey("certificates.id"), index=True)
    judge_num: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    judge_score: Mapped[float] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    single_num: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    single_score: Mapped[float] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    multiple_num: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    multiple_score: Mapped[float] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    answer_num: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    answer_score: Mapped[float] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    pass_score: Mapped[float] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    total_score: Mapped[float] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    exam_duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    remark: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class ExamPaper(AuditMixin, Base):
    """Store one fixed or generated paper."""

    __tablename__ = "exam_papers"
    __table_args__ = (UniqueConstraint("legacy_id", name="uq_exam_papers_legacy_id"),)

    paper_name: Mapped[str] = mapped_column(String(200), nullable=False)
    paper_type: Mapped[str] = mapped_column(String(32), nullable=False)
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("exam_paper_rules.id"), index=True)
    bank_id: Mapped[int] = mapped_column(ForeignKey("question_banks.id"), index=True, nullable=False)
    total_score: Mapped[float] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    pass_score: Mapped[float] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    exam_duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)
    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    legacy_payload: Mapped[dict | None] = mapped_column(JSON)
    remark: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class ExamPaperQuestion(AuditMixin, Base):
    """Store one paper-question mapping."""

    __tablename__ = "exam_paper_questions"
    __table_args__ = (UniqueConstraint("paper_id", "question_id", name="uq_exam_paper_questions_paper_question"),)

    paper_id: Mapped[int] = mapped_column(ForeignKey("exam_papers.id"), index=True, nullable=False)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"), index=True, nullable=False)
    question_type: Mapped[str] = mapped_column(String(32), nullable=False)
    score: Mapped[float] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    remark: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class PracticeSession(AuditMixin, Base):
    """Store one practice or mock exam session."""

    __tablename__ = "practice_sessions"
    __table_args__ = (
        UniqueConstraint("legacy_table", "legacy_id", name="uq_practice_sessions_legacy"),
        {"comment": "练习会话表"},
    )

    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True, nullable=False)
    practice_mode: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    scope_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    scope_id: Mapped[int | None] = mapped_column(Integer, index=True)
    round_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    question_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    answered_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    correct_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    wrong_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    score: Mapped[float | None] = mapped_column(Numeric(10, 2))
    accuracy: Mapped[float | None] = mapped_column(Numeric(10, 2))
    started_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), default="SUBMITTED", nullable=False)
    legacy_table: Mapped[str | None] = mapped_column(String(128), index=True)
    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    legacy_payload: Mapped[dict | None] = mapped_column(JSON)
    remark: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class PracticeAnswer(AuditMixin, Base):
    """Store one practice answer detail."""

    __tablename__ = "practice_answers"
    __table_args__ = (
        UniqueConstraint("legacy_table", "legacy_id", name="uq_practice_answers_legacy"),
        {"comment": "练习答题记录表"},
    )

    session_id: Mapped[int | None] = mapped_column(ForeignKey("practice_sessions.id"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True, nullable=False)
    practice_mode: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"), index=True, nullable=False)
    question_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    chapter_id: Mapped[int | None] = mapped_column(ForeignKey("question_bank_chapters.id"), index=True)
    submit_answer: Mapped[str | None] = mapped_column(Text)
    is_correct: Mapped[bool | None] = mapped_column(Boolean, index=True)
    answer_sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    round_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    answered_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True)
    legacy_table: Mapped[str | None] = mapped_column(String(128), index=True)
    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    legacy_payload: Mapped[dict | None] = mapped_column(JSON)
    remark: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class PracticeProgressStat(AuditMixin, Base):
    """Store practice progress and round counters."""

    __tablename__ = "practice_progress_stats"
    __table_args__ = (
        UniqueConstraint("legacy_table", "legacy_id", name="uq_practice_progress_stats_legacy"),
        {"comment": "练习进度统计表"},
    )

    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True, nullable=False)
    practice_mode: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    scope_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    scope_id: Mapped[int | None] = mapped_column(Integer, index=True)
    question_type: Mapped[str | None] = mapped_column(String(32), index=True)
    current_round_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    completed_round_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    answered_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    correct_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    wrong_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    accuracy: Mapped[float | None] = mapped_column(Numeric(10, 2))
    last_finished_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    legacy_table: Mapped[str | None] = mapped_column(String(128), index=True)
    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    legacy_payload: Mapped[dict | None] = mapped_column(JSON)
    remark: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class StudentWrongQuestion(AuditMixin, Base):
    """Store one student's wrong-question state."""

    __tablename__ = "student_wrong_questions"
    __table_args__ = (
        UniqueConstraint("student_id", "question_id", name="uq_student_wrong_questions_student_question"),
        {"comment": "错题记录表"},
    )

    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True, nullable=False)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"), index=True, nullable=False)
    chapter_id: Mapped[int | None] = mapped_column(ForeignKey("question_bank_chapters.id"), index=True)
    question_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    last_wrong_answer: Mapped[str | None] = mapped_column(Text)
    wrong_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    round_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    legacy_statistics_id: Mapped[int | None] = mapped_column(Integer, index=True)
    legacy_payload: Mapped[dict | None] = mapped_column(JSON)
    last_wrong_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    remark: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class LegacyPracticeStudentMap(AuditMixin, Base):
    """Store legacy practice student id to new student id mapping."""

    __tablename__ = "legacy_practice_student_map"
    __table_args__ = (
        UniqueConstraint("legacy_student_id", name="uq_legacy_practice_student_map_legacy_student"),
        {"comment": "旧练习学员映射表"},
    )

    legacy_student_id: Mapped[int] = mapped_column(Integer, nullable=False)
    legacy_phone: Mapped[str | None] = mapped_column(String(32), index=True)
    legacy_id_card_no: Mapped[str | None] = mapped_column(String(32), index=True)
    legacy_student_name: Mapped[str | None] = mapped_column(String(128))
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    match_status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    match_reason: Mapped[str | None] = mapped_column(Text)
    legacy_payload: Mapped[dict | None] = mapped_column(JSON)
    remark: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class LegacyPracticeMigrationError(AuditMixin, Base):
    """Store recoverable practice migration exceptions."""

    __tablename__ = "legacy_practice_migration_errors"
    __table_args__ = ({"comment": "旧练习迁移错误表"},)

    legacy_table: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    error_code: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, nullable=False)
    legacy_student_id: Mapped[int | None] = mapped_column(Integer, index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    legacy_question_id: Mapped[int | None] = mapped_column(Integer, index=True)
    question_id: Mapped[int | None] = mapped_column(ForeignKey("questions.id"), index=True)
    legacy_payload: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    remark: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
