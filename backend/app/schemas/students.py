from pydantic import BaseModel, Field


class StudentSaveRequest(BaseModel):
    student_name: str = Field(alias="studentName", min_length=1, max_length=64)
    phone: str = Field(min_length=1, max_length=32)
    id_card_no: str = Field(alias="idCardNo", min_length=1, max_length=32)
    gender: str = Field(default="0", max_length=16)
    age: int | None = Field(default=None, ge=0, le=120)
    wechat: str | None = Field(default=None, max_length=128)
    education_level: str | None = Field(default=None, alias="educationLevel", max_length=64)
    region: str | None = Field(default=None, max_length=255)
    is_employed: bool | None = Field(default=None, alias="isEmployed")
    company_name: str | None = Field(default=None, alias="companyName", max_length=128)
    company_post: str | None = Field(default=None, alias="companyPost", max_length=128)
    contact_address: str | None = Field(default=None, alias="contactAddress", max_length=255)
    student_status: str = Field(alias="studentStatus", max_length=32)
    remark: str | None = None


class StudentUpdateRequest(StudentSaveRequest):
    pass


class StudentChangeApplicationCreateRequest(StudentSaveRequest):
    """Submit a student profile change approval application."""

    change_reason: str = Field(alias="changeReason", min_length=1, max_length=1000)
