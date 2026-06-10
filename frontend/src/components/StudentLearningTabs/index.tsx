import { Empty, Progress, Statistic, Tabs, Tag } from "antd";
import DataTable from "@/components/DataTable";
import StatusTag from "@/components/StatusTag";
import type { StudentLearningCertificate, StudentLearningCourse, StudentLearningRecord } from "@/api/students";
import { formatDateTime } from "@/utils/date";

function durationText(seconds?: number) {
  const total = Math.max(0, Math.floor(seconds ?? 0));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secondsPart = total % 60;
  if (hours > 0 && secondsPart > 0) return `${hours}小时${minutes}分${secondsPart}秒`;
  if (hours > 0) return `${hours}小时${minutes}分钟`;
  if (minutes > 0 && secondsPart > 0) return `${minutes}分${secondsPart}秒`;
  if (minutes === 0) return `${secondsPart}秒`;
  return `${minutes}分钟`;
}

function learningLessonCount(stats: StudentLearningCertificate["learningStats"]) {
  return stats.studiedLessons ?? stats.lessonHours ?? 0;
}

function LearningEmpty() {
  return (
    <div className="rounded-[8px] bg-slate-50 py-8">
      <Empty description="暂无学习数据" />
    </div>
  );
}

function LearningCourseList({ courses }: { courses: StudentLearningCourse[] }) {
  if (!courses.length) return <LearningEmpty />;
  return (
    <div className="space-y-3">
      {courses.map((course) => (
        <div key={course.courseId} className="rounded-[8px] border border-slate-100 bg-white p-3">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="truncate font-medium text-slate-800">{course.courseName}</div>
              <div className="mt-1 text-xs text-slate-500">
                已学 {course.studiedLessons}/{course.totalLessons || course.studiedLessons} 课时 · 已完成 {course.completedLessons} 课时
              </div>
            </div>
            <span className="shrink-0 text-sm font-semibold text-[#4a90e2]">{course.progressPercent}%</span>
          </div>
          <Progress className="mt-2" percent={Math.min(100, course.progressPercent)} size="small" />
          <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
            <span>学习时长：{durationText(course.studyTimeSeconds)}</span>
            <span>复看次数：{course.reviewCount ?? 0}</span>
            <span>最近学习：{formatDateTime(course.lastStudiedAt)}</span>
          </div>
        </div>
      ))}
    </div>
  );
}

function LearningStatsGrid({ stats }: { stats: StudentLearningCertificate["learningStats"] }) {
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
      <div className="rounded-[8px] bg-slate-50 p-3 text-center">
        <Statistic title="学习天数" value={stats.learningDays ?? 0} />
      </div>
      <div className="rounded-[8px] bg-slate-50 p-3 text-center">
        <Statistic title="学习课时" value={learningLessonCount(stats)} />
      </div>
      <div className="rounded-[8px] bg-slate-50 p-3 text-center">
        <Statistic title="完成课时" value={stats.completedLessons ?? 0} />
      </div>
      <div className="rounded-[8px] bg-slate-50 p-3 text-center">
        <Statistic title="学习时长" value={stats.learningDurationHours ?? 0} suffix="h" />
      </div>
    </div>
  );
}

function LearningRecordTable({ records, loading, compact }: { records: StudentLearningRecord[]; loading: boolean; compact?: boolean }) {
  return (
    <DataTable<StudentLearningRecord>
      rowKey="id"
      loading={loading}
      size={compact ? "small" : undefined}
      columns={[
        {
          title: "课程/章节",
          dataIndex: "courseName",
          width: 240,
          render: (value, record) => (
            <div>
              <div className="font-medium text-slate-800">{value}</div>
              <div className="text-xs text-slate-400">{record.chapterName}</div>
            </div>
          ),
        },
        {
          title: "课时",
          dataIndex: "lessonTitle",
          width: 260,
          render: (value) => <span className="text-slate-700">{value}</span>,
        },
        {
          title: "完成状态",
          dataIndex: "isCompleteWatch",
          width: 110,
          render: (value) =>
            value ? <StatusTag variant="success" label="已完整观看" /> : <StatusTag variant="warning" label="未完整观看" />,
        },
        {
          title: "最新观看",
          dataIndex: "progressSeconds",
          width: 110,
          render: (value) => durationText(value),
        },
        {
          title: "累计学习",
          dataIndex: "studyTimeSeconds",
          width: 110,
          render: (value) => durationText(value),
        },
        {
          title: "观看次数",
          dataIndex: "studyNum",
          width: 110,
          render: (value) => value ?? 0,
        },
        {
          title: "最近学习",
          dataIndex: "lastStudiedAt",
          width: 170,
          render: (value) => formatDateTime(value),
        },
      ]}
      dataSource={records}
      pagination={records.length > 10 ? { pageSize: 10 } : false}
      scroll={{ x: 1130 }}
    />
  );
}

function LearningCertificatePanel({
  item,
  loading,
  compact,
}: {
  item: StudentLearningCertificate;
  loading: boolean;
  compact?: boolean;
}) {
  return (
    <div className="space-y-4">
      <LearningStatsGrid stats={item.learningStats} />
      <div className="rounded-[8px] bg-slate-50 p-3">
        <div className="mb-2 flex items-center justify-between gap-3">
          <span className="text-xs text-slate-500">证书学习进度</span>
          <span className="text-sm font-semibold text-[#4a90e2]">{item.learningStats.progressPercent ?? 0}%</span>
        </div>
        <Progress percent={Math.min(100, item.learningStats.progressPercent ?? 0)} size="small" />
      </div>
      <div>
        <div className="mb-2 text-sm font-medium text-slate-800">课程进度</div>
        <LearningCourseList courses={item.learningCourses} />
      </div>
      <div>
        <div className="mb-2 text-sm font-medium text-slate-800">课时学习明细</div>
        <LearningRecordTable records={item.learningRecords} loading={loading} compact={compact} />
      </div>
    </div>
  );
}

/**
 * Render certificate tabs for a student's learning situation.
 */
export default function StudentLearningTabs({
  certificates,
  loading,
  compact = false,
}: {
  certificates: StudentLearningCertificate[];
  loading: boolean;
  compact?: boolean;
}) {
  if (!certificates.length) return <LearningEmpty />;
  return (
    <Tabs
      items={certificates.map((item, index) => ({
        key: String(item.certificateId ?? `certificate-${index}`),
        label: (
          <span>
            {item.certificateName || "未绑定证书"}
            <Tag className="ml-2" color="blue">{item.learningCourses.length}门课程</Tag>
          </span>
        ),
        children: <LearningCertificatePanel item={item} loading={loading} compact={compact} />,
      }))}
    />
  );
}
