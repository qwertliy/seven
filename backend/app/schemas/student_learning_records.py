from pydantic import BaseModel, Field


class StudentLearningImportRowRequest(BaseModel):
    """Validate one frontend-parsed student learning import row."""

    row_no: int = Field(alias="rowNo", ge=2)
    name: str | None = Field(default=None, max_length=64)
    phone: str | None = Field(default=None, max_length=32)
    id_card_no: str | None = Field(default=None, alias="idCardNo", max_length=32)


class StudentLearningImportRequest(BaseModel):
    """Validate frontend-parsed student learning import rows."""

    rows: list[StudentLearningImportRowRequest] = Field(min_length=1, max_length=5000)


class StudentLearningImportExportRequest(StudentLearningImportRequest):
    """Validate import-export parameters for student learning records."""

    certificate_id: int | None = Field(default=None, alias="certificateId")
