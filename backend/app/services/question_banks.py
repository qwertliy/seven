from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from datetime import datetime

from sqlalchemy import String, case, cast, func, or_
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.certificate import Certificate
from app.models.question_bank import (
    ExamPaper,
    ExamPaperQuestion,
    ExamPaperRule,
    Question,
    QuestionBank,
    QuestionBankChapter,
    QuestionBankSubject,
    QuestionOption,
)
from app.models.true_exam import TrueExamTask
from app.schemas.question_banks import (
    ExamPaperRuleSaveRequest,
    ExamPaperSaveRequest,
    QuestionBankChapterSaveRequest,
    QuestionBankSaveRequest,
    QuestionBankSubjectSaveRequest,
    QuestionSaveRequest,
)


QUESTION_TYPES = {"SINGLE", "MULTIPLE", "JUDGE", "ANSWER"}
BANK_TYPES = {"BASIC", "SPRINT", "MIXED"}
COMMON_STATUSES = {"ACTIVE", "DISABLED"}
PAPER_STATUSES = {"DRAFT", "ACTIVE", "DISABLED"}
PAPER_TYPES = {"FIXED"}


def _normalize_text(value: str | None) -> str | None:
    """Trim text and convert blanks to None."""
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _decimal(value: float | int | Decimal | None) -> Decimal:
    """Convert one numeric value into a Decimal."""
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _question_bank_not_found() -> AppError:
    """Return a consistent not-found error."""
    return AppError("QUESTION-BANK-NOT-FOUND-001", "题库不存在", 404)


def _subject_not_found() -> AppError:
    """Return a consistent not-found error for subject."""
    return AppError("QUESTION-BANK-SUBJECT-NOT-FOUND-001", "科目不存在", 404)


def _chapter_not_found() -> AppError:
    """Return a consistent not-found error for chapter."""
    return AppError("QUESTION-BANK-CHAPTER-NOT-FOUND-001", "章节不存在", 404)


def _question_not_found() -> AppError:
    """Return a consistent not-found error for question."""
    return AppError("QUESTION-NOT-FOUND-001", "题目不存在", 404)


def _rule_not_found() -> AppError:
    """Return a consistent not-found error for exam paper rule."""
    return AppError("EXAM-PAPER-RULE-NOT-FOUND-001", "组卷规则不存在", 404)


def _paper_not_found() -> AppError:
    """Return a consistent not-found error for exam paper."""
    return AppError("EXAM-PAPER-NOT-FOUND-001", "试卷不存在", 404)


def _ensure_bank(db: Session, bank_id: int) -> QuestionBank:
    """Return one active question bank or raise an error."""
    bank = db.query(QuestionBank).filter(QuestionBank.id == bank_id, QuestionBank.is_deleted.is_(False)).first()
    if bank is None:
        raise _question_bank_not_found()
    return bank


def _ensure_subject(db: Session, subject_id: int) -> QuestionBankSubject:
    """Return one active subject or raise an error."""
    subject = db.query(QuestionBankSubject).filter(QuestionBankSubject.id == subject_id, QuestionBankSubject.is_deleted.is_(False)).first()
    if subject is None:
        raise _subject_not_found()
    return subject


def _ensure_chapter(db: Session, chapter_id: int) -> QuestionBankChapter:
    """Return one active chapter or raise an error."""
    chapter = db.query(QuestionBankChapter).filter(QuestionBankChapter.id == chapter_id, QuestionBankChapter.is_deleted.is_(False)).first()
    if chapter is None:
        raise _chapter_not_found()
    return chapter


def _ensure_question(db: Session, question_id: int) -> Question:
    """Return one active question or raise an error."""
    question = db.query(Question).filter(Question.id == question_id, Question.is_deleted.is_(False)).first()
    if question is None:
        raise _question_not_found()
    return question


def _ensure_rule(db: Session, rule_id: int) -> ExamPaperRule:
    """Return one active exam paper rule or raise an error."""
    rule = db.query(ExamPaperRule).filter(ExamPaperRule.id == rule_id, ExamPaperRule.is_deleted.is_(False)).first()
    if rule is None:
        raise _rule_not_found()
    return rule


def _ensure_paper(db: Session, paper_id: int) -> ExamPaper:
    """Return one active exam paper or raise an error."""
    paper = (
        db.query(ExamPaper)
        .filter(
            ExamPaper.id == paper_id,
            ExamPaper.is_deleted.is_(False),
            ExamPaper.paper_type != "RANDOM_SNAPSHOT",
        )
        .first()
    )
    if paper is None:
        raise _paper_not_found()
    return paper


def _resolve_dimension_names(db: Session, bank_items: list[QuestionBank]) -> dict[int, dict[str, list[str]]]:
    """Resolve certificate names for banks."""
    certificate_ids = {
        certificate_id
        for item in bank_items
        for certificate_id in (item.certificate_ids or [])
        if certificate_id is not None
    }

    certificate_name_map = {
        row.id: row.certificate_name
        for row in db.query(Certificate.id, Certificate.certificate_name).filter(Certificate.id.in_(certificate_ids)).all()
    }

    resolved: dict[int, dict[str, list[str]]] = {}
    for item in bank_items:
        bank_certificate_ids = [certificate_id for certificate_id in (item.certificate_ids or []) if certificate_id is not None]
        if not bank_certificate_ids and item.certificate_id is not None:
            bank_certificate_ids = [item.certificate_id]
        resolved[item.id] = {
            "certificateNames": [
                certificate_name_map.get(certificate_id)
                for certificate_id in bank_certificate_ids
                if certificate_name_map.get(certificate_id)
            ],
        }
    return resolved


def _bank_summary_counts(db: Session, bank_ids: list[int]) -> dict[int, dict[str, int]]:
    """Return summary counts for each bank."""
    if not bank_ids:
        return {}

    subject_count_map = {
        int(bank_id): int(count)
        for bank_id, count in (
            db.query(QuestionBankSubject.bank_id, func.count(QuestionBankSubject.id))
            .filter(QuestionBankSubject.bank_id.in_(bank_ids), QuestionBankSubject.is_deleted.is_(False))
            .group_by(QuestionBankSubject.bank_id)
            .all()
        )
    }
    chapter_count_map = {
        int(bank_id): int(count)
        for bank_id, count in (
            db.query(QuestionBankChapter.bank_id, func.count(QuestionBankChapter.id))
            .filter(QuestionBankChapter.bank_id.in_(bank_ids), QuestionBankChapter.is_deleted.is_(False))
            .group_by(QuestionBankChapter.bank_id)
            .all()
        )
    }
    question_rows = (
        db.query(
            Question.bank_id.label("bank_id"),
            func.count(Question.id).label("question_count"),
            func.coalesce(func.sum(case((Question.is_sprint.is_(True), 1), else_=0)), 0).label("sprint_question_count"),
            func.coalesce(func.sum(case((Question.is_exam_enabled.is_(True), 1), else_=0)), 0).label("exam_enabled_question_count"),
        )
        .filter(Question.bank_id.in_(bank_ids), Question.is_deleted.is_(False))
        .group_by(Question.bank_id)
        .all()
    )
    summary: dict[int, dict[str, int]] = {}
    for row in question_rows:
        summary[int(row.bank_id)] = {
            "subject_count": subject_count_map.get(int(row.bank_id), 0),
            "chapter_count": chapter_count_map.get(int(row.bank_id), 0),
            "question_count": int(row.question_count or 0),
            "sprint_question_count": int(row.sprint_question_count or 0),
            "exam_enabled_question_count": int(row.exam_enabled_question_count or 0),
        }
    for bank_id in bank_ids:
        summary.setdefault(
            bank_id,
            {
                "subject_count": subject_count_map.get(bank_id, 0),
                "chapter_count": chapter_count_map.get(bank_id, 0),
                "question_count": 0,
                "sprint_question_count": 0,
                "exam_enabled_question_count": 0,
            },
        )
    return summary


def _question_bank_snapshot(item: QuestionBank, resolved_names: dict[str, list[str]], counts: dict[str, int]) -> dict:
    """Serialize one question bank into a frontend-safe payload."""
    certificate_ids = [certificate_id for certificate_id in (item.certificate_ids or []) if certificate_id is not None]
    if not certificate_ids and item.certificate_id is not None:
        certificate_ids = [item.certificate_id]
    return {
        "id": item.id,
        "bankCode": item.bank_code,
        "bankName": item.bank_name,
        "bankType": item.bank_type,
        "certificateId": item.certificate_id,
        "certificateIds": certificate_ids,
        "certificateNames": resolved_names.get("certificateNames") or [],
        "status": item.status,
        "subjectCount": counts.get("subject_count", 0),
        "chapterCount": counts.get("chapter_count", 0),
        "questionCount": counts.get("question_count", 0),
        "sprintQuestionCount": counts.get("sprint_question_count", 0),
        "examEnabledQuestionCount": counts.get("exam_enabled_question_count", 0),
        "legacyWordClassId": item.legacy_word_class_id,
        "legacyCardLevelClassId": item.legacy_card_level_class_id,
        "legacyWordDirectionClassId": item.legacy_word_direction_class_id,
        "remark": item.remark,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _subject_snapshot(item: QuestionBankSubject) -> dict:
    """Serialize one subject."""
    return {
        "id": item.id,
        "bankId": item.bank_id,
        "subjectName": item.subject_name,
        "sort": item.sort,
        "status": item.status,
        "legacyId": item.legacy_id,
        "remark": item.remark,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _chapter_snapshot(item: QuestionBankChapter) -> dict:
    """Serialize one chapter."""
    return {
        "id": item.id,
        "bankId": item.bank_id,
        "subjectId": item.subject_id,
        "chapterName": item.chapter_name,
        "sort": item.sort,
        "isTry": item.is_try,
        "isSprint": item.is_sprint,
        "status": item.status,
        "legacyId": item.legacy_id,
        "remark": item.remark,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _option_snapshot(item: QuestionOption) -> dict:
    """Serialize one question option."""
    return {
        "id": item.id,
        "questionId": item.question_id,
        "optionKey": item.option_key,
        "optionContent": item.option_content,
        "coverUrl": item.cover_url,
        "sort": item.sort,
        "isCorrect": item.is_correct,
        "legacyId": item.legacy_id,
        "remark": item.remark,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _question_snapshot(item: Question, options: list[dict] | None = None) -> dict:
    """Serialize one question."""
    return {
        "id": item.id,
        "bankId": item.bank_id,
        "subjectId": item.subject_id,
        "chapterId": item.chapter_id,
        "questionType": item.question_type,
        "title": item.title,
        "coverUrl": item.cover_url,
        "score": float(item.score) if item.score is not None else None,
        "correctAnswer": item.correct_answer,
        "analysis": item.analysis,
        "difficulty": item.difficulty,
        "isSprint": item.is_sprint,
        "isExamEnabled": item.is_exam_enabled,
        "practiceCount": item.practice_count,
        "correctRate": float(item.correct_rate) if item.correct_rate is not None else None,
        "status": item.status,
        "legacyId": item.legacy_id,
        "legacyPayload": item.legacy_payload,
        "remark": item.remark,
        "options": options or [],
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _rule_snapshot(item: ExamPaperRule) -> dict:
    """Serialize one exam paper rule."""
    return {
        "id": item.id,
        "ruleName": item.rule_name,
        "bankId": item.bank_id,
        "certificateId": item.certificate_id,
        "judgeNum": item.judge_num,
        "judgeScore": float(item.judge_score),
        "singleNum": item.single_num,
        "singleScore": float(item.single_score),
        "multipleNum": item.multiple_num,
        "multipleScore": float(item.multiple_score),
        "answerNum": item.answer_num,
        "answerScore": float(item.answer_score),
        "passScore": float(item.pass_score),
        "totalScore": float(item.total_score),
        "examDurationSeconds": item.exam_duration_seconds,
        "status": item.status,
        "legacyId": item.legacy_id,
        "remark": item.remark,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _paper_question_snapshot(item: ExamPaperQuestion) -> dict:
    """Serialize one paper-question relation."""
    return {
        "id": item.id,
        "paperId": item.paper_id,
        "questionId": item.question_id,
        "questionType": item.question_type,
        "score": float(item.score),
        "sort": item.sort,
        "remark": item.remark,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def _paper_snapshot(item: ExamPaper, questions: list[dict] | None = None, bank_name: str | None = None) -> dict:
    """Serialize one exam paper."""
    metadata = item.legacy_payload if isinstance(item.legacy_payload, dict) else {}
    return {
        "id": item.id,
        "paperName": item.paper_name,
        "paperType": item.paper_type,
        "ruleId": item.rule_id,
        "bankId": item.bank_id,
        "bankName": metadata.get("certificateDirection") or bank_name,
        "paperYear": metadata.get("year"),
        "paperBatch": metadata.get("batch"),
        "sourceFile": metadata.get("sourceFile"),
        "sourcePages": metadata.get("sourcePages"),
        "paperVersion": metadata.get("version"),
        "validationStatus": metadata.get("validationStatus"),
        "validationSummary": metadata.get("validationSummary"),
        "originalOrderLocked": metadata.get("originalOrderLocked", False),
        "totalScore": float(item.total_score),
        "passScore": float(item.pass_score),
        "examDurationSeconds": item.exam_duration_seconds,
        "status": item.status,
        "legacyId": item.legacy_id,
        "legacyPayload": item.legacy_payload,
        "remark": item.remark,
        "questions": questions or [],
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def list_question_banks(
    db: Session,
    keyword: str | None = None,
    bank_type: str | None = None,
    status: str | None = None,
    certificate_id: int | None = None,
    updated_after: datetime | None = None,
    updated_before: datetime | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    """List question banks with summary counts."""
    query = db.query(QuestionBank).filter(QuestionBank.is_deleted.is_(False))
    if keyword:
        like_value = f"%{_normalize_text(keyword) or keyword}%"
        query = query.filter(or_(QuestionBank.bank_name.ilike(like_value), QuestionBank.bank_code.ilike(like_value)))
    if bank_type:
        query = query.filter(QuestionBank.bank_type == bank_type)
    if status:
        query = query.filter(QuestionBank.status == status)
    if certificate_id is not None:
        query = query.filter(
            or_(
                cast(QuestionBank.certificate_ids, JSONB).contains([certificate_id]),
                QuestionBank.certificate_id == certificate_id,
            )
        )
    if updated_after is not None:
        query = query.filter(QuestionBank.updated_at >= updated_after)
    if updated_before is not None:
        query = query.filter(QuestionBank.updated_at <= updated_before)
    total = query.count()
    rows = query.order_by(QuestionBank.created_at.desc(), QuestionBank.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    if not rows:
        return [], total
    bank_ids = [item.id for item in rows]
    resolved_names = _resolve_dimension_names(db, rows)
    summary_map = _bank_summary_counts(db, bank_ids)
    items = [_question_bank_snapshot(item, resolved_names.get(item.id, {}), summary_map.get(item.id, {})) for item in rows]
    return items, total


def list_question_bank_tree(db: Session) -> list[dict]:
    """Return all active question banks with nested subjects and chapters."""
    banks = db.query(QuestionBank).filter(QuestionBank.is_deleted.is_(False)).order_by(QuestionBank.created_at.desc(), QuestionBank.id.desc()).all()
    if not banks:
        return []
    bank_ids = [item.id for item in banks]
    subjects = (
        db.query(QuestionBankSubject)
        .filter(QuestionBankSubject.bank_id.in_(bank_ids), QuestionBankSubject.is_deleted.is_(False))
        .order_by(QuestionBankSubject.sort.asc(), QuestionBankSubject.id.asc())
        .all()
    )
    subject_ids = [item.id for item in subjects]
    chapters = (
        db.query(QuestionBankChapter)
        .filter(QuestionBankChapter.subject_id.in_(subject_ids), QuestionBankChapter.is_deleted.is_(False))
        .order_by(QuestionBankChapter.sort.asc(), QuestionBankChapter.id.asc())
        .all()
        if subject_ids
        else []
    )
    subject_map: dict[int, list[QuestionBankSubject]] = defaultdict(list)
    for subject in subjects:
        subject_map[subject.bank_id].append(subject)
    chapter_map: dict[int, list[dict]] = defaultdict(list)
    for chapter in chapters:
        chapter_map[chapter.subject_id].append(_chapter_snapshot(chapter))
    resolved_names = _resolve_dimension_names(db, banks)
    summary_map = _bank_summary_counts(db, bank_ids)
    items: list[dict] = []
    for bank in banks:
        items.append(
            {
                **_question_bank_snapshot(bank, resolved_names.get(bank.id, {}), summary_map.get(bank.id, {})),
                "subjects": [
                    {**_subject_snapshot(subject), "chapters": chapter_map.get(subject.id, [])}
                    for subject in subject_map.get(bank.id, [])
                ],
            }
        )
    return items


def get_question_bank_or_404(db: Session, bank_id: int) -> QuestionBank:
    """Fetch one question bank or raise a not-found error."""
    return _ensure_bank(db, bank_id)


def get_question_bank_detail(db: Session, bank_id: int) -> dict:
    """Return one question bank with nested subjects and chapters."""
    bank = get_question_bank_or_404(db, bank_id)
    resolved_names = _resolve_dimension_names(db, [bank]).get(bank.id, {})
    subjects = (
        db.query(QuestionBankSubject)
        .filter(QuestionBankSubject.bank_id == bank.id, QuestionBankSubject.is_deleted.is_(False))
        .order_by(QuestionBankSubject.sort.asc(), QuestionBankSubject.id.asc())
        .all()
    )
    subject_ids = [item.id for item in subjects]
    chapters = (
        db.query(QuestionBankChapter)
        .filter(QuestionBankChapter.subject_id.in_(subject_ids), QuestionBankChapter.is_deleted.is_(False))
        .order_by(QuestionBankChapter.sort.asc(), QuestionBankChapter.id.asc())
        .all()
        if subject_ids
        else []
    )
    chapter_map: dict[int, list[dict]] = defaultdict(list)
    for chapter in chapters:
        chapter_map[chapter.subject_id].append(_chapter_snapshot(chapter))
    return {
        **_question_bank_snapshot(
            bank,
            resolved_names,
            {
                "subject_count": len(subjects),
                "chapter_count": len(chapters),
            },
        ),
        "subjects": [{**_subject_snapshot(subject), "chapters": chapter_map.get(subject.id, [])} for subject in subjects],
    }


def create_question_bank(db: Session, payload: QuestionBankSaveRequest, operator_id: int | None = None) -> dict:
    """Create one question bank."""
    if payload.bank_type not in BANK_TYPES:
        raise AppError("QUESTION-BANK-TYPE-INVALID", "题库类型不正确", 400)
    if payload.status not in COMMON_STATUSES:
        raise AppError("QUESTION-BANK-STATUS-INVALID", "题库状态不正确", 400)
    if db.query(QuestionBank).filter(QuestionBank.bank_code == payload.bank_code, QuestionBank.is_deleted.is_(False)).first() is not None:
        raise AppError("QUESTION-BANK-CODE-CONFLICT", "题库编码已存在", 409)
    certificate_ids = sorted({int(certificate_id) for certificate_id in payload.certificate_ids if certificate_id is not None})
    if certificate_ids:
        existing_certificate_ids = {
            row.id
            for row in db.query(Certificate.id).filter(
                Certificate.id.in_(certificate_ids),
                Certificate.is_deleted.is_(False),
            ).all()
        }
        missing_certificate_ids = [certificate_id for certificate_id in certificate_ids if certificate_id not in existing_certificate_ids]
        if missing_certificate_ids:
            raise AppError("QUESTION-BANK-CERTIFICATE-NOT-FOUND", "证书不存在", 404)
    item = QuestionBank(
        bank_code=payload.bank_code.strip(),
        bank_name=payload.bank_name.strip(),
        bank_type=payload.bank_type,
        certificate_id=certificate_ids[0] if certificate_ids else None,
        certificate_ids=certificate_ids,
        status=payload.status,
        legacy_word_class_id=payload.legacy_word_class_id,
        legacy_card_level_class_id=payload.legacy_card_level_class_id,
        legacy_word_direction_class_id=payload.legacy_word_direction_class_id,
        legacy_payload=payload.legacy_payload,
        remark=_normalize_text(payload.remark),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_question_bank", item.id, item.bank_name)
    set_audit_content(f"新增题库【{item.bank_name}】")
    set_audit_diff({"bankCode": item.bank_code, "bankType": item.bank_type, "status": item.status})
    return _question_bank_snapshot(item, {}, {})


def update_question_bank(db: Session, bank_id: int, payload: QuestionBankSaveRequest, operator_id: int | None = None) -> dict:
    """Update one question bank."""
    if payload.bank_type not in BANK_TYPES:
        raise AppError("QUESTION-BANK-TYPE-INVALID", "题库类型不正确", 400)
    if payload.status not in COMMON_STATUSES:
        raise AppError("QUESTION-BANK-STATUS-INVALID", "题库状态不正确", 400)
    item = get_question_bank_or_404(db, bank_id)
    existed = (
        db.query(QuestionBank)
        .filter(QuestionBank.bank_code == payload.bank_code, QuestionBank.id != bank_id, QuestionBank.is_deleted.is_(False))
        .first()
    )
    if existed is not None:
        raise AppError("QUESTION-BANK-CODE-CONFLICT", "题库编码已存在", 409)
    certificate_ids = sorted({int(certificate_id) for certificate_id in payload.certificate_ids if certificate_id is not None})
    if certificate_ids:
        existing_certificate_ids = {
            row.id
            for row in db.query(Certificate.id).filter(
                Certificate.id.in_(certificate_ids),
                Certificate.is_deleted.is_(False),
            ).all()
        }
        missing_certificate_ids = [certificate_id for certificate_id in certificate_ids if certificate_id not in existing_certificate_ids]
        if missing_certificate_ids:
            raise AppError("QUESTION-BANK-CERTIFICATE-NOT-FOUND", "证书不存在", 404)
    item.bank_code = payload.bank_code.strip()
    item.bank_name = payload.bank_name.strip()
    item.bank_type = payload.bank_type
    item.certificate_id = certificate_ids[0] if certificate_ids else None
    item.certificate_ids = certificate_ids
    item.status = payload.status
    item.legacy_word_class_id = payload.legacy_word_class_id
    item.legacy_card_level_class_id = payload.legacy_card_level_class_id
    item.legacy_word_direction_class_id = payload.legacy_word_direction_class_id
    item.legacy_payload = payload.legacy_payload
    item.remark = _normalize_text(payload.remark)
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_question_bank", item.id, item.bank_name)
    set_audit_content(f"修改题库【{item.bank_name}】")
    set_audit_diff({"bankCode": item.bank_code, "bankType": item.bank_type, "status": item.status})
    return _question_bank_snapshot(item, {}, {})


def update_question_bank_status(db: Session, bank_id: int, status: str, operator_id: int | None = None) -> dict:
    """Update one question bank status."""
    if status not in COMMON_STATUSES:
        raise AppError("QUESTION-BANK-STATUS-INVALID", "题库状态不正确", 400)
    item = get_question_bank_or_404(db, bank_id)
    before_status = item.status
    item.status = status
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_question_bank", item.id, item.bank_name)
    set_audit_content(f"将题库【{item.bank_name}】状态由【{before_status}】改为【{item.status}】")
    set_audit_diff({"bankId": item.id, "bankCode": item.bank_code, "beforeStatus": before_status, "afterStatus": item.status})
    return _question_bank_snapshot(item, {}, {})


def delete_question_bank(db: Session, bank_id: int, operator_id: int | None = None) -> None:
    """Soft delete one question bank."""
    item = get_question_bank_or_404(db, bank_id)
    item.is_deleted = True
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    set_audit_target("education_question_bank", item.id, item.bank_name)
    set_audit_content(f"删除题库【{item.bank_name}】")
    set_audit_diff({"bankId": item.id, "bankCode": item.bank_code})


def list_question_bank_subjects(db: Session, bank_id: int) -> list[dict]:
    """List subjects under one bank."""
    _ensure_bank(db, bank_id)
    rows = (
        db.query(QuestionBankSubject)
        .filter(QuestionBankSubject.bank_id == bank_id, QuestionBankSubject.is_deleted.is_(False))
        .order_by(QuestionBankSubject.sort.asc(), QuestionBankSubject.id.asc())
        .all()
    )
    return [_subject_snapshot(item) for item in rows]


def create_question_bank_subject(
    db: Session,
    bank_id: int,
    payload: QuestionBankSubjectSaveRequest,
    operator_id: int | None = None,
) -> dict:
    """Create one subject under a question bank."""
    _ensure_bank(db, bank_id)
    if payload.status not in COMMON_STATUSES:
        raise AppError("QUESTION-BANK-SUBJECT-STATUS-INVALID", "科目状态不正确", 400)
    item = QuestionBankSubject(
        bank_id=bank_id,
        subject_name=payload.subject_name.strip(),
        sort=payload.sort,
        status=payload.status,
        legacy_id=payload.legacy_id,
        remark=_normalize_text(payload.remark),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_question_bank_subject", item.id, item.subject_name)
    set_audit_content(f"新增科目【{item.subject_name}】")
    set_audit_diff({"bankId": bank_id, "subjectName": item.subject_name})
    return _subject_snapshot(item)


def update_question_bank_subject(
    db: Session,
    subject_id: int,
    payload: QuestionBankSubjectSaveRequest,
    operator_id: int | None = None,
) -> dict:
    """Update one subject."""
    item = _ensure_subject(db, subject_id)
    if payload.status not in COMMON_STATUSES:
        raise AppError("QUESTION-BANK-SUBJECT-STATUS-INVALID", "科目状态不正确", 400)
    item.subject_name = payload.subject_name.strip()
    item.sort = payload.sort
    item.status = payload.status
    item.legacy_id = payload.legacy_id
    item.remark = _normalize_text(payload.remark)
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_question_bank_subject", item.id, item.subject_name)
    set_audit_content(f"修改科目【{item.subject_name}】")
    set_audit_diff({"subjectId": item.id, "subjectName": item.subject_name, "status": item.status})
    return _subject_snapshot(item)


def delete_question_bank_subject(db: Session, subject_id: int, operator_id: int | None = None) -> None:
    """Soft delete one subject."""
    item = _ensure_subject(db, subject_id)
    item.is_deleted = True
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    set_audit_target("education_question_bank_subject", item.id, item.subject_name)
    set_audit_content(f"删除科目【{item.subject_name}】")
    set_audit_diff({"subjectId": item.id})


def list_question_bank_chapters(db: Session, subject_id: int) -> list[dict]:
    """List chapters under one subject."""
    _ensure_subject(db, subject_id)
    rows = (
        db.query(QuestionBankChapter)
        .filter(QuestionBankChapter.subject_id == subject_id, QuestionBankChapter.is_deleted.is_(False))
        .order_by(QuestionBankChapter.sort.asc(), QuestionBankChapter.id.asc())
        .all()
    )
    return [_chapter_snapshot(item) for item in rows]


def create_question_bank_chapter(
    db: Session,
    bank_id: int,
    payload: QuestionBankChapterSaveRequest,
    operator_id: int | None = None,
) -> dict:
    """Create one chapter under a subject."""
    _ensure_bank(db, bank_id)
    subject = _ensure_subject(db, payload.subject_id)
    if subject.bank_id != bank_id:
        raise AppError("QUESTION-BANK-SUBJECT-SCOPE-001", "科目不属于当前题库", 400)
    if payload.status not in COMMON_STATUSES:
        raise AppError("QUESTION-BANK-CHAPTER-STATUS-INVALID", "章节状态不正确", 400)
    item = QuestionBankChapter(
        bank_id=bank_id,
        subject_id=payload.subject_id,
        chapter_name=payload.chapter_name.strip(),
        sort=payload.sort,
        is_try=payload.is_try,
        is_sprint=payload.is_sprint,
        status=payload.status,
        legacy_id=payload.legacy_id,
        remark=_normalize_text(payload.remark),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_question_bank_chapter", item.id, item.chapter_name)
    set_audit_content(f"新增章节【{item.chapter_name}】")
    set_audit_diff({"bankId": bank_id, "subjectId": item.subject_id, "chapterName": item.chapter_name})
    return _chapter_snapshot(item)


def update_question_bank_chapter(
    db: Session,
    chapter_id: int,
    payload: QuestionBankChapterSaveRequest,
    operator_id: int | None = None,
) -> dict:
    """Update one chapter."""
    item = _ensure_chapter(db, chapter_id)
    subject = _ensure_subject(db, payload.subject_id)
    if subject.bank_id != item.bank_id:
        raise AppError("QUESTION-BANK-SUBJECT-SCOPE-001", "科目不属于当前题库", 400)
    if payload.status not in COMMON_STATUSES:
        raise AppError("QUESTION-BANK-CHAPTER-STATUS-INVALID", "章节状态不正确", 400)
    item.subject_id = payload.subject_id
    item.chapter_name = payload.chapter_name.strip()
    item.sort = payload.sort
    item.is_try = payload.is_try
    item.is_sprint = payload.is_sprint
    item.status = payload.status
    item.legacy_id = payload.legacy_id
    item.remark = _normalize_text(payload.remark)
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_question_bank_chapter", item.id, item.chapter_name)
    set_audit_content(f"修改章节【{item.chapter_name}】")
    set_audit_diff({"chapterId": item.id, "subjectId": item.subject_id, "status": item.status})
    return _chapter_snapshot(item)


def delete_question_bank_chapter(db: Session, chapter_id: int, operator_id: int | None = None) -> None:
    """Soft delete one chapter."""
    item = _ensure_chapter(db, chapter_id)
    item.is_deleted = True
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    set_audit_target("education_question_bank_chapter", item.id, item.chapter_name)
    set_audit_content(f"删除章节【{item.chapter_name}】")
    set_audit_diff({"chapterId": item.id})


def list_questions(
    db: Session,
    keyword: str | None = None,
    bank_id: int | None = None,
    subject_id: int | None = None,
    chapter_id: int | None = None,
    question_type: str | None = None,
    status: str | None = None,
    is_sprint: bool | None = None,
    is_exam_enabled: bool | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    """List questions with server-side filters and pagination."""
    query = db.query(Question).filter(Question.is_deleted.is_(False))
    if keyword:
        like_value = f"%{_normalize_text(keyword) or keyword}%"
        query = query.filter(or_(Question.title.ilike(like_value), Question.correct_answer.ilike(like_value)))
    if bank_id is not None:
        query = query.filter(Question.bank_id == bank_id)
    if subject_id is not None:
        query = query.filter(Question.subject_id == subject_id)
    if chapter_id is not None:
        query = query.filter(Question.chapter_id == chapter_id)
    if question_type:
        query = query.filter(Question.question_type == question_type)
    if status:
        query = query.filter(Question.status == status)
    if is_sprint is not None:
        query = query.filter(Question.is_sprint.is_(is_sprint))
    if is_exam_enabled is not None:
        query = query.filter(Question.is_exam_enabled.is_(is_exam_enabled))
    total = query.count()
    rows = query.order_by(Question.created_at.desc(), Question.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    if not rows:
        return [], total
    question_ids = [item.id for item in rows]
    option_rows = (
        db.query(QuestionOption)
        .filter(QuestionOption.question_id.in_(question_ids), QuestionOption.is_deleted.is_(False))
        .order_by(QuestionOption.sort.asc(), QuestionOption.id.asc())
        .all()
    )
    option_map: dict[int, list[dict]] = defaultdict(list)
    for option in option_rows:
        option_map[option.question_id].append(_option_snapshot(option))
    return [_question_snapshot(item, option_map.get(item.id, [])) for item in rows], total


def get_question_detail(db: Session, question_id: int) -> dict:
    """Return one question detail payload."""
    item = _ensure_question(db, question_id)
    rows = (
        db.query(QuestionOption)
        .filter(QuestionOption.question_id == item.id, QuestionOption.is_deleted.is_(False))
        .order_by(QuestionOption.sort.asc(), QuestionOption.id.asc())
        .all()
    )
    return _question_snapshot(item, [_option_snapshot(option) for option in rows])


def create_question(db: Session, payload: QuestionSaveRequest, operator_id: int | None = None) -> dict:
    """Create one question with options."""
    subject = _ensure_subject(db, payload.subject_id)
    chapter = _ensure_chapter(db, payload.chapter_id)
    if chapter.subject_id != subject.id:
        raise AppError("QUESTION-CHAPTER-SCOPE-001", "章节不属于当前科目", 400)
    if payload.question_type not in QUESTION_TYPES:
        raise AppError("QUESTION-TYPE-INVALID", "题型不正确", 400)
    if payload.status not in COMMON_STATUSES:
        raise AppError("QUESTION-STATUS-INVALID", "题目状态不正确", 400)
    item = Question(
        bank_id=subject.bank_id,
        subject_id=payload.subject_id,
        chapter_id=payload.chapter_id,
        question_type=payload.question_type,
        title=payload.title.strip(),
        cover_url=_normalize_text(payload.cover_url),
        score=_decimal(payload.score),
        correct_answer=_normalize_text(payload.correct_answer),
        analysis=_normalize_text(payload.analysis),
        difficulty=payload.difficulty,
        is_sprint=payload.is_sprint,
        is_exam_enabled=payload.is_exam_enabled,
        status=payload.status,
        legacy_id=payload.legacy_id,
        legacy_payload=payload.legacy_payload,
        remark=_normalize_text(payload.remark),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.flush()
    for index, option in enumerate(payload.options, start=1):
        option_key = option.option_key or chr(ord("A") + index - 1)
        db.add(
            QuestionOption(
                question_id=item.id,
                option_key=option_key,
                option_content=option.option_content.strip(),
                cover_url=_normalize_text(option.cover_url),
                sort=option.sort,
                is_correct=option.is_correct,
                legacy_id=option.legacy_id,
                remark=_normalize_text(option.remark),
                created_by=operator_id,
                updated_by=operator_id,
            )
        )
    db.commit()
    db.refresh(item)
    set_audit_target("education_question_bank_question", item.id, item.title[:32])
    set_audit_content(f"新增题目【{item.title[:32]}】")
    set_audit_diff({"questionId": item.id, "questionType": item.question_type, "status": item.status})
    return get_question_detail(db, item.id)


def update_question(db: Session, question_id: int, payload: QuestionSaveRequest, operator_id: int | None = None) -> dict:
    """Update one question and replace its options."""
    item = _ensure_question(db, question_id)
    subject = _ensure_subject(db, payload.subject_id)
    chapter = _ensure_chapter(db, payload.chapter_id)
    if chapter.subject_id != subject.id:
        raise AppError("QUESTION-CHAPTER-SCOPE-001", "章节不属于当前科目", 400)
    if subject.bank_id != item.bank_id:
        raise AppError("QUESTION-SUBJECT-SCOPE-001", "科目不属于当前题库", 400)
    if payload.question_type not in QUESTION_TYPES:
        raise AppError("QUESTION-TYPE-INVALID", "题型不正确", 400)
    if payload.status not in COMMON_STATUSES:
        raise AppError("QUESTION-STATUS-INVALID", "题目状态不正确", 400)
    item.subject_id = payload.subject_id
    item.chapter_id = payload.chapter_id
    item.question_type = payload.question_type
    item.title = payload.title.strip()
    item.cover_url = _normalize_text(payload.cover_url)
    item.score = _decimal(payload.score)
    item.correct_answer = _normalize_text(payload.correct_answer)
    item.analysis = _normalize_text(payload.analysis)
    item.difficulty = payload.difficulty
    item.is_sprint = payload.is_sprint
    item.is_exam_enabled = payload.is_exam_enabled
    item.status = payload.status
    item.legacy_id = payload.legacy_id
    item.legacy_payload = payload.legacy_payload
    item.remark = _normalize_text(payload.remark)
    item.updated_by = operator_id
    db.query(QuestionOption).filter(QuestionOption.question_id == item.id).delete(synchronize_session=False)
    db.flush()
    for index, option in enumerate(payload.options, start=1):
        option_key = option.option_key or chr(ord("A") + index - 1)
        db.add(
            QuestionOption(
                question_id=item.id,
                option_key=option_key,
                option_content=option.option_content.strip(),
                cover_url=_normalize_text(option.cover_url),
                sort=option.sort,
                is_correct=option.is_correct,
                legacy_id=option.legacy_id,
                remark=_normalize_text(option.remark),
                created_by=operator_id,
                updated_by=operator_id,
            )
        )
    db.commit()
    db.refresh(item)
    set_audit_target("education_question_bank_question", item.id, item.title[:32])
    set_audit_content(f"修改题目【{item.title[:32]}】")
    set_audit_diff({"questionId": item.id, "questionType": item.question_type, "status": item.status})
    return get_question_detail(db, item.id)


def delete_question(db: Session, question_id: int, operator_id: int | None = None) -> None:
    """Soft delete one question."""
    item = _ensure_question(db, question_id)
    item.is_deleted = True
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    set_audit_target("education_question_bank_question", item.id, item.title[:32])
    set_audit_content(f"删除题目【{item.title[:32]}】")
    set_audit_diff({"questionId": item.id})


def list_exam_paper_rules(
    db: Session,
    keyword: str | None = None,
    status: str | None = None,
    certificate_id: int | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    """List exam paper rules with certificate and bank names."""
    query = db.query(ExamPaperRule).filter(ExamPaperRule.is_deleted.is_(False))
    if keyword:
        like_value = f"%{_normalize_text(keyword) or keyword}%"
        query = query.filter(or_(ExamPaperRule.rule_name.ilike(like_value), ExamPaperRule.id.cast(String).ilike(like_value)))
    if status:
        query = query.filter(ExamPaperRule.status == status)
    if certificate_id is not None:
        query = query.filter(ExamPaperRule.certificate_id == certificate_id)
    total = query.count()
    rows = query.order_by(ExamPaperRule.created_at.desc(), ExamPaperRule.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    if not rows:
        return [], total
    bank_ids = [item.bank_id for item in rows]
    bank_name_map = {row.id: row.bank_name for row in db.query(QuestionBank.id, QuestionBank.bank_name).filter(QuestionBank.id.in_(bank_ids)).all()}
    certificate_ids = [item.certificate_id for item in rows if item.certificate_id is not None]
    certificate_name_map = {
        row.id: row.certificate_name
        for row in db.query(Certificate.id, Certificate.certificate_name).filter(Certificate.id.in_(certificate_ids)).all()
    }
    items = []
    for item in rows:
        snapshot = _rule_snapshot(item)
        snapshot["bankName"] = bank_name_map.get(item.bank_id)
        snapshot["certificateName"] = certificate_name_map.get(item.certificate_id) if item.certificate_id is not None else None
        items.append(snapshot)
    return items, total


def create_exam_paper_rule(db: Session, payload: ExamPaperRuleSaveRequest, operator_id: int | None = None) -> dict:
    """Create one exam paper rule."""
    _ensure_bank(db, payload.bank_id)
    if payload.status not in COMMON_STATUSES:
        raise AppError("EXAM-PAPER-RULE-STATUS-INVALID", "组卷规则状态不正确", 400)
    item = ExamPaperRule(
        rule_name=payload.rule_name.strip(),
        bank_id=payload.bank_id,
        certificate_id=payload.certificate_id,
        judge_num=payload.judge_num,
        judge_score=_decimal(payload.judge_score),
        single_num=payload.single_num,
        single_score=_decimal(payload.single_score),
        multiple_num=payload.multiple_num,
        multiple_score=_decimal(payload.multiple_score),
        answer_num=payload.answer_num,
        answer_score=_decimal(payload.answer_score),
        pass_score=_decimal(payload.pass_score),
        total_score=_decimal(payload.total_score),
        exam_duration_seconds=payload.exam_duration_seconds,
        status=payload.status,
        legacy_id=payload.legacy_id,
        remark=_normalize_text(payload.remark),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_exam_paper_rule", item.id, item.rule_name)
    set_audit_content(f"新增组卷规则【{item.rule_name}】")
    set_audit_diff({"ruleName": item.rule_name, "bankId": item.bank_id, "status": item.status})
    return _rule_snapshot(item)


def update_exam_paper_rule(db: Session, rule_id: int, payload: ExamPaperRuleSaveRequest, operator_id: int | None = None) -> dict:
    """Update one exam paper rule."""
    item = _ensure_rule(db, rule_id)
    _ensure_bank(db, payload.bank_id)
    if payload.status not in COMMON_STATUSES:
        raise AppError("EXAM-PAPER-RULE-STATUS-INVALID", "组卷规则状态不正确", 400)
    item.rule_name = payload.rule_name.strip()
    item.bank_id = payload.bank_id
    item.certificate_id = payload.certificate_id
    item.judge_num = payload.judge_num
    item.judge_score = _decimal(payload.judge_score)
    item.single_num = payload.single_num
    item.single_score = _decimal(payload.single_score)
    item.multiple_num = payload.multiple_num
    item.multiple_score = _decimal(payload.multiple_score)
    item.answer_num = payload.answer_num
    item.answer_score = _decimal(payload.answer_score)
    item.pass_score = _decimal(payload.pass_score)
    item.total_score = _decimal(payload.total_score)
    item.exam_duration_seconds = payload.exam_duration_seconds
    item.status = payload.status
    item.legacy_id = payload.legacy_id
    item.remark = _normalize_text(payload.remark)
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_exam_paper_rule", item.id, item.rule_name)
    set_audit_content(f"修改组卷规则【{item.rule_name}】")
    set_audit_diff({"ruleId": item.id, "ruleName": item.rule_name, "status": item.status})
    return _rule_snapshot(item)


def delete_exam_paper_rule(db: Session, rule_id: int, operator_id: int | None = None) -> None:
    """Soft delete one exam paper rule."""
    item = _ensure_rule(db, rule_id)
    item.is_deleted = True
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    set_audit_target("education_exam_paper_rule", item.id, item.rule_name)
    set_audit_content(f"删除组卷规则【{item.rule_name}】")
    set_audit_diff({"ruleId": item.id})


def _exam_paper_query(
    db: Session,
    *,
    keyword: str | None = None,
    bank_id: int | None = None,
    status: str | None = None,
    paper_type: str | None = None,
    paper_year: str | None = None,
    direction: str | None = None,
    validation_status: str | None = None,
):
    """Build the shared filtered exam-paper query used by lists and statistics."""
    query = db.query(ExamPaper).filter(
        ExamPaper.is_deleted.is_(False),
        ExamPaper.paper_type != "RANDOM_SNAPSHOT",
    )
    if keyword:
        like_value = f"%{_normalize_text(keyword) or keyword}%"
        query = query.filter(or_(ExamPaper.paper_name.ilike(like_value), ExamPaper.id.cast(String).ilike(like_value)))
    if bank_id is not None:
        query = query.filter(ExamPaper.bank_id == bank_id)
    if status:
        query = query.filter(ExamPaper.status == status)
    if paper_type:
        query = query.filter(ExamPaper.paper_type == paper_type)
    if paper_year:
        query = query.filter(ExamPaper.legacy_payload["year"].as_string() == paper_year.strip())
    if direction:
        query = query.filter(ExamPaper.legacy_payload["certificateDirection"].as_string().ilike(f"%{direction.strip()}%"))
    if validation_status:
        query = query.filter(ExamPaper.legacy_payload["validationStatus"].as_string() == validation_status)
    return query


def list_exam_papers(
    db: Session,
    keyword: str | None = None,
    bank_id: int | None = None,
    status: str | None = None,
    paper_type: str | None = None,
    paper_year: str | None = None,
    direction: str | None = None,
    validation_status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    """List exam papers with nested paper questions."""
    query = _exam_paper_query(
        db,
        keyword=keyword,
        bank_id=bank_id,
        status=status,
        paper_type=paper_type,
        paper_year=paper_year,
        direction=direction,
        validation_status=validation_status,
    )
    total = query.count()
    rows = query.order_by(ExamPaper.created_at.desc(), ExamPaper.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    if not rows:
        return [], total
    paper_ids = [item.id for item in rows]
    paper_question_rows = (
        db.query(ExamPaperQuestion)
        .filter(ExamPaperQuestion.paper_id.in_(paper_ids), ExamPaperQuestion.is_deleted.is_(False))
        .order_by(ExamPaperQuestion.sort.asc(), ExamPaperQuestion.id.asc())
        .all()
    )
    paper_question_map: dict[int, list[dict]] = defaultdict(list)
    for row in paper_question_rows:
        paper_question_map[row.paper_id].append(_paper_question_snapshot(row))
    bank_names = {
        item.id: item.bank_name
        for item in db.query(QuestionBank).filter(QuestionBank.id.in_([item.bank_id for item in rows])).all()
    }
    return [_paper_snapshot(item, paper_question_map.get(item.id, []), bank_names.get(item.bank_id)) for item in rows], total


def get_exam_paper_stats(
    db: Session,
    *,
    keyword: str | None = None,
    bank_id: int | None = None,
    status: str | None = None,
    paper_type: str | None = None,
    paper_year: str | None = None,
    direction: str | None = None,
    validation_status: str | None = None,
) -> dict:
    """Return paper summary counts for the same filtered result as the paper table."""
    query = _exam_paper_query(
        db,
        keyword=keyword,
        bank_id=bank_id,
        status=status,
        paper_type=paper_type,
        paper_year=paper_year,
        direction=direction,
        validation_status=validation_status,
    )
    papers = query.with_entities(ExamPaper.id, ExamPaper.status, ExamPaper.legacy_payload).all()
    paper_ids = [paper_id for paper_id, _, _ in papers]
    linked = 0
    if paper_ids:
        linked = int(
            db.query(func.count(TrueExamTask.id))
            .filter(TrueExamTask.paper_id.in_(paper_ids), TrueExamTask.is_deleted.is_(False))
            .scalar()
            or 0
        )
    pending = sum(
        1
        for _, _, metadata in papers
        if not isinstance(metadata, dict) or metadata.get("validationStatus") != "PASSED"
    )
    return {
        "total": len(papers),
        "active": sum(status_value == "ACTIVE" for _, status_value, _ in papers),
        "pending": pending,
        "linked": linked,
    }


def create_exam_paper(db: Session, payload: ExamPaperSaveRequest, operator_id: int | None = None) -> dict:
    """Create one exam paper."""
    _ensure_bank(db, payload.bank_id)
    if payload.rule_id is not None:
        _ensure_rule(db, payload.rule_id)
    if payload.paper_type not in PAPER_TYPES:
        raise AppError("EXAM-PAPER-TYPE-INVALID", "试卷类型不正确", 400)
    if payload.status not in PAPER_STATUSES:
        raise AppError("EXAM-PAPER-STATUS-INVALID", "试卷状态不正确", 400)
    item = ExamPaper(
        paper_name=payload.paper_name.strip(),
        paper_type=payload.paper_type,
        rule_id=payload.rule_id,
        bank_id=payload.bank_id,
        total_score=_decimal(payload.total_score),
        pass_score=_decimal(payload.pass_score),
        exam_duration_seconds=payload.exam_duration_seconds,
        status=payload.status,
        legacy_id=payload.legacy_id,
        legacy_payload=payload.legacy_payload,
        remark=_normalize_text(payload.remark),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.flush()
    for question in payload.questions:
        _ensure_question(db, question.question_id)
        db.add(
            ExamPaperQuestion(
                paper_id=item.id,
                question_id=question.question_id,
                question_type=question.question_type,
                score=_decimal(question.score),
                sort=question.sort,
                remark=_normalize_text(question.remark),
                created_by=operator_id,
                updated_by=operator_id,
            )
        )
    db.commit()
    db.refresh(item)
    set_audit_target("education_exam_paper", item.id, item.paper_name)
    set_audit_content(f"新增试卷【{item.paper_name}】")
    set_audit_diff({"paperName": item.paper_name, "paperType": item.paper_type, "status": item.status})
    return get_exam_paper_detail(db, item.id)


def update_exam_paper(db: Session, paper_id: int, payload: ExamPaperSaveRequest, operator_id: int | None = None) -> dict:
    """Update one exam paper."""
    item = _ensure_paper(db, paper_id)
    _ensure_bank(db, payload.bank_id)
    if payload.rule_id is not None:
        _ensure_rule(db, payload.rule_id)
    if payload.paper_type not in PAPER_TYPES:
        raise AppError("EXAM-PAPER-TYPE-INVALID", "试卷类型不正确", 400)
    if payload.status not in PAPER_STATUSES:
        raise AppError("EXAM-PAPER-STATUS-INVALID", "试卷状态不正确", 400)
    item.paper_name = payload.paper_name.strip()
    item.paper_type = payload.paper_type
    item.rule_id = payload.rule_id
    item.bank_id = payload.bank_id
    item.total_score = _decimal(payload.total_score)
    item.pass_score = _decimal(payload.pass_score)
    item.exam_duration_seconds = payload.exam_duration_seconds
    item.status = payload.status
    item.legacy_id = payload.legacy_id
    item.legacy_payload = payload.legacy_payload
    item.remark = _normalize_text(payload.remark)
    item.updated_by = operator_id
    db.query(ExamPaperQuestion).filter(ExamPaperQuestion.paper_id == item.id).delete(synchronize_session=False)
    db.flush()
    for question in payload.questions:
        _ensure_question(db, question.question_id)
        db.add(
            ExamPaperQuestion(
                paper_id=item.id,
                question_id=question.question_id,
                question_type=question.question_type,
                score=_decimal(question.score),
                sort=question.sort,
                remark=_normalize_text(question.remark),
                created_by=operator_id,
                updated_by=operator_id,
            )
        )
    db.commit()
    db.refresh(item)
    set_audit_target("education_exam_paper", item.id, item.paper_name)
    set_audit_content(f"修改试卷【{item.paper_name}】")
    set_audit_diff({"paperId": item.id, "paperName": item.paper_name, "status": item.status})
    return get_exam_paper_detail(db, item.id)


def get_exam_paper_detail(db: Session, paper_id: int) -> dict:
    """Return one exam paper detail payload."""
    item = _ensure_paper(db, paper_id)
    rows = (
        db.query(ExamPaperQuestion)
        .filter(ExamPaperQuestion.paper_id == item.id, ExamPaperQuestion.is_deleted.is_(False))
        .order_by(ExamPaperQuestion.sort.asc(), ExamPaperQuestion.id.asc())
        .all()
    )
    bank = db.query(QuestionBank).filter(QuestionBank.id == item.bank_id).first()
    return _paper_snapshot(item, [_paper_question_snapshot(row) for row in rows], bank.bank_name if bank else None)


def validate_exam_paper(db: Session, paper_id: int, operator_id: int | None = None) -> dict:
    """Validate paper question order, uniqueness, and score total, then persist the result."""
    item = _ensure_paper(db, paper_id)
    rows = (
        db.query(ExamPaperQuestion)
        .filter(ExamPaperQuestion.paper_id == item.id, ExamPaperQuestion.is_deleted.is_(False))
        .order_by(ExamPaperQuestion.sort.asc(), ExamPaperQuestion.id.asc())
        .all()
    )
    question_ids = [row.question_id for row in rows]
    if not rows:
        status, summary = "PENDING", "题目待核：尚未关联题目"
    elif len(set(question_ids)) != len(question_ids):
        status, summary = "WARNING", "有警告：存在重复题目"
    else:
        score_total = sum(Decimal(str(row.score)) for row in rows)
        expected = Decimal(str(item.total_score))
        if expected > 0 and score_total != expected:
            status, summary = "WARNING", f"有警告：题目分值合计 {score_total} 分，应为 {expected} 分"
        else:
            status, summary = "PASSED", f"{len(rows)}/{len(rows)} 已通过"
    metadata = dict(item.legacy_payload or {})
    metadata["validationStatus"] = status
    metadata["validationSummary"] = summary
    metadata["originalOrderLocked"] = status == "PASSED"
    item.legacy_payload = metadata
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    set_audit_target("education_exam_paper", item.id, item.paper_name)
    set_audit_content(f"校验真题卷【{item.paper_name}】")
    set_audit_diff({"validationStatus": status, "validationSummary": summary})
    return get_exam_paper_detail(db, item.id)


def delete_exam_paper(db: Session, paper_id: int, operator_id: int | None = None) -> None:
    """Soft delete one exam paper."""
    item = _ensure_paper(db, paper_id)
    item.is_deleted = True
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    set_audit_target("education_exam_paper", item.id, item.paper_name)
    set_audit_content(f"删除试卷【{item.paper_name}】")
    set_audit_diff({"paperId": item.id})
