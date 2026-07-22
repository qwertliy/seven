from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import AuditMixin, Base


class TrueExamTask(AuditMixin, Base):
    """Store one independent true-exam publishing task."""

    __tablename__ = "true_exam_tasks"
    __table_args__ = {"comment": "真题考试任务表"}

    task_no: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True, comment="真题考试任务编号")
    task_name: Mapped[str] = mapped_column(String(200), nullable=False, comment="真题考试名称")
    paper_id: Mapped[int] = mapped_column(ForeignKey("exam_papers.id"), nullable=False, index=True, comment="固定真题试卷ID")
    scope_name: Mapped[str] = mapped_column(String(200), nullable=False, comment="考试开放范围")
    start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), comment="考试开放时间")
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), comment="考试截止时间")
    assigned_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="开放人数")
    submitted_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="已交卷人数")
    average_score: Mapped[float | None] = mapped_column(Numeric(10, 2), comment="平均分")
    pass_rate: Mapped[float | None] = mapped_column(Numeric(10, 2), comment="通过率")
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False, index=True, comment="任务状态")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
