import { useMemo, useState } from "react";
import { Button, Form, Input, Space, type TableColumnsType } from "antd";
import { Download, RotateCcw, Search } from "lucide-react";
import { useNavigate } from "react-router-dom";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import PermissionControl from "@/components/auth/PermissionControl";
import {
  MetricCard,
  RepeatedWrongTag,
  SourceStatTags,
} from "@/pages/education/mockExam/WrongQuestionShared";
import {
  type WrongQuestionMasteryStatus,
  type WrongQuestionSource,
  type WrongQuestionSummary,
  wrongQuestionSourceMeta,
  wrongQuestionSummaries,
} from "@/pages/education/mockExam/wrongQuestionData";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";
import "./index.css";

type FilterValues = {
  keyword?: string;
  questionType?: "ALL" | "SINGLE" | "MULTIPLE" | "JUDGE";
  module?: "ALL" | string;
  source?: "ALL" | WrongQuestionSource;
  direction?: "ALL" | string;
  className?: "ALL" | string;
  mastery?: "ALL" | WrongQuestionMasteryStatus;
};

type SortValue = "studentCountDesc" | "wrongCountDesc" | "latestDesc";

const PAGE_SIZE = 10;

const questionTypeOptions = [
  { label: "全部题型", value: "ALL" },
  { label: "单选题", value: "SINGLE" },
  { label: "多选题", value: "MULTIPLE" },
  { label: "判断题", value: "JUDGE" },
];

const moduleOptions = [
  { label: "全部模块", value: "ALL" },
  { label: "消防设施监控", value: "消防设施监控" },
  { label: "自动喷水灭火系统", value: "自动喷水灭火系统" },
  { label: "消防安全基础", value: "消防安全基础" },
];

const sourceOptions = [
  { label: "全部来源", value: "ALL" },
  ...Object.entries(wrongQuestionSourceMeta).map(([key, meta]) => ({ label: meta.label, value: key })),
];

const directionOptions = [
  { label: "全部方向", value: "ALL" },
  { label: "监控", value: "监控" },
  { label: "维保", value: "维保" },
];

const classOptions = [
  { label: "全部班级", value: "ALL" },
  { label: "7月周末班", value: "7月周末班" },
  { label: "7月晚班", value: "7月晚班" },
];

const masteryOptions = [
  { label: "全部状态", value: "ALL" },
  { label: "反复答错", value: "REPEATED" },
  { label: "已掌握", value: "MASTERED" },
];

function normalizeText(value?: string) {
  return (value ?? "").trim().toLowerCase();
}

function exportCsv(rows: WrongQuestionSummary[]) {
  const headers = ["题目编号", "题目", "题型", "知识点", "模块", "方向", "错题学生数", "累计错次", "最近答错"];
  const csvRows = rows.map((item) => [
    item.questionId,
    item.title,
    item.questionTypeLabel,
    item.knowledgePoint,
    item.module,
    item.direction,
    item.affectedStudentCount,
    item.totalWrongCount,
    formatDateTime(item.latestWrongAt),
  ]);
  const csv = [headers, ...csvRows]
    .map((row) => row.map((cell) => `"${String(cell).replaceAll('"', '""')}"`).join(","))
    .join("\n");
  const blob = new Blob([`\ufeff${csv}`], { type: "text/csv;charset=utf-8;" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = `全体学生错题汇总-${new Date().toISOString().slice(0, 10)}.csv`;
  link.click();
  URL.revokeObjectURL(link.href);
}

/** Render the screenshot-style wrong-question summary page. */
function WrongQuestionSummaryPage() {
  const navigate = useNavigate();
  const [form] = Form.useForm<FilterValues>();
  const [filters, setFilters] = useState<FilterValues>({
    questionType: "ALL",
    module: "ALL",
    source: "ALL",
    direction: "ALL",
    className: "ALL",
    mastery: "ALL",
  });
  const [sortValue, setSortValue] = useState<SortValue>("studentCountDesc");
  const [page, setPage] = useState(1);

  const filteredRows = useMemo(() => {
    const keyword = normalizeText(filters.keyword);
    const rows = wrongQuestionSummaries.filter((item) => {
      if (filters.questionType && filters.questionType !== "ALL" && item.questionType !== filters.questionType) return false;
      if (filters.module && filters.module !== "ALL" && item.module !== filters.module) return false;
      if (filters.direction && filters.direction !== "ALL" && item.direction !== filters.direction) return false;
      if (filters.className && filters.className !== "ALL" && !item.classNames.includes(filters.className)) return false;
      if (filters.mastery && filters.mastery !== "ALL") {
        if (filters.mastery === "REPEATED" && item.repeatedStudentCount === 0) return false;
        if (filters.mastery === "MASTERED" && item.masteredCount === 0) return false;
      }
      if (filters.source && filters.source !== "ALL" && !item.sourceStats.some((stat) => stat.source === filters.source)) return false;
      if (!keyword) return true;
      return [
        item.questionId,
        item.title,
        item.knowledgePoint,
        item.module,
        item.direction,
        item.latestWrongStudentName,
        item.affectedStudentNames.join(" "),
      ].some((text) => normalizeText(text).includes(keyword));
    });

    return [...rows].sort((a, b) => {
      if (sortValue === "wrongCountDesc") return b.totalWrongCount - a.totalWrongCount;
      if (sortValue === "latestDesc") return new Date(b.latestWrongAt).getTime() - new Date(a.latestWrongAt).getTime();
      return b.affectedStudentCount - a.affectedStudentCount;
    });
  }, [filters, sortValue]);

  const pagedRows = useMemo(() => {
    const start = (page - 1) * PAGE_SIZE;
    return filteredRows.slice(start, start + PAGE_SIZE);
  }, [filteredRows, page]);

  const stats = useMemo(() => {
    const totalQuestions = filteredRows.length;
    const affectedStudents = new Set(filteredRows.flatMap((item) => item.affectedStudentNames)).size;
    const totalWrongCount = filteredRows.reduce((sum, item) => sum + item.totalWrongCount, 0);
    const repeatedQuestions = filteredRows.filter((item) => item.repeatedStudentCount > 0).length;
    return { totalQuestions, affectedStudents, totalWrongCount, repeatedQuestions };
  }, [filteredRows]);

  const columns: TableColumnsType<WrongQuestionSummary> = [
    {
      title: "题目 / 题型 / 知识点",
      dataIndex: "title",
      width: 380,
      render: (_, record) => (
        <div className="wrong-summary-question">
          <div className="wrong-summary-code">{record.questionId}</div>
          <div className="wrong-summary-title">{record.title}</div>
          <div className="wrong-summary-subtitle">
            {record.questionTypeLabel} · {record.knowledgePoint}
          </div>
        </div>
      ),
    },
    {
      title: "错题学生数",
      dataIndex: "affectedStudentCount",
      width: 120,
      render: (value: number, record) => (
        <div className="wrong-summary-metric-cell">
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
        <div className="wrong-summary-metric-cell">
          <strong className="text-red-600">{value} 次</strong>
          <span>人均 {record.avgWrongCount} 次</span>
        </div>
      ),
    },
    {
      title: "来源分布",
      dataIndex: "sourceStats",
      width: 260,
      render: (_, record) => <SourceStatTags stats={record.sourceStats} />,
    },
    {
      title: "最近答错",
      dataIndex: "latestWrongAt",
      width: 180,
      render: (value: string, record) => (
        <div className="wrong-summary-metric-cell">
          <strong>{formatDateTime(value)}</strong>
          <span>{record.latestWrongStudentName}</span>
        </div>
      ),
    },
    {
      title: "影响班级 / 方向",
      dataIndex: "classNames",
      width: 190,
      render: (_, record) => (
        <div className="wrong-summary-metric-cell">
          <strong>{record.classNames.join("、")}</strong>
          <span>{record.direction}</span>
        </div>
      ),
    },
    {
      title: "掌握 / 复错情况",
      dataIndex: "masteredCount",
      width: 180,
      render: (_, record) => (
        <div className="wrong-summary-status-cell">
          {record.repeatedStudentCount > 0 ? <RepeatedWrongTag /> : null}
          <span>
            复错 {record.repeatedStudentCount} 人 · 已掌握 {record.masteredCount} 人
          </span>
        </div>
      ),
    },
    {
      title: "操作",
      key: "actions",
      width: 130,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="education:mock-exam-wrong-question:view">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => navigate(`/education/mock-exams/wrong-questions/${record.questionId}`)}
            >
              错题详情
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  const handleSearch = () => {
    setFilters(form.getFieldsValue());
    setPage(1);
  };

  const handleReset = () => {
    const nextFilters: FilterValues = {
      questionType: "ALL",
      module: "ALL",
      source: "ALL",
      direction: "ALL",
      className: "ALL",
      mastery: "ALL",
    };
    form.setFieldsValue(nextFilters);
    setFilters(nextFilters);
    setPage(1);
  };

  return (
    <div className="prototype-page-shell wrong-summary-page">
      <PageHeader
        title="全体学生错题汇总"
        actions={
          <Space>
            <Button icon={<Download size={16} />} onClick={() => exportCsv(filteredRows)}>
              导出当前结果
            </Button>
          </Space>
        }
      />

      <div className="wrong-summary-stats">
        <MetricCard value={stats.totalQuestions} label="错题题目" description="当前筛选范围" />
        <MetricCard value={stats.affectedStudents} label="受影响学生" description={`覆盖 ${stats.affectedStudents} 名学员`} />
        <MetricCard value={stats.totalWrongCount} label="累计错次" description="四类错题来源合计" />
        <MetricCard
          value={stats.repeatedQuestions}
          label="多人复错题目"
          description="至少 2 人存在重复答错"
          tone="danger"
        />
      </div>

      <div className="prototype-filter-card wrong-summary-filter-card">
        <Form form={form} layout="vertical" initialValues={filters}>
          <div className="wrong-summary-filter-grid">
            <Form.Item name="keyword" label="题目关键词">
              <Input allowClear placeholder="题目ID / 题干 / 知识点" />
            </Form.Item>
            <Form.Item name="questionType" label="题型">
              <Select options={questionTypeOptions} searchMode="off" />
            </Form.Item>
            <Form.Item name="module" label="知识模块">
              <Select options={moduleOptions} searchMode="local" />
            </Form.Item>
            <Form.Item name="source" label="错题来源">
              <Select options={sourceOptions} searchMode="off" />
            </Form.Item>
            <Form.Item name="direction" label="影响方向">
              <Select options={directionOptions} searchMode="off" />
            </Form.Item>
            <Form.Item name="className" label="影响班级">
              <Select options={classOptions} searchMode="local" />
            </Form.Item>
            <Form.Item name="mastery" label="掌握 / 复错">
              <Select options={masteryOptions} searchMode="off" />
            </Form.Item>
            <div className="wrong-summary-filter-actions">
              <Button type="primary" icon={<Search size={16} />} onClick={handleSearch}>
                查询
              </Button>
              <Button icon={<RotateCcw size={16} />} onClick={handleReset}>
                重置
              </Button>
            </div>
          </div>
        </Form>
      </div>

      <div className="wrong-summary-toolbar">
        <span>共聚合 {filteredRows.length} 道错题；同一题只展示一行</span>
        <Select
          value={sortValue}
          options={[
            { label: "影响学生数从高到低", value: "studentCountDesc" },
            { label: "累计错次从高到低", value: "wrongCountDesc" },
            { label: "最近答错从近到远", value: "latestDesc" },
          ]}
          onChange={(value) => setSortValue(value as SortValue)}
          searchMode="off"
          className="wrong-summary-sort"
        />
      </div>

      <div className="prototype-table-card">
        <DataTable<WrongQuestionSummary>
          rowKey="questionId"
          columns={columns}
          dataSource={pagedRows}
          pagination={{
            current: page,
            pageSize: PAGE_SIZE,
            total: filteredRows.length,
            showSizeChanger: false,
            onChange: (nextPage) => setPage(nextPage),
          }}
        />
      </div>
    </div>
  );
}

export default WrongQuestionSummaryPage;
