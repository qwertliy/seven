import { useMemo, useState } from "react";
import { Button, Empty, Form, Select, Tabs, Tag, type TableColumnsType } from "antd";
import { ArrowLeft, Filter, Phone } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import {
  MetricCard,
  SourceStatTags,
} from "@/pages/education/mockExam/WrongQuestionShared";
import {
  getWrongQuestionById,
  getWrongQuestionStudentRecords,
  type WrongQuestionSource,
  type WrongQuestionSummary,
  type WrongQuestionStudentProfile,
  wrongQuestionSourceMeta,
  wrongQuestionStudentProfiles,
  wrongQuestionSummaries,
} from "@/pages/education/mockExam/wrongQuestionData";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";
import "./index.css";

type FilterValues = {
  source?: "ALL" | WrongQuestionSource;
  mastery?: "ALL" | "REPEATED" | "MASTERED";
};

const sourceOptions = [
  { label: "全部来源", value: "ALL" },
  ...Object.entries(wrongQuestionSourceMeta).map(([value, meta]) => ({ label: meta.label, value })),
];

const masteryOptions = [
  { label: "全部状态", value: "ALL" },
  { label: "反复答错", value: "REPEATED" },
  { label: "已掌握", value: "MASTERED" },
];

function calcSourceCards(rows: WrongQuestionSummary[]) {
  const totals: Record<WrongQuestionSource, number> = {
    PRACTICE: 0,
    PRACTICE_EXAM: 0,
    TRUE_EXAM: 0,
    MOCK_EXAM: 0,
  };

  rows.forEach((row) => {
    row.sourceStats.forEach((item) => {
      totals[item.source] += item.count;
    });
  });

  const totalWrong = rows.reduce((sum, row) => sum + row.totalWrongCount, 0);
  return (Object.keys(totals) as WrongQuestionSource[]).map((source) => ({
    source,
    count: totals[source],
    percent: totalWrong === 0 ? 0 : Math.round((totals[source] / totalWrong) * 100),
  }));
}

function buildFallbackProfile(
  record: ReturnType<typeof getWrongQuestionStudentRecords>[number],
  relatedQuestions: WrongQuestionSummary[],
  sourceCards: Array<{ source: WrongQuestionSource; count: number; percent: number }>,
): WrongQuestionStudentProfile {
  const totalWrong = relatedQuestions.reduce((sum, row) => sum + row.totalWrongCount, 0) || record.wrongCount;
  const practiceRecordCount = sourceCards.reduce((sum, item) => sum + item.count, 0);

  return {
    studentId: record.studentId,
    studentName: record.studentName,
    studentNo: record.studentNo,
    phone: record.phone,
    statusLabel: record.masteryStatus === "MASTERED" ? "已掌握" : "在学",
    direction: record.direction,
    className: record.className,
    campusName: "江北校区",
    teacherName: "王老师",
    latestStudyAt: record.latestWrongAt,
    stats: {
      answeredCount: Math.max(20, totalWrong * 3),
      comprehensiveAccuracy: Math.max(45, 100 - totalWrong * 2),
      practiceRecordCount,
      examAverageScore: Math.max(50, 100 - totalWrong),
      totalWrongCount: totalWrong,
      weakPointCount: Math.max(1, relatedQuestions.filter((item) => item.repeatedStudentCount > 0).length),
    },
    sourceSummary: sourceCards.map((item) => ({
      source: item.source,
      recordCount: item.count,
      wrongCount: item.count,
    })),
  };
}

/** Render the wrong-question module student detail page. */
function WrongQuestionStudentDetailPage() {
  const navigate = useNavigate();
  const { questionId, studentId } = useParams();
  const [form] = Form.useForm<FilterValues>();
  const [filters, setFilters] = useState<FilterValues>({ source: "ALL", mastery: "ALL" });

  const question = getWrongQuestionById(questionId);
  const studentRecord = useMemo(() => {
    const rows = getWrongQuestionStudentRecords(questionId);
    return rows.find((row) => String(row.studentId) === String(studentId)) ?? rows[0];
  }, [questionId, studentId]);

  const relatedQuestions = useMemo(
    () => wrongQuestionSummaries.filter((row) => row.affectedStudentNames.includes(studentRecord.studentName)),
    [studentRecord.studentName],
  );

  const sourceCards = useMemo(() => calcSourceCards(relatedQuestions), [relatedQuestions]);
  const profile = useMemo(
    () => wrongQuestionStudentProfiles[studentRecord.studentId] ?? buildFallbackProfile(studentRecord, relatedQuestions, sourceCards),
    [relatedQuestions, sourceCards, studentRecord],
  );

  const filteredQuestions = useMemo(() => {
    return relatedQuestions
      .filter((row) => {
        if (filters.source && filters.source !== "ALL" && !row.sourceStats.some((item) => item.source === filters.source)) return false;
        if (filters.mastery && filters.mastery !== "ALL") {
          if (filters.mastery === "REPEATED" && row.repeatedStudentCount === 0) return false;
          if (filters.mastery === "MASTERED" && row.masteredCount === 0) return false;
        }
        return true;
      })
      .sort((a, b) => new Date(b.latestWrongAt).getTime() - new Date(a.latestWrongAt).getTime());
  }, [filters.mastery, filters.source, relatedQuestions]);

  const columns: TableColumnsType<WrongQuestionSummary> = [
    {
      title: "题目 / 题型 / 知识点",
      dataIndex: "title",
      width: 360,
      render: (_, record) => (
        <div className="wrong-student-question">
          <div className="wrong-student-question-code">{record.questionId}</div>
          <div className="wrong-student-question-title">{record.title}</div>
          <div className="wrong-student-question-subtitle">
            {record.questionTypeLabel} · {record.knowledgePoint}
          </div>
        </div>
      ),
    },
    {
      title: "错题学生数",
      dataIndex: "affectedStudentCount",
      width: 110,
      render: (value: number, record) => (
        <div className="wrong-student-metric-cell">
          <strong>{value} 人</strong>
          <span>{record.affectedStudentNames.join("、")}</span>
        </div>
      ),
    },
    {
      title: "累计错次",
      dataIndex: "totalWrongCount",
      width: 110,
      render: (value: number, record) => (
        <div className="wrong-student-metric-cell">
          <strong className="text-red-600">{value} 次</strong>
          <span>人均 {record.avgWrongCount} 次</span>
        </div>
      ),
    },
    {
      title: "来源分布",
      dataIndex: "sourceStats",
      width: 250,
      render: (_, record) => <SourceStatTags stats={record.sourceStats} />,
    },
    {
      title: "最近答错",
      dataIndex: "latestWrongAt",
      width: 170,
      render: (value: string) => formatDateTime(value),
    },
    {
      title: "影响班级 / 方向",
      dataIndex: "classNames",
      width: 190,
      render: (_, record) => (
        <div className="wrong-student-metric-cell">
          <strong>{record.classNames.join("、")}</strong>
          <span>{record.direction}</span>
        </div>
      ),
    },
    {
      title: "掌握 / 复错情况",
      key: "status",
      width: 170,
      render: (_, record) => (
        <div className="wrong-student-status-cell">
          {record.repeatedStudentCount > 0 ? <Tag color="red">多人复错</Tag> : null}
          <span>
            复错 {record.repeatedStudentCount} 人 · 已掌握 {record.masteredCount} 人
          </span>
        </div>
      ),
    },
    {
      title: "操作",
      key: "actions",
      width: 120,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <Button
            size="small"
            color="default"
            variant="filled"
            onClick={() => navigate(`/education/mock-exams/wrong-questions/${record.questionId}`)}
          >
            错题详情
          </Button>
        </div>
      ),
    },
  ];

  const resetFilters = () => {
    const next: FilterValues = { source: "ALL", mastery: "ALL" };
    form.setFieldsValue(next);
    setFilters(next);
  };

  return (
    <div className="prototype-page-shell wrong-student-detail-page">
      <PageHeader
        title={
          <div className="wrong-student-topbar-title">
            <Button
              icon={<ArrowLeft size={16} />}
              onClick={() => navigate(`/education/mock-exams/wrong-questions/${question.questionId}`)}
            >
              返回错题汇总
            </Button>
            <span>学员详情</span>
          </div>
        }
        actions={
          <Button
            icon={<Phone size={16} />}
            onClick={() => navigate(`/education/mock-exams/wrong-questions/${question.questionId}`)}
          >
            联系学员
          </Button>
        }
      />

      <section className="wrong-student-hero">
        <div className="wrong-student-hero-main">
          <div className="wrong-student-avatar">{profile.studentName.slice(0, 1)}</div>
          <div className="wrong-student-identity">
            <div className="wrong-student-name-row">
              <StudentProfilePopover
                studentId={profile.studentId}
                name={profile.studentName}
                phone={profile.phone}
                trigger={(open) => (
                  <button type="button" className="wrong-student-name-trigger" onClick={open}>
                    {profile.studentName}
                  </button>
                )}
              />
              <Tag color={studentRecord.masteryStatus === "MASTERED" ? "green" : "blue"}>{profile.statusLabel}</Tag>
            </div>
            <div className="wrong-student-subtitle">
              {profile.studentNo} · {profile.phone}
            </div>
            <div className="wrong-student-question-meta">
              <span>{question.questionId}</span>
              <span>{question.questionTypeLabel}</span>
              <span>{question.knowledgePoint}</span>
              <span>{question.module}</span>
            </div>
          </div>
        </div>
        <div className="wrong-student-hero-side">
          <div>
            <span>最近答错</span>
            <strong>{formatDateTime(studentRecord.latestWrongAt)}</strong>
          </div>
          <div>
            <span>当前错题</span>
            <strong>{studentRecord.wrongCount} 次</strong>
          </div>
          <div>
            <span>来源记录</span>
            <strong>{studentRecord.sourceStats.reduce((sum, item) => sum + item.count, 0)} 条</strong>
          </div>
        </div>
      </section>

      <Tabs
        defaultActiveKey="practice"
        items={[
          {
            key: "basic",
            label: "基本信息",
            children: (
              <section className="wrong-student-panel">
                <div className="wrong-student-panel-card">
                  <div className="wrong-student-panel-head">
                    <div>
                      <h3>基本信息</h3>
                      <p>展示当前错题学员的基础档案和最近学习状态。</p>
                    </div>
                  </div>
                  <div className="wrong-student-basic-layout">
                    <div className="wrong-student-basic-card">
                      <div className="wrong-student-basic-card-title">学员档案</div>
                      <div className="wrong-student-basic-grid">
                        <div>
                          <span>学员姓名</span>
                          <strong>{profile.studentName}</strong>
                        </div>
                        <div>
                          <span>学员编号</span>
                          <strong>{profile.studentNo}</strong>
                        </div>
                        <div>
                          <span>联系电话</span>
                          <strong>{profile.phone}</strong>
                        </div>
                        <div>
                          <span>学员状态</span>
                          <strong>{profile.statusLabel}</strong>
                        </div>
                        <div>
                          <span>方向</span>
                          <strong>{profile.direction}</strong>
                        </div>
                        <div>
                          <span>班级</span>
                          <strong>{profile.className}</strong>
                        </div>
                        <div>
                          <span>校区</span>
                          <strong>{profile.campusName}</strong>
                        </div>
                        <div>
                          <span>负责老师</span>
                          <strong>{profile.teacherName}</strong>
                        </div>
                        <div>
                          <span>最近学习</span>
                          <strong>{formatDateTime(profile.latestStudyAt)}</strong>
                        </div>
                      </div>
                    </div>
                    <div className="wrong-student-basic-card">
                      <div className="wrong-student-basic-card-title">学习统计</div>
                      <div className="grid grid-cols-2 gap-3">
                        <div className="wrong-student-stat-box">
                          <span>累计作答次数</span>
                          <strong>{profile.stats.answeredCount}</strong>
                        </div>
                        <div className="wrong-student-stat-box">
                          <span>综合正确率</span>
                          <strong>{profile.stats.comprehensiveAccuracy}%</strong>
                        </div>
                        <div className="wrong-student-stat-box">
                          <span>练习记录</span>
                          <strong>{profile.stats.practiceRecordCount}</strong>
                        </div>
                        <div className="wrong-student-stat-box">
                          <span>考试平均分</span>
                          <strong>{profile.stats.examAverageScore}</strong>
                        </div>
                        <div className="wrong-student-stat-box">
                          <span>累计错题</span>
                          <strong>{profile.stats.totalWrongCount}</strong>
                        </div>
                        <div className="wrong-student-stat-box">
                          <span>待补知识点</span>
                          <strong>{profile.stats.weakPointCount}</strong>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </section>
            ),
          },
          {
            key: "practice",
            label: "练习与考试",
            children: (
              <section className="wrong-student-panel">
                <div className="wrong-student-metric-grid">
                  <MetricCard value={profile.stats.answeredCount} label="累计作答次数" description="当前学员全部练考合计" />
                  <MetricCard value={`${profile.stats.comprehensiveAccuracy}%`} label="综合正确率" description="按已完成题目统计" />
                  <MetricCard value={profile.stats.practiceRecordCount} label="练习记录" description="来源记录数量" />
                  <MetricCard value={profile.stats.examAverageScore} label="考试平均分" description="最近考试平均得分" />
                  <MetricCard value={profile.stats.totalWrongCount} label="累计错题" description="当前学员相关错题统计" tone="danger" />
                  <MetricCard value={profile.stats.weakPointCount} label="待补知识点" description="需要重点补练的考点" tone="success" />
                </div>

                <div className="wrong-student-panel-card">
                  <div className="wrong-student-panel-head">
                    <div>
                      <h3>来源分布</h3>
                      <p>按练习来源统计当前学员的错题归因。</p>
                    </div>
                  </div>
                  <div className="wrong-student-source-grid">
                    {sourceCards.map((item) => (
                      <div key={item.source} className="wrong-student-source-card">
                        <div className="wrong-student-source-head">
                          <strong>{wrongQuestionSourceMeta[item.source].label}</strong>
                          <span>{item.count} 次</span>
                        </div>
                        <div className="wrong-student-source-bar">
                          <span style={{ width: `${Math.max(item.percent, 8)}%` }} />
                        </div>
                        <small>占累计错次 {item.percent}%</small>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="wrong-student-panel-card">
                  <div className="wrong-student-panel-head">
                    <div>
                      <h3>做题清单</h3>
                      <p>共 {filteredQuestions.length} 道错题，按最近答错倒序展示。</p>
                    </div>
                    <Form form={form} layout="inline" initialValues={filters} onValuesChange={(_, values) => setFilters(values)}>
                      <Form.Item name="source">
                        <Select style={{ width: 140 }} options={sourceOptions} />
                      </Form.Item>
                      <Form.Item name="mastery">
                        <Select style={{ width: 140 }} options={masteryOptions} />
                      </Form.Item>
                      <Button icon={<Filter size={16} />} onClick={resetFilters}>
                        重置
                      </Button>
                    </Form>
                  </div>

                  <DataTable<WrongQuestionSummary>
                    rowKey="questionId"
                    columns={columns}
                    dataSource={filteredQuestions}
                    pagination={false}
                    scroll={{ x: 1400 }}
                  />
                </div>
              </section>
            ),
          },
          {
            key: "service",
            label: "课程与服务",
            children: (
              <section className="wrong-student-panel">
                <div className="wrong-student-empty-card">
                  <Empty description="当前版本仅展示错题相关练考档案" />
                </div>
              </section>
            ),
          },
          {
            key: "order",
            label: "订单与证书",
            children: (
              <section className="wrong-student-panel">
                <div className="wrong-student-empty-card">
                  <Empty description="当前页面不展示订单与证书数据" />
                </div>
              </section>
            ),
          },
        ]}
      />
    </div>
  );
}

export default WrongQuestionStudentDetailPage;
