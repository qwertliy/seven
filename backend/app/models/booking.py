from datetime import time

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, Time, UniqueConstraint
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
    certificate_short_name: Mapped[str | None] = mapped_column(String(64), comment="证书简称")
    course_type: Mapped[str] = mapped_column(String(32), nullable=False)
    teacher_id: Mapped[int | None] = mapped_column(ForeignKey("unified_users.id"), index=True)
    teacher_name: Mapped[str | None] = mapped_column(String(64))
    site_id: Mapped[int | None] = mapped_column(ForeignKey("education_sites.id"), index=True)
    site_name: Mapped[str | None] = mapped_column(String(128))
    start_time: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    end_time: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    morning_sign_start_time: Mapped[time] = mapped_column(Time(), default=time(7, 30), nullable=False, comment="上午签到开始时间")
    morning_sign_end_time: Mapped[time] = mapped_column(Time(), default=time(12, 0), nullable=False, comment="上午签到结束时间")
    afternoon_sign_start_time: Mapped[time] = mapped_column(Time(), default=time(12, 1), nullable=False, comment="下午签到开始时间")
    afternoon_sign_end_time: Mapped[time] = mapped_column(Time(), default=time(19, 0), nullable=False, comment="下午签到结束时间")
    capacity: Mapped[int | None] = mapped_column(Integer)
    booked_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    paper_sign_sheet_files: Mapped[list[dict] | None] = mapped_column(JSON)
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


class EducationScheduleStudent(AuditMixin, Base):
    __tablename__ = "education_schedule_students"
    __table_args__ = (UniqueConstraint("schedule_id", "student_id", name="uq_education_schedule_students_schedule_student"),)

    schedule_id: Mapped[int] = mapped_column(ForeignKey("education_schedules.id"), nullable=False, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), nullable=False, index=True)
    student_name: Mapped[str] = mapped_column(String(64), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32))
    student_no: Mapped[str | None] = mapped_column(String(64))
    attendance_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False, index=True)
    morning_sign_time: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    afternoon_sign_time: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True))
    sign_source: Mapped[str | None] = mapped_column(String(32))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EducationAutoScheduleRule(AuditMixin, Base):
    __tablename__ = "education_auto_schedule_rules"
    __table_args__ = (UniqueConstraint("rule_code", name="uq_education_auto_schedule_rules_code"),)

    rule_code: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    course_name: Mapped[str] = mapped_column(String(128), nullable=False)
    certificate_short_name: Mapped[str | None] = mapped_column(String(64), comment="证书简称")
    course_type: Mapped[str] = mapped_column(String(32), nullable=False)
    schedule_time_slots: Mapped[list[dict] | None] = mapped_column(JSON)
    include_weekends: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    include_holidays: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    holiday_dates: Mapped[list[str] | None] = mapped_column(JSON)
    capacity: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EducationAutoScheduleRuleSite(AuditMixin, Base):
    __tablename__ = "education_auto_schedule_rule_sites"
    __table_args__ = (UniqueConstraint("rule_id", "site_id", name="uq_auto_schedule_rule_sites_rule_site"),)

    rule_id: Mapped[int] = mapped_column(ForeignKey("education_auto_schedule_rules.id"), nullable=False, index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("education_sites.id"), nullable=False, index=True)
    site_name: Mapped[str] = mapped_column(String(128), nullable=False)


class EducationAutoScheduleRuleTeacher(AuditMixin, Base):
    __tablename__ = "education_auto_schedule_rule_teachers"
    __table_args__ = (UniqueConstraint("rule_id", "teacher_id", name="uq_auto_schedule_rule_teachers_rule_teacher"),)

    rule_id: Mapped[int] = mapped_column(ForeignKey("education_auto_schedule_rules.id"), nullable=False, index=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("education_teachers.id"), nullable=False, index=True)
    teacher_name: Mapped[str] = mapped_column(String(64), nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("unified_users.id"), index=True)


class EducationAutoScheduleExcludeDate(AuditMixin, Base):
    __tablename__ = "education_auto_schedule_exclude_dates"
    __table_args__ = (UniqueConstraint("rule_id", "exclude_date", name="uq_auto_schedule_exclude_dates_rule_date"),)

    rule_id: Mapped[int] = mapped_column(ForeignKey("education_auto_schedule_rules.id"), nullable=False, index=True)
    exclude_date: Mapped[Date] = mapped_column(Date, nullable=False, index=True)
    reason: Mapped[str | None] = mapped_column(String(255))
