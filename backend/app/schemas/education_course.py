from pydantic import BaseModel, Field


class EducationCourseBaseRequest(BaseModel):
    course_name: str = Field(alias="courseName", min_length=1, max_length=200)
    category_id: int = Field(alias="categoryId", ge=1)
    category_name: str | None = Field(default=None, alias="categoryName", max_length=100)
    course_type: str = Field(alias="courseType", min_length=1, max_length=32)
    price: float | None = Field(default=None, ge=0)
    course_intro: str | None = Field(default=None, alias="courseIntro", max_length=2000)
    validity_days: int | None = Field(default=None, alias="validityDays", ge=1)
    lesson_count: int = Field(default=0, alias="lessonCount", ge=0)
    student_count: int = Field(default=0, alias="studentCount", ge=0)
    teacher_id: int | None = Field(default=None, alias="teacherId")
    teacher_name: str | None = Field(default=None, alias="teacherName", max_length=64)
    status: str = Field(default="DRAFT", max_length=32)
    is_trial: bool = Field(default=False, alias="isTrial")
    remark: str | None = None


class EducationCourseCreateRequest(EducationCourseBaseRequest):
    pass


class EducationCourseUpdateRequest(EducationCourseBaseRequest):
    pass


class EducationCourseCategoryBaseRequest(BaseModel):
    category_name: str = Field(alias="categoryName", min_length=1, max_length=100)
    parent_id: int | None = Field(default=None, alias="parentId")
    icon_key: str = Field(default="fire", alias="iconKey", min_length=1, max_length=32)
    sort: int = Field(default=0, ge=0)
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = None


class EducationCourseCategoryCreateRequest(EducationCourseCategoryBaseRequest):
    pass


class EducationCourseCategoryUpdateRequest(EducationCourseCategoryBaseRequest):
    pass


class CourseChapterBindingSaveRequest(BaseModel):
    """Replace course bindings for one course-system chapter."""

    course_ids: list[int] = Field(default_factory=list, alias="courseIds", max_length=200)


class EducationCourseChapterSaveRequest(BaseModel):
    """Create or update one standalone course chapter."""

    chapter_name: str = Field(alias="chapterName", min_length=1, max_length=200)
    sort: int = Field(default=0, ge=0)
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = None


class EducationCourseLessonSaveRequest(BaseModel):
    """Create or update one lesson under a standalone course chapter."""

    lesson_title: str = Field(alias="lessonTitle", min_length=1, max_length=200)
    duration_minutes: int = Field(default=0, alias="durationMinutes", ge=0)
    sort: int = Field(default=0, ge=0)
    status: str = Field(default="ACTIVE", max_length=32)
    is_free: bool = Field(default=False, alias="isFree")
    video_url: str | None = Field(default=None, alias="videoUrl", max_length=500)
    remark: str | None = None
