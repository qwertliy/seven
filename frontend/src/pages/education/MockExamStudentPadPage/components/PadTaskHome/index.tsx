import { useState } from "react";
import { Button, Input, Modal } from "antd";
import {
  BookOpenCheck,
  CheckCircle2,
  ClipboardCheck,
  Info,
  LockKeyhole,
  PlayCircle,
  UserRound,
} from "lucide-react";
import { formatPrintDateTimeMinute } from "@/utils/date";
import {
  PAD_EXAM_QUESTIONS,
  PAD_ASSIGNMENTS,
  PAD_MODE_OPTIONS,
  PAD_TASK_CONFIGS,
} from "../../data";
import type { PadAssignment } from "../../types";
import PadHeader from "../PadHeader";
import "./index.css";

type PadTaskHomeProps = {
  assignment?: PadAssignment;
  openCode: string;
  snapshotTime?: string;
  onCodeChange: (value: string) => void;
  onBind: () => void;
  onClearBinding: () => void;
  onStartExam: () => void;
};

const MODE_ICONS = [BookOpenCheck, ClipboardCheck, CheckCircle2];

/** Render the student binding gate and the teacher-assigned exam summary. */
function PadTaskHome({
  assignment,
  openCode,
  snapshotTime,
  onCodeChange,
  onBind,
  onClearBinding,
  onStartExam,
}: PadTaskHomeProps) {
  const [switchBindingOpen, setSwitchBindingOpen] = useState(false);
  const task = assignment ? PAD_TASK_CONFIGS[assignment.taskType] : undefined;

  const confirmSwitchBinding = () => {
    setSwitchBindingOpen(false);
    onClearBinding();
  };

  return (
    <div className="student-pad-page student-pad-home-page">
      <PadHeader
        assignment={assignment}
        onClearBinding={() => setSwitchBindingOpen(true)}
      />
      <main className="student-pad-home-content">
        <section className="student-pad-welcome">
          <div>
            <h2>{assignment ? `下午好，${assignment.studentName}` : "请先绑定本场考试"}</h2>
            <p>学校 Pad 会循环使用，开考前必须核对学员、座位与老师安排的任务。</p>
          </div>
          <span>{assignment?.program ?? "尚未读取学员方向"}</span>
        </section>

        <section className="student-pad-bind-card">
          <div className="student-pad-bind-copy">
            <h3><UserRound size={17} /> 学员与考试任务绑定</h3>
            <p>输入老师 Pad 上该学员的 4 位开考码；绑定信息包含学员档案、座位、考试任务和唯一安排编号。</p>
          </div>
          {assignment ? (
            <div className="student-pad-binding-summary">
              <strong>{assignment.studentName} · {assignment.seatNo} 已绑定</strong>
              <span>安排编号 {assignment.assignmentId} · 设备 {assignment.deviceId} · 题目快照已锁定</span>
              <button type="button" onClick={onClearBinding}>本场结束，解除绑定</button>
            </div>
          ) : (
            <div className="student-pad-bind-panel">
              <div className="student-pad-bind-form">
                <Input
                  aria-label="4 位开考码"
                  inputMode="numeric"
                  maxLength={4}
                  placeholder="4 位开考码"
                  size="large"
                  value={openCode}
                  onChange={(event) => onCodeChange(event.target.value.replace(/\D/g, "").slice(0, 4))}
                  onPressEnter={onBind}
                />
                <Button type="primary" size="large" onClick={onBind}>核对并绑定</Button>
              </div>
              <div className="student-pad-code-list">
                <strong><Info size={15} /> 本页可用开考码，点击即可填入</strong>
                <div>
                  {Object.values(PAD_ASSIGNMENTS).map((item) => (
                    <button type="button" key={item.code} onClick={() => onCodeChange(item.code)}>
                      <b>{item.code}</b>
                      <span>{item.studentName}<small>{PAD_TASK_CONFIGS[item.taskType].title.split(" · ")[1]}</small></span>
                    </button>
                  ))}
                </div>
                <p>正式开考时，以监考老师在老师 Pad“当前考生”卡片中告知的开考码为准。</p>
              </div>
            </div>
          )}
        </section>

        <section className="student-pad-mode-cards">
          {PAD_MODE_OPTIONS.map((mode, index) => {
            const Icon = MODE_ICONS[index];
            const active = assignment?.taskType === mode.key;
            return (
              <div className={active ? "is-active" : ""} key={mode.key}>
                <Icon size={27} />
                <h3>{mode.title}</h3>
                <p>{mode.description}</p>
              </div>
            );
          })}
        </section>

        <h2 className="student-pad-section-title">老师已安排</h2>
        <section className="student-pad-task-grid">
          <div className="student-pad-task-card">
            <div className="student-pad-task-heading">
              <div>
                <h3>{task?.title ?? "等待老师安排"}</h3>
                <p>{task?.description ?? "绑定后只开放该开考码对应的逐题任务，避免错考与成绩串档。"}</p>
              </div>
              <span className={assignment ? "is-ready" : ""}>{assignment ? "可以开考" : "未绑定"}</span>
            </div>
            <div className="student-pad-task-meta">
              {[
                ["考试时长", task ? `${task.durationMinutes}分钟` : "--"],
                ["题目数量", task ? `${task.questionCount}题` : "--"],
                ["总分", "100分"],
                ["主考老师", assignment?.teacher ?? "--"],
              ].map(([label, value]) => (
                <div key={label}><small>{label}</small><b>{value}</b></div>
              ))}
            </div>
            <div className="student-pad-rule-panels">
              <div><strong>必答题</strong><span>{task ? `${task.requiredCount} 道 · 需全部通过，任一未通过则本场未达标` : "等待读取，必答题需全部通过"}</span></div>
              <div><strong>随机抽题</strong><span>{task ? `从 ${task.randomPoolCount} 道题池随机抽 ${task.questionCount - task.requiredCount} 道 · 本场抽题结果固定` : "等待读取题池与抽题数量"}</span></div>
            </div>
            {assignment && task ? (
              <>
                <div className="student-pad-task-pace">
                  <span>逐题节奏</span>
                  {PAD_EXAM_QUESTIONS.slice(0, task.questionCount).map((question, index) => (
                    <div key={question.id}><b>{question.targetSeconds}秒</b>{index < task.questionCount - 1 ? <i>→</i> : null}</div>
                  ))}
                </div>
                <p className="student-pad-task-pace-note">每题目标用时逐步缩短，系统只记录目标/实际用时辅助评估，不直接扣分。</p>
                <div className="student-pad-snapshot">
                  <LockKeyhole size={15} />
                  <span><b>已发布 · 抽题快照已锁定</b>快照 QSN-{assignment.assignmentId}-v1 · {formatPrintDateTimeMinute(snapshotTime ?? "2026-07-21T11:13:00+08:00")} 绑定锁定，本场题目与顺序不再变化</span>
                </div>
                <div className="student-pad-task-tags">
                  {task.tags.map((tag) => <span key={tag}>{tag}</span>)}
                </div>
              </>
            ) : (
              <div className="student-pad-snapshot is-waiting">
                <LockKeyhole size={15} />
                <span><b>抽题快照待绑定</b>任务发布后生成抽题结果，绑定后锁定本场题目与顺序。</span>
              </div>
            )}
            <Button
              className="student-pad-start-button"
              disabled={!assignment}
              icon={<PlayCircle size={17} />}
              size="large"
              type="primary"
              onClick={onStartExam}
            >
              开始考试
            </Button>
          </div>

          <aside className="student-pad-task-aside">
            {["单元模考 · 5题", "模块模考 · 7题", "考前综合模考 · 10题", "上一次考试结果"].map((item, index) => (
              <div key={item}>
                <strong>{item}</strong>
                <p>{index === 3 ? (assignment ? "当前学员尚无已同步考试结果" : "绑定学员后按本人档案读取") : `${index + 2}道必答题 + 从题池随机抽题`}</p>
              </div>
            ))}
          </aside>
        </section>

        <div className="student-pad-notice">
          <Info size={16} /> 学生 Pad 只用于现场考试与即时查看本场反馈。离场后请在学员小程序查看完整成绩、作答证据和知识点学习任务。
        </div>
      </main>
      <Modal
        cancelText="继续本场考试"
        okText="确认切换"
        open={switchBindingOpen}
        title="切换当前学员绑定"
        zIndex={1300}
        onCancel={() => setSwitchBindingOpen(false)}
        onOk={confirmSwitchBinding}
      >
        <p>切换后将清除当前学员、座位和本场题目快照，需要重新输入老师提供的 4 位开考码。</p>
      </Modal>
    </div>
  );
}

export default PadTaskHome;
