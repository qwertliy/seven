import { useMemo } from "react";
import { Button, message, Space } from "antd";
import {
  ArrowLeft,
  ArrowRight,
  BarChart3,
  BookOpen,
  CheckCircle2,
  ChevronRight,
  ClipboardCheck,
  Clock3,
  Cloud,
  FileText,
  ListChecks,
  Mic,
  Send,
  Settings2,
  Tablet,
  Users,
} from "lucide-react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import PageHeader from "@/components/PageHeader";
import StatusTag from "@/components/StatusTag";
import { mockExamTasks, type MockExamTask } from "@/pages/education/mockExam/data";
import "./index.css";

type LocationState = { task?: MockExamTask };

const questionCards = [
  { no: "第1题", type: "必答题", title: "报警阀组识别", code: "REQ-VALVE-IDENTIFY", points: "报警阀、信号蝶阀、压力开关", target: "90秒" },
  { no: "第2题", type: "必答题", title: "末端试水与压力记录", code: "REQ-TERMINAL-TEST", points: "开启、压力、关闭、复位", target: "75秒" },
  { no: "第3题", type: "随机抽题", title: "控制柜手动启停消防水泵", code: "RND-PUMP-MANUAL", points: "手动、启停、运行反馈", target: "60秒" },
  { no: "第4题", type: "随机抽题", title: "主备泵切换", code: "RND-PUMP-SWITCH", points: "故障确认、备泵、反馈", target: "50秒" },
  { no: "第5题", type: "随机抽题", title: "手动/自动状态切换", code: "RND-AUTO-MANUAL", points: "现场恢复、自动状态、联动反馈", target: "45秒" },
];

const speechSteps = [
  ["1. AI 模拟人声读题", "按当前题完整播报题干，支持重新播放。"],
  ["2. 展示作答信息", "同步展示题目、选项和语音回答区，留出理解时间。"],
  ["3. 提示音后开始", "播放“滴”声并显示明确标识，再开启录音计时。"],
  ["4. 语音识别作答", "保留原始录音、转写文本、置信度和实际用时。"],
  ["5. AI 判定并下一题", "按答案与考点规则自动判定，正常结果直接进入下一题。"],
];

function DetailCard({ title, icon, action, children, className = "" }: { title: string; icon: React.ReactNode; action?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <section className={`mock-detail-card ${className}`}>
      <div className="mock-detail-card-header">
        <div className="mock-detail-card-title">{icon}<span>{title}</span></div>
        {action}
      </div>
      <div className="mock-detail-card-body">{children}</div>
    </section>
  );
}

function MockExamDetailPage() {
  const navigate = useNavigate();
  const { id } = useParams();
  const location = useLocation();
  const state = location.state as LocationState | null;
  const task = useMemo(
    () => state?.task ?? mockExamTasks.find((item) => String(item.id) === id) ?? mockExamTasks[1],
    [id, state?.task],
  );

  const publish = () => message.success("模考发布设置已保存");

  return (
    <div className="prototype-page-shell mock-detail-page">
      <PageHeader
        title="模考详情"
        actions={
          <Space>
            <Button icon={<Tablet size={16} />} onClick={() => navigate("/education/mock-exams/teacher-pad")}>老师 PAD</Button>
            <Button icon={<Tablet size={16} />} onClick={() => navigate("/education/mock-exams/student-pad")}>学生 PAD</Button>
          </Space>
        }
      />

      <div className="mock-detail-breadcrumb"><Button type="link" icon={<ArrowLeft size={16} />} onClick={() => navigate("/education/mock-exams/tasks")}>返回</Button><ChevronRight size={14} /><span>模考任务</span><ChevronRight size={14} /><strong>模考详情</strong></div>

      <section className="mock-detail-hero">
        <div className="mock-detail-hero-title">{task.mode === "TEACHER_PAD" ? "末端试水系统 · 单元实操模拟考试" : task.name}</div>
        <div className="mock-detail-hero-subtitle"><StatusTag variant="info" label="单元实操模考" /> 老师 Pad 组织考试 · 学生 Pad 现场作答与学习</div>
        <div className="mock-detail-hero-meta">
          <span><BookOpen size={17} /> 消防设施操作员（中级·监控方向）</span>
          <span><Clock3 size={17} /> 考试时长：35分钟</span>
          <span><Users size={17} /> 测评人次：3,568</span>
          <span><BarChart3 size={17} /> 通过率：68.5%</span>
        </div>
      </section>

      <DetailCard title="本场考试端侧协作" icon={<Users size={18} color="#2563eb" />} action={<span className="mock-detail-online">27/28 台学生 PAD 在线</span>}>
        <div className="mock-detail-flow-grid">
          {["1. 老师组织开考", "2. 学生 PAD 逐题作答", "3. 系统逐题自动判定", "4. 整场结果同步"].map((title, index) => (
            <div className="mock-detail-flow-item" key={title}><strong>{title}</strong><p>{["核对学员、设备和本场 2 道必答题、3 道随机抽题的组卷快照。", "每道题依次完成 AI 读题、查看题目与选项、提示音后语音作答。", "识别语音并按答案和考点规则判对错；正常题直接进入下一题。", "结束后汇总必答、随机题、作答节奏和知识点，同步后台、老师端与学员小程序。"][index]}</p>{index < 3 ? <ArrowRight className="mock-detail-flow-arrow" size={16} /> : null}</div>
          ))}
        </div>
      </DetailCard>

      <div className="mock-detail-columns">
        <div className="mock-detail-main-column">
          <DetailCard title="本场组题规则" icon={<ClipboardCheck size={18} color="#2563eb" />} action={<span className="mock-detail-pill success">发布并绑定后锁定题目快照</span>}>
            <div className="mock-detail-rule-stats"><div><b>2题</b><span>必答题 · 全部通过</span></div><div><b>3题</b><span>从8题池随机抽取</span></div><div><b>5题</b><span>逐题语音作答</span></div></div>
            <ul className="mock-detail-bullets"><li>必答题固定进入本场，属于核心能力门禁；任一必答题未通过则本场未通过。</li><li>随机题从本任务已发布题池抽取，绑定学员时锁定题目、顺序和规则版本。</li><li>每题保存录音、提示音、原始语音、转写、AI 判定、知识点及目标/实际用时。</li></ul>
          </DetailCard>

          <DetailCard title="学生 Pad 模拟题目结构" icon={<ListChecks size={18} color="#2563eb" />} action={<span className="mock-detail-pill success">2道必答题 + 3道随机抽题</span>}>
            <div className="mock-detail-notice-grid"><div className="danger">必答题：本场固定出现，属于必须通过的核心题；任一必答题未通过，整场结果标记“必答未通过”。</div><div className="info">随机抽题：开考时从对应考点池随机抽取，生成本次组卷快照，确保结果可追溯。</div></div>
            <div className="mock-detail-question-grid">{questionCards.map((item) => <div className="mock-detail-question" key={item.code}><div className="mock-detail-question-head"><strong>{item.no}</strong><span className={item.type === "必答题" ? "required" : "random"}>{item.type}</span></div><h4>{item.title}</h4><p>题目编号：{item.code}</p><p>考点：{item.points}</p><p>辅助目标：{item.target}</p></div>)}</div>
          </DetailCard>

          <DetailCard title="学生 Pad 逐题语音作答流程" icon={<Mic size={18} color="#2563eb" />} action={<span className="mock-detail-pill warning">系统正常判定 · 老师仅复核异常</span>}>
            <div className="mock-detail-flow-grid speech">{speechSteps.map(([title, text], index) => <div className="mock-detail-flow-item" key={title}><strong>{title}</strong><p>{text}</p>{index < speechSteps.length - 1 ? <ArrowRight className="mock-detail-flow-arrow" size={16} /> : null}</div>)}</div>
            <div className="mock-detail-speech-table"><div className="table-row table-head"><span>题号</span><span>题目类型</span><span>AI 判定依据</span><span>辅助目标时长</span><span>完成后动作</span></div>{questionCards.map((item, index) => <div className="table-row" key={item.code}><span>{index + 1}</span><span><span className={item.type === "必答题" ? "mock-detail-tag required" : "mock-detail-tag random"}>{item.type}</span></span><span>原始语音 + ASR 转写 + {index < 2 ? "标准答案 + 必过考点" : "抽题快照 + 考点规则"}</span><span>{item.target}</span><span>{index < 4 ? `系统判定后进入第${index + 2}题` : "生成整场结果与知识点"}</span></div>)}</div>
            <div className="mock-detail-alert"><Clock3 size={17} />逾时成长仅用于辅助评估与训练节奏。系统记录每题目标时长和实际用时，不直接改变题目对错，也不替代必答题、标准答案和考点规则。</div>
            <div className="mock-detail-muted">异常复核边界：ASR 失败、低置信度、规则冲突或设备/录音异常才进入老师 Pad 复核；其余题目以系统自动判定为正式结果。老师修正后保留原判定、修正依据与操作日志。</div>
          </DetailCard>
        </div>

        <div className="mock-detail-side-column">
          <DetailCard title="评分配置" icon={<Settings2 size={18} color="#2563eb" />}>
            <div className="mock-detail-score-grid"><div><b>100</b><span>本场满分</span></div><div><b>60</b><span>总分及格线</span></div><div><b>2/2</b><span>必答通过门槛</span></div><div><b>3</b><span>随机抽题数</span></div></div>
            <h4>整场通过规则</h4><div className="mock-detail-field">总分 ≥ 60，且 2 道必答题全部通过</div><h4>逾题节奏目标</h4><p className="mock-detail-copy">90秒 → 75秒 → 60秒 → 50秒 → 45秒（仅辅助评估）</p>
          </DetailCard>

          <DetailCard title="薄弱知识点与推荐练习" icon={<BookOpen size={18} color="#2563eb" />}>
            <p className="mock-detail-copy">成绩报告按系统大类聚合展示系统判定（异常题复核后）的薄弱知识点与推荐练习：</p>
            {[['自动喷水灭火系统 · 报警阀组识别', 52, '专项练习：专项练习 12 题'], ['火灾自动报警系统 · 控制器消音/复位', 64, '推荐练习：章节测验 8 题'], ['防排烟系统及防火分隔设施', 78, '推荐练习：真题模拟 6 题']].map(([label, value, link]) => <div className="mock-detail-weak" key={String(label)}><div><span>{label}</span><b>{`掌握 ${value}%`}</b></div><div className="mock-detail-progress"><span style={{ width: `${value}%` }} /></div><a href="#practice" onClick={(event) => { event.preventDefault(); message.info(String(link)); }}>{link} <ChevronRight size={14} /></a></div>)}
          </DetailCard>

          <DetailCard title="讲评与结果同步" icon={<Cloud size={18} color="#2563eb" />}>
            {[['逐题作答旁', '学生只看当前题、选项和作答空间；提示音后开始录音，不提前展示答案或考点命中规则。'], ['每题自动判定后', '保存题目类型、选题记录、提示音、原始语音、转写、目标/实际用时，判定后进入下一题。'], ['整场结束后', '汇总必答通过数、随机题表现、答题节奏、总成绩和知识点，直接同步后台、老师端和学生小程序。'], ['仅异常进入老师复核', '系统正常判定无需老师题确认；复核修正后更新各端，并保留原始判定和修正日志。']].map(([title, text], index) => <div className="mock-detail-sync-item" key={title}><CheckCircle2 size={18} color={index === 3 ? "#f59e0b" : "#16a34a"} /><div><strong>{title}</strong><p>{text}</p></div></div>)}
          </DetailCard>

          <DetailCard title="发布设置" icon={<Send size={18} color="#2563eb" />}>
            <h4>开放范围（班级 / 学员 / SKU 多选）</h4><div className="mock-detail-chips"><span><Users size={14} />班级：消操中级监控 7月周末班 ×</span><span><Users size={14} />学员：张三 ×</span><span><FileText size={14} />SKU：消操中级监控·冲刺班 ×</span><button type="button" onClick={() => message.info("打开范围选择器")}>＋ 添加</button></div><p className="mock-detail-copy">范围预览名单：去重后 <b>41 人</b> <a href="#students" onClick={(event) => { event.preventDefault(); message.info("名单预览功能"); }}>查看名单</a></p>
            <div className="mock-detail-form-item"><label>开始时间</label><div>2026-07-05 09:00</div></div><div className="mock-detail-form-item"><label>截止时间</label><div>2026-07-12 21:00</div></div><div className="mock-detail-form-item"><label>可作答次数（每任务）</label><div>1</div><small>默认 1 次；需要复练时由老师在成绩记录中安排。</small></div>
            {["ASR、判定规则或设备异常自动进入老师复核", "逐题系统自动判定，正常结果直接进入下一题", "整场结果自动同步；异常修正后更新全部终端"].map((text) => <label className="mock-detail-switch" key={text}><input type="checkbox" defaultChecked /><span>{text}</span></label>)}
            <div className="mock-detail-publisher">发布人：张老师（自动取当前登录人）</div><Button type="primary" block icon={<Send size={16} />} onClick={publish}>发布模考</Button>
          </DetailCard>
        </div>
      </div>
    </div>
  );
}

export default MockExamDetailPage;
