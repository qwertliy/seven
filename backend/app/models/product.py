from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import AuditMixin, Base


class CourseSku(AuditMixin, Base):
    __tablename__ = "course_skus"
    __table_args__ = (UniqueConstraint("sku_code", name="uq_course_skus_code"),)

    sku_code: Mapped[str] = mapped_column(String(64), nullable=False)
    sku_name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    delivery_template: Mapped[str] = mapped_column(String(32), nullable=False)
    activation_rule_type: Mapped[str | None] = mapped_column(String(32))
    activation_rule_config: Mapped[dict | None] = mapped_column(JSON)
    resource_refs: Mapped[list | None] = mapped_column(JSON)
    question_scope_type: Mapped[str | None] = mapped_column(String(32), comment="题目范围类型")
    sale_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    base_price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)
    owner_id: Mapped[int | None] = mapped_column(Integer)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class CourseSkuCertificate(AuditMixin, Base):
    __tablename__ = "course_sku_certificates"
    __table_args__ = (UniqueConstraint("sku_id", "certificate_id", name="uq_course_sku_certificates_sku_certificate"),)

    sku_id: Mapped[int] = mapped_column(ForeignKey("course_skus.id"), nullable=False, index=True)
    certificate_id: Mapped[int] = mapped_column(ForeignKey("certificates.id"), nullable=False, index=True)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class EducationCourse(AuditMixin, Base):
    __tablename__ = "education_courses"
    __table_args__ = (UniqueConstraint("course_code", name="uq_education_courses_code"),)

    course_code: Mapped[str] = mapped_column(String(64), nullable=False, comment="课程编码")
    course_name: Mapped[str] = mapped_column(String(200), nullable=False, comment="课程名称")
    category_name: Mapped[str] = mapped_column(String(100), nullable=False, comment="课程分类")
    category_id: Mapped[int | None] = mapped_column(ForeignKey("education_course_categories.id"), comment="课程分类ID")
    certificate_id: Mapped[int | None] = mapped_column(ForeignKey("certificates.id"), index=True, comment="证书ID")
    course_type: Mapped[str] = mapped_column(String(32), nullable=False, comment="课程类型")
    price: Mapped[float | None] = mapped_column(Numeric(12, 2), comment="价格")
    course_intro: Mapped[str | None] = mapped_column(Text, comment="课程简介")
    validity_days: Mapped[int | None] = mapped_column(Integer, comment="有效期天数")
    legacy_product_course_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="老系统课程ID")
    legacy_word_class_id: Mapped[int | None] = mapped_column(Integer, comment="老系统工种ID")
    legacy_card_level_class_id: Mapped[int | None] = mapped_column(Integer, comment="老系统等级ID")
    legacy_word_direction_class_id: Mapped[int | None] = mapped_column(Integer, comment="老系统方向ID")
    legacy_course_kind: Mapped[str | None] = mapped_column(String(32), comment="老系统课程类型")
    cover_url: Mapped[str | None] = mapped_column(String(500), comment="课程封面地址")
    source_type: Mapped[str | None] = mapped_column(String(32), index=True, comment="数据来源类型")
    source_payload: Mapped[dict | None] = mapped_column(JSON, comment="来源数据快照")
    lesson_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="课时数")
    student_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="学员数")
    teacher_id: Mapped[int | None] = mapped_column(Integer, comment="讲师ID")
    teacher_name: Mapped[str | None] = mapped_column(String(64), comment="讲师姓名")
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False, comment="状态")
    is_trial: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否引流课")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
    category: Mapped["EducationCourseCategory | None"] = relationship("EducationCourseCategory")
    certificate: Mapped["Certificate | None"] = relationship("Certificate")


class EducationCourseCategory(AuditMixin, Base):
    __tablename__ = "education_course_categories"
    __table_args__ = (UniqueConstraint("category_code", name="uq_education_course_categories_code"),)

    category_code: Mapped[str] = mapped_column(String(64), nullable=False, comment="分类编码")
    category_name: Mapped[str] = mapped_column(String(100), nullable=False, comment="分类名称")
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("education_course_categories.id"), comment="上级分类ID")
    icon_key: Mapped[str] = mapped_column(String(32), default="fire", nullable=False, comment="分类图标")
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="排序值")
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, comment="状态")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class EducationCourseChapterBinding(AuditMixin, Base):
    __tablename__ = "education_course_chapter_bindings"
    __table_args__ = (
        UniqueConstraint("course_id", "chapter_id", name="uq_education_course_chapter_bindings_course_chapter"),
    )

    course_id: Mapped[int] = mapped_column(ForeignKey("education_courses.id"), nullable=False, index=True, comment="课程ID")
    subject_id: Mapped[int] = mapped_column(ForeignKey("question_bank_subjects.id"), nullable=False, index=True, comment="科目ID")
    chapter_id: Mapped[int] = mapped_column(ForeignKey("question_bank_chapters.id"), nullable=False, index=True, comment="章节ID")
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="排序")
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, comment="状态")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class EducationCourseChapter(AuditMixin, Base):
    __tablename__ = "education_course_chapters"
    __table_args__ = (
        UniqueConstraint("course_id", "chapter_name", name="uq_education_course_chapters_course_name"),
        {"comment": "课程详情章节表"},
    )

    course_id: Mapped[int] = mapped_column(ForeignKey("education_courses.id"), nullable=False, index=True, comment="课程ID")
    chapter_name: Mapped[str] = mapped_column(String(200), nullable=False, comment="章节名称")
    legacy_video_chapter_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="老系统视频章节ID")
    description: Mapped[str | None] = mapped_column(Text, comment="章节描述")
    source_type: Mapped[str | None] = mapped_column(String(32), index=True, comment="数据来源类型")
    source_payload: Mapped[dict | None] = mapped_column(JSON, comment="来源数据快照")
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="排序值")
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, comment="状态")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class EducationCourseLesson(AuditMixin, Base):
    __tablename__ = "education_course_lessons"
    __table_args__ = (
        UniqueConstraint("chapter_id", "lesson_title", name="uq_education_course_lessons_chapter_title"),
        {"comment": "课程详情课时表"},
    )

    course_id: Mapped[int] = mapped_column(ForeignKey("education_courses.id"), nullable=False, index=True, comment="课程ID")
    chapter_id: Mapped[int] = mapped_column(ForeignKey("education_course_chapters.id"), nullable=False, index=True, comment="课程章节ID")
    lesson_title: Mapped[str] = mapped_column(String(200), nullable=False, comment="课时标题")
    legacy_video_article_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="老系统视频课时ID")
    cover_url: Mapped[str | None] = mapped_column(String(500), comment="课时封面地址")
    content: Mapped[str | None] = mapped_column(Text, comment="课时正文")
    duration_seconds: Mapped[int | None] = mapped_column(Integer, comment="时长秒数")
    video_info: Mapped[dict | list | str | None] = mapped_column(JSON, comment="视频信息")
    attachments: Mapped[dict | list | str | None] = mapped_column(JSON, comment="附件资料")
    read_number: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="阅读人数")
    play_number: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="播放次数")
    legacy_watch_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="老系统观看次数")
    source_type: Mapped[str | None] = mapped_column(String(32), index=True, comment="数据来源类型")
    source_payload: Mapped[dict | None] = mapped_column(JSON, comment="来源数据快照")
    duration_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="时长分钟")
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="排序值")
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, comment="状态")
    is_free: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否试听")
    video_url: Mapped[str | None] = mapped_column(String(500), comment="视频地址")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class EducationCourseStudyRecord(AuditMixin, Base):
    __tablename__ = "education_course_study_records"
    __table_args__ = (
        UniqueConstraint("source_type", "legacy_study_record_id", name="uq_education_course_study_records_source_legacy"),
        Index("ix_education_course_study_records_student_course", "student_id", "course_id"),
        {"comment": "课程学习记录表"},
    )

    legacy_study_record_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="老系统学习记录ID")
    legacy_student_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="老系统学员ID")
    legacy_user_id: Mapped[int | None] = mapped_column(Integer, comment="老系统用户ID")
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True, comment="学员ID")
    course_id: Mapped[int] = mapped_column(ForeignKey("education_courses.id"), nullable=False, index=True, comment="课程ID")
    chapter_id: Mapped[int] = mapped_column(ForeignKey("education_course_chapters.id"), nullable=False, index=True, comment="课程章节ID")
    lesson_id: Mapped[int] = mapped_column(ForeignKey("education_course_lessons.id"), nullable=False, index=True, comment="课程课时ID")
    max_progress_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="最大观看进度秒数")
    progress_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="当前观看进度秒数")
    study_time_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="学习总时长秒数")
    study_num: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="完整复看次数")
    add_study_num: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="后台增加学习次数")
    allow_num: Mapped[int | None] = mapped_column(Integer, comment="允许学习次数")
    watch_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="可观看次数")
    is_complete_watch: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否完整观看")
    last_studied_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), index=True, comment="最后学习时间")
    source_type: Mapped[str] = mapped_column(String(32), default="JHSX", nullable=False, comment="数据来源类型")
    source_payload: Mapped[dict | None] = mapped_column(JSON, comment="来源数据快照")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class CourseProduct(AuditMixin, Base):
    __tablename__ = "course_products"
    __table_args__ = (UniqueConstraint("product_code", name="uq_course_products_code"),)

    product_code: Mapped[str] = mapped_column(String(64), nullable=False)
    product_name: Mapped[str] = mapped_column(String(100), nullable=False)
    certificate_id: Mapped[int] = mapped_column(ForeignKey("certificates.id"), nullable=False, index=True)
    product_type: Mapped[str] = mapped_column(String(32), nullable=False)
    class_tag: Mapped[str | None] = mapped_column(String(32))
    class_rule_id: Mapped[int | None] = mapped_column(Integer)
    legacy_class_id: Mapped[int | None] = mapped_column(Integer, index=True, comment="旧系统class_class_id")
    sales_channel: Mapped[str] = mapped_column(String(32), nullable=False)
    sale_price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    base_price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    original_price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    is_agreement_price: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    validity_type: Mapped[str | None] = mapped_column(String(32))
    validity_days: Mapped[int | None] = mapped_column(Integer)
    sale_scope: Mapped[list | None] = mapped_column(JSON)
    delivery_summary: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="排序")
    owner_id: Mapped[int | None] = mapped_column(Integer)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class CourseProductSku(AuditMixin, Base):
    __tablename__ = "course_product_skus"
    __table_args__ = (UniqueConstraint("product_id", "sku_id", name="uq_course_product_skus_product_sku"),)

    product_id: Mapped[int] = mapped_column(ForeignKey("course_products.id"), nullable=False, index=True)
    sku_id: Mapped[int] = mapped_column(ForeignKey("course_skus.id"), nullable=False, index=True)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    limit_count: Mapped[int | None] = mapped_column(Integer)
    sku_item_type: Mapped[str] = mapped_column(String(32), default="STANDARD", nullable=False)
    rule_override: Mapped[dict | None] = mapped_column(JSON)
    display_name: Mapped[str | None] = mapped_column(String(100))
    display_description: Mapped[str | None] = mapped_column(String(255))
    is_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class CourseProductSkuScope(AuditMixin, Base):
    """Store dynamic question-bank scope for one product service item."""

    __tablename__ = "course_product_sku_scopes"
    __table_args__ = (
        UniqueConstraint("product_sku_id", name="uq_course_product_sku_scopes_product_sku"),
        {"comment": "产品SKU题库权益范围表"},
    )

    product_sku_id: Mapped[int] = mapped_column(ForeignKey("course_product_skus.id"), nullable=False, index=True, comment="产品SKU关系ID")
    question_bank_id: Mapped[int] = mapped_column(ForeignKey("new_question_banks.id"), nullable=False, index=True, comment="题库ID")
    subject_scope_type: Mapped[str] = mapped_column(String(16), nullable=False, default="ALL", comment="科目范围类型")
    subject_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list, comment="指定科目ID列表")
    chapter_scope_type: Mapped[str] = mapped_column(String(16), nullable=False, default="ALL", comment="章节范围类型")
    chapter_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list, comment="指定章节ID列表")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE", comment="状态")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class CourseProductFeeComponent(AuditMixin, Base):
    __tablename__ = "course_product_fee_components"
    __table_args__ = (UniqueConstraint("component_code", name="uq_course_product_fee_components_code"),)

    product_id: Mapped[int] = mapped_column(ForeignKey("course_products.id"), nullable=False, index=True)
    component_code: Mapped[str] = mapped_column(String(64), nullable=False)
    component_name: Mapped[str] = mapped_column(String(100), nullable=False)
    component_type: Mapped[str] = mapped_column(String(32), nullable=False)
    amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    pricing_mode: Mapped[str] = mapped_column(String(32), default="MANUAL", nullable=False)
    revenue_included: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    commission_included: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    refundable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    payable_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    payable_type: Mapped[str] = mapped_column(String(32), default="NONE", nullable=False)
    payout_limit: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    payee_type: Mapped[str | None] = mapped_column(String(32))
    payee_id: Mapped[int | None] = mapped_column(Integer)
    payee_name: Mapped[str | None] = mapped_column(String(200))
    payee_snapshot: Mapped[dict | None] = mapped_column(JSON)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    remark: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
