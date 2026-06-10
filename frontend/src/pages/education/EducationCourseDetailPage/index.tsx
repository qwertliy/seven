import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Button, Card, Empty, Form, Input, InputNumber, Modal, Skeleton, Space, Switch, Tag, message } from "antd";
import { ArrowLeftOutlined, EditOutlined, EyeOutlined, PlayCircleOutlined, PlusOutlined } from "@ant-design/icons";
import {
  createEducationCourseChapter,
  createEducationCourseLesson,
  fetchEducationCourseCategories,
  fetchEducationCourseDetail,
  type EducationCourseCategoryOption,
  type EducationCourseChapterItem,
  type EducationCourseDetail,
  type EducationCourseLessonItem,
  type EducationCoursePayload,
  type EducationCourseStatus,
  type EducationCourseType,
  updateEducationCourse,
  updateEducationCourseChapter,
  updateEducationCourseLesson,
} from "@/api/educationCourses";
import { fetchCertificateOptions, type CertificateOptionItem } from "@/api/certificates";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";
import "./index.css";

type CourseFormValues = {
  courseName: string;
  categoryId: number;
  certificateId: number;
  courseType: EducationCourseType;
  price?: number;
  courseIntro?: string;
  validityDays?: number;
  teacherName?: string;
  status: EducationCourseStatus;
  isTrial: boolean;
  remark?: string;
};

const courseTypeLabels: Record<EducationCourseType, string> = {
  RECORDED: "录播课",
  LIVE: "直播课",
  OFFLINE: "线下课",
};

const courseTypeOptions = [
  { label: "录播课", value: "RECORDED" },
  { label: "直播课", value: "LIVE" },
  { label: "线下课", value: "OFFLINE" },
];

const courseStatusOptions = [
  { label: "草稿", value: "DRAFT" },
  { label: "已上架", value: "ON_SHELF" },
  { label: "已下架", value: "OFF_SHELF" },
];

function courseStatusTag(status: EducationCourseStatus) {
  if (status === "ON_SHELF") return <StatusTag variant="success" label="已上架" />;
  if (status === "OFF_SHELF") return <StatusTag variant="info" label="已下架" />;
  return <StatusTag variant="warning" label="草稿" />;
}

function displayText(value?: string | number | null) {
  if (value === undefined || value === null || value === "") return "-";
  return value;
}

function metricText(value?: number | null, suffix = "") {
  if (value === undefined || value === null) return "-";
  return `${value.toLocaleString()}${suffix}`;
}

function durationText(minutes?: number | null) {
  const value = minutes ?? 0;
  if (value <= 0) return "时长：未设置";
  const hour = Math.floor(value / 60);
  const minute = value % 60;
  if (!hour) return `时长：${minute}分钟`;
  if (!minute) return `时长：${hour}小时`;
  return `时长：${hour}小时${minute}分钟`;
}

function toCoursePayload(values: CourseFormValues): EducationCoursePayload {
  return {
    courseName: values.courseName.trim(),
    categoryId: values.categoryId,
    certificateId: values.certificateId,
    courseType: values.courseType,
    price: values.price,
    courseIntro: values.courseIntro?.trim(),
    validityDays: values.validityDays,
    teacherName: values.teacherName?.trim(),
    status: values.status,
    isTrial: values.isTrial,
    remark: values.remark?.trim(),
  };
}

function EducationCourseDetailPage() {
  const params = useParams();
  const navigate = useNavigate();
  const courseId = Number(params.id);
  const [course, setCourse] = useState<EducationCourseDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [courseOpen, setCourseOpen] = useState(false);
  const [categories, setCategories] = useState<EducationCourseCategoryOption[]>([]);
  const [certificates, setCertificates] = useState<CertificateOptionItem[]>([]);
  const [chapterOpen, setChapterOpen] = useState(false);
  const [lessonOpen, setLessonOpen] = useState(false);
  const [editingChapter, setEditingChapter] = useState<EducationCourseChapterItem | null>(null);
  const [lessonChapter, setLessonChapter] = useState<EducationCourseChapterItem | null>(null);
  const [editingLesson, setEditingLesson] = useState<EducationCourseLessonItem | null>(null);
  const [courseForm] = Form.useForm<CourseFormValues>();
  const [chapterForm] = Form.useForm();
  const [lessonForm] = Form.useForm();

  const categoryOptions = useMemo(
    () => categories.map((item) => ({ label: item.categoryName, value: item.id })),
    [categories],
  );
  const certificateOptions = useMemo(
    () => certificates.map((item) => ({ label: item.certificateName, value: item.id })),
    [certificates],
  );
  const chapterCount = course?.chapters.length ?? 0;
  const lessonCount = useMemo(
    () => course?.chapters.reduce((sum, chapter) => sum + (chapter.lessonCount ?? chapter.lessons?.length ?? 0), 0) ?? 0,
    [course],
  );

  async function loadData() {
    if (!courseId) return;
    setLoading(true);
    try {
      setCourse(await fetchEducationCourseDetail(courseId));
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载课程详情失败");
    } finally {
      setLoading(false);
    }
  }

  async function loadCategories() {
    try {
      setCategories(await fetchEducationCourseCategories());
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载课程分类失败");
    }
  }

  async function loadCertificates() {
    try {
      setCertificates(await fetchCertificateOptions());
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载证书选项失败");
    }
  }

  useEffect(() => {
    void loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [courseId]);

  function openCourseModal() {
    if (!course) return;
    if (!categories.length) {
      void loadCategories();
    }
    if (!certificates.length) {
      void loadCertificates();
    }
    courseForm.setFieldsValue({
      courseName: course.courseName,
      categoryId: course.categoryId,
      certificateId: course.certificateId,
      courseType: course.courseType,
      price: course.price === undefined ? undefined : Number(course.price),
      courseIntro: course.courseIntro,
      validityDays: course.validityDays,
      teacherName: course.teacherName,
      status: course.status,
      isTrial: course.isTrial,
      remark: course.remark,
    });
    setCourseOpen(true);
  }

  function openChapterModal(record?: EducationCourseChapterItem) {
    setEditingChapter(record || null);
    chapterForm.setFieldsValue({
      chapterName: record?.chapterName,
      sort: record?.sort ?? 0,
      status: record?.status || "ACTIVE",
      remark: record?.remark,
    });
    setChapterOpen(true);
  }

  function openLessonModal(chapter: EducationCourseChapterItem, record?: EducationCourseLessonItem) {
    setLessonChapter(chapter);
    setEditingLesson(record || null);
    lessonForm.setFieldsValue({
      lessonTitle: record?.lessonTitle,
      durationMinutes: record?.durationMinutes ?? 0,
      sort: record?.sort ?? 0,
      status: record?.status || "ACTIVE",
      isFree: record?.isFree ?? false,
      videoUrl: record?.videoUrl,
      remark: record?.remark,
    });
    setLessonOpen(true);
  }

  async function submitCourse() {
    const values = await courseForm.validateFields();
    if (!course) return;
    setSaving(true);
    try {
      await updateEducationCourse(course.id, toCoursePayload(values));
      message.success("课程已更新");
      setCourseOpen(false);
      await loadData();
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "保存课程失败");
    } finally {
      setSaving(false);
    }
  }

  async function submitChapter() {
    const values = await chapterForm.validateFields();
    setSaving(true);
    try {
      const payload = {
        chapterName: values.chapterName.trim(),
        sort: values.sort ?? 0,
        status: values.status || "ACTIVE",
        remark: values.remark?.trim(),
      };
      if (editingChapter) {
        await updateEducationCourseChapter(courseId, editingChapter.id, payload);
        message.success("章节已更新");
      } else {
        await createEducationCourseChapter(courseId, payload);
        message.success("章节已新增");
      }
      setChapterOpen(false);
      setEditingChapter(null);
      chapterForm.resetFields();
      await loadData();
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "保存章节失败");
    } finally {
      setSaving(false);
    }
  }

  async function submitLesson() {
    const values = await lessonForm.validateFields();
    if (!lessonChapter) return;
    setSaving(true);
    try {
      const payload = {
        lessonTitle: values.lessonTitle.trim(),
        durationMinutes: values.durationMinutes ?? 0,
        sort: values.sort ?? 0,
        status: values.status || "ACTIVE",
        isFree: values.isFree ?? false,
        videoUrl: values.videoUrl?.trim(),
        remark: values.remark?.trim(),
      };
      if (editingLesson) {
        await updateEducationCourseLesson(courseId, lessonChapter.id, editingLesson.id, payload);
        message.success("课时已更新");
      } else {
        await createEducationCourseLesson(courseId, lessonChapter.id, payload);
        message.success("课时已新增");
      }
      setLessonOpen(false);
      setLessonChapter(null);
      setEditingLesson(null);
      lessonForm.resetFields();
      await loadData();
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "保存课时失败");
    } finally {
      setSaving(false);
    }
  }

  if (loading && !course) {
    return <Skeleton active paragraph={{ rows: 12 }} />;
  }

  if (!course) {
    return <Empty description="课程不存在或暂无权限访问" />;
  }

  return (
    <div className="education-course-detail-page">
      <div className="education-course-detail-header">
        <Space split={<span className="education-course-detail-divider" />}>
          <Button type="text" icon={<ArrowLeftOutlined />} onClick={() => navigate("/education/courses")}>
            返回列表
          </Button>
          <h1>课程详情</h1>
        </Space>
        <Space>
          <Button icon={<EyeOutlined />} onClick={() => message.info("课程预览暂未开放")}>
            预览
          </Button>
          <PermissionControl permission="education:course:update">
            <Button type="primary" icon={<EditOutlined />} onClick={openCourseModal}>
              编辑课程
            </Button>
          </PermissionControl>
        </Space>
      </div>

      <div className="education-course-detail-layout">
        <div className="education-course-detail-main">
          <Card title="基本信息" className="education-course-detail-card">
            <div className="education-course-basic">
              <div className="education-course-video">
                <PlayCircleOutlined />
              </div>
              <div className="education-course-basic-fields">
                <div className="education-course-field"><span>课程名称</span><strong>{course.courseName}</strong></div>
                <div className="education-course-field"><span>课程分类</span><strong>{course.categoryName}</strong></div>
                <div className="education-course-field"><span>课程类型</span><strong>{courseTypeLabels[course.courseType] ?? course.courseType}</strong></div>
                <div className="education-course-field"><span>课程状态</span><strong>{courseStatusTag(course.status)}</strong></div>
                <div className="education-course-field"><span>课程价格</span><strong className="education-course-price">¥{Number(course.price ?? 0).toLocaleString()}</strong></div>
                <div className="education-course-field"><span>原价</span><strong>-</strong></div>
              </div>
            </div>
            <div className="education-course-description">
              <span>课程简介</span>
              <p>{course.courseIntro || "暂无课程简介"}</p>
            </div>
          </Card>

          <Card
            title="课程章节"
            className="education-course-detail-card"
            extra={
              <PermissionControl permission="education:course:chapter:create">
                <Button type="primary" size="small" icon={<PlusOutlined />} onClick={() => openChapterModal()}>
                  添加章节
                </Button>
              </PermissionControl>
            }
          >
            {course.chapters.length ? (
              <div className="education-course-chapters">
                {course.chapters.map((chapter, chapterIndex) => (
                  <div className="education-course-subject" key={chapter.id}>
                    <div className="education-course-subject-head">
                      <div>
                        <strong>第{chapterIndex + 1}章 {chapter.chapterName}</strong>
                        <span>{chapter.lessonCount ?? chapter.lessons?.length ?? 0}节课 | {durationText(chapter.durationMinutes).replace("时长：", "共")}</span>
                      </div>
                      <Space>
                        <PermissionControl permission="education:course:lesson:create">
                          <Button size="small" color="default" variant="filled" onClick={() => openLessonModal(chapter)}>添加课时</Button>
                        </PermissionControl>
                        <PermissionControl permission="education:course:chapter:update">
                          <Button size="small" color="default" variant="filled" onClick={() => openChapterModal(chapter)}>编辑</Button>
                        </PermissionControl>
                      </Space>
                    </div>
                    <div className="education-course-chapter-list">
                      {(chapter.lessons || []).map((lesson, lessonIndex) => (
                        <div className="education-course-chapter" key={lesson.id}>
                          <span className="education-course-chapter-play"><PlayCircleOutlined /></span>
                          <div>
                            <strong>{chapterIndex + 1}.{lessonIndex + 1} {lesson.lessonTitle}</strong>
                            <span>{durationText(lesson.durationMinutes)}{lesson.isFree ? " | 试听课时" : ""}</span>
                          </div>
                          <PermissionControl permission="education:course:lesson:update">
                            <Button size="small" color="default" variant="filled" onClick={() => openLessonModal(chapter, lesson)}>编辑</Button>
                          </PermissionControl>
                        </div>
                      ))}
                      {!(chapter.lessons || []).length ? <div className="education-course-empty-line">暂无课时</div> : null}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <Empty description="暂无课程章节" />
            )}
          </Card>
        </div>

        <div className="education-course-detail-side">
          <Card title="课程统计" className="education-course-detail-card">
            <div className="education-course-metrics">
              <div><strong>{metricText(course.stats.studentCount)}</strong><span>学员数</span></div>
              <div><strong>{metricText(course.stats.completionRate, "%")}</strong><span>完课率</span></div>
              <div><strong>{metricText(lessonCount || course.stats.lessonCount)}</strong><span>课时数</span></div>
              <div><strong>{metricText(course.stats.rating)}</strong><span>评分</span></div>
            </div>
          </Card>

          <Card title="课程设置" className="education-course-detail-card">
            <div className="education-course-setting-list">
              <span>主讲讲师</span><strong>{displayText(course.teacherName)}</strong>
              <span>有效期</span><strong>{course.validityDays ? `${course.validityDays}天` : "-"}</strong>
              <span>学习模式</span><strong>{courseTypeLabels[course.courseType] ?? course.courseType}</strong>
              <span>课程章节</span><strong>{chapterCount ? "已配置" : "未配置"}</strong>
              <span>课程编码</span><strong>{course.courseCode}</strong>
              <span>创建时间</span><strong>{formatDateTime(course.createdAt)}</strong>
              <span>更新时间</span><strong>{formatDateTime(course.updatedAt)}</strong>
            </div>
          </Card>

          <Card title="关联证书" className="education-course-detail-card">
            {course.certificates.length ? (
              <div className="education-course-certificates">
                {course.certificates.map((certificate) => (
                  <Tag color="blue" key={certificate.id}>{certificate.certificateName}</Tag>
                ))}
              </div>
            ) : (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂未关联证书" />
            )}
          </Card>
        </div>
      </div>

      <Modal
        title="编辑课程"
        open={courseOpen}
        onCancel={() => setCourseOpen(false)}
        onOk={() => void submitCourse()}
        confirmLoading={saving}
        destroyOnClose
        width={680}
      >
        <Form form={courseForm} layout="vertical" initialValues={{ courseType: "RECORDED", status: "DRAFT", isTrial: false }}>
          <Form.Item
            name="courseName"
            label="课程名称"
            rules={[
              { required: true, message: "请输入课程名称" },
              { max: 200, message: "课程名称不能超过200个字" },
            ]}
          >
            <Input placeholder="消防设施操作员（初级）VIP班" />
          </Form.Item>
          <Form.Item name="categoryId" label="课程分类" rules={[{ required: true, message: "请选择课程分类" }]}>
            <Select
              showSearch
              allowClear
              options={categoryOptions}
              placeholder="请选择课程分类"
            />
          </Form.Item>
          <Form.Item name="certificateId" label="绑定证书" rules={[{ required: true, message: "请选择绑定证书" }]}>
            <Select
              showSearch
              allowClear
              options={certificateOptions}
              placeholder="请选择课程对应证书"
            />
          </Form.Item>
          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
            <Form.Item name="courseType" label="课程类型" rules={[{ required: true, message: "请选择课程类型" }]}>
              <Select options={courseTypeOptions} />
            </Form.Item>
            <Form.Item name="status" label="课程状态" rules={[{ required: true, message: "请选择课程状态" }]}>
              <Select options={courseStatusOptions} />
            </Form.Item>
            <Form.Item name="price" label="价格" rules={[{ type: "number", min: 0, message: "价格不能小于0" }]}>
              <InputNumber className="w-full" min={0} precision={2} addonBefore="¥" placeholder="2800" />
            </Form.Item>
            <Form.Item name="validityDays" label="有效期天数" rules={[{ type: "number", min: 1, message: "有效期天数不能小于1" }]}>
              <InputNumber className="w-full" min={1} precision={0} addonAfter="天" placeholder="365" />
            </Form.Item>
            <Form.Item name="teacherName" label="讲师" rules={[{ max: 64, message: "讲师姓名不能超过64个字" }]}>
              <Input placeholder="张老师" />
            </Form.Item>
          </div>
          <Form.Item name="isTrial" label="引流课" valuePropName="checked">
            <Switch checkedChildren="是" unCheckedChildren="否" />
          </Form.Item>
          <Form.Item name="courseIntro" label="课程简介" rules={[{ max: 2000, message: "课程简介不能超过2000个字" }]}>
            <Input.TextArea rows={4} placeholder="请输入课程简介" />
          </Form.Item>
          <Form.Item name="remark" label="备注" rules={[{ max: 500, message: "备注不能超过500个字" }]}>
            <Input.TextArea rows={3} placeholder="课程补充说明" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal title={editingChapter ? "编辑章节" : "添加章节"} open={chapterOpen} onCancel={() => setChapterOpen(false)} onOk={() => void submitChapter()} confirmLoading={saving} destroyOnClose>
        <Form form={chapterForm} layout="vertical" initialValues={{ sort: 0, status: "ACTIVE" }}>
          <Form.Item name="chapterName" label="章节名称" rules={[{ required: true, message: "请输入章节名称" }, { max: 200, message: "章节名称不能超过200个字" }]}>
            <Input placeholder="第一章 消防基础知识" />
          </Form.Item>
          <Form.Item name="sort" label="排序" rules={[{ type: "number", min: 0, message: "排序不能小于0" }]}>
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item name="remark" label="备注" rules={[{ max: 500, message: "备注不能超过500个字" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal title={editingLesson ? "编辑课时" : "添加课时"} open={lessonOpen} onCancel={() => setLessonOpen(false)} onOk={() => void submitLesson()} confirmLoading={saving} destroyOnClose>
        <Form form={lessonForm} layout="vertical" initialValues={{ durationMinutes: 0, sort: 0, status: "ACTIVE", isFree: false }}>
          <Form.Item name="lessonTitle" label="课时标题" rules={[{ required: true, message: "请输入课时标题" }, { max: 200, message: "课时标题不能超过200个字" }]}>
            <Input placeholder="1.1 燃烧基础知识" />
          </Form.Item>
          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
            <Form.Item name="durationMinutes" label="时长（分钟）" rules={[{ type: "number", min: 0, message: "时长不能小于0" }]}>
              <InputNumber className="w-full" min={0} />
            </Form.Item>
            <Form.Item name="sort" label="排序" rules={[{ type: "number", min: 0, message: "排序不能小于0" }]}>
              <InputNumber className="w-full" min={0} />
            </Form.Item>
          </div>
          <Form.Item name="isFree" label="试听课时" valuePropName="checked"><Switch /></Form.Item>
          <Form.Item name="videoUrl" label="视频地址" rules={[{ max: 500, message: "视频地址不能超过500个字" }]}>
            <Input placeholder="请输入视频地址" />
          </Form.Item>
          <Form.Item name="remark" label="备注" rules={[{ max: 500, message: "备注不能超过500个字" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

export default EducationCourseDetailPage;
