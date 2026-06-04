import { useEffect, useMemo, useState } from "react";
import { Button, Empty, Form, Input, InputNumber, Modal, Spin, Tag, message } from "antd";
import { EditOutlined, PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import {
  ensureCourseSystemBank,
  fetchCourseSystemChapterCourses,
  fetchCourseSystemTree,
  saveCourseSystemChapterCourses,
  saveCourseSystemChapter,
  saveCourseSystemSubject,
  type CourseSystemCertificate,
  type CourseSystemChapter,
  type CourseSystemSubject,
} from "@/api/courseSystem";
import { fetchEducationCourses, type EducationCourseItem } from "@/api/educationCourses";
import "./index.css";

type SubjectFormValues = {
  subjectName?: string;
  sort?: number;
  status?: "ACTIVE" | "DISABLED";
  remark?: string;
};

type ChapterFormValues = {
  subjectId?: number;
  chapterName?: string;
  sort?: number;
  status?: "ACTIVE" | "DISABLED";
  remark?: string;
};

const STATUS_OPTIONS = [
  { label: "启用", value: "ACTIVE" },
  { label: "停用", value: "DISABLED" },
];

/** Render certificate-centered course system management. */
function CourseSystemPage() {
  const [subjectForm] = Form.useForm<SubjectFormValues>();
  const [chapterForm] = Form.useForm<ChapterFormValues>();
  const [items, setItems] = useState<CourseSystemCertificate[]>([]);
  const [activeCertificateId, setActiveCertificateId] = useState<number>();
  const [expandedSubjectIds, setExpandedSubjectIds] = useState<number[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [subjectOpen, setSubjectOpen] = useState(false);
  const [chapterOpen, setChapterOpen] = useState(false);
  const [courseBindOpen, setCourseBindOpen] = useState(false);
  const [editingSubject, setEditingSubject] = useState<CourseSystemSubject | null>(null);
  const [editingChapter, setEditingChapter] = useState<CourseSystemChapter | null>(null);
  const [chapterSubject, setChapterSubject] = useState<CourseSystemSubject | null>(null);
  const [bindingChapter, setBindingChapter] = useState<CourseSystemChapter | null>(null);
  const [courseOptions, setCourseOptions] = useState<EducationCourseItem[]>([]);
  const [selectedCourseIds, setSelectedCourseIds] = useState<number[]>([]);
  const [courseKeyword, setCourseKeyword] = useState("");
  const [bindingLoading, setBindingLoading] = useState(false);

  const activeCertificate = useMemo(
    () => items.find((item) => item.id === activeCertificateId) || items[0],
    [activeCertificateId, items],
  );

  async function loadData(nextActiveId?: number) {
    setLoading(true);
    try {
      const data = await fetchCourseSystemTree();
      setItems(data.items);
      const current = data.items.find((item) => item.id === nextActiveId)
        || data.items.find((item) => item.id === activeCertificateId)
        || data.items[0];
      setActiveCertificateId(current?.id);
      setExpandedSubjectIds((old) => {
        if (old.length) return old;
        return current?.subjects.slice(0, 2).map((subject) => subject.id) || [];
      });
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载课程体系失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  async function resolveBankId() {
    if (!activeCertificate) {
      message.warning("请选择证书");
      return undefined;
    }
    if (activeCertificate.bankId) {
      return activeCertificate.bankId;
    }
    const bank = await ensureCourseSystemBank(activeCertificate.id);
    return bank.bankId;
  }

  function openSubjectModal(record?: CourseSystemSubject) {
    setEditingSubject(record || null);
    setSubjectOpen(true);
    subjectForm.setFieldsValue({
      subjectName: record?.subjectName,
      sort: record?.sort ?? 0,
      status: record?.status || "ACTIVE",
      remark: record?.remark,
    });
  }

  function openChapterModal(subject: CourseSystemSubject, record?: CourseSystemChapter) {
    setChapterSubject(subject);
    setEditingChapter(record || null);
    setChapterOpen(true);
    chapterForm.setFieldsValue({
      subjectId: record?.subjectId || subject.id,
      chapterName: record?.chapterName,
      sort: record?.sort ?? 0,
      status: record?.status || "ACTIVE",
      remark: record?.remark,
    });
  }

  async function openCourseBindModal(chapter: CourseSystemChapter) {
    setBindingChapter(chapter);
    setCourseBindOpen(true);
    setBindingLoading(true);
    try {
      const [bound, courses] = await Promise.all([
        fetchCourseSystemChapterCourses(chapter.id),
        fetchEducationCourses({ page: 1, pageSize: 50 }),
      ]);
      setSelectedCourseIds(bound.courseIds);
      setCourseOptions(courses.items);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载关联课程失败");
    } finally {
      setBindingLoading(false);
    }
  }

  async function searchCourses(keyword: string) {
    setCourseKeyword(keyword);
    setBindingLoading(true);
    try {
      const data = await fetchEducationCourses({ keyword, page: 1, pageSize: 50 });
      setCourseOptions(data.items);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "搜索课程失败");
    } finally {
      setBindingLoading(false);
    }
  }

  async function submitCourseBindings() {
    if (!bindingChapter) return;
    setSaving(true);
    try {
      await saveCourseSystemChapterCourses(bindingChapter.id, selectedCourseIds);
      message.success("关联课程已保存");
      setCourseBindOpen(false);
      setBindingChapter(null);
      setSelectedCourseIds([]);
      setCourseKeyword("");
      void loadData(activeCertificate?.id);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存关联课程失败");
    } finally {
      setSaving(false);
    }
  }

  async function submitSubject() {
    const values = await subjectForm.validateFields();
    const bankId = editingSubject?.bankId || await resolveBankId();
    if (!bankId) return;
    setSaving(true);
    try {
      await saveCourseSystemSubject(
        bankId,
        {
          subjectName: values.subjectName?.trim() || "",
          sort: values.sort ?? 0,
          status: values.status || "ACTIVE",
          remark: values.remark,
        },
        editingSubject?.id,
      );
      message.success(editingSubject ? "科目已更新" : "科目已新增");
      setSubjectOpen(false);
      setEditingSubject(null);
      subjectForm.resetFields();
      void loadData(activeCertificate?.id);
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "保存科目失败");
    } finally {
      setSaving(false);
    }
  }

  async function submitChapter() {
    const values = await chapterForm.validateFields();
    const bankId = editingChapter?.bankId || chapterSubject?.bankId || activeCertificate?.bankId || await resolveBankId();
    if (!bankId || !values.subjectId) return;
    setSaving(true);
    try {
      await saveCourseSystemChapter(
        bankId,
        {
          subjectId: values.subjectId,
          chapterName: values.chapterName?.trim() || "",
          sort: values.sort ?? 0,
          isTry: editingChapter?.isTry ?? false,
          isSprint: editingChapter?.isSprint ?? false,
          status: values.status || "ACTIVE",
          remark: values.remark,
        },
        editingChapter?.id,
      );
      message.success(editingChapter ? "章节已更新" : "章节已新增");
      setChapterOpen(false);
      setEditingChapter(null);
      chapterForm.resetFields();
      void loadData(activeCertificate?.id);
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "保存章节失败");
    } finally {
      setSaving(false);
    }
  }

  function toggleSubject(subjectId: number) {
    setExpandedSubjectIds((old) =>
      old.includes(subjectId) ? old.filter((id) => id !== subjectId) : [...old, subjectId],
    );
  }

  const subjectOptions = activeCertificate?.subjects.map((subject) => ({
    label: subject.subjectName,
    value: subject.id,
  })) || [];

  return (
    <div className="prototype-page-shell course-system-page">
      <PageHeader
        title="课程体系管理"
        actions={
          <Button icon={<ReloadOutlined />} onClick={() => void loadData()} loading={loading}>
            刷新
          </Button>
        }
      />

      <div className="course-system-layout">
        <aside className="course-system-cert-panel">
          <div className="course-system-panel-title">证书列表</div>
          <Spin spinning={loading}>
            <div className="course-system-cert-list">
              {items.map((item) => (
                <button
                  key={item.id}
                  className={`course-system-cert-item ${activeCertificate?.id === item.id ? "active" : ""}`}
                  onClick={() => setActiveCertificateId(item.id)}
                >
                  <span className="course-system-cert-name">{item.certificateName}</span>
                  <span className="course-system-cert-meta">
                    {item.subjectCount}个科目 · {item.chapterCount}个章节 · {item.courseCount}门课程
                  </span>
                </button>
              ))}
              {!items.length && <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无证书" />}
            </div>
          </Spin>
        </aside>

        <section className="course-system-tree-panel">
          <div className="course-system-tree-header">
            <div className="course-system-tree-title">
              {activeCertificate?.certificateName || "未选择证书"} — 科目与章节管理
            </div>
            <PermissionControl permission="education:course-system:subject:create">
              <Button type="primary" icon={<PlusOutlined />} onClick={() => openSubjectModal()}>
                新增科目
              </Button>
            </PermissionControl>
          </div>

          <Spin spinning={loading}>
            <div className="course-system-tree-body">
              {activeCertificate?.subjects.map((subject) => {
                const expanded = expandedSubjectIds.includes(subject.id);
                return (
                  <div className="course-system-subject" key={subject.id}>
                    <div className="course-system-subject-row" onClick={() => toggleSubject(subject.id)}>
                      <i className={`bi ${expanded ? "bi-chevron-down" : "bi-chevron-right"}`} />
                      <i className="bi bi-book" />
                      <span className="course-system-subject-name">{subject.subjectName}</span>
                      <span className="course-system-subject-meta">
                        {subject.chapterCount}个章节 · {subject.courseCount}门课程
                      </span>
                      <div className="course-system-actions" onClick={(event) => event.stopPropagation()}>
                        <PermissionControl permission="education:course-system:chapter:create">
                          <Button size="small" icon={<PlusOutlined />} onClick={() => openChapterModal(subject)}>
                            章节
                          </Button>
                        </PermissionControl>
                        <PermissionControl permission="education:course-system:subject:update">
                          <Button size="small" icon={<EditOutlined />} onClick={() => openSubjectModal(subject)} />
                        </PermissionControl>
                      </div>
                    </div>
                    {expanded && (
                      <div className="course-system-chapter-list">
                        {subject.chapters.map((chapter) => (
                          <div className="course-system-chapter-row" key={chapter.id}>
                            <i className="bi bi-file-text" />
                            <span className="course-system-chapter-name">{chapter.chapterName}</span>
                            <span className="course-system-chapter-meta">关联课程：{chapter.courseCount}</span>
                            <PermissionControl permission="education:course-system:course-bind">
                              <Button size="small" onClick={() => void openCourseBindModal(chapter)}>
                                课程
                              </Button>
                            </PermissionControl>
                            <PermissionControl permission="education:course-system:chapter:update">
                              <Button size="small" icon={<EditOutlined />} onClick={() => openChapterModal(subject, chapter)} />
                            </PermissionControl>
                          </div>
                        ))}
                        {!subject.chapters.length && <div className="course-system-empty-line">暂无章节</div>}
                      </div>
                    )}
                  </div>
                );
              })}
              {activeCertificate && !activeCertificate.subjects.length && (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无科目，请先新增科目" />
              )}
            </div>
          </Spin>
        </section>
      </div>

      <Modal
        title={editingSubject ? "编辑科目" : "新增科目"}
        open={subjectOpen}
        onCancel={() => setSubjectOpen(false)}
        onOk={() => void submitSubject()}
        confirmLoading={saving}
        destroyOnClose
      >
        <Form form={subjectForm} layout="vertical" initialValues={{ sort: 0, status: "ACTIVE" }}>
          <Form.Item name="subjectName" label="科目名称" rules={[{ required: true, message: "请输入科目名称" }, { max: 128, message: "科目名称不能超过128个字" }]}>
            <Input placeholder="请输入科目名称" />
          </Form.Item>
          <Form.Item name="sort" label="排序" rules={[{ type: "number", min: 0, message: "排序不能小于0" }]}>
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select options={STATUS_OPTIONS} searchMode="off" />
          </Form.Item>
          <Form.Item name="remark" label="备注" rules={[{ max: 500, message: "备注不能超过500个字" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={editingChapter ? "编辑章节" : "新增章节"}
        open={chapterOpen}
        onCancel={() => setChapterOpen(false)}
        onOk={() => void submitChapter()}
        confirmLoading={saving}
        destroyOnClose
      >
        <Form form={chapterForm} layout="vertical" initialValues={{ sort: 0, status: "ACTIVE" }}>
          <Form.Item name="subjectId" label="所属科目" rules={[{ required: true, message: "请选择所属科目" }]}>
            <Select options={subjectOptions} placeholder="请选择所属科目" searchMode="local" />
          </Form.Item>
          <Form.Item name="chapterName" label="章节名称" rules={[{ required: true, message: "请输入章节名称" }, { max: 200, message: "章节名称不能超过200个字" }]}>
            <Input placeholder="请输入章节名称" />
          </Form.Item>
          <Form.Item name="sort" label="排序" rules={[{ type: "number", min: 0, message: "排序不能小于0" }]}>
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select options={STATUS_OPTIONS} searchMode="off" />
          </Form.Item>
          <Form.Item name="remark" label="备注" rules={[{ max: 500, message: "备注不能超过500个字" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={`关联课程${bindingChapter ? `：${bindingChapter.chapterName}` : ""}`}
        open={courseBindOpen}
        onCancel={() => setCourseBindOpen(false)}
        onOk={() => void submitCourseBindings()}
        confirmLoading={saving}
        width={720}
        destroyOnClose
      >
        <div className="course-system-bind-toolbar">
          <Input.Search
            allowClear
            value={courseKeyword}
            placeholder="搜索课程名称、课程编码、讲师"
            enterButton="搜索"
            loading={bindingLoading}
            onChange={(event) => setCourseKeyword(event.target.value)}
            onSearch={(value) => void searchCourses(value)}
          />
        </div>
        <Select
          mode="multiple"
          className="w-full"
          value={selectedCourseIds}
          loading={bindingLoading}
          placeholder="请选择要关联到该章节的课程"
          searchMode="local"
          options={courseOptions.map((course) => ({
            label: `${course.courseName}（${course.courseCode}）`,
            value: course.id,
          }))}
          onChange={(value) => setSelectedCourseIds(value as number[])}
        />
        <div className="course-system-bind-selected">
          {selectedCourseIds.length ? (
            selectedCourseIds.map((courseId) => {
              const course = courseOptions.find((item) => item.id === courseId);
              return <Tag key={courseId}>{course?.courseName || `课程ID：${courseId}`}</Tag>;
            })
          ) : (
            <span>暂未选择课程</span>
          )}
        </div>
      </Modal>
    </div>
  );
}

export default CourseSystemPage;
