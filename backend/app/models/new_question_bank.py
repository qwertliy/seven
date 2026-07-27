"""Persistence models for the isolated new question bank center."""

from sqlalchemy import Boolean, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import AuditMixin, Base


class NewQuestionBank(AuditMixin, Base):
    """Store an independently managed new question bank."""

    __tablename__ = "new_question_banks"
    __table_args__ = (UniqueConstraint("bank_code", name="uq_new_question_banks_bank_code"), {"comment": "新题库表"})

    bank_code: Mapped[str] = mapped_column(String(64), nullable=False, comment="题库编码")
    bank_name: Mapped[str] = mapped_column(String(200), nullable=False, comment="题库名称")
    certificate_id: Mapped[int | None] = mapped_column(ForeignKey("certificates.id"), nullable=True, index=True, comment="适用证书ID")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, comment="是否默认题库")
    bank_type: Mapped[str] = mapped_column(String(32), nullable=False, default="BASIC", comment="题库类型")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE", index=True, comment="状态")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")


class NewSubject(AuditMixin, Base):
    """Store new-system subject master data."""

    __tablename__ = "new_subjects"
    __table_args__ = (
        UniqueConstraint("subject_code", name="uq_new_subjects_subject_code"),
        UniqueConstraint("certificate_id", "subject_name", name="uq_new_subjects_certificate_name"),
        {"comment": "新题库科目表"},
    )

    subject_code: Mapped[str] = mapped_column(String(64), nullable=False, comment="科目编码")
    subject_name: Mapped[str] = mapped_column(String(128), nullable=False, comment="科目名称")
    certificate_id: Mapped[int | None] = mapped_column(ForeignKey("certificates.id"), index=True, comment="适用证书ID")
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="排序")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE", index=True, comment="状态")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")


class NewChapter(AuditMixin, Base):
    """Store a chapter belonging to one new-system subject."""

    __tablename__ = "new_chapters"
    __table_args__ = (UniqueConstraint("subject_id", "chapter_code", name="uq_new_chapters_subject_code"), {"comment": "新题库章节表"})

    subject_id: Mapped[int] = mapped_column(ForeignKey("new_subjects.id"), nullable=False, index=True, comment="科目ID")
    chapter_code: Mapped[str] = mapped_column(String(64), nullable=False, comment="章节编码")
    chapter_name: Mapped[str] = mapped_column(String(200), nullable=False, comment="章节名称")
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="排序")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE", index=True, comment="状态")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")


class NewQuestionBankSubject(AuditMixin, Base):
    """Bind a selected subject to one new question bank."""

    __tablename__ = "new_question_bank_subjects"
    __table_args__ = (UniqueConstraint("bank_id", "subject_id", name="uq_new_question_bank_subjects_scope"), {"comment": "新题库科目绑定表"})

    bank_id: Mapped[int] = mapped_column(ForeignKey("new_question_banks.id"), nullable=False, index=True, comment="题库ID")
    subject_id: Mapped[int] = mapped_column(ForeignKey("new_subjects.id"), nullable=False, index=True, comment="科目ID")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")


class NewQuestionBankChapter(AuditMixin, Base):
    """Bind a selected chapter to one new question bank."""

    __tablename__ = "new_question_bank_chapters"
    __table_args__ = (UniqueConstraint("bank_id", "chapter_id", name="uq_new_question_bank_chapters_scope"), {"comment": "新题库章节绑定表"})

    bank_id: Mapped[int] = mapped_column(ForeignKey("new_question_banks.id"), nullable=False, index=True, comment="题库ID")
    chapter_id: Mapped[int] = mapped_column(ForeignKey("new_chapters.id"), nullable=False, index=True, comment="章节ID")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")


class NewQuestionBankRule(AuditMixin, Base):
    """Store operating rules separately from question bank master data."""

    __tablename__ = "new_question_bank_rules"
    __table_args__ = (UniqueConstraint("bank_id", "rule_name", name="uq_new_question_bank_rules_name"), {"comment": "新题库规则表"})

    bank_id: Mapped[int] = mapped_column(ForeignKey("new_question_banks.id"), nullable=False, index=True, comment="题库ID")
    rule_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True, comment="规则类型")
    rule_name: Mapped[str] = mapped_column(String(200), nullable=False, comment="规则名称")
    scope_config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, comment="范围配置")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE", index=True, comment="状态")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")


class NewQuestion(AuditMixin, Base):
    """Store one new-system question."""

    __tablename__ = "new_questions"
    __table_args__ = ({"comment": "新题目表"},)

    chapter_id: Mapped[int] = mapped_column(ForeignKey("new_chapters.id"), nullable=False, index=True, comment="章节ID")
    question_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True, comment="题型")
    title: Mapped[str] = mapped_column(Text, nullable=False, comment="题目内容")
    cover_url: Mapped[str | None] = mapped_column(String(2048), comment="题目封面地址")
    score: Mapped[float | None] = mapped_column(Numeric(10, 2), comment="题目分值")
    correct_answer: Mapped[str | None] = mapped_column(Text, comment="正确答案")
    analysis: Mapped[str | None] = mapped_column(Text, comment="答案解析")
    difficulty: Mapped[int | None] = mapped_column(Integer, comment="难度")
    is_sprint: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, comment="是否冲刺题")
    is_exam_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, comment="是否允许用于考试")
    practice_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="练习次数")
    correct_rate: Mapped[float | None] = mapped_column(Numeric(10, 2), comment="正确率")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE", index=True, comment="状态")
    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="旧系统ID")
    legacy_payload: Mapped[dict | None] = mapped_column(JSONB, comment="旧系统原始数据")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")


class NewQuestionOption(AuditMixin, Base):
    """Store an option belonging to one new-system question."""

    __tablename__ = "new_question_options"
    __table_args__ = (UniqueConstraint("question_id", "option_key", name="uq_new_question_options_key"), {"comment": "新题目选项表"})

    question_id: Mapped[int] = mapped_column(ForeignKey("new_questions.id"), nullable=False, index=True, comment="题目ID")
    option_key: Mapped[str] = mapped_column(String(16), nullable=False, comment="选项标识")
    option_content: Mapped[str] = mapped_column(Text, nullable=False, comment="选项内容")
    cover_url: Mapped[str | None] = mapped_column(String(2048), comment="选项封面地址")
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, comment="是否正确")
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="排序")
    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="旧系统ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
