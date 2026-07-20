from copy import deepcopy

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.schemas.mock_exam import MockExamPadSaveRequest


MOCK_EXAM_PAD_WORKBENCH = {
    "task": {
        "taskName": "2026-07 中级监控实操模考（第2场）",
        "className": "消操中级监控 · 7月周末班（巴南校区）",
        "questionCode": "Q-2D-031",
        "teacherName": "张老师",
        "remainingSeconds": 768,
        "syncedAt": "2026-07-17T12:47:00+08:00",
    },
    "students": [
        {"id": 1, "name": "钱七", "studentNo": "20260312", "seat": "B-07", "status": "SCORING", "summary": "已完成 2/5 题，AI 初评 48% 待复核"},
        {"id": 2, "name": "孙八", "studentNo": "20260318", "seat": "B-08", "status": "LOW_CONFIDENCE", "summary": "控制柜面板识别，AI 置信度 52%"},
        {"id": 3, "name": "周九", "studentNo": "20260321", "seat": "B-09", "status": "FORBIDDEN_HIT", "summary": "主备泵切换，未核实报警直接复位"},
        {"id": 4, "name": "李四", "studentNo": "20260326", "seat": "B-10", "status": "COMPLETED", "summary": "总分 82，已通过"},
        {"id": 5, "name": "吴十", "studentNo": "20260330", "seat": "B-11", "status": "WAITING", "summary": "排队第 4 位，题卡：控制柜面板"},
    ],
    "questions": [
        {"title": "报警阀组识别", "shortTitle": "报警阀组", "sceneTitle": "2D 场景图 · 湿式报警阀组", "description": "考生指认报警阀组并说明信号来源。"},
        {"title": "控制柜启停", "shortTitle": "控制柜启停", "sceneTitle": "2D 场景图 · 消防泵控制柜", "description": "考生完成控制柜状态检查与启停确认。"},
        {"title": "末端试水", "shortTitle": "末端试水", "sceneTitle": "2D 场景图 · 火灾报警控制器 + 末端试水阀组", "description": "场景素材 SCENE-2D-031（实操场景库同款），考生指认部件、说明顺序，老师现场对照热点确认。"},
        {"title": "主备泵切换", "shortTitle": "主备泵切换", "sceneTitle": "2D 场景图 · 喷淋泵控制系统", "description": "考生说明主备泵切换与复位确认流程。"},
        {"title": "手动/自动", "shortTitle": "手动/自动", "sceneTitle": "2D 场景图 · 控制方式切换", "description": "考生识别手动、自动状态并说明使用条件。"},
    ],
    "requirement": "请考生在场景图上指认火灾报警控制器、消音键、复位键、末端试水阀，并口述末端试水的操作与复位步骤（记录压力/水流 → 关闭 → 主机复位确认）。",
    "checklist": [
        {"id": "alarm", "title": "指认火灾报警控制器并读报警信息", "score": 2, "tags": ["指认"], "hint": "命中方式：热点 SP-01", "evidence": "点击场景热点 1（火灾报警控制器）+ 口述“2区03号探测器报警”"},
        {"id": "verify", "title": "说明“先现场核实再处理”的处置顺序", "score": 1, "tags": ["口述"], "hint": "命中方式：关键词“现场核实”", "evidence": "AI 转写命中关键词“去现场核实”"},
        {"id": "silence", "title": "指认消音键并完成报警消音", "score": 1, "tags": ["指认", "操作"], "hint": "命中方式：热点 SP-02", "evidence": "点击场景热点 2（消音键）并在口述中说明先消音"},
        {"id": "valve", "title": "指认末端试水阀并说明打开试水", "score": 1, "tags": ["指认", "操作"], "hint": "命中方式：热点 SP-04", "evidence": "点击场景热点 4（末端试水阀）"},
        {"id": "pressure", "title": "观察并读出末端试水压力/水流值", "score": 1, "tags": ["时限"], "hint": "命中方式：口述压力数值 + 观察 ≥ 5s", "evidence": "AI 未在转写中检出压力数值（缺失）"},
        {"id": "reset", "title": "关闭末端试水阀并回主机复位确认", "score": 2, "tags": ["操作"], "hint": "命中方式：步骤序列（关闭→复位）", "evidence": "AI 转写检出复位步骤不确定"},
    ],
    "risks": [
        {"id": "reset_before_verify", "title": "未核实报警即擅自直接复位主机", "level": "禁止项", "effect": "清本题后直接计 0 分并强制进入复核", "judgement": "本次考生未直接复位，判“无此错误（安全）”。"},
        {"id": "continue_before_silence", "title": "未先消音即操作后续步骤", "level": "阻断项", "effect": "阻断至纠正后再继续其余核算", "judgement": "本次考生已先按消音键，判“无此错误”。"},
        {"id": "leave_valve_open", "title": "试水完成未关闭直接离场（造成误喷/漏水）", "level": "禁止项", "effect": "清本题后直接计 0 分并强制进入复核", "judgement": "本次考生已关闭，判“无此错误”。"},
    ],
    "transcript": "先看主机报警信息，去现场核实。末端试水要打开末端试水阀，看水流、听警铃。记录压力值这一步我忘了说。结束以后应该把阀门关掉，主机这边复位确认我不太确定。",
    "aiReview": "命中部件识别 3 项（控制器/消音/试水阀），步骤遗漏“记录压力值、复位确认”2 项。未触发禁止性错误。置信度 64%（<85% 建议教师确认；已低于强制复核阈值边缘）。知识库依据：喷淋系统维护规程（doc#SPR-07 v2）。",
    "defaultTeacherComment": "部件识别到位；遗漏“记录压力值”和“主机复位确认”两步。建议回看末端试水标准流程 3.2 节，下次强调闭环复位。",
}


def get_mock_exam_pad_workbench(_: Session) -> dict:
    """Return the teacher PAD workbench demo payload."""
    return deepcopy(MOCK_EXAM_PAD_WORKBENCH)


def save_mock_exam_pad_score(db: Session, payload: MockExamPadSaveRequest, operator_id: int) -> dict:
    """Validate and record one teacher scoring confirmation."""
    students = MOCK_EXAM_PAD_WORKBENCH["students"]
    questions = MOCK_EXAM_PAD_WORKBENCH["questions"]
    student = next((item for item in students if item["id"] == payload.student_id), None)
    if student is None:
        raise AppError("EDU-MOCK-EXAM-STUDENT-NOT-FOUND-001", "模考考生不存在", 404)
    if payload.question_index >= len(questions):
        raise AppError("EDU-MOCK-EXAM-QUESTION-NOT-FOUND-001", "模考题目不存在", 404)

    question = questions[payload.question_index]
    set_audit_target("education_mock_exam_score", f"{payload.student_id}:{payload.question_index}", student["name"])
    set_audit_content(f"保存考生【{student['name']}】模考题目【{question['title']}】的教师评分")
    set_audit_diff({
        "operatorId": operator_id,
        "studentId": payload.student_id,
        "questionIndex": payload.question_index,
        "teacherScore": payload.teacher_score,
        "checklistResults": payload.checklist_results,
        "riskResults": payload.risk_results,
        "teacherComment": payload.teacher_comment,
    })
    db.commit()
    return {"saved": True, "studentId": payload.student_id, "questionIndex": payload.question_index, "teacherScore": payload.teacher_score}
