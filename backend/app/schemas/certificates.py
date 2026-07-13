from pydantic import BaseModel, Field


class StatusUpdateRequest(BaseModel):
    status: str = Field(min_length=1, max_length=20)


class WorkTypeCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    work_type_category: str | None = Field(default=None, alias="workTypeCategory", max_length=64)
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class WorkTypeUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    work_type_category: str | None = Field(default=None, alias="workTypeCategory", max_length=64)
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class WorkTypeCourseNameCreateRequest(BaseModel):
    work_type_id: int = Field(alias="workTypeId")
    course_name: str = Field(alias="courseName", min_length=1, max_length=128)
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class WorkTypeCourseNameUpdateRequest(BaseModel):
    work_type_id: int = Field(alias="workTypeId")
    course_name: str = Field(alias="courseName", min_length=1, max_length=128)
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class WorkLevelCreateRequest(BaseModel):
    work_type_id: int = Field(alias="workTypeId")
    name: str = Field(min_length=1, max_length=100)
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class WorkLevelUpdateRequest(BaseModel):
    work_type_id: int = Field(alias="workTypeId")
    name: str = Field(min_length=1, max_length=100)
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class WorkDirectionCreateRequest(BaseModel):
    work_type_id: int = Field(alias="workTypeId")
    work_level_id: int | None = Field(default=None, alias="workLevelId")
    name: str = Field(min_length=1, max_length=100)
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class WorkDirectionUpdateRequest(BaseModel):
    work_type_id: int = Field(alias="workTypeId")
    work_level_id: int | None = Field(default=None, alias="workLevelId")
    name: str = Field(min_length=1, max_length=100)
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class CertificateCreateRequest(BaseModel):
    certificate_name: str = Field(alias="certificateName", min_length=1, max_length=200)
    certificate_short_name: str | None = Field(default=None, alias="certificateShortName", max_length=64)
    certificate_category: str | None = Field(
        default=None,
        alias="certificateCategory",
        max_length=50,
    )
    work_type_id: int = Field(alias="workTypeId")
    work_level_id: int | None = Field(default=None, alias="workLevelId")
    work_direction_id: int | None = Field(default=None, alias="workDirectionId")
    issuer: str | None = Field(default=None, max_length=200)
    validity_period: int | None = Field(default=None, alias="validityPeriod", ge=1)
    renewal_required: bool = Field(default=False, alias="renewalRequired")
    renewal_period: int | None = Field(default=None, alias="renewalPeriod", ge=1)
    status: str = "ACTIVE"
    description: str | None = None
    remark: str | None = None


class CertificateUpdateRequest(BaseModel):
    certificate_name: str = Field(alias="certificateName", min_length=1, max_length=200)
    certificate_short_name: str | None = Field(default=None, alias="certificateShortName", max_length=64)
    certificate_category: str | None = Field(
        default=None,
        alias="certificateCategory",
        max_length=50,
    )
    work_type_id: int = Field(alias="workTypeId")
    work_level_id: int | None = Field(default=None, alias="workLevelId")
    work_direction_id: int | None = Field(default=None, alias="workDirectionId")
    issuer: str | None = Field(default=None, max_length=200)
    validity_period: int | None = Field(default=None, alias="validityPeriod", ge=1)
    renewal_required: bool = Field(default=False, alias="renewalRequired")
    renewal_period: int | None = Field(default=None, alias="renewalPeriod", ge=1)
    status: str = "ACTIVE"
    description: str | None = None
    remark: str | None = None
