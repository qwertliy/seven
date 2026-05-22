from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class EducationSiteBaseRequest(BaseModel):
    site_code: str = Field(alias="siteCode", min_length=1, max_length=64)
    site_name: str = Field(alias="siteName", min_length=1, max_length=128)
    contact_person: str | None = Field(default=None, alias="contactPerson", max_length=64)
    contact_phone: str | None = Field(default=None, alias="contactPhone", max_length=32)
    address: str | None = Field(default=None, max_length=255)
    capacity: int | None = Field(default=None, ge=0, le=100000)
    sort: int = Field(default=0, ge=0, le=100000)
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)

    @field_validator("site_code", "site_name")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        """Strip required site text fields."""
        normalized = value.strip()
        if not normalized:
            raise ValueError("不能为空")
        return normalized


class EducationSiteCreateRequest(EducationSiteBaseRequest):
    pass


class EducationSiteUpdateRequest(EducationSiteBaseRequest):
    pass


class EducationScheduleBaseRequest(BaseModel):
    course_name: str = Field(alias="courseName", min_length=1, max_length=128)
    course_type: str = Field(alias="courseType", min_length=1, max_length=32)
    teacher_id: int | None = Field(default=None, alias="teacherId")
    teacher_name: str | None = Field(default=None, alias="teacherName", max_length=64)
    site_id: int | None = Field(default=None, alias="siteId")
    start_time: datetime = Field(alias="startTime")
    end_time: datetime = Field(alias="endTime")
    capacity: int | None = Field(default=None, ge=0, le=100000)
    booked_count: int = Field(default=0, alias="bookedCount", ge=0, le=100000)
    status: str = Field(default="PENDING", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)

    @field_validator("course_name", "course_type")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        """Strip required schedule text fields."""
        normalized = value.strip()
        if not normalized:
            raise ValueError("不能为空")
        return normalized


class EducationScheduleCreateRequest(EducationScheduleBaseRequest):
    pass


class EducationScheduleUpdateRequest(EducationScheduleBaseRequest):
    pass


class EducationTeacherBaseRequest(BaseModel):
    teacher_name: str = Field(alias="teacherName", min_length=1, max_length=64)
    teacher_type: str = Field(alias="teacherType", min_length=1, max_length=32)
    user_id: int | None = Field(default=None, alias="userId")
    phone: str | None = Field(default=None, max_length=32)
    avatar_url: str | None = Field(default=None, alias="avatarUrl", max_length=512)
    subjects: list[str] = Field(default_factory=list, max_length=20)
    site_ids: list[int] = Field(alias="siteIds", min_length=1, max_length=100)
    student_count: int = Field(default=0, alias="studentCount", ge=0, le=1000000)
    rating: float | None = Field(default=None, ge=0, le=5)
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)

    @field_validator("teacher_name", "teacher_type")
    @classmethod
    def strip_required_teacher_text(cls, value: str) -> str:
        """Strip required teacher text fields."""
        normalized = value.strip()
        if not normalized:
            raise ValueError("不能为空")
        return normalized

    @field_validator("subjects")
    @classmethod
    def normalize_subjects(cls, value: list[str]) -> list[str]:
        """Normalize teacher subject names."""
        result: list[str] = []
        for item in value:
            normalized = item.strip()
            if normalized and normalized not in result:
                result.append(normalized)
        return result

    @field_validator("site_ids")
    @classmethod
    def normalize_site_ids(cls, value: list[int]) -> list[int]:
        """Normalize selected teaching site IDs."""
        result: list[int] = []
        for item in value:
            if item not in result:
                result.append(item)
        return result


class EducationTeacherCreateRequest(EducationTeacherBaseRequest):
    pass


class EducationTeacherUpdateRequest(EducationTeacherBaseRequest):
    pass
