import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import DataTable from "@/components/DataTable";
import {
  Button,
  Drawer,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Space,
  Switch,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import {
  DownloadOutlined,
  PlayCircleOutlined,
  PlusOutlined,
  SearchOutlined,
} from "@ant-design/icons";
import {
  createEducationCourseChapter,
  createEducationCourseLesson,
  createEducationCourse,
  type EducationCourseCategoryOption,
  type EducationCourseChapterItem,
  type EducationCourseDetail,
  type EducationCourseItem,
  type EducationCourseLessonItem,
  type EducationCoursePayload,
  type EducationCourseQuery,
  type EducationCourseStats,
  type EducationCourseStatus,
  type EducationCourseType,
  exportEducationCourses,
  fetchEducationCourseCategories,
  fetchEducationCourseDetail,
  fetchEducationCourseStats,
  fetchEducationCourses,
  offShelfEducationCourse,
  onShelfEducationCourse,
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

type FilterValues = {
  keyword?: string;
  categoryId?: number;
  certificateId?: number;
  courseType?: EducationCourseType;
  status?: EducationCourseStatus;
};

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

type ChapterFormValues = {
  chapterName: string;
  sort?: number;
  status?: string;
  remark?: string;
};

type LessonFormValues = {
  lessonTitle: string;
  durationMinutes?: number;
  sort?: number;
  status?: string;
  isFree?: boolean;
  videoUrl?: string;
  remark?: string;
};

const defaultStats: EducationCourseStats = {
  total: 0,
  onShelf: 0,
  offShelf: 0,
  studentCount: 0,
};

const courseTypeOptions = [
  { label: "录播课", value: "RECORDED" },
  { label: "直播课", value: "LIVE" },
  { label: "线下课", value: "OFFLINE" },
];

const courseTypeFilterOptions = [
  { label: "全部类型", value: "" },
  ...courseTypeOptions,
];

const courseStatusOptions = [
  { label: "草稿", value: "DRAFT" },
  { label: "已上架", value: "ON_SHELF" },
  { label: "已下架", value: "OFF_SHELF" },
];

const courseStatusFilterOptions = [
  { label: "全部状态", value: "" },
  ...courseStatusOptions,
];

const fallbackCategoryOptions = [
  "消防设施操作员",
  "注册安全工程师",
  "一级消防工程师",
  "应急救援员",
];

function courseTypeTag(value: EducationCourseType) {
  const label = courseTypeOptions.find((item) => item.value === value)?.label.replace("课", "") ?? value;
  if (value === "LIVE") return <Tag color="gold">{label}</Tag>;
  if (value === "OFFLINE") return <Tag>{label}</Tag>;
  return <Tag color="blue">{label}</Tag>;
}

function statusTag(value: EducationCourseStatus) {
  if (value === "ON_SHELF") return <StatusTag variant="success" label="已上架" />;
  if (value === "OFF_SHELF") return <StatusTag variant="info" label="已下架" />;
  return <StatusTag variant="warning" label="草稿" />;
}

function durationText(minutes?: number | null) {
  const value = minutes ?? 0;
  if (value <= 0) return "未设置时长";
  const hour = Math.floor(value / 60);
  const minute = value % 60;
  if (!hour) return `${minute}分钟`;
  if (!minute) return `${hour}小时`;
  return `${hour}小时${minute}分钟`;
}

function toPayload(values: CourseFormValues): EducationCoursePayload {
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

function CourseEditDrawer({
  categories,
  certificates,
  course,
  onClose,
  onSaved,
}: {
  categories: EducationCourseCategoryOption[];
  certificates: CertificateOptionItem[];
  course?: EducationCourseItem | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [form] = Form.useForm<CourseFormValues>();
  const [saving, setSaving] = useState(false);
  const categoryOptions = categories.map((item) => ({ label: item.categoryName, value: item.id }));
  const certificateOptions = certificates.map((item) => ({ label: item.certificateName, value: item.id }));

  useEffect(() => {
    form.setFieldsValue(
      course
        ? {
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
          }
        : {
            courseType: "RECORDED",
            status: "DRAFT",
            isTrial: false,
          },
    );
  }, [course, form]);

  async function handleSubmit() {
    const values = await form.validateFields();
    setSaving(true);
    try {
      if (course) {
        await updateEducationCourse(course.id, toPayload(values));
        message.success("课程已更新");
      } else {
        await createEducationCourse(toPayload(values));
        message.success("课程已新增");
      }
      onSaved();
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "保存课程失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Drawer
      open
      width={520}
      title={course ? "编辑课程" : "新增课程"}
      onClose={onClose}
      extra={
        <Space>
          <Button onClick={onClose}>取消</Button>
          <PermissionControl permission={course ? "education:course:update" : "education:course:create"}>
            <Button type="primary" loading={saving} onClick={handleSubmit}>
              保存
            </Button>
          </PermissionControl>
        </Space>
      }
    >
      <Form form={form} layout="vertical">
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
        <Form.Item
          name="categoryId"
          label="课程分类"
          rules={[
            { required: true, message: "请选择课程分类" },
          ]}
        >
          <Select
            showSearch
            allowClear
            options={categoryOptions}
            placeholder="消防设施操作员"
          />
        </Form.Item>
        <Form.Item
          name="certificateId"
          label="绑定证书"
          rules={[{ required: true, message: "请选择绑定证书" }]}
        >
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
    </Drawer>
  );
}

function CourseChapterDrawer({
  course,
  onClose,
}: {
  course: EducationCourseItem;
  onClose: () => void;
}) {
  const [detail, setDetail] = useState<EducationCourseDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [chapterOpen, setChapterOpen] = useState(false);
  const [lessonOpen, setLessonOpen] = useState(false);
  const [editingChapter, setEditingChapter] = useState<EducationCourseChapterItem | null>(null);
  const [lessonChapter, setLessonChapter] = useState<EducationCourseChapterItem | null>(null);
  const [editingLesson, setEditingLesson] = useState<EducationCourseLessonItem | null>(null);
  const [chapterForm] = Form.useForm<ChapterFormValues>();
  const [lessonForm] = Form.useForm<LessonFormValues>();

  async function loadDetail() {
    setLoading(true);
    try {
      setDetail(await fetchEducationCourseDetail(course.id));
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载课程章节失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadDetail();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [course.id]);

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
        await updateEducationCourseChapter(course.id, editingChapter.id, payload);
        message.success("章节已更新");
      } else {
        await createEducationCourseChapter(course.id, payload);
        message.success("章节已新增");
      }
      setChapterOpen(false);
      setEditingChapter(null);
      chapterForm.resetFields();
      await loadDetail();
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
        await updateEducationCourseLesson(course.id, lessonChapter.id, editingLesson.id, payload);
        message.success("课时已更新");
      } else {
        await createEducationCourseLesson(course.id, lessonChapter.id, payload);
        message.success("课时已新增");
      }
      setLessonOpen(false);
      setLessonChapter(null);
      setEditingLesson(null);
      lessonForm.resetFields();
      await loadDetail();
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "保存课时失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <Drawer
        open
        width={760}
        title={`章节管理 - ${course.courseName}`}
        onClose={onClose}
        extra={
          <PermissionControl permission="education:course:chapter:create">
            <Button type="primary" icon={<PlusOutlined />} onClick={() => openChapterModal()}>
              添加章节
            </Button>
          </PermissionControl>
        }
      >
        {detail?.chapters.length ? (
          <div className="education-course-chapters">
            {detail.chapters.map((chapter, chapterIndex) => (
              <div className="education-course-subject" key={chapter.id}>
                <div className="education-course-subject-head">
                  <div>
                    <strong>第{chapterIndex + 1}章 {chapter.chapterName}</strong>
                    <span>{chapter.lessonCount ?? chapter.lessons?.length ?? 0}节课 | 共{durationText(chapter.durationMinutes)}</span>
                  </div>
                  <Space>
                    <PermissionControl permission="education:course:lesson:create">
                      <Button size="small" color="default" variant="filled" onClick={() => openLessonModal(chapter)}>
                        添加课时
                      </Button>
                    </PermissionControl>
                    <PermissionControl permission="education:course:chapter:update">
                      <Button size="small" color="default" variant="filled" onClick={() => openChapterModal(chapter)}>
                        编辑
                      </Button>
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
                        <Button size="small" color="default" variant="filled" onClick={() => openLessonModal(chapter, lesson)}>
                          编辑
                        </Button>
                      </PermissionControl>
                    </div>
                  ))}
                  {!(chapter.lessons || []).length ? <div className="education-course-empty-line">暂无课时</div> : null}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <Empty description={loading ? "正在加载章节" : "暂无课程章节"} />
        )}
      </Drawer>

      <Modal
        title={editingChapter ? "编辑章节" : "添加章节"}
        open={chapterOpen}
        onCancel={() => setChapterOpen(false)}
        onOk={() => void submitChapter()}
        confirmLoading={saving}
        destroyOnClose
      >
        <Form form={chapterForm} layout="vertical" initialValues={{ sort: 0, status: "ACTIVE" }}>
          <Form.Item name="chapterName" label="章节名称" rules={[{ required: true, message: "请输入章节名称" }, { max: 200, message: "章节名称不能超过200个字" }]}>
            <Input placeholder="第一章 消防基础知识" />
          </Form.Item>
          <Form.Item name="sort" label="排序" rules={[{ type: "number", min: 0, message: "排序不能小于0" }]}>
            <InputNumber className="w-full" min={0} precision={0} />
          </Form.Item>
          <Form.Item name="remark" label="备注" rules={[{ max: 500, message: "备注不能超过500个字" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={editingLesson ? "编辑课时" : "添加课时"}
        open={lessonOpen}
        onCancel={() => setLessonOpen(false)}
        onOk={() => void submitLesson()}
        confirmLoading={saving}
        destroyOnClose
      >
        <Form form={lessonForm} layout="vertical" initialValues={{ durationMinutes: 0, sort: 0, status: "ACTIVE", isFree: false }}>
          <Form.Item name="lessonTitle" label="课时标题" rules={[{ required: true, message: "请输入课时标题" }, { max: 200, message: "课时标题不能超过200个字" }]}>
            <Input placeholder="1.1 燃烧基础知识" />
          </Form.Item>
          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
            <Form.Item name="durationMinutes" label="时长（分钟）" rules={[{ type: "number", min: 0, message: "时长不能小于0" }]}>
              <InputNumber className="w-full" min={0} precision={0} />
            </Form.Item>
            <Form.Item name="sort" label="排序" rules={[{ type: "number", min: 0, message: "排序不能小于0" }]}>
              <InputNumber className="w-full" min={0} precision={0} />
            </Form.Item>
          </div>
          <Form.Item name="isFree" label="试听课时" valuePropName="checked">
            <Switch />
          </Form.Item>
          <Form.Item name="videoUrl" label="视频地址" rules={[{ max: 500, message: "视频地址不能超过500个字" }]}>
            <Input placeholder="请输入视频地址" />
          </Form.Item>
          <Form.Item name="remark" label="备注" rules={[{ max: 500, message: "备注不能超过500个字" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>
    </>
  );
}

function EducationCourseListPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [filterForm] = Form.useForm<FilterValues>();
  const [filters, setFilters] = useState<FilterValues>({});
  const [records, setRecords] = useState<EducationCourseItem[]>([]);
  const [stats, setStats] = useState(defaultStats);
  const [categories, setCategories] = useState<EducationCourseCategoryOption[]>([]);
  const [certificates, setCertificates] = useState<CertificateOptionItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [editingCourse, setEditingCourse] = useState<EducationCourseItem | null | undefined>(undefined);
  const [chapterCourse, setChapterCourse] = useState<EducationCourseItem | null>(null);

  const categoryOptions = useMemo(
    () => categories.map((item) => ({ label: item.categoryName, value: item.id })),
    [categories],
  );
  const categoryFilterOptions = useMemo(
    () => [{ label: "全部分类", value: "" }, ...categoryOptions],
    [categoryOptions],
  );
  const certificateOptions = useMemo(
    () => certificates.map((item) => ({ label: item.certificateName, value: item.id })),
    [certificates],
  );
  const certificateFilterOptions = useMemo(
    () => [{ label: "全部证书", value: "" }, ...certificateOptions],
    [certificateOptions],
  );

  async function loadData(nextPage = page, nextPageSize = pageSize, nextFilters = filters) {
    setLoading(true);
    try {
      const [list, stat] = await Promise.all([
        fetchEducationCourses({
          ...nextFilters,
          page: nextPage,
          pageSize: nextPageSize,
        }),
        fetchEducationCourseStats(),
      ]);
      setRecords(list.items);
      setTotal(list.total);
      setStats(stat);
      setPage(list.page);
      setPageSize(list.pageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载课程列表失败");
    } finally {
      setLoading(false);
    }
  }

  async function refreshCategories() {
    try {
      setCategories(await fetchEducationCourseCategories());
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载课程分类失败");
      setCategories([]);
    }
  }

  async function refreshCertificates() {
    try {
      setCertificates(await fetchCertificateOptions());
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载证书选项失败");
      setCertificates([]);
    }
  }

  useEffect(() => {
    refreshCategories();
    refreshCertificates();
  }, []);

  useEffect(() => {
    loadData(1, pageSize, filters);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filters]);

  useEffect(() => {
    const editId = Number(searchParams.get("editId"));
    if (!editId || editingCourse !== undefined) return;
    const target = records.find((item) => item.id === editId);
    if (target) {
      setEditingCourse(target);
      setSearchParams({}, { replace: true });
      return;
    }
    fetchEducationCourseDetail(editId)
      .then((item) => {
        setEditingCourse(item);
        setSearchParams({}, { replace: true });
      })
      .catch((error) => {
        message.error(error instanceof Error ? error.message : "加载课程详情失败");
        setSearchParams({}, { replace: true });
      });
  }, [editingCourse, records, searchParams, setSearchParams]);

  async function handleExport() {
    try {
      const blob = await exportEducationCourses(filters as EducationCourseQuery);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `课程列表-${new Date().toISOString().slice(0, 10)}.csv`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "导出课程列表失败");
    }
  }

  async function handleStatusChange(record: EducationCourseItem) {
    try {
      if (record.status === "ON_SHELF") {
        await offShelfEducationCourse(record.id);
        message.success("课程已下架");
      } else {
        await onShelfEducationCourse(record.id);
        message.success("课程已上架");
      }
      loadData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "课程状态更新失败");
    }
  }

  const columns: TableColumnsType<EducationCourseItem> = [
    {
      title: "课程名称",
      dataIndex: "courseName",
      width: 260,
      fixed: "left",
      render: (_, record) => (
        <button className="education-course-name" onClick={() => navigate(`/education/courses/${record.id}`)}>
          <span className="truncate">{record.courseName}</span>
          {record.isTrial ? <Tag color="gold">引流课</Tag> : null}
        </button>
      ),
    },
    { title: "课程分类", dataIndex: "categoryName", width: 150, fixed: "left" },
    { title: "绑定证书", dataIndex: "certificateName", width: 220, render: (value?: string) => value || "-" },
    { title: "课程类型", dataIndex: "courseType", width: 110, render: courseTypeTag },
    {
      title: "价格",
      dataIndex: "price",
      width: 110,
      render: (value?: string, record?: EducationCourseItem) => (
        <span className={`font-semibold ${record?.isTrial ? "text-amber-500" : "text-green-600"}`}>
          ¥{Number(value ?? 0).toLocaleString()}
        </span>
      ),
    },
    { title: "课时数", dataIndex: "lessonCount", width: 100, render: (value: number) => `${value}课时` },
    { title: "学员数", dataIndex: "studentCount", width: 100, render: (value: number) => value.toLocaleString() },
    { title: "讲师", dataIndex: "teacherName", width: 100, render: (value?: string) => value || "-" },
    { title: "状态", dataIndex: "status", width: 110, render: statusTag },
    { title: "创建时间", dataIndex: "createdAt", width: 170, render: formatDateTime },
    {
      title: "操作",
      width: 180,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="education:course:update">
            <Button size="small" color="default" variant="filled" onClick={() => setEditingCourse(record)}>
              编辑
            </Button>
          </PermissionControl>
          <Button
            size="small"
            color="default"
            variant="filled"
            onClick={() => setChapterCourse(record)}
          >
            章节
          </Button>
          {record.status === "ON_SHELF" ? (
            <PermissionControl permission="education:course:off-shelf">
              <Button size="small" color="default" variant="filled" onClick={() => handleStatusChange(record)}>
                下架
              </Button>
            </PermissionControl>
          ) : (
            <PermissionControl permission="education:course:on-shelf">
              <Button size="small" color="default" variant="filled" onClick={() => handleStatusChange(record)}>
                上架
              </Button>
            </PermissionControl>
          )}
        </div>
      ),
    },
  ];

  return (
    <div>
      <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <h1 className="m-0 text-xl font-semibold text-slate-900">课程列表</h1>
        <div className="flex flex-wrap gap-2">
          <PermissionControl permission="education:course:export">
            <Button icon={<DownloadOutlined />} onClick={handleExport}>
              导出
            </Button>
          </PermissionControl>
          <PermissionControl permission="education:course:create">
            <Button type="primary" icon={<PlusOutlined />} onClick={() => setEditingCourse(null)}>
              新增课程
            </Button>
          </PermissionControl>
        </div>
      </div>

      <div className="mb-4 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          ["课程总数", stats.total.toLocaleString()],
          ["已上架", stats.onShelf.toLocaleString()],
          ["已下架", stats.offShelf.toLocaleString()],
          ["在学学员", stats.studentCount.toLocaleString()],
        ].map(([label, value]) => (
          <div key={label} className="education-course-stat-card">
            <div className="education-course-stat-value">{value}</div>
            <div className="education-course-stat-label">{label}</div>
          </div>
        ))}
      </div>

      <div className="education-course-filter-card">
        <Form
          form={filterForm}
          layout="vertical"
          onFinish={(values) => {
            setPage(1);
            setFilters({
              ...values,
              categoryId: values.categoryId || undefined,
              certificateId: values.certificateId || undefined,
              status: values.status || undefined,
              courseType: values.courseType || undefined,
            });
          }}
        >
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)_auto]">
            <Form.Item name="keyword" label="关键词">
              <Input allowClear placeholder="课程名称" />
            </Form.Item>
            <Form.Item name="categoryId" label="课程分类">
              <Select allowClear showSearch placeholder="全部分类" options={categoryFilterOptions} />
            </Form.Item>
            <Form.Item name="certificateId" label="绑定证书">
              <Select allowClear showSearch placeholder="全部证书" options={certificateFilterOptions} />
            </Form.Item>
            <Form.Item name="status" label="课程状态">
              <Select allowClear placeholder="全部状态" options={courseStatusFilterOptions} />
            </Form.Item>
            <Form.Item name="courseType" label="课程类型">
              <Select allowClear placeholder="全部类型" options={courseTypeFilterOptions} />
            </Form.Item>
            <div className="flex items-end gap-2">
              <Button type="primary" htmlType="submit" icon={<SearchOutlined />}>
                查询
              </Button>
              <Button
                onClick={() => {
                  filterForm.resetFields();
                  setFilters({});
                }}
              >
                重置
              </Button>
            </div>
          </div>
        </Form>
      </div>

      <div className="prototype-table-card min-w-0">
        <DataTable
          rowKey="id"
          loading={loading}
          rowSelection={{}}
          rowClassName={(record) => (record.isTrial ? "education-course-trial-row" : "")}
          columns={columns}
          dataSource={records}
          scroll={{ x: 1500 }}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            onChange: (nextPage, nextPageSize) => loadData(nextPage, nextPageSize, filters),
          }}
        />
      </div>

      {editingCourse !== undefined ? (
        <CourseEditDrawer
          categories={categories}
          certificates={certificates}
          course={editingCourse}
          onClose={() => setEditingCourse(undefined)}
          onSaved={() => {
            setEditingCourse(undefined);
            refreshCategories();
            loadData(1, pageSize, filters);
          }}
        />
      ) : null}
      {chapterCourse ? (
        <CourseChapterDrawer
          course={chapterCourse}
          onClose={() => setChapterCourse(null)}
        />
      ) : null}
    </div>
  );
}

export default EducationCourseListPage;
