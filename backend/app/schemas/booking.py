from datetime import date, datetime, time

from pydantic import BaseModel, Field, field_validator


class EducationSiteBaseRequest(BaseModel):
    company_id: int | None = Field(default=None, alias="companyId")
    site_code: str | None = Field(default=None, alias="siteCode", max_length=64)
    site_name: str = Field(alias="siteName", min_length=1, max_length=128)
    site_type: str = Field(default="BRANCH", alias="siteType", max_length=32)
    contact_person: str | None = Field(default=None, alias="contactPerson", max_length=64)
    contact_phone: str | None = Field(default=None, alias="contactPhone", max_length=32)
    address: str | None = Field(default=None, max_length=255)
    capacity: int | None = Field(default=None, ge=0, le=100000)
    sort: int = Field(default=0, ge=0, le=100000)
    status: str = Field(default="ACTIVE", max_length=32)
    is_default: bool = Field(default=False, alias="isDefault")
    remark: str | None = Field(default=None, max_length=1000)

    @field_validator("site_name")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        """Strip required site text fields."""
        normalized = value.strip()
        if not normalized:
            raise ValueError("不能为空")
        return normalized

    @field_validator("site_code", "site_type")
    @classmethod
    def strip_optional_site_text(cls, value: str | None) -> str | None:
        """Strip optional site text fields."""
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class EducationSiteCreateRequest(EducationSiteBaseRequest):
    pass


class EducationSiteUpdateRequest(EducationSiteBaseRequest):
    pass


class EducationScheduleBaseRequest(BaseModel):
    course_name: str = Field(alias="courseName", min_length=1, max_length=128)
    certificate_short_name: str = Field(alias="certificateShortName", min_length=1, max_length=64)
    course_type: str = Field(alias="courseType", min_length=1, max_length=32)
    teacher_id: int | None = Field(default=None, alias="teacherId")
    teacher_name: str | None = Field(default=None, alias="teacherName", max_length=64)
    teacher_ids: list[int] = Field(default_factory=list, alias="teacherIds", max_length=20)
    teacher_names: list[str] = Field(default_factory=list, alias="teacherNames", max_length=20)
    site_id: int = Field(alias="siteId")
    start_time: datetime = Field(alias="startTime")
    end_time: datetime = Field(alias="endTime")
    morning_sign_start_time: time = Field(default=time(7, 30), alias="morningSignStartTime")
    morning_sign_end_time: time = Field(default=time(12, 0), alias="morningSignEndTime")
    afternoon_sign_start_time: time = Field(default=time(12, 1), alias="afternoonSignStartTime")
    afternoon_sign_end_time: time = Field(default=time(19, 0), alias="afternoonSignEndTime")
    capacity: int | None = Field(default=None, ge=0, le=100000)
    booked_count: int = Field(default=0, alias="bookedCount", ge=0, le=100000)
    status: str = Field(default="PENDING", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)

    @field_validator("course_name", "certificate_short_name", "course_type")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        """Strip required schedule text fields."""
        normalized = value.strip()
        if not normalized:
            raise ValueError("不能为空")
        return normalized

    @field_validator("teacher_names")
    @classmethod
    def strip_teacher_names(cls, value: list[str]) -> list[str]:
        """Normalize teacher name snapshots for multi-teacher schedules."""
        return [item.strip() for item in value if item and item.strip()]


class EducationScheduleCreateRequest(EducationScheduleBaseRequest):
    pass


class EducationScheduleUpdateRequest(EducationScheduleBaseRequest):
    pass


class EducationScheduleConfirmRequest(BaseModel):
    schedule_ids: list[int] = Field(alias="scheduleIds", min_length=1, max_length=500)


class EducationScheduleResetPendingRequest(BaseModel):
    schedule_ids: list[int] = Field(alias="scheduleIds", min_length=1, max_length=500)


class EducationTeachingPlanPullStudentsRequest(BaseModel):
    student_ids: list[int] = Field(alias="studentIds", min_length=1, max_length=500)


class EducationTeachingPlanImportStudentRow(BaseModel):
    row_no: int = Field(alias="rowNo", ge=2)
    student_name: str | None = Field(default=None, alias="studentName", max_length=64)
    id_card_no: str | None = Field(default=None, alias="idCardNo", max_length=32)
    phone: str | None = Field(default=None, max_length=32)
    student_no: str | None = Field(default=None, alias="studentNo", max_length=64)
    certificate_info: str | None = Field(default=None, alias="certificateInfo", max_length=200)

    @field_validator("student_name", "id_card_no", "phone", "student_no", "certificate_info")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        """Normalize imported teaching plan student text cells."""
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class EducationTeachingPlanImportStudentsRequest(BaseModel):
    rows: list[EducationTeachingPlanImportStudentRow] = Field(min_length=1, max_length=1000)


class EducationTeachingPlanAttendanceRequest(BaseModel):
    attendance_status: str = Field(alias="attendanceStatus", max_length=32)
    morning_sign_time: datetime | None = Field(default=None, alias="morningSignTime")
    afternoon_sign_time: datetime | None = Field(default=None, alias="afternoonSignTime")
    remark: str | None = Field(default=None, max_length=1000)


class EducationTeachingPlanPaperSheetRequest(BaseModel):
    paper_sign_sheet_files: list[dict] = Field(default_factory=list, alias="paperSignSheetFiles", max_length=20)


class EducationBookingHandleRequest(BaseModel):
    handle_remark: str | None = Field(default=None, alias="handleRemark", max_length=1000)
    target_schedule_id: int | None = Field(default=None, alias="targetScheduleId", gt=0)

    @field_validator("handle_remark")
    @classmethod
    def strip_handle_remark(cls, value: str | None) -> str | None:
        """Normalize booking handling remark."""
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class EducationBookingCreateRequest(BaseModel):
    student_id: int = Field(alias="studentId", gt=0)
    schedule_id: int = Field(alias="scheduleId", gt=0)
    remark: str | None = Field(default=None, max_length=1000)

    @field_validator("remark")
    @classmethod
    def strip_booking_remark(cls, value: str | None) -> str | None:
        """Normalize booking creation remark."""
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class EducationBookingBatchConfirmRequest(BaseModel):
    booking_ids: list[int] = Field(alias="bookingIds", min_length=1, max_length=500)
    handle_remark: str | None = Field(default=None, alias="handleRemark", max_length=1000)

    @field_validator("booking_ids")
    @classmethod
    def normalize_booking_ids(cls, value: list[int]) -> list[int]:
        """Normalize selected booking IDs."""
        return list(dict.fromkeys(value))

    @field_validator("handle_remark")
    @classmethod
    def strip_batch_remark(cls, value: str | None) -> str | None:
        """Normalize batch booking handling remark."""
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class EducationPublicScheduleSignRequest(BaseModel):
    phone: str = Field(min_length=1, max_length=32)

    @field_validator("phone")
    @classmethod
    def strip_phone(cls, value: str) -> str:
        """Strip public sign-in phone number."""
        normalized = value.strip()
        if not normalized:
            raise ValueError("请输入手机号")
        return normalized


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


class EducationClassBaseRequest(BaseModel):
    class_name: str = Field(alias="className", min_length=1, max_length=128)
    generation_method: str = Field(default="MANUAL", alias="generationMethod", max_length=32)
    rule_id: int | None = Field(default=None, alias="ruleId")
    head_teacher_id: int = Field(alias="headTeacherId")
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)

    @field_validator("class_name")
    @classmethod
    def strip_class_name(cls, value: str) -> str:
        """Strip required class name."""
        normalized = value.strip()
        if not normalized:
            raise ValueError("不能为空")
        return normalized


class EducationClassCreateRequest(EducationClassBaseRequest):
    pass


class EducationClassUpdateRequest(EducationClassBaseRequest):
    pass


class EducationClassPullStudentsRequest(BaseModel):
    order_ids: list[int] = Field(alias="orderIds", min_length=1, max_length=500)

    @field_validator("order_ids")
    @classmethod
    def normalize_order_ids(cls, value: list[int]) -> list[int]:
        """Normalize selected order IDs."""
        return list(dict.fromkeys(value))


class EducationClassStudentImportRowRequest(BaseModel):
    row_no: int = Field(alias="rowNo", ge=1)
    student_name: str | None = Field(default=None, alias="studentName", max_length=64)
    id_card_no: str | None = Field(default=None, alias="idCardNo", max_length=32)
    phone: str | None = Field(default=None, max_length=32)
    certificate_name: str | None = Field(default=None, alias="certificateName", max_length=200)

    @field_validator("student_name", "id_card_no", "phone", "certificate_name")
    @classmethod
    def strip_optional_import_text(cls, value: str | None) -> str | None:
        """Strip optional import text fields."""
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class EducationClassStudentImportRequest(BaseModel):
    rows: list[EducationClassStudentImportRowRequest] = Field(min_length=1, max_length=1000)


class EducationClassStudentImportConfirmRequest(BaseModel):
    order_ids: list[int] = Field(alias="orderIds", min_length=1, max_length=1000)

    @field_validator("order_ids")
    @classmethod
    def normalize_order_ids(cls, value: list[int]) -> list[int]:
        """Normalize import-confirmed order IDs."""
        return list(dict.fromkeys(value))


class EducationClassTransferStudentRequest(BaseModel):
    target_class_id: int = Field(alias="targetClassId", gt=0)


class EducationClassRuleTeacherRequest(BaseModel):
    teacher_id: int = Field(alias="teacherId")
    weight: int = Field(default=1, ge=1, le=10000)


class EducationClassRuleBaseRequest(BaseModel):
    rule_name: str = Field(alias="ruleName", min_length=1, max_length=128)
    certificate_id: int = Field(alias="certificateId")
    product_ids: list[int] = Field(alias="productIds", min_length=1, max_length=200)
    teachers: list[EducationClassRuleTeacherRequest] = Field(min_length=1, max_length=50)
    default_capacity: int = Field(default=50, alias="defaultCapacity", ge=1, le=100000)
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)

    @field_validator("rule_name")
    @classmethod
    def strip_rule_name(cls, value: str) -> str:
        """Strip required class rule name."""
        normalized = value.strip()
        if not normalized:
            raise ValueError("不能为空")
        return normalized

    @field_validator("product_ids")
    @classmethod
    def normalize_product_ids(cls, value: list[int]) -> list[int]:
        """Normalize selected product IDs."""
        return list(dict.fromkeys(value))


class EducationClassRuleCreateRequest(EducationClassRuleBaseRequest):
    pass


class EducationClassRuleUpdateRequest(EducationClassRuleBaseRequest):
    pass


class EducationClassAssignmentBatchRetryRequest(BaseModel):
    record_ids: list[int] = Field(alias="recordIds", min_length=1, max_length=100)

    @field_validator("record_ids")
    @classmethod
    def normalize_record_ids(cls, value: list[int]) -> list[int]:
        """Normalize selected automatic assignment record IDs."""
        return list(dict.fromkeys(value))


class EducationClassAssignmentBatchConfirmRequest(BaseModel):
    record_ids: list[int] = Field(alias="recordIds", min_length=1, max_length=100)

    @field_validator("record_ids")
    @classmethod
    def normalize_record_ids(cls, value: list[int]) -> list[int]:
        """Normalize selected pending-confirm record IDs."""
        return list(dict.fromkeys(value))


class EducationClassAssignmentIgnoreRequest(BaseModel):
    remark: str | None = Field(default=None, max_length=1000)


class EducationClassAssignmentBatchAssignRequest(BaseModel):
    record_ids: list[int] = Field(alias="recordIds", min_length=1, max_length=100)
    class_id: int = Field(alias="classId", gt=0)

    @field_validator("record_ids")
    @classmethod
    def normalize_record_ids(cls, value: list[int]) -> list[int]:
        """Normalize selected automatic assignment record IDs."""
        return list(dict.fromkeys(value))


class EducationClassAssignmentBackfillRequest(BaseModel):
    limit: int = Field(default=100, ge=1, le=1000)
    order_ids: list[int] | None = Field(default=None, alias="orderIds", max_length=1000)

    @field_validator("order_ids")
    @classmethod
    def normalize_order_ids(cls, value: list[int] | None) -> list[int] | None:
        """Normalize selected backfill order IDs."""
        if value is None:
            return None
        return list(dict.fromkeys(value))


class EducationAutoScheduleTimeSlot(BaseModel):
    start_time: str = Field(alias="startTime", pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(alias="endTime", pattern=r"^\d{2}:\d{2}$")

    @field_validator("start_time", "end_time")
    @classmethod
    def validate_time_text(cls, value: str) -> str:
        """Validate one HH:mm time text."""
        hour_text, minute_text = value.split(":")
        hour = int(hour_text)
        minute = int(minute_text)
        if hour > 23 or minute > 59:
            raise ValueError("时间格式不正确")
        return value


class EducationAutoScheduleExcludeDateRequest(BaseModel):
    date: date
    reason: str | None = Field(default=None, max_length=255)


class EducationAutoScheduleRuleBaseRequest(BaseModel):
    rule_code: str = Field(alias="ruleCode", min_length=1, max_length=64)
    rule_name: str = Field(alias="ruleName", min_length=1, max_length=128)
    course_name: str = Field(alias="courseName", min_length=1, max_length=128)
    certificate_short_name: str = Field(alias="certificateShortName", min_length=1, max_length=64)
    course_type: str = Field(alias="courseType", min_length=1, max_length=32)
    site_ids: list[int] = Field(alias="siteIds", min_length=1, max_length=100)
    teacher_ids: list[int] = Field(alias="teacherIds", min_length=1, max_length=100)
    schedule_time_slots: list[EducationAutoScheduleTimeSlot] = Field(alias="scheduleTimeSlots", min_length=1, max_length=20)
    include_weekends: bool = Field(default=False, alias="includeWeekends")
    include_holidays: bool = Field(default=False, alias="includeHolidays")
    holiday_dates: list[date] = Field(default_factory=list, alias="holidayDates", max_length=366)
    exclude_dates: list[EducationAutoScheduleExcludeDateRequest] = Field(default_factory=list, alias="excludeDates", max_length=366)
    capacity: int | None = Field(default=None, ge=0, le=100000)
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)

    @field_validator("rule_code", "rule_name", "course_name", "certificate_short_name", "course_type")
    @classmethod
    def strip_required_rule_text(cls, value: str) -> str:
        """Strip required auto schedule rule text fields."""
        normalized = value.strip()
        if not normalized:
            raise ValueError("不能为空")
        return normalized

    @field_validator("site_ids", "teacher_ids")
    @classmethod
    def normalize_id_list(cls, value: list[int]) -> list[int]:
        """Normalize selected IDs."""
        return list(dict.fromkeys(value))


class EducationAutoScheduleRuleCreateRequest(EducationAutoScheduleRuleBaseRequest):
    pass


class EducationAutoScheduleRuleUpdateRequest(EducationAutoScheduleRuleBaseRequest):
    pass


class EducationAutoScheduleGenerateRequest(BaseModel):
    rule_id: int = Field(alias="ruleId")
    site_ids: list[int] | None = Field(default=None, alias="siteIds", max_length=100)
    date_range: list[date] = Field(alias="dateRange", min_length=2, max_length=2)
    include_weekends: bool | None = Field(default=None, alias="includeWeekends")
    include_holidays: bool | None = Field(default=None, alias="includeHolidays")
    exclude_dates: list[date] = Field(default_factory=list, alias="excludeDates", max_length=366)
    overwrite_existing: bool = Field(default=False, alias="overwriteExisting")

    @field_validator("site_ids")
    @classmethod
    def normalize_optional_site_ids(cls, value: list[int] | None) -> list[int] | None:
        """Normalize optional selected site IDs."""
        if value is None:
            return None
        return list(dict.fromkeys(value))
