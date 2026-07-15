from typing import Any

from pydantic import BaseModel, Field

from app.schemas.education_lifecycle import MaterialSubmissionItemRequest
from app.schemas.students import FileAssetRequest


class StudentSmsCodeRequest(BaseModel):
    """Validate one student SMS-code request."""

    phone: str = Field(min_length=1, max_length=32)


class StudentLoginRequest(BaseModel):
    """Validate one student phone-code login request."""

    phone: str = Field(min_length=1, max_length=32)
    code: str = Field(min_length=4, max_length=12)


class StudentRefreshTokenRequest(BaseModel):
    """Validate one student refresh-token request."""

    refresh_token: str = Field(alias="refreshToken", min_length=1)


class StudentMaterialSaveRequest(BaseModel):
    """Validate one student material save request."""

    items: list[MaterialSubmissionItemRequest] = Field(default_factory=list)


class StudentBasicProfileRequest(BaseModel):
    """Validate current student basic identity profile save request."""

    avatar: str | None = Field(default=None, max_length=255)
    student_name: str | None = Field(default=None, alias="studentName", max_length=64)
    gender: str | None = Field(default=None, max_length=16)
    email: str | None = Field(default=None, max_length=128)
    nation: str | None = Field(default=None, max_length=32)
    household_region: dict | None = Field(default=None, alias="householdRegion")
    id_card_address: str | None = Field(default=None, alias="idCardAddress", max_length=255)
    id_card_valid_period: str | None = Field(default=None, alias="idCardValidPeriod", max_length=64)
    id_card_front_file: FileAssetRequest | None = Field(default=None, alias="idCardFrontFile")
    id_card_back_file: FileAssetRequest | None = Field(default=None, alias="idCardBackFile")
    id_card_ocr_status: str | None = Field(default=None, alias="idCardOcrStatus", max_length=32)
    school_name: str | None = Field(default=None, alias="schoolName", max_length=128)
    graduation_date: str | None = Field(default=None, alias="graduationDate", max_length=32)
    education_certificate_file: FileAssetRequest | None = Field(default=None, alias="educationCertificateFile")
    education_certificate_ocr_status: str | None = Field(default=None, alias="educationCertificateOcrStatus", max_length=32)
    candidate_photo_file: FileAssetRequest | None = Field(default=None, alias="candidatePhotoFile")


class StudentIdCardOcrRequest(BaseModel):
    """Validate current student ID-card OCR request."""

    front_file: FileAssetRequest | None = Field(default=None, alias="frontFile")
    back_file: FileAssetRequest | None = Field(default=None, alias="backFile")


class StudentEducationCertificateOcrRequest(BaseModel):
    """Validate current student education-certificate OCR request."""

    file: FileAssetRequest | None = Field(default=None)


class StudentUploadCredentialRequest(BaseModel):
    """Validate one student material upload credential request."""

    filename: str = Field(min_length=1, max_length=255)
    field_code: str | None = Field(default=None, alias="fieldCode", max_length=64)


class StudentFileAccessUrlRequest(BaseModel):
    """Validate one student material private-file access request."""

    key: str = Field(min_length=1, max_length=512)
    field_code: str | None = Field(default=None, alias="fieldCode", max_length=64)
    expires_seconds: int = Field(default=600, alias="expiresSeconds", ge=60, le=3600)


class StudentLessonProgressRequest(BaseModel):
    """Validate one student lesson progress save request."""

    progress_seconds: int = Field(default=0, alias="progressSeconds", ge=0)
    max_progress_seconds: int = Field(default=0, alias="maxProgressSeconds", ge=0)
    study_time_seconds: int = Field(default=0, alias="studyTimeSeconds", ge=0)
    is_complete_watch: bool = Field(default=False, alias="isCompleteWatch")


class StudentBookingCreateRequest(BaseModel):
    """Validate one student-side booking request."""

    schedule_id: int = Field(alias="scheduleId", gt=0)
    remark: str | None = Field(default=None, max_length=1000)


class StudentBookingCancelRequest(BaseModel):
    """Validate one student-side booking cancel request."""

    handle_remark: str | None = Field(default=None, alias="handleRemark", max_length=1000)


class StudentInvoiceApplyRequest(BaseModel):
    """Validate one student-side invoice application request."""

    invoice_title: str = Field(alias="invoiceTitle", min_length=1, max_length=200)
    title_type: str = Field(default="PERSONAL", alias="titleType", max_length=32)
    tax_no: str | None = Field(default=None, alias="taxNo", max_length=64)
    person_id_no: str | None = Field(default=None, alias="personIdNo", max_length=64)
    buyer_email: str | None = Field(default=None, alias="buyerEmail", max_length=200)
    buyer_mobile: str | None = Field(default=None, alias="buyerMobile", max_length=64)
    invoice_content: str | None = Field(default=None, alias="invoiceContent", max_length=64)
    requested_amount: float = Field(alias="requestedAmount", gt=0)
    remark: str | None = Field(default=None, max_length=1000)


class StudentOptionRequest(BaseModel):
    """Describe a student option item."""

    label: str
    value: str
    extra: dict[str, Any] | None = None
