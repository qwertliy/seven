from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import AuditMixin, Base


class WorkType(AuditMixin, Base):
    __tablename__ = "work_types"
    __table_args__ = (UniqueConstraint("name", name="uq_work_types_name"),)

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    code: Mapped[str | None] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    work_type_category: Mapped[str | None] = mapped_column(String(64), comment="工种分类")
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class WorkTypeCourseName(AuditMixin, Base):
    __tablename__ = "work_type_course_names"
    __table_args__ = (
        UniqueConstraint("work_type_id", "course_name", name="uq_work_type_course_names_type_name"),
    )

    work_type_id: Mapped[int] = mapped_column(ForeignKey("work_types.id"), nullable=False, index=True, comment="工种类型ID")
    course_name: Mapped[str] = mapped_column(String(128), nullable=False, comment="课程名称")
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="排序")
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False, comment="状态")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class WorkLevel(AuditMixin, Base):
    __tablename__ = "work_levels"
    __table_args__ = (
        UniqueConstraint("work_type_id", "name", name="uq_work_levels_type_name"),
    )

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    work_type_id: Mapped[int] = mapped_column(ForeignKey("work_types.id"), nullable=False)
    code: Mapped[str | None] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class WorkDirection(AuditMixin, Base):
    __tablename__ = "work_directions"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    work_type_id: Mapped[int] = mapped_column(ForeignKey("work_types.id"), nullable=False)
    work_level_id: Mapped[int | None] = mapped_column(ForeignKey("work_levels.id"))
    code: Mapped[str | None] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    short_name: Mapped[str | None] = mapped_column(String(100))
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class Certificate(AuditMixin, Base):
    __tablename__ = "certificates"
    __table_args__ = (UniqueConstraint("certificate_code", name="uq_certificates_code"),)

    certificate_name: Mapped[str] = mapped_column(String(200), nullable=False)
    certificate_short_name: Mapped[str | None] = mapped_column(String(64), comment="证书简称")
    certificate_code: Mapped[str] = mapped_column(String(64), nullable=False)
    certificate_category: Mapped[str | None] = mapped_column(String(50))
    work_type_id: Mapped[int] = mapped_column(ForeignKey("work_types.id"), nullable=False)
    work_level_id: Mapped[int | None] = mapped_column(ForeignKey("work_levels.id"))
    work_direction_id: Mapped[int | None] = mapped_column(ForeignKey("work_directions.id"))
    issuer: Mapped[str | None] = mapped_column(String(200))
    validity_period: Mapped[int | None] = mapped_column(Integer)
    renewal_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    renewal_period: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)
