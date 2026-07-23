import { useMemo, useState, type ReactElement } from "react";
import { Button, Card, Checkbox, Form, Input, InputNumber, Radio, Select, Space, Tag, message } from "antd";
import { CheckCircle2, CircleAlert, CircleX, Info, PlayCircle, RotateCcw, Save, Search, SlidersHorizontal } from "lucide-react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import PageHeader from "@/components/PageHeader";
import { formatPrintTime } from "@/utils/date";
import {
  getReviewDetail,
  initialMockExamRecords,
  mockExamOptions,
  questionTypeText,
  riskFlagText,
  type MockExamQuestionType,
  type MockExamReviewItem,
  type MockExamRiskFlag,
  type MockExamScoreRecord,
} from "../mockExam/mockExamData";
import "./index.css";

type FilterValues = {
  examName?: string;
  questionType?: MockExamQuestionType | "ALL";
  confidence?: "ALL" | "LOW" | "MID" | "HIGH";
  riskFlag?: MockExamRiskFlag | "ALL";
  keyword?: string;
};

function normalize(value?: string) {
  return value?.trim().toLowerCase() ?? "";
}

function confidenceColor(value?: number) {
  if (value === undefined) return "default";
  if (value < 60) return "red";
  if (value < 85) return "gold";
  return "green";
}

function findingIcon(type: MockExamReviewItem["aiFindings"][number]["type"]) {
  if (type === "ok") return <CheckCircle2 size={16} color="#16a34a" />;
  if (type === "error") return <CircleX size={16} color="#dc2626" />;
  if (type === "warn") return <CircleAlert size={16} color="#d97706" />;
  return <Info size={16} color="#d97706" />;
}

function highlightTranscript(detail: MockExamReviewItem) {
  let parts: Array<string | ReactElement> = [detail.transcript];
  detail.hitKeywords.forEach((keyword) => {
    parts = parts.flatMap((part) => {
      if (typeof part !== "string") return [part];
      return part.split(keyword).flatMap((slice, index, array) => (
        index < array.length - 1 ? [slice, <mark key={`${keyword}-${index}`}>{keyword}</mark>] : [slice]
      ));
    });
  });
  return parts;
}

/** 提供 AI 评分复核队列、题目详情、教师改分和保存联动。 */
function MockExamReviewPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const [messageApi, contextHolder] = message.useMessage();
  const [form] = Form.useForm<FilterValues>();
  const [reviewForm] = Form.useForm<{ finalScore: number; conclusion: "PASS" | "FAIL"; opinion: string; qualitySample?: boolean }>();
  const [records, setRecords] = useState<MockExamScoreRecord[]>(initialMockExamRecords);
  const [filters, setFilters] = useState<FilterValues>({});
  const [lowOnly, setLowOnly] = useState(false);
  const firstPendingId = records.find((item) => item.reviewStatus === "PENDING")?.id ?? records[0]?.id;
  const reviewStudent = (location.state as { student?: { name?: string; studentNo?: string } } | null)?.student;
  const studentRecord = reviewStudent?.name
    ? records.find((item) => item.studentName === reviewStudent.name)
    : undefined;
  const [activeId, setActiveId] = useState(searchParams.get("recordId") || studentRecord?.id || firstPendingId);

  const pendingRecords = useMemo(() => records.filter((item) => item.reviewStatus === "PENDING"), [records]);
  const filteredQueue = useMemo(() => {
    const keyword = normalize(filters.keyword);
    return pendingRecords
      .filter((item) => {
        const matchedKeyword = !keyword || [item.studentName, item.studentPhone, item.examName, item.questionTitle].some((value) => normalize(value).includes(keyword));
        const matchedExam = !filters.examName || filters.examName === "ALL" || item.examName === filters.examName;
        const matchedType = !filters.questionType || filters.questionType === "ALL" || item.questionType === filters.questionType;
        const confidence = item.aiConfidence ?? 100;
        const matchedConfidence =
          !filters.confidence ||
          filters.confidence === "ALL" ||
          (filters.confidence === "LOW" && confidence < 60) ||
          (filters.confidence === "MID" && confidence >= 60 && confidence < 85) ||
          (filters.confidence === "HIGH" && confidence >= 85);
        const matchedRisk = !filters.riskFlag || filters.riskFlag === "ALL" || item.riskFlag === filters.riskFlag;
        const matchedLowOnly = !lowOnly || confidence < 60;
        return matchedKeyword && matchedExam && matchedType && matchedConfidence && matchedRisk && matchedLowOnly;
      })
      .sort((a, b) => (a.aiConfidence ?? 100) - (b.aiConfidence ?? 100));
  }, [filters, lowOnly, pendingRecords]);

  const activeRecord = records.find((item) => item.id === activeId) ?? filteredQueue[0] ?? records[0];
  const detail = activeRecord ? getReviewDetail(activeRecord) : null;

  const stats = useMemo(() => {
    const low = pendingRecords.filter((item) => (item.aiConfidence ?? 100) < 60).length;
    return {
      pending: pendingRecords.length,
      low,
      reviewedToday: records.filter((item) => item.reviewStatus === "REVIEWED").length + 84,
    };
  }, [pendingRecords, records]);

  function selectRecord(record: MockExamScoreRecord) {
    setActiveId(record.id);
    reviewForm.setFieldsValue({
      finalScore: record.finalScore ?? record.aiScore,
      conclusion: record.passStatus === "FAIL" ? "FAIL" : "PASS",
      opinion: record.reviewOpinion || "部件识别基本到位，末端试水顺序需补充复位步骤。AI 给分合理，维持原分。",
      qualitySample: record.qualitySample,
    });
  }

  function search() {
    setFilters(form.getFieldsValue());
  }

  function reset() {
    form.resetFields();
    setFilters({});
    setLowOnly(false);
  }

  function saveReview() {
    if (!activeRecord) return;
    const values = reviewForm.getFieldsValue();
    const finalScore = Number(values.finalScore ?? activeRecord.aiScore);
    setRecords((current) => current.map((item) => item.id === activeRecord.id ? {
      ...item,
      reviewStatus: "REVIEWED",
      passStatus: values.conclusion,
      finalScore,
      totalScore: item.maxScore <= 20 ? finalScore : item.totalScore,
      reviewOpinion: values.opinion,
      qualitySample: values.qualitySample,
      reviewedAt: new Date().toISOString(),
    } : item));
    messageApi.success("已保存复核结果，成绩正式计入");
  }

  return (
    <>
      {contextHolder}
      <PageHeader
        title="模拟考试 AI 评分复核工作台"
        actions={
          <Space>
            <Button icon={<SlidersHorizontal size={16} />} onClick={() => setLowOnly((value) => !value)}>
              {lowOnly ? "查看全部置信度" : "仅看低置信度"}
            </Button>
            <Button icon={<SlidersHorizontal size={16} />} onClick={() => navigate("/education/mock-exams/ai-grading-rules")}>
              评分规则
            </Button>
          </Space>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <Card><div className="text-3xl font-semibold text-amber-600">{stats.pending}</div><div className="mt-2 text-sm text-slate-500">待复核</div><div className="mt-1 text-xs text-slate-500">口述 19 · 解答 9 · 视频 6</div></Card>
        <Card><div className="text-3xl font-semibold text-red-600">{stats.low}</div><div className="mt-2 text-sm text-slate-500">AI 低置信度待核</div><div className="mt-1 text-xs text-slate-500">置信度 &lt; 60%</div></Card>
        <Card><div className="text-3xl font-semibold text-green-600">{stats.reviewedToday}</div><div className="mt-2 text-sm text-slate-500">今日已复核</div><div className="mt-1 text-xs text-emerald-500">较昨日 +12</div></Card>
        <Card><div className="text-3xl font-semibold text-slate-900">82%</div><div className="mt-2 text-sm text-slate-500">AI 评分采纳率</div><div className="mt-1 text-xs text-slate-500">教师维持 AI 分数比例</div></Card>
      </div>

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" onFinish={search}>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-[1fr_0.9fr_0.9fr_0.9fr_1fr_auto]">
            <Form.Item label="考试" name="examName" className="!mb-0" initialValue="ALL">
              <Select showSearch optionFilterProp="label" options={[{ label: "全部考试", value: "ALL" }, ...mockExamOptions.map((item) => ({ label: item, value: item }))]} />
            </Form.Item>
            <Form.Item label="题型" name="questionType" className="!mb-0" initialValue="ALL">
              <Select options={[{ label: "全部题型", value: "ALL" }, ...Object.entries(questionTypeText).map(([value, label]) => ({ value, label }))]} />
            </Form.Item>
            <Form.Item label="AI 置信度" name="confidence" className="!mb-0" initialValue="ALL">
              <Select options={[{ label: "全部", value: "ALL" }, { label: "低（<60%）", value: "LOW" }, { label: "中（60-85%）", value: "MID" }, { label: "高（≥85%）", value: "HIGH" }]} />
            </Form.Item>
            <Form.Item label="风险标记" name="riskFlag" className="!mb-0" initialValue="ALL">
              <Select options={[{ label: "全部", value: "ALL" }, ...Object.entries(riskFlagText).map(([value, label]) => ({ value, label }))]} />
            </Form.Item>
            <Form.Item label="学员" name="keyword" className="!mb-0">
              <Input allowClear placeholder="姓名/手机" />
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

      <div className="mock-exam-review-layout">
        <aside className="mock-exam-review-queue">
          <div className="border-b border-slate-100 px-4 py-3 text-xs leading-5 text-slate-400">
            待复核队列 · 多级排序：低置信度 &gt; 临界分 &gt; 禁止性命中 &gt; 提交早
          </div>
          {filteredQueue.map((item) => (
            <button key={item.id} type="button" className={`mock-exam-review-queue-item ${item.id === activeRecord?.id ? "active" : ""}`} onClick={() => selectRecord(item)}>
              <div className="mb-1 flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-800">{item.studentName} · {questionTypeText[item.questionType]}</span>
                <Tag color={confidenceColor(item.aiConfidence)}>{item.aiConfidence}%</Tag>
              </div>
              <div className="text-xs leading-5 text-slate-400">{item.examName} · {item.questionTitle || "模拟题"}</div>
              <div className="mt-2 flex flex-wrap gap-1">
                <Tag color="blue">AI 给分 {item.aiScore}</Tag>
                {item.riskFlag !== "NONE" ? <Tag color={item.riskFlag === "FORBIDDEN_HIT" ? "red" : "gold"}>{riskFlagText[item.riskFlag]}</Tag> : null}
                <Tag color="gold">待复核</Tag>
              </div>
            </button>
          ))}
        </aside>

        {detail ? (
          <main className="min-w-0">
            <Card className="mb-4">
              <div className="mb-3 text-sm font-semibold text-slate-900">题目 · {detail.studentName} / {detail.examName} / {detail.questionTitle || "模拟题"}</div>
              <div className="text-sm leading-6 text-slate-700"><strong>题干：</strong>{detail.questionStem}</div>
              <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3">
                <div><div className="text-xs text-slate-400">题型</div><div className="mt-1 font-medium">{questionTypeText[detail.questionType]}</div></div>
                <div><div className="text-xs text-slate-400">满分 / 及格</div><div className="mt-1 font-medium">10分 / 6分</div></div>
                <div><div className="text-xs text-slate-400">作答时长</div><div className="mt-1 font-medium">{detail.answerDuration}</div></div>
              </div>
            </Card>

            <Card className="mb-4" title="PAD现场记录 · 口述转写">
              <div className="mock-exam-media mb-3"><PlayCircle size={24} /> <span className="ml-2">录音回放 01:12（原型占位）</span></div>
              <div className="mock-exam-transcript">
                {highlightTranscript(detail)}
                <div className="mt-2 text-xs text-slate-400">绿色=命中关键词/步骤；遗漏项由 AI 标注，教师可修正。</div>
              </div>
            </Card>

            <Card className="mb-4" title={<span>AI 评分明细 <Tag color="purple">置信度 {detail.aiConfidence}% · 建议人工复核</Tag></span>}>
              <div className="mb-4 grid grid-cols-2 gap-3 xl:grid-cols-4">
                {detail.aiBreakdown.map((item) => (
                  <div key={item.label} className="rounded-md border border-slate-100 bg-slate-50 p-3 text-center">
                    <div className={`text-2xl font-bold ${item.tone === "green" ? "text-green-600" : item.tone === "amber" ? "text-amber-600" : "text-blue-600"}`}>{item.value}</div>
                    <div className="mt-1 text-xs text-slate-400">{item.label}</div>
                  </div>
                ))}
              </div>
              {detail.aiFindings.map((item, index) => (
                <div key={`${item.type}-${index}`} className="mock-exam-finding">
                  {findingIcon(item.type)}
                  <span>{item.text}</span>
                </div>
              ))}
            </Card>

            <Card title="教师复核">
              <Form
                form={reviewForm}
                layout="vertical"
                initialValues={{
                  finalScore: detail.finalScore ?? detail.aiScore,
                  conclusion: detail.passStatus === "FAIL" ? "FAIL" : "PASS",
                  opinion: detail.reviewOpinion || "部件识别基本到位，遗漏信号蝶阀；末端试水顺序需补充复位步骤。AI 给分合理，维持 6 分。",
                  qualitySample: false,
                }}
              >
                <div className="grid grid-cols-1 gap-4 md:grid-cols-[160px_1fr]">
                  <Form.Item label="最终得分" name="finalScore" rules={[{ required: true, message: "请输入最终得分" }]}>
                    <InputNumber min={0} max={10} addonAfter="/ 10分" />
                  </Form.Item>
                  <Form.Item label="结论" name="conclusion" rules={[{ required: true, message: "请选择结论" }]}>
                    <Radio.Group optionType="button" buttonStyle="solid" options={[{ label: "通过", value: "PASS" }, { label: "不通过", value: "FAIL" }]} />
                  </Form.Item>
                </div>
                <Form.Item label="复核意见" name="opinion" rules={[{ required: true, message: "请输入复核意见" }, { max: 500, message: "复核意见不能超过500个字符" }]}>
                  <Input.TextArea rows={4} placeholder="给学员的反馈、扣分依据、AI 评分是否准确等" />
                </Form.Item>
                <Form.Item name="qualitySample" valuePropName="checked">
                  <Checkbox>标记为优质标注样本（回流入库备用）</Checkbox>
                </Form.Item>
                <div className="flex flex-wrap justify-between gap-3">
                  <div className="text-xs leading-8 text-slate-400">
                    {detail.reviewedAt ? `上次复核时间 ${formatPrintTime(detail.reviewedAt)}` : "教师确认后才正式计入成绩。"}
                  </div>
                  <Space>
                    <Button onClick={() => reviewForm.setFieldValue("finalScore", detail.aiScore)}>维持 AI 分数</Button>
                    <Button type="primary" icon={<Save size={16} />} onClick={saveReview}>保存并计入成绩</Button>
                  </Space>
                </div>
              </Form>
            </Card>

            <p className="mt-3 text-xs leading-5 text-slate-400">
              评分记录来自老师/PAD 现场模拟考试：场景点击、老师勾选、口述转写和 AI 初评共同进入复核，教师确认后正式计入成绩。
            </p>
          </main>
        ) : (
          <Card className="text-center text-slate-400">暂无待复核记录</Card>
        )}
      </div>
    </>
  );
}

export default MockExamReviewPage;
