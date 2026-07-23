from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.question_bank import ExamPaper, ExamPaperQuestion, Question, QuestionBank
from app.models.true_exam import TrueExamTask


PAPER_SAMPLES = (
    {
        "legacy_id": 92025001,
        "name": "2025年消防设施操作员中级理论真题 A卷",
        "batch": "上半年 A卷",
        "direction": "消操中级·监控方向·理论",
        "source": "原始试卷 PDF + 官方答案页",
        "pages": 18,
        "version": "v1.2",
        "validation": "PASSED",
        "validation_summary": "100/100 已通过",
        "status": "ACTIVE",
        "created_at": datetime(2026, 7, 12, 16, 40, tzinfo=timezone.utc),
    },
    {
        "legacy_id": 92025002,
        "name": "2025年消防设施操作员中级维保真题 A卷",
        "batch": "上半年 A卷",
        "direction": "消操中级·维保方向·理论",
        "source": "原始试卷 PDF + 官方答案页",
        "pages": 19,
        "version": "v1.1",
        "validation": "PASSED",
        "validation_summary": "100/100 已通过",
        "status": "ACTIVE",
        "created_at": datetime(2026, 7, 11, 10, 18, tzinfo=timezone.utc),
    },
    {
        "legacy_id": 92025003,
        "name": "2025年消防设施操作员中级理论真题 B卷",
        "batch": "下半年 B卷",
        "direction": "消操中级·监控方向·理论",
        "source": "纸质扫描件 + 答案表",
        "pages": 22,
        "version": "v0.9",
        "validation": "WARNING",
        "validation_summary": "98/100 · 2题待核",
        "status": "DRAFT",
        "created_at": datetime(2026, 7, 10, 9, 42, tzinfo=timezone.utc),
    },
    {
        "legacy_id": 92024001,
        "name": "2024年消防设施操作员中级理论真题 A卷",
        "batch": "全年 A卷",
        "direction": "消操中级·监控方向·理论",
        "source": "归档扫描件 + 教研校对稿",
        "pages": 20,
        "version": "v2.0",
        "validation": "PASSED",
        "validation_summary": "100/100 已通过",
        "status": "ACTIVE",
        "created_at": datetime(2026, 7, 9, 14, 5, tzinfo=timezone.utc),
    },
    {
        "legacy_id": 92024002,
        "name": "2024年消防设施操作员中级维保真题 B卷",
        "batch": "全年 B卷",
        "direction": "消操中级·维保方向·理论",
        "source": "归档扫描件",
        "pages": 17,
        "version": "v1.0",
        "validation": "PENDING",
        "validation_summary": "等待答案校验",
        "status": "DRAFT",
        "created_at": datetime(2026, 7, 8, 18, 20, tzinfo=timezone.utc),
    },
    {
        "legacy_id": 92023001,
        "name": "2023年消防设施操作员中级理论真题 A卷",
        "batch": "全年 A卷",
        "direction": "消操中级·监控方向·理论",
        "source": "归档扫描件 + 官方答案页",
        "pages": 16,
        "version": "v1.3",
        "validation": "PASSED",
        "validation_summary": "100/100 已通过",
        "status": "DISABLED",
        "created_at": datetime(2026, 7, 7, 16, 30, tzinfo=timezone.utc),
    },
)

TASK_SAMPLES = (
    {
        "task_no": "TE202607008",
        "paper_legacy_id": 92025001,
        "name": "2025年消防设施操作员理论真题 A卷考试",
        "scope": "7月周末班 · 28人",
        "start": (2026, 7, 12, 9, 0),
        "end": (2026, 7, 18, 21, 0),
        "assigned": 28,
        "submitted": 24,
        "average": 73.8,
        "pass_rate": 79.2,
        "status": "RUNNING",
        "created_at": datetime(2026, 7, 21, 8, 45, tzinfo=timezone.utc),
    },
    {
        "task_no": "TE202607007",
        "paper_legacy_id": 92025002,
        "name": "2025年消防设施操作员中级维保真题 A卷考试",
        "scope": "维保冲刺班 SKU · 46人",
        "start": (2026, 7, 15, 8, 0),
        "end": (2026, 7, 21, 21, 0),
        "assigned": 46,
        "submitted": 0,
        "average": None,
        "pass_rate": None,
        "status": "PENDING",
        "created_at": datetime(2026, 7, 20, 7, 50, tzinfo=timezone.utc),
    },
    {
        "task_no": "TE202607006",
        "paper_legacy_id": 92024001,
        "name": "2024年消防设施操作员中级监控真题强化考试",
        "scope": "6月晚班 · 35人",
        "start": (2026, 7, 1, 9, 0),
        "end": (2026, 7, 8, 21, 0),
        "assigned": 35,
        "submitted": 33,
        "average": 76.3,
        "pass_rate": 66.7,
        "status": "FINISHED",
        "created_at": datetime(2026, 7, 19, 8, 50, tzinfo=timezone.utc),
    },
    {
        "task_no": "TE202606014",
        "paper_legacy_id": 92023001,
        "name": "2023年消防设施操作员中级监控真题考试",
        "scope": "指定学员 · 18人",
        "start": (2026, 6, 20, 9, 0),
        "end": (2026, 6, 26, 22, 0),
        "assigned": 18,
        "submitted": 18,
        "average": 71.5,
        "pass_rate": 61.1,
        "status": "FINISHED",
        "created_at": datetime(2026, 7, 18, 8, 50, tzinfo=timezone.utc),
    },
    {
        "task_no": "TE202607009",
        "paper_legacy_id": 92024002,
        "name": "2024年消防设施操作员中级维保真题补测",
        "scope": "补测学员 · 12人",
        "start": (2026, 7, 20, 9, 0),
        "end": (2026, 7, 20, 18, 0),
        "assigned": 12,
        "submitted": 0,
        "average": None,
        "pass_rate": None,
        "status": "DRAFT",
        "created_at": datetime(2026, 7, 17, 8, 45, tzinfo=timezone.utc),
    },
    {
        "task_no": "TE202607010",
        "paper_legacy_id": 92025003,
        "name": "2025年消防设施操作员理论真题 B卷考试",
        "scope": "线上开放 · 40人",
        "start": (2026, 7, 10, 9, 0),
        "end": (2026, 7, 20, 22, 0),
        "assigned": 40,
        "submitted": 30,
        "average": 69.2,
        "pass_rate": 73.4,
        "status": "FINISHED",
        "created_at": datetime(2026, 7, 16, 8, 50, tzinfo=timezone.utc),
    },
)


def _sample_questions(db: Session, bank_id: int) -> list[Question]:
    """Select stable active questions for the fixed sample papers."""
    return (
        db.query(Question)
        .filter(Question.bank_id == bank_id, Question.is_deleted.is_(False), Question.status == "ACTIVE")
        .order_by(Question.id.asc())
        .limit(100)
        .all()
    )


def seed_true_exam_samples(db: Session) -> None:
    """Create the reference true-exam sample records once and keep them independent from mock exams."""
    bank = db.query(QuestionBank).filter(QuestionBank.bank_name == "基础题库", QuestionBank.is_deleted.is_(False)).first()
    if bank is None:
        bank = db.query(QuestionBank).filter(QuestionBank.is_deleted.is_(False)).order_by(QuestionBank.id.asc()).first()
    if bank is None:
        return

    questions = _sample_questions(db, bank.id)
    if len(questions) < 100:
        return
    paper_by_legacy_id: dict[int, ExamPaper] = {}
    for sample in PAPER_SAMPLES:
        metadata = {
            "sampleKey": f"true-exam-reference-{sample['legacy_id']}",
            "year": int(str(sample["legacy_id"])[1:5]),
            "batch": sample["batch"],
            "certificateDirection": sample["direction"],
            "sourceFile": sample["source"],
            "sourcePages": sample["pages"],
            "version": sample["version"],
            "validationStatus": sample["validation"],
            "validationSummary": sample["validation_summary"],
            "originalOrderLocked": True,
        }
        paper = db.query(ExamPaper).filter(ExamPaper.legacy_id == sample["legacy_id"]).first()
        if paper is None:
            paper = ExamPaper(
                paper_name=sample["name"],
                paper_type="FIXED",
                bank_id=bank.id,
                total_score=100,
                pass_score=60,
                exam_duration_seconds=90 * 60,
                status=sample["status"],
                legacy_id=sample["legacy_id"],
                legacy_payload=metadata,
                remark=sample["source"],
                created_by=1,
                updated_by=1,
                created_at=sample["created_at"],
                updated_at=sample["created_at"],
            )
            db.add(paper)
            db.flush()
        else:
            paper.paper_name = sample["name"]
            paper.paper_type = "FIXED"
            paper.bank_id = bank.id
            paper.total_score = 100
            paper.pass_score = 60
            paper.exam_duration_seconds = 90 * 60
            paper.status = sample["status"]
            paper.legacy_payload = metadata
            paper.remark = sample["source"]
            paper.updated_by = 1
            db.add(paper)
        paper_by_legacy_id[sample["legacy_id"]] = paper
        question_count = db.query(ExamPaperQuestion).filter(
            ExamPaperQuestion.paper_id == paper.id,
            ExamPaperQuestion.is_deleted.is_(False),
        ).count()
        if question_count != len(questions):
            db.query(ExamPaperQuestion).filter(ExamPaperQuestion.paper_id == paper.id).delete(synchronize_session=False)
            db.add_all(
                ExamPaperQuestion(
                    paper_id=paper.id,
                    question_id=question.id,
                    question_type=question.question_type,
                    score=1,
                    sort=index,
                    created_by=1,
                    updated_by=1,
                )
                for index, question in enumerate(questions)
            )

    db.flush()
    for sample in TASK_SAMPLES:
        paper = paper_by_legacy_id.get(sample["paper_legacy_id"])
        if paper is None:
            continue
        start_at = datetime(*sample["start"], tzinfo=timezone.utc)
        end_at = datetime(*sample["end"], tzinfo=timezone.utc)
        task = db.query(TrueExamTask).filter(TrueExamTask.task_no == sample["task_no"]).first()
        if task is None:
            task = TrueExamTask(
                task_no=sample["task_no"],
                task_name=sample["name"],
                paper_id=paper.id,
                scope_name=sample["scope"],
                start_at=start_at,
                end_at=end_at,
                assigned_count=sample["assigned"],
                submitted_count=sample["submitted"],
                average_score=sample["average"],
                pass_rate=sample["pass_rate"],
                status=sample["status"],
                remark="参考图样板数据",
                created_by=1,
                updated_by=1,
                created_at=sample["created_at"],
                updated_at=sample["created_at"],
            )
            db.add(task)
        else:
            task.task_name = sample["name"]
            task.paper_id = paper.id
            task.scope_name = sample["scope"]
            task.start_at = start_at
            task.end_at = end_at
            task.assigned_count = sample["assigned"]
            task.submitted_count = sample["submitted"]
            task.average_score = sample["average"]
            task.pass_rate = sample["pass_rate"]
            task.status = sample["status"]
            task.remark = "参考图样板数据"
            task.is_deleted = False
            task.updated_by = 1
            db.add(task)
    db.flush()
