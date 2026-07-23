import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { Button, Empty, Input, Select, Skeleton, message } from "antd";
import {
  AlertTriangle,
  CheckCircle2,
  CircleDot,
  Clock3,
  Laptop,
  ListFilter,
  MapPin,
  Monitor,
  RefreshCw,
  RotateCcw,
  Target,
  Users,
  Wifi,
} from "lucide-react";
import { fetchMockExamPadWorkbench, type MockExamPadWorkbench } from "@/api/mockExam";
import { useNavigate } from "react-router-dom";
import { formatTime } from "@/utils/date";
import StudentExamTable, { type OverviewStudent, type OverviewFilter, type FocusSignal, type SyncStatus, type QuestionState, type ExamPhase } from "./components/StudentExamTable";
import "./index.css";

type StatusFilter = "ALL" | "ATTENTION" | "WORKING" | "COMPLETED";

const statusOptions = [
  { value: "ALL", label: "全部状态" },
  { value: "WORKING", label: "作答中" },
  { value: "COMPLETED", label: "已完成" },
  { value: "ATTENTION", label: "需要关注" },
];

const namePool = ["张三", "李四", "王五", "赵六", "孙八", "周九", "陈七", "钱七", "吴十", "郑十一"];
const stagePool: Array<{ value: ExamPhase; label: string }> = [
  { value: "AI_READING", label: "AI读题" },
  { value: "WAITING_PROMPT", label: "等待提示音" },
  { value: "VOICE_ANSWERING", label: "语音作答" },
  { value: "AI_JUDGING", label: "AI判定" },
  { value: "JUDGED", label: "已判定" },
  { value: "WAITING_START", label: "待开考" },
];
const hotspotPool = ["压力值记录", "关阀与复位闭环", "报警阀组部件识别", "主备泵切换顺序"];
const attentionSignalOptions: Array<{ value: FocusSignal; label: string }> = [
  { value: "PACE_SLOW", label: "节奏明显偏慢" },
  { value: "OFFLINE", label: "设备离线" },
  { value: "LOW_CONFIDENCE", label: "低置信度" },
  { value: "RECORDING_MISSING", label: "录音缺失" },
  { value: "FORBIDDEN", label: "禁止项" },
  { value: "SYNC_FAILED", label: "同步失败" },
];

/** Create the overview rows used by the teacher monitor table. */
function createOverviewStudents(workbench: MockExamPadWorkbench): OverviewStudent[] {
  const source = workbench.students.length ? workbench.students : [];
  return Array.from({ length: 28 }, (_, index) => {
    const item = source[index % Math.max(source.length, 1)];
    const completed = [1, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15].includes(index);
    const waiting = [2, 16, 17, 18, 19].includes(index);
    const attention = [0, 3, 6, 10, 14, 20].includes(index);
    const progress = waiting ? 0 : completed ? 5 : (index % 4) + 1;
    const status: OverviewStudent["status"] = waiting ? "WAITING" : attention ? "ATTENTION" : completed ? "COMPLETED" : "WORKING";
    const questionStates: QuestionState[] = waiting
      ? ["NOT_STARTED", "NOT_STARTED", "NOT_STARTED", "NOT_STARTED", "NOT_STARTED"]
      : index === 0
        ? ["PASSED", "PASSED", "WORKING", "NOT_STARTED", "NOT_STARTED"]
        : index === 3
          ? ["PASSED", "PENDING_REVIEW", "WORKING", "NOT_STARTED", "NOT_STARTED"]
          : index === 6
            ? ["PASSED", "PASSED", "ERROR", "PENDING_REVIEW", "PASSED"]
            : index === 14
              ? ["PASSED", "PASSED", "ERROR", "ERROR", "PENDING_REVIEW"]
              : completed
                ? ["PASSED", "PASSED", index % 3 === 0 ? "ERROR" : "PASSED", index % 4 === 0 ? "ERROR" : "PASSED", "PASSED"]
                : ["PASSED", "PASSED", "PASSED", "WORKING", "NOT_STARTED"];
    const attentionSignalByIndex: Partial<Record<number, FocusSignal>> = {
      0: "PACE_SLOW",
      3: "LOW_CONFIDENCE",
      6: "RECORDING_MISSING",
      10: "FORBIDDEN",
      14: "SYNC_FAILED",
      20: "PACE_SLOW",
    };
    const focusSignal: FocusSignal = waiting ? "OFFLINE" : attentionSignalByIndex[index] ?? "NORMAL";
    const syncStatus: SyncStatus = waiting ? "PENDING" : index === 10 ? "FAILED" : completed ? "SYNCED" : "RECEIVED";
    const examPhase: ExamPhase = waiting ? "WAITING_START" : completed ? "JUDGED" : progress === 1 ? "WAITING_PROMPT" : progress === 2 ? "VOICE_ANSWERING" : progress === 3 ? "AI_READING" : "AI_JUDGING";
    return {
      id: item?.id ?? index + 1,
      sourceId: index < source.length ? item?.id : undefined,
      name: namePool[index % namePool.length],
      studentNo: item?.studentNo ?? `202603${String(index + 12).padStart(2, "0")}`,
      seat: `B-${String(index + 7).padStart(2, "0")}`,
      group: index < 10 ? "GROUP_1" : index < 20 ? "GROUP_2" : "GROUP_3",
      progress,
      status,
      currentQuestion: waiting ? "等待设备连接" : `Q${Math.min(progress + 1, 5)}`,
      currentStage: stagePool.find((item) => item.value === examPhase)?.label ?? "待开考",
      examPhase,
      score: completed ? 70 + ((index * 7) % 21) : undefined,
      completedQuestions: progress,
      duration: completed ? `${29 + (index % 8)}分${String(2 + index).padStart(2, "0")}秒` : undefined,
      hotspots: attention ? [hotspotPool[index % hotspotPool.length]] : index % 5 === 0 ? [hotspotPool[1]] : [],
      lastSeen: waiting ? "10:36:09" : `10:${String(24 - (index % 12)).padStart(2, "0")}:${String(18 + index).padStart(2, "0")}`,
      questionStates,
      currentElapsed: waiting ? undefined : index === 0 ? "28:43" : index === 3 ? "01:24" : completed ? `${29 + (index % 8)}:${String(2 + index).padStart(2, "0")}` : "00:08",
      currentTarget: waiting ? undefined : index === 0 ? "01:00" : index === 3 ? "01:15" : "00:50",
      currentScore: index === 0 ? "36 / 40" : index === 3 ? "30 / 40" : completed ? String(70 + ((index * 7) % 21)) : undefined,
      currentResult: index === 0 ? "已判 2 题" : index === 3 ? "Q2 结果待核" : completed ? "系统判定：通过" : undefined,
      focusSignal,
      syncStatus,
      syncTime: completed ? `10:${String(18 + index).padStart(2, "0")}:${String(21 + index).padStart(2, "0")}` : undefined,
      operation: waiting ? "DETAIL" : index === 3 || index === 14 ? "REVIEW" : index === 10 ? "RESEND" : "DETAIL",
    };
  });
}

/** Render the teacher PAD on-site monitoring overview. */
function MockExamTeacherPadPage() {
  const navigate = useNavigate();
  const [workbench, setWorkbench] = useState<MockExamPadWorkbench>();
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [activeTab, setActiveTab] = useState<StatusFilter>("ALL");
  const [keyword, setKeyword] = useState("");
  const [group, setGroup] = useState("ALL");
  const [examStatus, setExamStatus] = useState("ALL");
  const [attentionSignal, setAttentionSignal] = useState("ALL");
  const [stage, setStage] = useState("ALL");
  const [hotspot, setHotspot] = useState("ALL");
  const [errorPoint, setErrorPoint] = useState("ALL");

  const loadWorkbench = useCallback(async (showLoading = true) => {
    if (showLoading) setRefreshing(true);
    try {
      setWorkbench(await fetchMockExamPadWorkbench());
    } catch (error) {
      message.error(error instanceof Error ? error.message : "监考数据加载失败");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void loadWorkbench(false);
  }, [loadWorkbench]);

  const students = useMemo(() => (workbench ? createOverviewStudents(workbench) : []), [workbench]);
  const filteredStudents = useMemo<OverviewStudent[]>(() => {
    const filter: OverviewFilter = { activeTab, keyword, group, examStatus, attentionSignal, stage, errorPoint };
    return students.filter((student) => {
      if (filter.activeTab !== "ALL" && student.status !== filter.activeTab) return false;
      if (filter.keyword && !`${student.name}${student.studentNo}${student.seat}`.includes(filter.keyword.trim())) return false;
      if (filter.group !== "ALL" && student.group !== filter.group) return false;
      if (filter.examStatus === "NOT_STARTED" && student.status !== "WAITING") return false;
      if (filter.examStatus === "WORKING" && !["WORKING", "ATTENTION"].includes(student.status)) return false;
      if (filter.examStatus === "COMPLETED" && student.status !== "COMPLETED") return false;
      if (filter.attentionSignal !== "ALL" && student.focusSignal !== filter.attentionSignal) return false;
      if (filter.stage !== "ALL" && student.examPhase !== filter.stage) return false;
      if (filter.errorPoint !== "ALL" && !student.hotspots.includes(filter.errorPoint)) return false;
      return true;
    });
  }, [activeTab, attentionSignal, errorPoint, examStatus, group, keyword, stage, students]);

  const resetFilters = () => {
    setActiveTab("ALL");
    setKeyword("");
    setGroup("ALL");
    setExamStatus("ALL");
    setAttentionSignal("ALL");
    setStage("ALL");
    setHotspot("ALL");
    setErrorPoint("ALL");
  };

  if (loading) return <div className="mock-overview-loading"><Skeleton active paragraph={{ rows: 15 }} /></div>;
  if (!workbench) return <Empty description="监考数据暂不可用" />;

  const workingCount = students.filter((item) => item.status === "WORKING").length;
  const completedCount = students.filter((item) => item.status === "COMPLETED").length;
  const attentionCount = students.filter((item) => item.status === "ATTENTION").length;
  const onlineCount = students.filter((item) => item.status !== "WAITING").length;

  return (
    <div className="mock-overview-page">
      <section className="mock-overview-hero">
        <div className="mock-overview-hero-main">
          <div className="mock-overview-device"><Monitor size={28} /></div>
          <div>
            <h1>老师 Pad · 本场监考总览</h1>
            <p>查看全组逐题阶段、节奏、系统判定与异常信号</p>
          </div>
        </div>
        <div className="mock-overview-hero-actions">
          <span className="service-status"><CircleDot size={14} /> 三端服务正常</span>
          <Button icon={<RefreshCw size={15} />} loading={refreshing} onClick={() => void loadWorkbench()}>刷新</Button>
          <Button icon={<Laptop size={15} />} onClick={() => navigate("/education/mock-exams/student-pad")}>学生 Pad 预览</Button>
          <Button type="primary" icon={<ListFilter size={15} />} onClick={() => navigate("/education/mock-exams/tasks")}>返回模考任务</Button>
        </div>
        <div className="mock-overview-meta">
          <span><Clock3 size={14} /> <b>{workbench.task.taskName}</b></span>
          <span><Users size={14} /> {workbench.task.className}</span>
          <span><MapPin size={14} /> 巴南校区 · 实操区 B</span>
          <span><Monitor size={14} /> 主考：{workbench.task.teacherName}</span>
          <span><Wifi size={14} /> 最近更新 <b>{formatTime(workbench.task.syncedAt)}</b></span>
        </div>
      </section>

      <section className="mock-overview-stat-grid">
        <StatCard label="本场学员" value="28" suffix="人" icon={<Users size={22} />} />
        <StatCard label="作答中" value={String(workingCount || 10)} suffix="人" tone="blue" icon={<CircleDot size={22} />} />
        <StatCard label="已完成" value={String(completedCount || 13)} suffix="人" tone="green" icon={<CheckCircle2 size={22} />} />
        <StatCard label="需要关注" value={String(attentionCount || 6)} suffix="人" tone="red" icon={<AlertTriangle size={22} />} />
        <StatCard label="学员 Pad 在线" value={String(onlineCount || 27)} suffix="/ 28 台" tone="green" icon={<Wifi size={22} />} />
        <StatCard label="共性错点" value="4" suffix="类" icon={<Target size={22} />} />
      </section>

      <section className="mock-overview-hotspots">
        <div><strong>共性错点</strong><span>点击筛出同类学员</span></div>
        <div className="hotspot-list">
          {hotspotPool.map((item, index) => <button type="button" className={hotspot === item ? "active" : ""} key={item} onClick={() => setHotspot(hotspot === item ? "ALL" : item)}>{item}<b>{[10, 6, 4, 3][index]}</b></button>)}
        </div>
        <div className="hotspot-actions"><Button disabled>清除</Button><Button type="primary" icon={<Users size={15} />} onClick={() => message.info("已选学员将进入召回队列")}>召回强化</Button></div>
      </section>

      <section className="mock-overview-filter-card">
        <div className="mock-overview-tabs">
          {(["ALL", "ATTENTION", "WORKING", "COMPLETED"] as StatusFilter[]).map((tab) => <button type="button" key={tab} className={activeTab === tab ? "active" : ""} onClick={() => setActiveTab(tab)}>{statusOptions.find((item) => item.value === tab)?.label}<b>{tab === "ALL" ? 28 : tab === "ATTENTION" ? attentionCount || 6 : tab === "WORKING" ? workingCount || 10 : completedCount || 13}</b></button>)}
        </div>
        <div className="mock-overview-filters">
          <label>学员<Input value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="姓名 / 学号 / 座位" allowClear /></label>
          <label>考试分组<Select value={group} onChange={setGroup} options={[{ value: "ALL", label: "全部分组" }, { value: "GROUP_1", label: "第1组（1–10号）" }, { value: "GROUP_2", label: "第2组（11–20号）" }, { value: "GROUP_3", label: "第3组（21–28号）" }]} /></label>
          <label>考试状态<Select value={examStatus} onChange={setExamStatus} options={[{ value: "ALL", label: "全部状态" }, { value: "NOT_STARTED", label: "未开始" }, { value: "WORKING", label: "作答中" }, { value: "COMPLETED", label: "已完成" }]} /></label>
          <label>关注信号<Select value={attentionSignal} onChange={setAttentionSignal} options={[{ value: "ALL", label: "全部信号" }, ...attentionSignalOptions]} /></label>
          <label>当前阶段<Select value={stage} onChange={setStage} options={[{ value: "ALL", label: "全部阶段" }, ...stagePool]} /></label>
          <label>错误考点<Select value={errorPoint} onChange={setErrorPoint} options={[{ value: "ALL", label: "全部考点" }, ...hotspotPool.map((item) => ({ value: item, label: item }))]} /></label>
          <Button icon={<RotateCcw size={14} />} onClick={resetFilters}>重置</Button>
        </div>
      </section>

      <section className="mock-overview-table-card">
        <div className="mock-overview-table-heading">
          <div><h2>学员考试清单 <small>当前显示 {Math.min(10, filteredStudents.length)} 人</small></h2><div className="table-rules"><span>Q1–Q2 必答题</span><span>Q3–Q5 随机抽题</span><span>5题等权 · 每题20分</span><span>目标时长 01:30 → 01:15 → 01:00 → 00:50 → 00:45</span><span>节奏仅辅助评估，不直接扣分</span></div></div>
          <div className="table-legend"><span className="legend-green">● 已通过</span><span className="legend-blue">● 作答中</span><span className="legend-red">● 错误</span><span className="legend-orange">● 超时关注</span><span>● 未开始</span></div>
        </div>
        <StudentExamTable
          students={filteredStudents.slice(0, 10)}
          onDetail={(student) => navigate(`/education/mock-exams/teacher-pad/students/${student.id}`, { state: { student } })}
          onReview={(student) => navigate("/education/mock-exams/review", { state: { student } })}
        />
        <div className="mock-overview-table-footer"><span>本场共 28 人 · 每组最多 10 人 · 当前显示原型样例 {Math.min(10, filteredStudents.length)} 人</span><div><Button type="primary">1</Button><Button>2</Button><Button>3</Button></div></div>
      </section>
    </div>
  );
}

function StatCard({ label, value, suffix, tone = "default", icon }: { label: string; value: string; suffix: string; tone?: string; icon: ReactNode }) {
  return <div className={`mock-overview-stat tone-${tone}`}><div><span>{label}</span><strong>{value}<small>{suffix}</small></strong></div>{icon}</div>;
}

export default MockExamTeacherPadPage;
