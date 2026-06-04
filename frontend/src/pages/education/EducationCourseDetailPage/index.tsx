import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Button, Card, Empty, Skeleton, Space, Tag, message } from "antd";
import {
  ArrowLeftOutlined,
  EditOutlined,
  EyeOutlined,
  PlayCircleOutlined,
} from "@ant-design/icons";
import {
  fetchEducationCourseDetail,
  type EducationCourseDetail,
  type EducationCourseStatus,
  type EducationCourseType,
} from "@/api/educationCourses";
import PermissionControl from "@/components/auth/PermissionControl";
import StatusTag from "@/components/StatusTag";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";
import "./index.css";

const courseTypeLabels: Record<EducationCourseType, string> = {
  RECORDED: "录播课",
  LIVE: "直播课",
  OFFLINE: "线下课",
};

const statusLabels: Record<EducationCourseStatus, string> = {
  DRAFT: "草稿",
  ON_SHELF: "已上架",
  OFF_SHELF: "已下架",
};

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

function EducationCourseDetailPage() {
  const params = useParams();
  const navigate = useNavigate();
  const courseId = Number(params.id);
  const [course, setCourse] = useState<EducationCourseDetail | null>(null);
  const [loading, setLoading] = useState(false);

  const chapterCount = useMemo(
    () => course?.subjects.reduce((sum, subject) => sum + subject.chapters.length, 0) ?? 0,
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

  useEffect(() => {
    loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [courseId]);

  if (loading && !course) {
    return (
      <div className="education-course-detail-page">
        <Skeleton active paragraph={{ rows: 12 }} />
      </div>
    );
  }

  if (!course) {
    return (
      <div className="education-course-detail-page">
        <Empty description="课程不存在或暂无权限访问" />
      </div>
    );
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
            <Button type="primary" icon={<EditOutlined />} onClick={() => navigate(`/education/courses?editId=${course.id}`)}>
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
                <div className="education-course-field">
                  <span>课程名称</span>
                  <strong>{course.courseName}</strong>
                </div>
                <div className="education-course-field">
                  <span>课程分类</span>
                  <strong>{course.categoryName}</strong>
                </div>
                <div className="education-course-field">
                  <span>课程类型</span>
                  <strong>{courseTypeLabels[course.courseType] ?? course.courseType}</strong>
                </div>
                <div className="education-course-field">
                  <span>课程状态</span>
                  <strong>{courseStatusTag(course.status)}</strong>
                </div>
                <div className="education-course-field">
                  <span>课程价格</span>
                  <strong className="education-course-price">
                    ¥{Number(course.price ?? 0).toLocaleString()}
                  </strong>
                </div>
                <div className="education-course-field">
                  <span>原价</span>
                  <strong>-</strong>
                </div>
              </div>
            </div>
            <div className="education-course-description">
              <span>课程简介</span>
              <p>{course.remark || "暂无课程简介"}</p>
            </div>
          </Card>

          <Card title="课程章节" className="education-course-detail-card">
            {course.subjects.length ? (
              <div className="education-course-chapters">
                {course.subjects.map((subject, subjectIndex) => (
                  <div className="education-course-subject" key={subject.id}>
                    <div className="education-course-subject-head">
                      <div>
                        <strong>
                          第{subjectIndex + 1}章 {subject.subjectName}
                        </strong>
                        <span>
                          {subject.chapters.length}节课 | 关联题库：{subject.bankName}
                        </span>
                      </div>
                      {subject.certificateName ? <Tag color="blue">{subject.certificateName}</Tag> : null}
                    </div>
                    <div className="education-course-chapter-list">
                      {subject.chapters.map((chapter, chapterIndex) => (
                        <div className="education-course-chapter" key={chapter.id}>
                          <span className="education-course-chapter-play">
                            <PlayCircleOutlined />
                          </span>
                          <div>
                            <strong>
                              {subjectIndex + 1}.{chapterIndex + 1} {chapter.chapterName}
                            </strong>
                            <span>
                              {chapter.isTry ? "试听章节" : "正式章节"}
                              {chapter.isSprint ? " | 冲刺章节" : ""}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <Empty description="暂未绑定课程章节" />
            )}
          </Card>
        </div>

        <div className="education-course-detail-side">
          <Card title="课程统计" className="education-course-detail-card">
            <div className="education-course-metrics">
              <div>
                <strong>{metricText(course.stats.studentCount)}</strong>
                <span>学员数</span>
              </div>
              <div>
                <strong>{metricText(course.stats.completionRate, "%")}</strong>
                <span>完课率</span>
              </div>
              <div>
                <strong>{metricText(course.stats.lessonCount)}</strong>
                <span>课时数</span>
              </div>
              <div>
                <strong>{metricText(course.stats.rating)}</strong>
                <span>评分</span>
              </div>
            </div>
          </Card>

          <Card title="课程设置" className="education-course-detail-card">
            <div className="education-course-setting-list">
              <span>主讲讲师</span>
              <strong>{displayText(course.teacherName)}</strong>
              <span>有效期</span>
              <strong>-</strong>
              <span>学习模式</span>
              <strong>{courseTypeLabels[course.courseType] ?? course.courseType}</strong>
              <span>配套题库</span>
              <strong>{chapterCount ? "已关联" : "未关联"}</strong>
              <span>课程编码</span>
              <strong>{course.courseCode}</strong>
              <span>创建时间</span>
              <strong>{formatDateTime(course.createdAt)}</strong>
              <span>更新时间</span>
              <strong>{formatDateTime(course.updatedAt)}</strong>
            </div>
          </Card>

          <Card title="关联证书" className="education-course-detail-card">
            {course.certificates.length ? (
              <div className="education-course-certificates">
                {course.certificates.map((certificate) => (
                  <Tag color="blue" key={certificate.id}>
                    {certificate.certificateShortName || certificate.certificateName}
                  </Tag>
                ))}
              </div>
            ) : (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂未关联证书" />
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}

export default EducationCourseDetailPage;
