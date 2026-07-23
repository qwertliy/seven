import { type ReactNode } from "react";
import { Button, Input, Space, Switch, type TableColumnsType } from "antd";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ClipboardCheck,
  Clock3,
  Cloud,
  FileText,
  Laptop,
  ListChecks,
  Mic,
  Send,
  Settings2,
  Tablet,
  Users,
} from "lucide-react";
import { useNavigate } from "react-router-dom";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import PermissionControl from "@/components/auth/PermissionControl";
import { type MockExamTask } from "@/pages/education/mockExam/data";
import "./index.css";

type PracticalTaskDetailProps = {
  task: MockExamTask;
};

const practicalQuestionCards = [
  { no: "第1题", type: "必答题", title: "识别末端试水装置并说明组件作用", code: "MPAD-MON-Q001", points: "末端试水装置组成、水流指示器反馈", target: "90 秒" },
  { no: "第2题", type: "必答题", title: "口述压力开关动作后的联锁启动流程", code: "MPAD-MON-Q002", points: "压力开关联锁、消防泵启动反馈", target: "75 秒" },
  { no: "第3题", type: "随机题", title: "在 2D 场景图上指认信号蝶阀和报警阀组", code: "MPAD-MON-Q003", points: "热点指认、设备状态判断", target: "60 秒" },
  { no: "第4题", type: "随机题", title: "根据报警主机反馈判断当前处置步骤", code: "MPAD-MON-Q004", points: "火警处置流程、主机复位闭环", target: "50 秒" },
  { no: "第5题", type: "随机题", title: "完成试水恢复并口述后续巡查要点", code: "MPAD-MON-Q005", points: "末端试水恢复、阀门状态监控", target: "45 秒" },
];

const practicalSpeechSteps = [
  ["老师 Pad 发起", "老师核对学员、设备、场景图和题目快照后发起考试。"],
  ["学生 Pad 接题", "学生端只展示当前题、场景图、热点区域和语音作答入口。"],
  ["AI 读题提示", "系统播报题干与作答要求，提示音结束后开始记录作答。"],
  ["学生语音作答", "保存原始录音、ASR 转写、热点点击和每题实际用时。"],
  ["系统初评同步", "正常题直接生成判定，低置信度或禁止项进入老师复核。"],
];

const practicalStudentRows = [
  { studentId: 15001, name: "张三", seat: "B-07", progress: "3 / 5", phase: "语音作答", result: "进行中", focus: "节奏偏慢", sync: "后台已接收" },
  { studentId: 15002, name: "李四", seat: "B-08", progress: "5 / 5", phase: "已判定", result: "86 分 · 通过", focus: "无异常", sync: "三端一致" },
  { studentId: 15003, name: "王五", seat: "B-09", progress: "0 / 5", phase: "待开考", result: "未开始", focus: "设备待连接", sync: "等待同步" },
  { studentId: 15004, name: "赵六", seat: "B-10", progress: "2 / 5", phase: "AI判定", result: "Q2 待复核", focus: "低置信度", sync: "初评已同步" },
  { studentId: 15005, name: "孙八", seat: "B-11", progress: "5 / 5", phase: "已判定", result: "74 分 · 通过", focus: "录音缺失 1", sync: "待复核后更新" },
];

function DetailCard({ title, icon, action, children }: { title: string; icon: ReactNode; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="mock-practical-card">
      <div className="mock-practical-card-head">
        <div className="mock-practical-card-title">{icon}{title}</div>
        {action}
      </div>
      <div className="mock-practical-card-body">{children}</div>
    </section>
  );
}

/** Render the teacher and student PAD practical mock-exam detail workspace. */
function PracticalTaskDetail({ task }: PracticalTaskDetailProps) {
  const navigate = useNavigate();
  const studentColumns: TableColumnsType<(typeof practicalStudentRows)[number]> = [
    {
      title: "学员",
      dataIndex: "name",
      width: 120,
      render: (_, item) => (
        <StudentProfilePopover
          studentId={item.studentId}
          name={item.name}
          trigger={(open) => <button type="button" className="mock-practical-student" onClick={open}>{item.name}</button>}
        />
      ),
    },
    { title: "座位", dataIndex: "seat", width: 90 },
    { title: "进度", dataIndex: "progress", width: 110 },
    { title: "当前阶段", dataIndex: "phase", width: 130, render: (value: string) => <span className="mock-practical-phase">{value}</span> },
    { title: "结果", dataIndex: "result", width: 160 },
    { title: "关注信号", dataIndex: "focus", width: 150 },
    { title: "同步状态", dataIndex: "sync", width: 170 },
  ];

  return (
    <div className="prototype-page-shell mock-practical-page">
      <PageHeader
        title={
          <div>
            <div className="mock-theory-breadcrumb">模考任务 <ArrowRight size={14} /> 模考详情</div>
            <div className="mock-practical-title-row">
              <Button icon={<ArrowLeft size={16} />} onClick={() => navigate("/education/mock-exams/tasks")}>返回</Button>
              <strong>模考详情</strong>
            </div>
          </div>
        }
        actions={
          <Space wrap>
            <PermissionControl permission="education:mock-exam-pad:menu">
              <Button icon={<Tablet size={16} />} onClick={() => navigate("/education/mock-exams/teacher-pad")}>老师 PAD</Button>
            </PermissionControl>
            <PermissionControl permission="education:mock-exam-pad:student-view">
              <Button icon={<Laptop size={16} />} onClick={() => navigate("/education/mock-exams/student-pad")}>学生 PAD</Button>
            </PermissionControl>
          </Space>
        }
      />

      <section className="mock-practical-hero">
        <div className="mock-practical-hero-copy">
          <h1>{task.id === 2 ? "末端试水系统 · 单元实操模拟考试" : task.name}</h1>
          <div className="mock-practical-hero-sub"><span>单元实操模考</span><span>老师 Pad 组织考试 · 学生 Pad 现场作答与学习</span></div>
          <div className="mock-practical-hero-meta">
            <span><BookOpen size={17} /> 消防设施操作员（中级·监控方向）</span>
            <span><Clock3 size={17} /> 考试时长：{task.durationText.replace(" 分钟", "分钟")}</span>
            <span><Users size={17} /> 测评人次：3,568</span>
            <span><span className="mock-practical-percent">%</span> 通过率：68.5%</span>
          </div>
        </div>
      </section>

      <DetailCard title="本场考试端侧协作" icon={<Users size={18} color="#2563eb" />} action={<span className="mock-practical-pill online">27/28 台学生 PAD 在线</span>}>
        <div className="mock-practical-flow-grid">
          {["老师组织开考", "学生 PAD 逐题作答", "系统逐题自动判定", "整场结果同步"].map((title, index) => (
            <div className="mock-practical-flow-item" key={title}>
              <strong>{index + 1}. {title}</strong>
              <p>{["核对学员、设备和本场 2 道必答题、3 道随机抽题快照。", "每道题依次完成 AI 读题、提示音和语音作答。", "识别语音并按答案与考点规则对错；正常题直接进入下一题。", "结束后汇总成绩、答题节奏和知识点，同步后台、老师端与学员端。"][index]}</p>
              {index < 3 ? <ArrowRight className="mock-practical-flow-arrow" size={16} /> : null}
            </div>
          ))}
        </div>
      </DetailCard>

      <div className="mock-practical-columns">
        <div className="mock-practical-main">
          <DetailCard title="本场组题规则" icon={<ClipboardCheck size={18} color="#2563eb" />} action={<span className="mock-practical-pill info">发布并绑定后锁定题目快照</span>}>
            <div className="mock-practical-rule-notes">
              <div className="required"><strong>必答题：</strong>本场固定出现，属于必须通过的核心题；任一必答题未通过，整场结果标记“必答未通过”。</div>
              <div className="random"><strong>随机抽题：</strong>开考时从对应考点题池随机抽取，生成本次组卷快照，确保结果可追溯。</div>
            </div>
            <div className="mock-practical-question-cards">
              {practicalQuestionCards.map((item) => (
                <article key={item.code} className={item.type === "必答题" ? "required" : "random"}>
                  <div className="mock-practical-question-head"><strong>{item.no}</strong><span>{item.type}</span></div>
                  <h3>{item.title}</h3>
                  <p>题目编号：{item.code}</p><p>考点：{item.points}</p><p>辅助目标：{item.target}</p>
                </article>
              ))}
            </div>
            <ul className="mock-practical-rule-list">
              <li>必答题固定进入本场，属于核心能力门禁；任一必答题未通过则本场未通过。</li>
              <li>随机题从本任务已发布题池抽取，绑定学员时锁定题目、顺序和规则版本。</li>
              <li>每题保存读题、提示音、原始语音、转写、AI 判定、知识点及目标/实际用时。</li>
            </ul>
          </DetailCard>

          <DetailCard title="学生 Pad 逐题语音作答流程" icon={<Mic size={18} color="#2563eb" />} action={<span className="mock-practical-pill warning">系统正常判定 · 老师仅复核异常</span>}>
            <div className="mock-practical-flow-grid speech">
              {practicalSpeechSteps.map(([title, text], index) => (
                <div className="mock-practical-flow-item" key={title}>
                  <strong>{index + 1}. {title}</strong><p>{text}</p>
                  {index < practicalSpeechSteps.length - 1 ? <ArrowRight className="mock-practical-flow-arrow" size={16} /> : null}
                </div>
              ))}
            </div>
            <div className="mock-practical-note-grid">
              <div className="mock-practical-alert"><Clock3 size={17} /><span><strong>逾时：</strong>仅用于辅助评估与训练节奏。系统记录每题目标时长和实际用时，不直接改变题目对错。</span></div>
              <div className="mock-practical-alert neutral"><AlertTriangle size={17} /><span><strong>异常复核边界：</strong>ASR 失败、低置信度、规则冲突或设备/录音异常进入老师 Pad 复核；其余题目由系统自动判定。</span></div>
            </div>
          </DetailCard>

          <DetailCard title="学员现场进度" icon={<ListChecks size={18} color="#2563eb" />} action={<Button size="small" onClick={() => navigate("/education/mock-exams/teacher-pad")}>查看老师 Pad 总览</Button>}>
            <DataTable rowKey="seat" columns={studentColumns} dataSource={practicalStudentRows} pagination={false} />
          </DetailCard>
        </div>

        <div className="mock-practical-side">
          <DetailCard title="评分配置" icon={<Settings2 size={18} color="#2563eb" />}>
            <div className="mock-practical-score-grid"><div><b>100</b><span>本场满分</span></div><div><b>60</b><span>总分及格线</span></div><div><b>2/2</b><span>必答通过门槛</span></div><div><b>3</b><span>随机抽题数</span></div></div>
            <h4>整场通过规则</h4><div className="mock-practical-field">总分 ≥ 60，且 2 道必答题全部通过；出现禁止项时进入老师复核。</div>
          </DetailCard>
          <DetailCard title="逐题节奏目标" icon={<Clock3 size={18} color="#2563eb" />}><div className="mock-practical-pace">90秒 → 75秒 → 60秒 → 50秒 → 45秒 <small>（仅辅助评估）</small></div></DetailCard>
          <DetailCard title="薄弱知识点与推荐练习" icon={<BookOpen size={18} color="#2563eb" />}>
            {[["自动喷水灭火系统 · 报警阀组识别", 52, "专项练习 12 题"], ["火灾自动报警系统 · 控制器消音/复位", 64, "章节测验 8 题"], ["防排烟系统及防火分隔设施", 78, "真题模拟 6 题"]].map(([label, value, link]) => (
              <div className="mock-practical-weak" key={String(label)}><div><span>{label}</span><b>掌握 {value}%</b></div><div className="mock-practical-progress"><span style={{ width: `${value}%` }} /></div><a>{link} <ArrowRight size={13} /></a></div>
            ))}
          </DetailCard>
          <DetailCard title="讲评与结果同步" icon={<Cloud size={18} color="#2563eb" />}>
            {[["逐题作答中", "学生只看当前题、选项和作答空间；提示音后开始录音，不提前展示答案或考点规则。"], ["每题自动判定后", "保存题目类型、读题记录、提示音、原始语音、转写、目标/实际用时及判定依据。"], ["整场结束后", "汇总必答通过数、随机题表现、答题节奏、总成绩和知识点，直接同步后台、老师端和学员小程序。"]].map(([title, text]) => (
              <div className="mock-practical-sync-item" key={title}><CheckCircle2 size={18} color="#16a34a" /><div><strong>{title}</strong><p>{text}</p></div></div>
            ))}
          </DetailCard>
          <DetailCard title="发布设置" icon={<Send size={18} color="#2563eb" />}>
            <div className="mock-practical-chips"><span><Users size={14} />班级：{task.scope}</span><span><Users size={14} />学员：张三</span><span><FileText size={14} />SKU：消操中级监控·冲刺班</span><button type="button">＋ 添加</button></div>
            <div className="mock-practical-range-preview">范围预览名单：去重后共 <b>41 人</b> <a>查看名单</a></div>
            <div className="mock-practical-form-item"><label>开始时间</label><Input readOnly value="2026-07-05 09:00" /></div>
            <div className="mock-practical-form-item"><label>截止时间</label><Input readOnly value="2026-07-12 21:00" /></div>
            <div className="mock-practical-form-item"><label>可作答次数（每任务）</label><Input readOnly value="1" /><small>默认 1 次；需要复练时由老师在成绩记录中安排。</small></div>
            <div className="mock-practical-switches"><label><Switch defaultChecked /> ASR、判定规则或设备异常自动进入老师复核</label><label><Switch defaultChecked /> 逐题系统自动判定，正常结果直接进入下一题</label><label><Switch defaultChecked /> 整场结果自动同步；异常修正后更新全部终端</label></div>
            <div className="mock-practical-publisher">发布人：张老师（自动取当前登录人）</div>
            <PermissionControl permission="education:mock-exam-task:create">
              <Button type="primary" block icon={<Send size={16} />} onClick={() => navigate("/education/mock-exams/teacher-pad")}>发布模考</Button>
            </PermissionControl>
          </DetailCard>
        </div>
      </div>
    </div>
  );
}

export default PracticalTaskDetail;
