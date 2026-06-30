from pydantic import BaseModel, Field


class FileAssetUploadedByRequest(BaseModel):
    """Validate one uploaded-by user payload for a stored file asset."""

    id: int
    name: str
    avatar: str | None = Field(default=None, max_length=2000)


class FileAssetRequest(BaseModel):
    """Validate one stored file asset payload."""

    name: str | None = Field(default=None, max_length=255)
    key: str = Field(min_length=1, max_length=512)
    url: str | None = Field(default=None, max_length=2000)
    preview_url: str | None = Field(default=None, alias="previewUrl", max_length=2000)
    size: int | None = Field(default=None, ge=0)
    type: str | None = Field(default=None, max_length=255)
    hash: str | None = Field(default=None, max_length=255)
    provider: str | None = Field(default=None, max_length=32)
    visibility: str | None = Field(default="PRIVATE", max_length=32)
    uploaded_at: str | None = Field(default=None, alias="uploadedAt", max_length=64)
    uploaded_by: FileAssetUploadedByRequest | None = Field(default=None, alias="uploadedBy")


class StudentSaveRequest(BaseModel):
    student_name: str = Field(alias="studentName", min_length=1, max_length=64)
    phone: str = Field(min_length=1, max_length=32)
    id_card_no: str = Field(alias="idCardNo", min_length=1, max_length=32)
    gender: str = Field(default="0", max_length=16)
    age: int | None = Field(default=None, ge=0, le=120)
    wechat: str | None = Field(default=None, max_length=128)
    education_level: str | None = Field(default=None, alias="educationLevel", max_length=64)
    region: str | None = Field(default=None, max_length=255)
    nation: str | None = Field(default=None, max_length=32)
    household_region: dict | None = Field(default=None, alias="householdRegion")
    id_card_address: str | None = Field(default=None, alias="idCardAddress", max_length=255)
    id_card_front_file: FileAssetRequest | None = Field(default=None, alias="idCardFrontFile")
    id_card_back_file: FileAssetRequest | None = Field(default=None, alias="idCardBackFile")
    school_name: str | None = Field(default=None, alias="schoolName", max_length=128)
    graduation_date: str | None = Field(default=None, alias="graduationDate", max_length=32)
    education_certificate_file: FileAssetRequest | None = Field(default=None, alias="educationCertificateFile")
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


class StudentOrderSupplierAssignmentRequest(BaseModel):
    """Validate one product-group supplier assignment request."""

    product_id: int = Field(alias="productId")
    supplier_product_price_id: int = Field(alias="supplierProductPriceId")
    order_ids: list[int] = Field(alias="orderIds", min_length=1)


class StudentOrderSupplierAssignRequest(BaseModel):
    """Validate batch supplier assignment for student orders."""

    assignments: list[StudentOrderSupplierAssignmentRequest] = Field(min_length=1)
    remark: str | None = Field(default=None, max_length=1000)
