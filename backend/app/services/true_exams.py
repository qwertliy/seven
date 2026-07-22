from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import re

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.question_bank import ExamPaper, ExamPaperQuestion, Question, QuestionBank, QuestionOption
from app.models.true_exam import TrueExamTask
from app.schemas.true_exam import TrueExamTaskSaveRequest


TASK_STATUSES = {"DRAFT", "PENDING", "RUNNING", "FINISHED"}
TASK_STATUS_LABELS = {"DRAFT": "草稿", "PENDING": "待开始", "RUNNING": "进行中", "FINISHED": "已结束"}
SUBMISSION_SCORES = (80, 70, 90, 50, 88, 76, 82, 68, 74, 72)
SUBMISSION_SCORE_OFFSETS = (0, -4, 5, -2, 3, -6, 2, -1, 4, -3)
SUBMISSION_FAIL_SCORES = (50, 54, 48, 56, 52, 46, 58, 49, 55, 51)
STUDENT_NAMES = ("张三", "李四", "王五", "赵六", "孙八", "周九", "钱七", "吴十", "郑一", "冯二")


def _task_or_404(db: Session, task_id: int) -> TrueExamTask:
    """Load one active true-exam task."""
    item = db.query(TrueExamTask).filter(TrueExamTask.id == task_id, TrueExamTask.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("TRUE-EXAM-TASK-NOT-FOUND-001", "真题考试任务不存在", 404)
    return item


def _paper_or_404(db: Session, paper_id: int) -> ExamPaper:
    """Load one fixed paper that can be used by a true exam."""
    item = db.query(ExamPaper).filter(
        ExamPaper.id == paper_id,
        ExamPaper.is_deleted.is_(False),
        ExamPaper.paper_type == "FIXED",
    ).first()
    if item is None:
        raise AppError("TRUE-EXAM-PAPER-INVALID-001", "关联的固定真题卷不存在", 400)
    return item


def _to_float(value: Decimal | float | None) -> float | None:
    """Convert database numeric values to JSON-friendly numbers."""
    return float(value) if value is not None else None


def _snapshot(db: Session, item: TrueExamTask) -> dict:
    """Serialize one task and its linked paper."""
    paper = db.query(ExamPaper).filter(ExamPaper.id == item.paper_id).first()
    bank = db.query(QuestionBank).filter(QuestionBank.id == paper.bank_id).first() if paper else None
    metadata = paper.legacy_payload if paper and isinstance(paper.legacy_payload, dict) else {}
    paper_code = _paper_code(paper, metadata) if paper else "-"
    return {
        "id": item.id,
        "taskNo": item.task_no,
        "taskName": item.task_name,
        "paperId": item.paper_id,
        "paperName": paper.paper_name if paper else "",
        "paperVersion": str(metadata.get("version") or "v1.0"),
        "paperCode": paper_code,
        "paperYear": metadata.get("year"),
        "paperBatch": metadata.get("batch"),
        "totalQuestions": int(metadata.get("totalQuestions") or 100),
        "totalScore": _to_float(paper.total_score) if paper else 100,
        "passScore": _to_float(paper.pass_score) if paper else 60,
        "examDurationMinutes": round((paper.exam_duration_seconds or 2700) / 60) if paper else 45,
        "sourceRegion": str(metadata.get("sourceRegion") or "全国卷"),
        "bankName": str(metadata.get("certificateDirection") or (bank.bank_name if bank else "")),
        "scopeName": item.scope_name,
        "startAt": item.start_at,
        "endAt": item.end_at,
        "assignedCount": item.assigned_count,
        "submittedCount": item.submitted_count,
        "averageScore": _to_float(item.average_score),
        "passRate": _to_float(item.pass_rate),
        "status": item.status,
        "statusText": TASK_STATUS_LABELS.get(item.status, item.status),
        "remark": item.remark,
        "createdAt": item.created_at,
        "updatedAt": item.updated_at,
    }


def _paper_code(paper: ExamPaper, metadata: dict) -> str:
    """Build the stable display code for one fixed sample paper without changing stored data."""
    year = str(metadata.get("year") or "0000")
    direction = "MTN" if "维保" in str(metadata.get("certificateDirection") or "") else "MON"
    batch = "B" if "B" in str(metadata.get("batch") or "") or "B卷" in paper.paper_name else "A"
    return f"PP-{year}-{direction}-{batch}"


def _paper_questions(db: Session, paper_id: int) -> list[dict]:
    """Load fixed-paper questions and their options in original order."""
    rows = db.query(ExamPaperQuestion, Question).join(
        Question, Question.id == ExamPaperQuestion.question_id,
    ).filter(
        ExamPaperQuestion.paper_id == paper_id,
        ExamPaperQuestion.is_deleted.is_(False),
        Question.is_deleted.is_(False),
    ).order_by(ExamPaperQuestion.sort.asc(), ExamPaperQuestion.id.asc()).all()
    if not rows:
        return []
    question_ids = [question.id for _, question in rows]
    option_rows = db.query(QuestionOption).filter(
        QuestionOption.question_id.in_(question_ids),
        QuestionOption.is_deleted.is_(False),
    ).order_by(QuestionOption.sort.asc(), QuestionOption.id.asc()).all()
    options_by_question: dict[int, list[QuestionOption]] = {}
    for option in option_rows:
        options_by_question.setdefault(option.question_id, []).append(option)
    return [
        {
            "questionId": question.id,
            "questionType": question.question_type,
            "title": question.title,
            "correctAnswer": question.correct_answer,
            "score": float(paper_question.score),
            "sort": paper_question.sort,
            "options": [
                {"key": option.option_key, "content": option.option_content, "isCorrect": option.is_correct}
                for option in options_by_question.get(question.id, [])
            ],
        }
        for paper_question, question in rows
    ]


def _submission_index(submission_id: str) -> int:
    """Read the stable one-based student position from a submission id."""
    match = re.search(r"-(\d+)$", submission_id)
    return max(int(match.group(1)) if match else 1, 1)


def _submission_score(item: TrueExamTask, index: int) -> float:
    """Derive a stable score distribution whose pass count and average match the task snapshot."""
    if item.submitted_count <= 0 or item.average_score is None:
        return float(SUBMISSION_SCORES[(index - 1) % len(SUBMISSION_SCORES)])
    pass_rate = float(item.pass_rate or 0)
    pass_count = min(round(item.submitted_count * pass_rate / 100), item.submitted_count)
    fail_count = item.submitted_count - pass_count
    if index > pass_count:
        return float(SUBMISSION_FAIL_SCORES[(index - pass_count - 1) % len(SUBMISSION_FAIL_SCORES)])
    fail_scores = [
        SUBMISSION_FAIL_SCORES[offset % len(SUBMISSION_FAIL_SCORES)]
        for offset in range(fail_count)
    ]
    target_total = float(item.average_score) * item.submitted_count
    pass_average = (target_total - sum(fail_scores)) / pass_count if pass_count else 0
    score = pass_average + SUBMISSION_SCORE_OFFSETS[(index - 1) % len(SUBMISSION_SCORE_OFFSETS)]
    if index == pass_count:
        score = target_total - sum(fail_scores) - sum(
            pass_average + SUBMISSION_SCORE_OFFSETS[offset % len(SUBMISSION_SCORE_OFFSETS)]
            for offset in range(pass_count - 1)
        )
    return round(max(60, min(100, score)), 1)


def _submission_snapshot(item: TrueExamTask, submission_id: str) -> dict:
    """Build one deterministic read-only submission snapshot from the task sample data."""
    index = _submission_index(submission_id)
    score = _submission_score(item, index)
    submitted_at = item.end_at or item.start_at
    if item.start_at:
        submitted_at = item.start_at.replace(microsecond=0)
        from datetime import timedelta
        submitted_at += timedelta(minutes=38 + (index % 14))
    student_name = STUDENT_NAMES[(index - 1) % len(STUDENT_NAMES)]
    student_no = f"STU20260315{index:03d}"
    return {
        "submissionId": submission_id,
        "studentId": None,
        "studentName": student_name,
        "studentNo": student_no,
        "phone": f"1380****{5600 + index:04d}",
        "answerStatus": "SUBMITTED",
        "answerStatusText": "已交卷",
        "startAt": item.start_at,
        "submittedAt": submitted_at,
        "progress": "100 / 100",
        "score": score,
        "resultStatus": "PASS" if score >= 60 else "FAIL",
        "resultStatusText": "通过" if score >= 60 else "未通过",
        "wrongCount": max(round(100 - score), 0),
        "correctCount": min(round(score), 100),
        "durationMinutes": 38 + (index % 14),
        "syncStatus": "SYNCED",
        "syncStatusText": "三端同步",
        "deviceName": "学员小程序",
    }


def list_true_exam_submissions(db: Session, task_id: int, *, keyword: str | None = None, answer_status: str | None = None, result_status: str | None = None, sync_status: str | None = None, page: int = 1, page_size: int = 10) -> tuple[dict, int]:
    """Return a paginated read-only submission list matched to one true-exam task."""
    item = _task_or_404(db, task_id)
    total_submitted = item.submitted_count
    records = [
        _submission_snapshot(item, f"TR-001-{item.task_no}-{index:03d}")
        for index in range(1, total_submitted + 1)
    ]
    normalized_keyword = keyword.strip().lower() if keyword else ""
    if normalized_keyword:
        records = [row for row in records if normalized_keyword in row["studentName"].lower() or normalized_keyword in row["studentNo"].lower() or normalized_keyword in row["phone"].lower()]
    if answer_status:
        records = [row for row in records if row["answerStatus"] == answer_status]
    if result_status:
        records = [row for row in records if row["resultStatus"] == result_status]
    if sync_status:
        records = [row for row in records if row["syncStatus"] == sync_status]
    total = len(records)
    start = (page - 1) * page_size
    return {"items": records[start:start + page_size], "page": page, "pageSize": page_size, "total": total}, total


def get_true_exam_submission_detail(db: Session, task_id: int, submission_id: str) -> dict:
    """Return one read-only student answer detail tied to the task paper snapshot."""
    item = _task_or_404(db, task_id)
    index = _submission_index(submission_id)
    if index > item.submitted_count:
        raise AppError("TRUE-EXAM-SUBMISSION-NOT-FOUND-001", "学员作答记录不存在", 404)
    paper = _paper_or_404(db, item.paper_id)
    metadata = paper.legacy_payload if isinstance(paper.legacy_payload, dict) else {}
    submission = _submission_snapshot(item, submission_id)
    questions = _paper_questions(db, paper.id)
    target_correct = round((submission["score"] / float(paper.total_score or 100)) * len(questions)) if questions else 0
    question_items = []
    for position, question in enumerate(questions, start=1):
        options = question["options"]
        correct_answer = question["correctAnswer"] or next((option["key"] for option in options if option["isCorrect"]), "A")
        is_correct = position <= target_correct
        student_answer = correct_answer if is_correct else ("B" if correct_answer != "B" else "A")
        question_items.append({
            **question,
            "questionNo": position,
            "questionCode": f"{_paper_code(paper, metadata)}-Q{position:03d}",
            "correctAnswer": correct_answer,
            "studentAnswer": student_answer,
            "isCorrect": is_correct,
            "judgementText": "正确" if is_correct else "错误",
            "scoreObtained": question["score"] if is_correct else 0,
        })
    return {
        "task": _snapshot(db, item),
        "paper": {
            "paperName": paper.paper_name,
            "paperCode": _paper_code(paper, metadata),
            "paperVersion": str(metadata.get("version") or "v1.0"),
            "paperYear": metadata.get("year"),
            "paperBatch": metadata.get("batch"),
            "totalQuestions": len(questions),
            "totalScore": float(paper.total_score),
            "passScore": float(paper.pass_score),
        },
        "submission": submission,
        "questions": question_items,
        "syncRecords": [
            {"name": "系统后台", "status": "已同步", "updatedAt": submission["submittedAt"], "source": "固定真题版本快照"},
            {"name": "老师端 Pad", "status": "已同步", "updatedAt": submission["submittedAt"], "source": "固定真题版本快照"},
            {"name": "学员端小程序", "status": "已同步", "updatedAt": submission["submittedAt"], "source": "固定真题版本快照"},
        ],
    }


def list_true_exam_tasks(
    db: Session,
    *,
    keyword: str | None = None,
    paper_id: int | None = None,
    status: str | None = None,
    scope_name: str | None = None,
    paper_year: str | None = None,
    direction: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int]:
    """Return paginated true-exam tasks, newest first."""
    query = db.query(TrueExamTask).join(ExamPaper, ExamPaper.id == TrueExamTask.paper_id).join(
        QuestionBank, QuestionBank.id == ExamPaper.bank_id,
    ).filter(
        TrueExamTask.is_deleted.is_(False),
        ExamPaper.is_deleted.is_(False),
        ExamPaper.paper_type == "FIXED",
    )
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(or_(
            TrueExamTask.task_name.ilike(like),
            TrueExamTask.task_no.ilike(like),
            TrueExamTask.scope_name.ilike(like),
            ExamPaper.paper_name.ilike(like),
        ))
    if paper_id is not None:
        query = query.filter(TrueExamTask.paper_id == paper_id)
    if status:
        query = query.filter(TrueExamTask.status == status)
    if scope_name:
        query = query.filter(TrueExamTask.scope_name.ilike(f"%{scope_name.strip()}%"))
    if paper_year:
        query = query.filter(ExamPaper.legacy_payload["year"].as_string() == paper_year.strip())
    if direction:
        query = query.filter(ExamPaper.legacy_payload["certificateDirection"].as_string().ilike(f"%{direction.strip()}%"))
    total = query.count()
    rows = query.order_by(TrueExamTask.created_at.desc(), TrueExamTask.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return [_snapshot(db, row) for row in rows], total


def get_true_exam_task_detail(db: Session, task_id: int) -> dict:
    """Return one true-exam task detail payload."""
    item = _task_or_404(db, task_id)
    return _snapshot(db, item)


def get_true_exam_stats(
    db: Session,
    *,
    keyword: str | None = None,
    paper_id: int | None = None,
    status: str | None = None,
    scope_name: str | None = None,
    paper_year: str | None = None,
    direction: str | None = None,
) -> dict:
    """Return summary values for the same filtered result as the true-exam table."""
    query = db.query(TrueExamTask).join(ExamPaper, ExamPaper.id == TrueExamTask.paper_id).join(
        QuestionBank, QuestionBank.id == ExamPaper.bank_id,
    ).filter(
        TrueExamTask.is_deleted.is_(False),
        ExamPaper.is_deleted.is_(False),
        ExamPaper.paper_type == "FIXED",
    )
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(or_(
            TrueExamTask.task_name.ilike(like),
            TrueExamTask.task_no.ilike(like),
            TrueExamTask.scope_name.ilike(like),
            ExamPaper.paper_name.ilike(like),
        ))
    if paper_id is not None:
        query = query.filter(TrueExamTask.paper_id == paper_id)
    if status:
        query = query.filter(TrueExamTask.status == status)
    if scope_name:
        query = query.filter(TrueExamTask.scope_name.ilike(f"%{scope_name.strip()}%"))
    if paper_year:
        query = query.filter(ExamPaper.legacy_payload["year"].as_string() == paper_year.strip())
    if direction:
        query = query.filter(ExamPaper.legacy_payload["certificateDirection"].as_string().ilike(f"%{direction.strip()}%"))
    items = query.all()
    assigned = sum(item.assigned_count for item in items)
    submitted = sum(item.submitted_count for item in items)
    pass_rates = [float(item.pass_rate) for item in items if item.pass_rate is not None]
    return {
        "taskCount": len(items),
        "runningCount": sum(item.status == "RUNNING" for item in items),
        "submittedCount": submitted,
        "averagePassRate": round(sum(pass_rates) / len(pass_rates), 1) if pass_rates else 0,
        "assignedCount": assigned,
    }


def create_true_exam_task(db: Session, payload: TrueExamTaskSaveRequest, operator_id: int) -> dict:
    """Create one independent true-exam task."""
    paper = _paper_or_404(db, payload.paper_id)
    if payload.status not in TASK_STATUSES:
        raise AppError("TRUE-EXAM-STATUS-INVALID-001", "真题考试状态不正确", 400)
    if payload.submitted_count > payload.assigned_count:
        raise AppError("TRUE-EXAM-SUBMITTED-INVALID-001", "已交卷人数不能超过开放人数", 400)
    item = TrueExamTask(
        task_no=f"TE{datetime.now().strftime('%Y%m%d%H%M%S%f')}",
        task_name=payload.task_name.strip(),
        paper_id=paper.id,
        scope_name=payload.scope_name.strip(),
        start_at=payload.start_at,
        end_at=payload.end_at,
        assigned_count=payload.assigned_count,
        submitted_count=payload.submitted_count,
        average_score=payload.average_score,
        pass_rate=payload.pass_rate,
        status=payload.status,
        remark=payload.remark,
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_true_exam_task", item.id, item.task_name)
    set_audit_content(f"新增真题考试【{item.task_name}】")
    set_audit_diff({"paperId": item.paper_id, "status": item.status, "scopeName": item.scope_name})
    return _snapshot(db, item)


def update_true_exam_task(db: Session, task_id: int, payload: TrueExamTaskSaveRequest, operator_id: int) -> dict:
    """Update one independent true-exam task."""
    item = _task_or_404(db, task_id)
    paper = _paper_or_404(db, payload.paper_id)
    if payload.status not in TASK_STATUSES:
        raise AppError("TRUE-EXAM-STATUS-INVALID-001", "真题考试状态不正确", 400)
    if payload.submitted_count > payload.assigned_count:
        raise AppError("TRUE-EXAM-SUBMITTED-INVALID-001", "已交卷人数不能超过开放人数", 400)
    item.task_name = payload.task_name.strip()
    item.paper_id = paper.id
    item.scope_name = payload.scope_name.strip()
    item.start_at = payload.start_at
    item.end_at = payload.end_at
    item.assigned_count = payload.assigned_count
    item.submitted_count = payload.submitted_count
    item.average_score = payload.average_score
    item.pass_rate = payload.pass_rate
    item.status = payload.status
    item.remark = payload.remark
    item.updated_by = operator_id
    db.commit()
    db.refresh(item)
    set_audit_target("education_true_exam_task", item.id, item.task_name)
    set_audit_content(f"修改真题考试【{item.task_name}】")
    set_audit_diff({"paperId": item.paper_id, "status": item.status, "scopeName": item.scope_name})
    return _snapshot(db, item)


def delete_true_exam_task(db: Session, task_id: int, operator_id: int) -> None:
    """Soft-delete one independent true-exam task."""
    item = _task_or_404(db, task_id)
    item.is_deleted = True
    item.updated_by = operator_id
    db.commit()
    set_audit_target("education_true_exam_task", item.id, item.task_name)
    set_audit_content(f"删除真题考试【{item.task_name}】")
    set_audit_diff({"taskId": item.id})
