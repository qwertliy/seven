import { useMemo, useState } from "react";
import { Button, Card, Form, Input, Select, Space, Tag, message, type TableColumnsType } from "antd";
import { ClipboardCheck, Download, RotateCcw, Search, Sparkles } from "lucide-react";
import { useNavigate } from "react-router-dom";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import {
  initialMockExamRecords,
  mockExamOptions,
  passStatusText,
  reviewStatusText,
  type MockExamPassStatus,
  type MockExamReviewStatus,
  type MockExamScoreRecord,
} from "../mockExam/mockExamData";
import "./index.css";

type FilterValues = {
  keyword?: string;
  examName?: string;
  reviewStatus?: MockExamReviewStatus | "ALL";
  passStatus?: MockExamPassStatus | "ALL";
};

const defaultPageSize = 10;

function normalize(value?: string) {
  return value?.trim().toLowerCase() ?? "";
}

function scoreColor(record: MockExamScoreRecord) {
  const ratio = record.totalScore / record.maxScore;
  if (ratio >= 0.75) return "#16a34a";
  if (ratio >= 0.6) return "#f59e0b";
  return "#ef4444";
}

function confidenceColor(value: number) {
  if (value < 60) return "#ef4444";
  if (value < 85) return "#f59e0b";
  return "#16a34a";
}

function reviewTag(value: MockExamReviewStatus) {
  if (value === "AI_AUTO") return <Tag color="blue">{reviewStatusText[value]}</Tag>;
  if (value === "PENDING") return <Tag color="gold">{reviewStatusText[value]}</Tag>;
  return <Tag color="green">{reviewStatusText[value]}</Tag>;
}

function passTag(value: MockExamPassStatus) {
  if (value === "PASS") return <Tag color="green">{passStatusText[value]}</Tag>;
  if (value === "FAIL") return <Tag color="red">{passStatusText[value]}</Tag>;
  return <Tag>{passStatusText[value]}</Tag>;
}

function renderConfidence(record: MockExamScoreRecord) {
  if (record.aiConfidence === undefined) {
    return <span className="text-xs text-slate-400">- 客观题</span>;
  }
  const color = confidenceColor(record.aiConfidence);
  return (
    <span className="mock-exam-confidence">
      <span className="mock-exam-confidence-track">
        <span className="mock-exam-confidence-fill" style={{ width: `${record.aiConfidence}%`, background: color }} />
      </span>
      <span style={{ color }}>{record.aiConfidence}%</span>
    </span>
  );
}

/** 展示模拟考试成绩总览、筛选列表和复核入口。 */
function MockExamScorePage() {
  const navigate = useNavigate();
  const [messageApi, contextHolder] = message.useMessage();
  const [form] = Form.useForm<FilterValues>();
  const [filters, setFilters] = useState<FilterValues>({});
  const [records] = useState<MockExamScoreRecord[]>(initialMockExamRecords);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(defaultPageSize);

  const stats = useMemo(() => {
    const reviewed = records.filter((item) => item.reviewStatus === "REVIEWED").length;
    const pending = records.filter((item) => item.reviewStatus === "PENDING").length;
    const lowConfidence = records.filter((item) => (item.aiConfidence ?? 100) < 60 && item.reviewStatus === "PENDING").length;
    return { reviewed, pending, lowConfidence };
  }, [records]);

  const filteredRecords = useMemo(() => {
    const keyword = normalize(filters.keyword);
    return records.filter((item) => {
      const matchedKeyword = !keyword || [item.studentName, item.studentPhone, item.examName, item.id].some((value) => normalize(value).includes(keyword));
      const matchedExam = !filters.examName || filters.examName === "ALL" || item.examName === filters.examName;
      const matchedReview = !filters.reviewStatus || filters.reviewStatus === "ALL" || item.reviewStatus === filters.reviewStatus;
      const matchedPass = !filters.passStatus || filters.passStatus === "ALL" || item.passStatus === filters.passStatus;
      return matchedKeyword && matchedExam && matchedReview && matchedPass;
    });
  }, [filters, records]);

  const columns: TableColumnsType<MockExamScoreRecord> = [
    {
      title: "学员信息",
      key: "student",
      width: 190,
      render: (_, record) => (
        <StudentProfilePopover studentId={record.studentId} name={record.studentName} phone={record.studentPhone} />
      ),
    },
    {
      title: "考试名称",
      dataIndex: "examName",
      width: 290,
      render: (value: string, record) => (
        <div>
          <div className="font-medium text-slate-800">{value}</div>
          {record.questionTitle ? <div className="mt-1 text-xs text-slate-400">{record.questionTitle}</div> : null}
        </div>
      ),
    },
    {
      title: "总分",
      key: "score",
      width: 100,
      render: (_, record) => <span className="font-semibold" style={{ color: scoreColor(record) }}>{record.totalScore}分</span>,
    },
    {
      title: "AI 置信度",
      key: "confidence",
      width: 150,
      render: (_, record) => renderConfidence(record),
    },
    {
      title: "复核状态",
      dataIndex: "reviewStatus",
      width: 120,
      render: (value: MockExamReviewStatus) => reviewTag(value),
    },
    {
      title: "是否通过",
      dataIndex: "passStatus",
      width: 110,
      render: (value: MockExamPassStatus) => passTag(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 120,
      render: (_, record) => (
        <div className="prototype-table-actions">
          {record.reviewStatus === "PENDING" ? (
            <Button size="small" type="primary" onClick={() => navigate(`/education/mock-exams/review?recordId=${record.id}`)}>
              复核
            </Button>
          ) : (
            <Button size="small" onClick={() => navigate(`/education/mock-exams/review?recordId=${record.id}`)}>
              详情
            </Button>
          )}
        </div>
      ),
    },
  ];

  function search() {
    setFilters(form.getFieldsValue());
    setPage(1);
  }

  function reset() {
    form.resetFields();
    setFilters({});
    setPage(1);
  }

  function exportData() {
    messageApi.success(`已生成 ${filteredRecords.length} 条成绩导出任务`);
  }

  return (
    <>
      {contextHolder}
      <PageHeader
        title="模拟考试成绩"
        actions={
          <Space>
            <Button icon={<ClipboardCheck size={16} />} onClick={() => navigate("/education/mock-exams/review")}>
              去复核工作台
            </Button>
            <Button icon={<Download size={16} />} onClick={exportData}>
              导出
            </Button>
          </Space>
        }
      />

      <section className="mock-exam-score-hero mb-4 p-5">
        <div className="mock-exam-metrics flex flex-wrap items-center justify-around gap-6">
          <div className="mock-exam-metric"><div className="text-4xl font-bold">8,560</div><div className="mt-1 text-sm opacity-85">总测评人次</div></div>
          <div className="mock-exam-metric"><div className="text-4xl font-bold">68.5%</div><div className="mt-1 text-sm opacity-85">平均通过率</div></div>
          <div className="mock-exam-metric"><div className="text-4xl font-bold">{stats.lowConfidence}</div><div className="mt-1 text-sm opacity-85">AI 低置信度待核</div></div>
          <div className="mock-exam-metric"><div className="text-4xl font-bold">{stats.pending}</div><div className="mt-1 text-sm opacity-85">待教师复核</div></div>
        </div>
        <div className="mt-4 text-sm font-medium opacity-90">主观题由 AI 初评并经教师复核后计入正式成绩；拿证概率预测为二期预留。</div>
      </section>

      <div className="mb-4 grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Card>
          <div className="mb-5 flex items-center gap-2 text-base font-semibold text-slate-900"><Sparkles size={18} color="#7c3aed" />AI 评分质量</div>
          <div className="mb-5 flex flex-wrap gap-8">
            <div><div className="text-3xl font-bold text-green-600">82%</div><div className="text-sm text-slate-400">AI 评分采纳率</div></div>
            <div><div className="text-3xl font-bold text-amber-600">{stats.pending}</div><div className="text-sm text-slate-400">待复核（低置信度 {stats.lowConfidence}）</div></div>
            <div><div className="text-3xl font-bold text-blue-600">1.2k</div><div className="text-sm text-slate-400">已复核样本回流</div></div>
          </div>
          <p className="mb-0 text-sm leading-6 text-slate-500">口述/解答等主观题由 AI 评分后进入复核队列，教师确认后正式计入成绩；低置信度自动置顶提醒。</p>
        </Card>

        <Card>
          <div className="mb-5 text-base font-semibold text-slate-900">高频错点 / 薄弱项分布</div>
          {[
            ["末端试水操作顺序", 78, "#ef4444"],
            ["主备泵切换", 64, "#f59e0b"],
            ["报警阀组部件识别", 52, "#f59e0b"],
            ["联动控制逻辑", 41, "#16a34a"],
          ].map(([label, value, color]) => (
            <div key={String(label)} className="mb-4 grid grid-cols-[150px_minmax(0,1fr)_48px] items-center gap-4 text-sm text-slate-600">
              <span>{label}</span>
              <span className="mock-exam-bar-track"><span className="mock-exam-bar-fill" style={{ width: `${value}%`, background: String(color) }} /></span>
              <strong className="text-right text-slate-900">{value}%</strong>
            </div>
          ))}
        </Card>
      </div>

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" onFinish={search}>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-[1.2fr_1.4fr_1fr_1fr_auto]">
            <Form.Item label="关键词" name="keyword" className="!mb-0">
              <Input allowClear placeholder="学员姓名/电话" />
            </Form.Item>
            <Form.Item label="考试名称" name="examName" className="!mb-0" initialValue="ALL">
              <Select showSearch optionFilterProp="label" options={[{ label: "全部考试", value: "ALL" }, ...mockExamOptions.map((item) => ({ label: item, value: item }))]} />
            </Form.Item>
            <Form.Item label="复核状态" name="reviewStatus" className="!mb-0" initialValue="ALL">
              <Select options={[{ label: "全部", value: "ALL" }, ...Object.entries(reviewStatusText).map(([value, label]) => ({ value, label }))]} />
            </Form.Item>
            <Form.Item label="是否通过" name="passStatus" className="!mb-0" initialValue="ALL">
              <Select options={[{ label: "全部", value: "ALL" }, ...Object.entries(passStatusText).map(([value, label]) => ({ value, label }))]} />
            </Form.Item>
            <Form.Item label=" " className="!mb-0">
              <Space>
                <Button type="primary" htmlType="submit" icon={<Search size={16} />}>搜索</Button>
                <Button icon={<RotateCcw size={16} />} onClick={reset}>重置</Button>
              </Space>
            </Form.Item>
          </div>
        </Form>
      </div>

      <Card>
        <DataTable<MockExamScoreRecord>
          rowKey="id"
          columns={columns}
          dataSource={filteredRecords}
          pagination={{
            current: page,
            pageSize,
            total: filteredRecords.length,
            showSizeChanger: true,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPage);
              setPageSize(nextPageSize);
            },
          }}
        />
      </Card>
    </>
  );
}

export default MockExamScorePage;
