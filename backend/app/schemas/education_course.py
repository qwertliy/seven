from pydantic import BaseModel, Field


class EducationCourseBaseRequest(BaseModel):
    course_name: str = Field(alias="courseName", min_length=1, max_length=200)
    category_name: str = Field(alias="categoryName", min_length=1, max_length=100)
    course_type: str = Field(alias="courseType", min_length=1, max_length=32)
    price: float | None = Field(default=None, ge=0)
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
