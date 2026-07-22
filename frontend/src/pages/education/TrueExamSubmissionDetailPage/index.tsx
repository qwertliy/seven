import { useEffect, useMemo, useState } from "react";
import { Button, Input, Modal, Select as AntSelect, message } from "antd";
import { ArrowLeft, CheckCircle2, Cloud, Download, FileText, RotateCcw, Search, ShieldCheck, XCircle } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";

import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import StatusTag from "@/components/StatusTag";
import { fetchTrueExamSubmissionDetail, type TrueExamQuestionItem, type TrueExamSubmissionDetail } from "@/api/trueExams";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

function resultCard(label: string, value: string | number, tone = "text-slate-900") {
  return <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-4"><div className="text-xs text-slate-500">{label}</div><div className={`mt-2 text-xl font-semibold ${tone}`}>{value}</div></div>;
}

function questionTypeText(value: string) {
  return ({ SINGLE: "单选题", MULTIPLE: "多选题", JUDGE: "判断题", ANSWER: "简答题" } as Record<string, string>)[value] || value || "题目";
}

function answerText(answer: string, options: TrueExamQuestionItem["options"]) {
  if (!answer) return "未作答";
  const matched = options.find((option) => option.key === answer);
  return matched ? `${answer} · ${matched.content}` : answer;
}

function exportQuestionCsv(detail: TrueExamSubmissionDetail) {
  const headers = ["题号", "题目", "题型", "现场判定", "学员答案", "标准答案", "分值", "得分"];
  const rows = detail.questions.map((item) => [
    item.questionNo,
    item.title,
    questionTypeText(item.questionType),
    item.judgementText,
    answerText(item.studentAnswer, item.options),
    answerText(item.correctAnswer, item.options),
    item.score,
    item.scoreObtained,
  ]);
  const escape = (value: unknown) => `"${String(value ?? "").replaceAll('"', '""')}"`;
  const csv = [headers, ...rows].map((row) => row.map(escape).join(",")).join("\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([`\ufeff${csv}`], { type: "text/csv;charset=utf-8" }));
  link.download = `${detail.submission.studentName}-${detail.paper.paperCode}-做题记录.csv`;
  link.click();
  URL.revokeObjectURL(link.href);
}

/** Render one learner's read-only answer record and the fixed-paper questions. */
function TrueExamSubmissionDetailPage() {
  const navigate = useNavigate();
  const { taskId, submissionId } = useParams();
  const [detail, setDetail] = useState<TrueExamSubmissionDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [questionKeyword, setQuestionKeyword] = useState("");
  const [questionResult, setQuestionResult] = useState("ALL");

  useEffect(() => {
    const numericTaskId = Number(taskId);
    if (!Number.isFinite(numericTaskId) || !submissionId) return;
    setLoading(true);
    fetchTrueExamSubmissionDetail(numericTaskId, submissionId)
      .then(setDetail)
      .catch((error) => message.error(error instanceof Error ? error.message : "做题详情加载失败"))
      .finally(() => setLoading(false));
  }, [submissionId, taskId]);

  const questions = useMemo(() => {
    if (!detail) return [];
    const keyword = questionKeyword.trim().toLowerCase();
    return detail.questions.filter((item) => {
      const keywordMatched = !keyword || item.title.toLowerCase().includes(keyword) || item.questionCode.toLowerCase().includes(keyword);
      const resultMatched = questionResult === "ALL" || (questionResult === "CORRECT" ? item.isCorrect : !item.isCorrect);
      return keywordMatched && resultMatched;
    });
  }, [detail, questionKeyword, questionResult]);

  if (loading) return <div className="prototype-page-shell"><div className="py-16 text-center text-slate-500">做题详情加载中...</div></div>;
  if (!detail) return <div className="prototype-page-shell"><div className="py-16 text-center text-slate-500">未找到做题详情</div></div>;

  const { paper, submission, task } = detail;
  const completed = submission.answerStatus === "SUBMITTED";
  const correctCount = submission.correctCount;
  const wrongCount = submission.wrongCount;

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title={<div><div className="flex items-center gap-2"><Button type="text" icon={<ArrowLeft size={16} />} onClick={() => navigate(`/education/true-exams/${task.id}`)}>返回真题考试详情</Button><span className="text-slate-300">/</span><span>做题详情</span></div></div>}
        actions={<div className="flex flex-wrap gap-2"><PermissionControl permission="education:true-exam-task:export"><Button icon={<Download size={16} />} onClick={() => exportQuestionCsv(detail)}>导出记录</Button></PermissionControl><PermissionControl permission="education:true-exam-task:detail"><Button type="primary" icon={<ShieldCheck size={16} />} onClick={() => Modal.info({ title: "发起复核", content: "当前记录为固定真题客观题，系统已完成判分。复核说明仅供查看，不会改动现有成绩或生成新的业务数据。", okText: "知道了" })}>发起复核</Button></PermissionControl></div>}
      />

      <div className="mb-4 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-col gap-4 xl:flex-row xl:items-center xl:justify-between">
          <div className="flex items-start gap-3"><div className="rounded-lg bg-violet-100 p-3 text-violet-600"><FileText size={22} /></div><div><div className="flex flex-wrap items-center gap-2 text-lg font-semibold text-slate-900">{paper.paperName}<span className="rounded-full bg-violet-100 px-2 py-1 text-xs text-violet-700">真题考试</span><StatusTag variant={completed ? "success" : "warning"} label={completed ? "已完成" : submission.answerStatusText} /></div><div className="mt-2 text-sm text-slate-500">{submission.submissionId} · {submission.studentName}（{submission.studentNo}）</div></div></div>
          <div className="grid grid-cols-2 gap-x-6 gap-y-3 text-sm md:grid-cols-4"><div><div className="text-xs text-slate-500">开始时间</div><div className="mt-1 font-medium">{submission.startAt ? formatDateTime(submission.startAt) : "-"}</div></div><div><div className="text-xs text-slate-500">完成时间</div><div className="mt-1 font-medium">{submission.submittedAt ? formatDateTime(submission.submittedAt) : "-"}</div></div><div><div className="text-xs text-slate-500">作答设备</div><div className="mt-1 font-medium">{submission.deviceName || "-"}</div></div><div><div className="text-xs text-slate-500">校验数据来源</div><div className="mt-1 font-medium">固定真题版本快照</div></div></div>
        </div>
      </div>

      <section className="mb-4 rounded-lg border border-slate-200 bg-white p-5 shadow-sm"><div className="mb-4 flex items-center justify-between"><h2 className="font-semibold text-slate-900">本次结果</h2><span className="text-xs text-slate-500">单次作答口径，不与其他来源重复累计</span></div><div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">{resultCard("作答进度", `${submission.progress} 题`)}{resultCard("得分", submission.score == null ? "—" : `${submission.score} 分`)}{resultCard("正确题数", `${correctCount} 题`, "text-emerald-600")}{resultCard("错误题数", `${wrongCount} 题`, "text-red-500")}{resultCard("作答用时", `${submission.durationMinutes ?? 0} 分钟`)}{resultCard("判分 / 复核状态", "系统已判分")}</div></section>

      <section className="mb-4 rounded-lg border border-slate-200 bg-white p-5 shadow-sm"><div className="mb-4 flex items-center justify-between"><h2 className="font-semibold text-slate-900">同步追踪</h2><span className="text-xs text-slate-500">统一记录同步至后台、老师端 Pad、学员端小程序</span></div><div className="grid grid-cols-1 gap-3 md:grid-cols-3">{detail.syncRecords.map((record) => <div key={record.name} className="rounded-md border border-emerald-200 bg-emerald-50 p-4"><div className="flex items-center gap-2 font-medium text-emerald-800"><Cloud size={16} />{record.name} · {record.status}</div><div className="mt-2 text-xs text-emerald-700">更新时间 {record.updatedAt ? formatDateTime(record.updatedAt) : "-"}</div><div className="mt-1 text-xs text-emerald-700">数据口径：{record.source}</div></div>)}</div></section>

      <section className="rounded-lg border border-slate-200 bg-white shadow-sm"><div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4"><div><h2 className="font-semibold text-slate-900">逐题作答清单</h2><div className="mt-1 text-xs text-slate-500">显示 {questions.length} / {detail.questions.length} 题 · 试卷编号 {paper.paperCode} · {paper.paperVersion}</div></div><div className="flex flex-wrap gap-2"><AntSelect value={questionResult} options={[{ label: "全部结果", value: "ALL" }, { label: "正确", value: "CORRECT" }, { label: "错误", value: "WRONG" }]} onChange={setQuestionResult} style={{ width: 120 }} /><Input allowClear prefix={<Search size={15} />} value={questionKeyword} onChange={(event) => setQuestionKeyword(event.target.value)} placeholder="搜索题目或考点" style={{ width: 210 }} /><Button icon={<RotateCcw size={15} />} onClick={() => { setQuestionKeyword(""); setQuestionResult("ALL"); }}>重置</Button></div></div>
        <div className="overflow-x-auto"><table className="min-w-[1260px] w-full text-left text-sm"><thead className="bg-slate-50 text-xs text-slate-600"><tr><th className="px-4 py-3">题号</th><th className="px-4 py-3">题目 / 题型</th><th className="px-4 py-3">现场判定</th><th className="px-4 py-3">学员答案</th><th className="px-4 py-3">标准答案</th><th className="px-4 py-3">判定依据</th><th className="px-4 py-3">考点与后续</th></tr></thead><tbody className="divide-y divide-slate-100">{questions.map((item) => <tr key={item.questionCode} className="align-top"><td className="px-4 py-4 font-semibold">{item.questionNo}</td><td className="max-w-[360px] px-4 py-4"><div className="font-medium text-slate-900">{item.title}（第 {item.questionNo} 题）</div><div className="mt-1 text-xs text-slate-500">{questionTypeText(item.questionType)} · {item.questionCode} · {item.score} 分</div></td><td className="px-4 py-4">{item.isCorrect ? <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-1 text-xs text-emerald-700"><CheckCircle2 size={13} />正确</span> : <span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2 py-1 text-xs text-red-600"><XCircle size={13} />错误</span>}</td><td className={`min-w-[180px] rounded-md px-4 py-4 ${item.isCorrect ? "text-emerald-700" : "text-red-600"}`}>{answerText(item.studentAnswer, item.options)}</td><td className="min-w-[180px] px-4 py-4 text-slate-700">{answerText(item.correctAnswer, item.options)}</td><td className="min-w-[220px] px-4 py-4 text-xs text-slate-500">答案与锁定版本标准答案{item.isCorrect ? "一致" : "不一致"}。</td><td className="min-w-[190px] px-4 py-4"><div className="font-medium text-slate-700">{item.questionType === "ANSWER" ? "作答规范与评分要点" : "重点知识与易错点"}</div><div className="mt-1 text-xs text-slate-500">已掌握，本次不加入错题</div></td></tr>)}</tbody></table>{questions.length === 0 ? <div className="py-12 text-center text-slate-500">没有匹配的题目</div> : null}</div>
      </section>
    </div>
  );
}

export default TrueExamSubmissionDetailPage;
