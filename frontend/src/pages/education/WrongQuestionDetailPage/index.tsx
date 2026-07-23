import { useMemo, useState } from "react";
import { Button, Form, Select, Space, type TableColumnsType } from "antd";
import { ArrowLeft, Filter, UserRoundSearch } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import {
  MasteryTag,
  MetricCard,
  SourceStatTags,
} from "@/pages/education/mockExam/WrongQuestionShared";
import {
  getWrongQuestionById,
  getWrongQuestionStudentRecords,
  type WrongQuestionStudentRecord,
  wrongQuestionSourceMeta,
} from "@/pages/education/mockExam/wrongQuestionData";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";
import "./index.css";

type FilterValues = {
  source?: "ALL" | keyof typeof wrongQuestionSourceMeta;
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

/** Render the wrong-question detail page for one question. */
function WrongQuestionDetailPage() {
  const navigate = useNavigate();
  const { questionId } = useParams();
  const [form] = Form.useForm<FilterValues>();
  const [filters, setFilters] = useState<FilterValues>({ source: "ALL", mastery: "ALL" });

  const question = getWrongQuestionById(questionId);

  const studentRows = useMemo(() => {
    return getWrongQuestionStudentRecords(questionId).filter((item) => {
      if (filters.source && filters.source !== "ALL" && !item.sourceStats.some((stat) => stat.source === filters.source)) {
        return false;
      }
      if (filters.mastery && filters.mastery !== "ALL" && item.masteryStatus !== filters.mastery) {
        return false;
      }
      return true;
    });
  }, [filters.mastery, filters.source, questionId]);

  const stats = useMemo(() => {
    const affectedStudents = studentRows.length;
    const totalWrongCount = studentRows.reduce((sum, item) => sum + item.wrongCount, 0);
    const repeatedCount = studentRows.filter((item) => item.masteryStatus === "REPEATED").length;
    const masteredCount = studentRows.filter((item) => item.masteryStatus === "MASTERED").length;
    return { affectedStudents, totalWrongCount, repeatedCount, masteredCount };
  }, [studentRows]);

  const sourceCards = question.sourceStats.map((item) => ({
    ...item,
    percent: question.totalWrongCount === 0 ? 0 : Math.round((item.count / question.totalWrongCount) * 100),
  }));

  const columns: TableColumnsType<WrongQuestionStudentRecord> = [
    {
      title: "学生",
      dataIndex: "studentName",
      width: 240,
      render: (_, record) => (
        <StudentProfilePopover
          studentId={record.studentId}
          name={record.studentName}
          phone={record.phone}
          trigger={(open) => (
            <button type="button" className="wrong-detail-student-trigger" onClick={open}>
              <strong>{record.studentName}</strong>
              <span>
                {record.studentNo} · {record.phone}
              </span>
            </button>
          )}
        />
      ),
    },
    {
      title: "班级 / 方向",
      dataIndex: "className",
      width: 180,
      render: (_, record) => (
        <div className="wrong-detail-metric-cell">
          <strong>{record.className}</strong>
          <span>{record.direction}</span>
        </div>
      ),
    },
    {
      title: "错题次数",
      dataIndex: "wrongCount",
      width: 120,
      render: (value: number) => (
        <div className="wrong-detail-metric-cell">
          <strong className="text-red-600">{value} 次</strong>
          <span>已发生复错</span>
        </div>
      ),
    },
    {
      title: "来源记录",
      dataIndex: "sourceStats",
      width: 240,
      render: (_, record) => <SourceStatTags stats={record.sourceStats} />,
    },
    {
      title: "最近来源",
      dataIndex: "latestSource",
      width: 140,
      render: (value: keyof typeof wrongQuestionSourceMeta) => (
        <span className={`wrong-detail-source-badge ${wrongQuestionSourceMeta[value].className}`}>
          {wrongQuestionSourceMeta[value].label}
        </span>
      ),
    },
    {
      title: "掌握情况",
      dataIndex: "masteryStatus",
      width: 120,
      render: (_, record) => <MasteryTag status={record.masteryStatus} />,
    },
    {
      title: "最近答错",
      dataIndex: "latestWrongAt",
      width: 180,
      render: (value: string) => formatDateTime(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 150,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="education:mock-exam-wrong-question:view">
            <Button
              size="small"
              color="default"
              variant="filled"
              icon={<UserRoundSearch size={14} />}
              onClick={() =>
                navigate(`/education/mock-exams/wrong-questions/${questionId}/students/${record.studentId}`)
              }
            >
              查看学员详情
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  const handleReset = () => {
    const nextFilters: FilterValues = { source: "ALL", mastery: "ALL" };
    form.setFieldsValue(nextFilters);
    setFilters(nextFilters);
  };

  return (
    <div className="prototype-page-shell wrong-detail-page">
      <PageHeader
        title={
          <div className="wrong-detail-header">
            <Button icon={<ArrowLeft size={16} />} onClick={() => navigate("/education/mock-exams/wrong-questions")}>
              返回汇总
            </Button>
            <div>
              <div className="wrong-detail-breadcrumb">全体学生错题汇总 / 错题汇总详情</div>
              <h1>{question.title}</h1>
              <p>
                {question.questionId} · {question.questionTypeLabel} · {question.knowledgePoint}
              </p>
            </div>
          </div>
        }
        actions={
          <Space>
            <Button icon={<Filter size={16} />} onClick={handleReset}>
              只看强化学员
            </Button>
          </Space>
        }
      />

      <section className="wrong-detail-hero">
        <div>
          <span className="wrong-detail-code">{question.questionId}</span>
          <h2>{question.title}</h2>
          <div className="wrong-detail-tags">
            <span>{question.questionTypeLabel}</span>
            <span>{question.direction}</span>
            <span>{question.module}</span>
          </div>
        </div>
        <div className="wrong-detail-answer-box">
          <div>
            <span>知识点</span>
            <strong>{question.knowledgePoint}</strong>
          </div>
          <div>
            <span>正确答案</span>
            <strong>{question.correctAnswer}</strong>
          </div>
          <div>
            <span>最近错误答案</span>
            <strong>{question.latestWrongAnswer}</strong>
          </div>
        </div>
      </section>

      <div className="wrong-detail-stats">
        <MetricCard value={stats.affectedStudents} label="受影响学员" description="当前筛选范围" />
        <MetricCard value={question.totalWrongCount} label="累计错次" description={`平均 ${question.avgWrongCount} 次`} />
        <MetricCard value={stats.repeatedCount} label="复错学员" description="存在重复答错" tone="danger" />
        <MetricCard value={stats.masteredCount} label="已掌握学员" description="已完成巩固" tone="success" />
        <MetricCard
          value={formatDateTime(question.latestWrongAt).slice(5)}
          label="最近答错"
          description={question.latestWrongStudentName}
        />
      </div>

      <div className="wrong-detail-warning">
        <div>
          <strong>异常与强化提醒</strong>
          <p>
            {stats.repeatedCount} 名学员仍需强化，其中 {question.repeatedStudentCount} 名已累计答错 3 次及以上，建议结合来源记录安排针对性练习。
          </p>
        </div>
        <Button>只看待强化学员</Button>
      </div>

      <section className="wrong-detail-panel">
        <div className="wrong-detail-panel-head">
          <div>
            <h3>错题来源分布</h3>
            <p>累计错次口径</p>
          </div>
        </div>
        <div className="wrong-detail-source-grid">
          {sourceCards.map((item) => (
            <div key={item.source} className="wrong-detail-source-card">
              <div className="wrong-detail-source-head">
                <strong>{wrongQuestionSourceMeta[item.source].label}</strong>
                <span>{item.count} 次</span>
              </div>
              <div className="wrong-detail-source-bar">
                <span style={{ width: `${Math.max(item.percent, 8)}%` }} />
              </div>
              <small>占累计错次 {item.percent}%</small>
            </div>
          ))}
        </div>
      </section>

      <section className="wrong-detail-panel">
        <div className="wrong-detail-panel-head">
          <div>
            <h3>受影响学员清单</h3>
            <p>共 {studentRows.length} 人，按错题次数从高到低展示</p>
          </div>
          <Form form={form} layout="inline" initialValues={filters} onValuesChange={(_, values) => setFilters(values)}>
            <Form.Item name="source">
              <Select style={{ width: 140 }} options={sourceOptions} />
            </Form.Item>
            <Form.Item name="mastery">
              <Select style={{ width: 140 }} options={masteryOptions} />
            </Form.Item>
          </Form>
        </div>

        <DataTable<WrongQuestionStudentRecord>
          rowKey="studentId"
          columns={columns}
          dataSource={studentRows}
          pagination={false}
          scroll={{ x: 1200 }}
        />
      </section>
    </div>
  );
}

export default WrongQuestionDetailPage;
