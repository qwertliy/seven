from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import AuditMixin, Base


class EducationSite(AuditMixin, Base):
    __tablename__ = "education_sites"
    __table_args__ = (UniqueConstraint("site_code", name="uq_education_sites_code"),)

    site_code: Mapped[str] = mapped_column(String(64), nullable=False)
    site_name: Mapped[str] = mapped_column(String(128), nullable=False)
    contact_person: Mapped[str | None] = mapped_column(String(64))
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    address: Mapped[str | None] = mapped_column(String(255))
    capacity: Mapped[int | None] = mapped_column(Integer)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EducationSchedule(AuditMixin, Base):
    __tablename__ = "education_schedules"

    course_name: Mapped[str] = mapped_column(String(128), nullable=False)
    course_type: Mapped[str] = mapped_column(String(32), nullable=False)
    teacher_id: Mapped[int | None] = mapped_column(ForeignKey("unified_users.id"), index=True)
    teacher_name: Mapped[str | None] = mapped_column(String(64))
    site_id: Mapped[int | None] = mapped_column(ForeignKey("education_sites.id"), index=True)
    site_name: Mapped[str | None] = mapped_column(String(128))
    start_time: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    end_time: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    capacity: Mapped[int | None] = mapped_column(Integer)
    booked_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EducationTeacher(AuditMixin, Base):
    __tablename__ = "education_teachers"

    teacher_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    teacher_type: Mapped[str] = mapped_column(String(32), nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("unified_users.id"), index=True)
    phone: Mapped[str | None] = mapped_column(String(32))
    avatar_url: Mapped[str | None] = mapped_column(String(512))
    subjects: Mapped[list[str] | None] = mapped_column(JSON)
    course_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    student_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rating: Mapped[float | None] = mapped_column(Numeric(3, 1))
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EducationTeacherSite(AuditMixin, Base):
    __tablename__ = "education_teacher_sites"
    __table_args__ = (UniqueConstraint("teacher_id", "site_id", name="uq_education_teacher_sites_teacher_site"),)

    teacher_id: Mapped[int] = mapped_column(ForeignKey("education_teachers.id"), nullable=False, index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("education_sites.id"), nullable=False, index=True)
    site_name: Mapped[str] = mapped_column(String(128), nullable=False)
