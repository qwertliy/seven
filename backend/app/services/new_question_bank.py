"""Business services for the isolated new question bank center."""

from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.certificate import Certificate
from app.models.new_question_bank import (
    NewChapter, NewQuestion, NewQuestionBank, NewQuestionBankChapter, NewQuestionBankRule,
    NewQuestionBankSubject, NewQuestionOption, NewSubject,
)
from app.schemas.new_question_bank import (
    NewBankSaveRequest, NewChapterSaveRequest, NewQuestionSaveRequest, NewRuleSaveRequest,
    NewSubjectSaveRequest,
)
from app.services.code_generation import compact_code, sequence_segment


STATUSES = {"ACTIVE", "DISABLED"}
QUESTION_TYPES = {"SINGLE", "MULTIPLE", "JUDGE", "ANSWER"}
RULE_TYPES = {"TRIAL", "SPRINT", "OPEN_WINDOW", "CHAPTER_SCOPE"}


def _error(code: str, message: str, status: int = 400) -> AppError:
    """Build a consistent new question bank domain error."""
    return AppError(code, message, status)


def _validate(value: str, allowed: set[str], label: str) -> str:
    """Validate an enum value against the supported values."""
    if value not in allowed:
        raise _error("NEW-QUESTION-BANK-VALIDATION-001", f"{label}不合法")
    return value


def _one(db: Session, model: type, item_id: int, label: str):
    """Find an undeleted entity by ID."""
    item = db.query(model).filter(model.id == item_id, model.is_deleted.is_(False)).first()
    if item is None:
        raise _error("NEW-QUESTION-BANK-NOT-FOUND-001", f"{label}不存在", 404)
    return item


def _commit(db: Session, item, *, target_type: str, target_name: str, content: str, diff: dict) -> None:
    """Persist an entity change and write business-level audit context."""
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target(target_type, item.id, target_name)
    set_audit_content(content)
    set_audit_diff(diff)


def _generated_code(prefix: str, item_id: int) -> str:
    """Build a stable readable new question bank business code."""
    return compact_code(prefix, sequence_segment(item_id))


def _reserve_id(db: Session, sequence_name: str) -> int:
    """Reserve a PostgreSQL sequence value before inserting a coded entity."""
    return int(db.execute(text("SELECT nextval(:sequence_name)"), {"sequence_name": sequence_name}).scalar_one())


def _bank_snapshot(item: NewQuestionBank, counts: dict | None = None, scope: dict | None = None) -> dict:
    """Serialize one question bank."""
    return {"id": item.id, "bankCode": item.bank_code, "bankName": item.bank_name, "certificateId": item.certificate_id,
            "certificateName": (counts or {}).get("certificateName"),
            "isDefault": item.is_default, "bankType": item.bank_type,
            "status": item.status, "remark": item.remark, "subjectCount": (counts or {}).get("subjects", 0),
            "chapterCount": (counts or {}).get("chapters", 0), "questionCount": (counts or {}).get("questions", 0),
            "subjectIds": (scope or {}).get("subjectIds", []), "chapterIds": (scope or {}).get("chapterIds", []),
            "createdAt": item.created_at.isoformat() if item.created_at else None,
            "updatedAt": item.updated_at.isoformat() if item.updated_at else None}


def _subject_snapshot(item: NewSubject, counts: dict | None = None) -> dict:
    """Serialize one subject."""
    return {"id": item.id, "subjectCode": item.subject_code, "subjectName": item.subject_name, "certificateId": item.certificate_id,
            "certificateName": (counts or {}).get("certificateName"), "sort": item.sort,
            "status": item.status, "remark": item.remark, "chapterCount": (counts or {}).get("chapterCount", 0),
            "questionCount": (counts or {}).get("questionCount", 0), "createdAt": item.created_at.isoformat() if item.created_at else None,
            "updatedAt": item.updated_at.isoformat() if item.updated_at else None}


def _chapter_snapshot(item: NewChapter, subject_name: str | None = None, question_count: int = 0) -> dict:
    """Serialize one chapter."""
    return {"id": item.id, "subjectId": item.subject_id, "subjectName": subject_name, "chapterCode": item.chapter_code,
            "chapterName": item.chapter_name, "sort": item.sort, "status": item.status, "remark": item.remark,
            "questionCount": question_count,
            "createdAt": item.created_at.isoformat() if item.created_at else None,
            "updatedAt": item.updated_at.isoformat() if item.updated_at else None}


def _question_snapshot(item: NewQuestion, names: dict | None = None, options: list[dict] | None = None) -> dict:
    """Serialize one question."""
    names = names or {}
    return {"id": item.id, "subjectId": names.get("subjectId"), "subjectName": names.get("subjectName"),
            "chapterId": item.chapter_id, "chapterName": names.get("chapterName"),
            "questionType": item.question_type, "title": item.title, "coverUrl": item.cover_url,
            "score": float(item.score) if item.score is not None else None, "correctAnswer": item.correct_answer,
            "analysis": item.analysis, "difficulty": item.difficulty, "isSprint": item.is_sprint,
            "isExamEnabled": item.is_exam_enabled, "practiceCount": item.practice_count,
            "correctRate": float(item.correct_rate) if item.correct_rate is not None else None,
            "status": item.status, "remark": item.remark,
            "options": options or [], "createdAt": item.created_at.isoformat() if item.created_at else None,
            "updatedAt": item.updated_at.isoformat() if item.updated_at else None}


def _rule_snapshot(item: NewQuestionBankRule, bank_name: str | None = None) -> dict:
    """Serialize one question bank rule."""
    return {"id": item.id, "bankId": item.bank_id, "bankName": bank_name, "ruleType": item.rule_type,
            "ruleName": item.rule_name, "scopeConfig": item.scope_config or {}, "status": item.status,
            "remark": item.remark, "createdAt": item.created_at.isoformat() if item.created_at else None,
            "updatedAt": item.updated_at.isoformat() if item.updated_at else None}


def _replace_scope(db: Session, bank_id: int, subject_ids: list[int], chapter_ids: list[int], operator_id: int) -> None:
    """Replace the selected subjects and chapters for one question bank."""
    subject_ids, chapter_ids = list(set(subject_ids)), list(set(chapter_ids))
    bank = _one(db, NewQuestionBank, bank_id, "题库")
    if subject_ids and db.query(NewSubject).filter(NewSubject.id.in_(subject_ids), NewSubject.is_deleted.is_(False), NewSubject.certificate_id == bank.certificate_id).count() != len(subject_ids):
        raise _error("NEW-QUESTION-BANK-SUBJECT-001", "存在无效科目")
    chapters = db.query(NewChapter).filter(NewChapter.id.in_(chapter_ids), NewChapter.is_deleted.is_(False)).all() if chapter_ids else []
    if len(chapters) != len(chapter_ids):
        raise _error("NEW-QUESTION-BANK-CHAPTER-001", "存在无效章节")
    chapter_subjects = {subject_id for subject_id in (chapter.subject_id for chapter in chapters)}
    if chapter_subjects and db.query(NewSubject.id).filter(NewSubject.id.in_(chapter_subjects), NewSubject.certificate_id == bank.certificate_id, NewSubject.is_deleted.is_(False)).count() != len(chapter_subjects):
        raise _error("NEW-QUESTION-BANK-CHAPTER-002", "章节所属科目与题库适用证书不一致")
    subject_ids = list({chapter.subject_id for chapter in chapters})
    db.query(NewQuestionBankSubject).filter(NewQuestionBankSubject.bank_id == bank_id).delete(synchronize_session=False)
    db.query(NewQuestionBankChapter).filter(NewQuestionBankChapter.bank_id == bank_id).delete(synchronize_session=False)
    db.add_all([NewQuestionBankSubject(bank_id=bank_id, subject_id=item_id, created_by=operator_id, updated_by=operator_id) for item_id in subject_ids])
    db.add_all([NewQuestionBankChapter(bank_id=bank_id, chapter_id=item_id, created_by=operator_id, updated_by=operator_id) for item_id in chapter_ids])


def list_banks(db: Session, keyword: str | None, status: str | None, page: int, page_size: int, certificate_id: int | None = None) -> tuple[list[dict], int]:
    """List new question banks with aggregated counts."""
    query = db.query(NewQuestionBank).filter(NewQuestionBank.is_deleted.is_(False))
    if keyword:
        query = query.filter(or_(NewQuestionBank.bank_code.ilike(f"%{keyword.strip()}%"), NewQuestionBank.bank_name.ilike(f"%{keyword.strip()}%")))
    if status:
        query = query.filter(NewQuestionBank.status == _validate(status, STATUSES, "状态"))
    if certificate_id is not None:
        query = query.filter(NewQuestionBank.certificate_id == certificate_id)
    total = query.count()
    rows = query.order_by(NewQuestionBank.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    ids = [item.id for item in rows]
    subject_counts = dict(db.query(NewQuestionBankSubject.bank_id, func.count(NewQuestionBankSubject.id)).filter(NewQuestionBankSubject.bank_id.in_(ids)).group_by(NewQuestionBankSubject.bank_id).all()) if ids else {}
    chapter_counts = dict(db.query(NewQuestionBankChapter.bank_id, func.count(NewQuestionBankChapter.id)).filter(NewQuestionBankChapter.bank_id.in_(ids)).group_by(NewQuestionBankChapter.bank_id).all()) if ids else {}
    question_counts = dict(
        db.query(NewQuestionBankChapter.bank_id, func.count(NewQuestion.id))
        .join(NewQuestion, NewQuestion.chapter_id == NewQuestionBankChapter.chapter_id)
        .filter(NewQuestionBankChapter.bank_id.in_(ids), NewQuestion.is_deleted.is_(False))
        .group_by(NewQuestionBankChapter.bank_id)
        .all()
    ) if ids else {}
    certificate_names = dict(db.query(Certificate.id, Certificate.certificate_name).filter(Certificate.id.in_([item.certificate_id for item in rows if item.certificate_id])).all()) if rows else {}
    return [_bank_snapshot(item, {"subjects": subject_counts.get(item.id, 0), "chapters": chapter_counts.get(item.id, 0), "questions": question_counts.get(item.id, 0), "certificateName": certificate_names.get(item.certificate_id)}) for item in rows], total


def get_bank(db: Session, bank_id: int) -> dict:
    """Return one question bank with its selected subject and chapter scope."""
    item = _one(db, NewQuestionBank, bank_id, "题库")
    chapter_ids = [
        row[0]
        for row in db.query(NewQuestionBankChapter.chapter_id)
        .filter(NewQuestionBankChapter.bank_id == bank_id)
        .all()
    ]
    subject_ids = [
        row[0]
        for row in db.query(NewQuestionBankSubject.subject_id)
        .filter(NewQuestionBankSubject.bank_id == bank_id)
        .all()
    ]
    certificate = db.query(Certificate).filter(Certificate.id == item.certificate_id).first() if item.certificate_id else None
    return _bank_snapshot(item, {"certificateName": certificate.certificate_name if certificate else None}, {"subjectIds": subject_ids, "chapterIds": chapter_ids})


def save_bank(db: Session, payload: NewBankSaveRequest, operator_id: int, bank_id: int | None = None) -> dict:
    """Create or update a new question bank and its scope bindings."""
    _validate(payload.status, STATUSES, "状态")
    if payload.certificate_id is None:
        raise _error("NEW-QUESTION-BANK-CERTIFICATE-001", "题库必须归属一个证书")
    certificate = db.query(Certificate).filter(
        Certificate.id == payload.certificate_id,
        Certificate.is_deleted.is_(False),
        Certificate.status == "ACTIVE",
    ).first()
    if certificate is None:
        raise _error("NEW-QUESTION-BANK-CERTIFICATE-002", "适用证书不存在或已停用")
    bank_name = payload.bank_name.strip()
    duplicate = db.query(NewQuestionBank.id).filter(
        NewQuestionBank.bank_name == bank_name,
        NewQuestionBank.is_deleted.is_(False),
        NewQuestionBank.id != (bank_id or 0),
    ).first()
    if duplicate:
        raise _error("NEW-QUESTION-BANK-NAME-001", "题库名称已存在，不能重复创建")
    if bank_id is None:
        item = NewQuestionBank(
            id=_reserve_id(db, "new_question_banks_id_seq"),
            bank_code="",
            created_by=operator_id,
        )
        item.bank_code = _generated_code("TK", item.id)
        action = "新增"
    else:
        item = _one(db, NewQuestionBank, bank_id, "题库")
        action = "修改"
    item.bank_name, item.certificate_id, item.is_default, item.bank_type, item.status, item.remark, item.updated_by = bank_name, payload.certificate_id, payload.is_default, payload.bank_type, payload.status, payload.remark, operator_id
    if payload.is_default:
        db.query(NewQuestionBank).filter(
            NewQuestionBank.certificate_id == payload.certificate_id,
            NewQuestionBank.id != item.id,
            NewQuestionBank.is_deleted.is_(False),
        ).update({NewQuestionBank.is_default: False}, synchronize_session=False)
    _replace_scope(db, item.id if item.id else -1, payload.subject_ids, payload.chapter_ids, operator_id) if item.id else None
    db.add(item); db.flush()
    if not bank_id: _replace_scope(db, item.id, payload.subject_ids, payload.chapter_ids, operator_id)
    _commit(db, item, target_type="新题库", target_name=item.bank_name, content=f"{action}新题库：{item.bank_name}", diff={"bankCode": item.bank_code, "subjectIds": payload.subject_ids, "chapterIds": payload.chapter_ids})
    return _bank_snapshot(item, scope={"subjectIds": payload.subject_ids, "chapterIds": payload.chapter_ids})


def list_subjects(db: Session, keyword: str | None, page: int, page_size: int, certificate_id: int | None = None, *, active_only: bool = False) -> tuple[list[dict], int]:
    """List independent subject master data."""
    query = db.query(NewSubject).filter(NewSubject.is_deleted.is_(False))
    if active_only:
        query = query.filter(NewSubject.status == "ACTIVE")
    if certificate_id is not None:
        query = query.filter(NewSubject.certificate_id == certificate_id)
    if keyword: query = query.filter(or_(NewSubject.subject_code.ilike(f"%{keyword.strip()}%"), NewSubject.subject_name.ilike(f"%{keyword.strip()}%")))
    total = query.count()
    items = query.order_by(NewSubject.sort, NewSubject.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    subject_ids = [item.id for item in items]
    chapter_counts = dict(
        db.query(NewChapter.subject_id, func.count(NewChapter.id))
        .filter(NewChapter.subject_id.in_(subject_ids), NewChapter.is_deleted.is_(False), *( [NewChapter.status == "ACTIVE"] if active_only else [] ))
        .group_by(NewChapter.subject_id)
        .all()
    ) if subject_ids else {}
    question_counts = dict(
        db.query(NewChapter.subject_id, func.count(NewQuestion.id))
        .join(NewQuestion, NewQuestion.chapter_id == NewChapter.id)
        .filter(NewChapter.subject_id.in_(subject_ids), NewChapter.is_deleted.is_(False), NewQuestion.is_deleted.is_(False), *( [NewChapter.status == "ACTIVE", NewQuestion.status == "ACTIVE"] if active_only else [] ))
        .group_by(NewChapter.subject_id)
        .all()
    ) if subject_ids else {}
    certificate_names = dict(db.query(Certificate.id, Certificate.certificate_name).filter(Certificate.id.in_([item.certificate_id for item in items if item.certificate_id])).all()) if items else {}
    return [_subject_snapshot(item, {"chapterCount": chapter_counts.get(item.id, 0), "questionCount": question_counts.get(item.id, 0), "certificateName": certificate_names.get(item.certificate_id)}) for item in items], total


def save_subject(db: Session, payload: NewSubjectSaveRequest, operator_id: int, subject_id: int | None = None) -> dict:
    """Create or update subject master data."""
    _validate(payload.status, STATUSES, "状态")
    subject_name = payload.subject_name.strip()
    if payload.certificate_id is None:
        raise _error("NEW-SUBJECT-CERTIFICATE-001", "科目必须归属一个适用证书")
    certificate = db.query(Certificate).filter(Certificate.id == payload.certificate_id, Certificate.is_deleted.is_(False), Certificate.status == "ACTIVE").first()
    if certificate is None:
        raise _error("NEW-SUBJECT-CERTIFICATE-002", "适用证书不存在或已停用")
    duplicate = db.query(NewSubject.id).filter(
        NewSubject.certificate_id == payload.certificate_id,
        NewSubject.subject_name == subject_name,
        NewSubject.is_deleted.is_(False),
        NewSubject.id != (subject_id or 0),
    ).first()
    if duplicate:
        raise _error("NEW-SUBJECT-NAME-001", "该科目名称已存在，不能重复添加")
    item = (
        NewSubject(
            id=_reserve_id(db, "new_subjects_id_seq"),
            subject_code="",
            created_by=operator_id,
        )
        if subject_id is None
        else _one(db, NewSubject, subject_id, "科目")
    )
    if subject_id is not None and item.certificate_id != payload.certificate_id:
        raise _error("NEW-SUBJECT-CERTIFICATE-003", "科目适用证书不可修改")
    item.subject_name, item.certificate_id, item.sort, item.status, item.remark, item.updated_by = subject_name, payload.certificate_id, payload.sort, payload.status, payload.remark, operator_id
    if subject_id is None:
        item.subject_code = _generated_code("KM", item.id)
    _commit(db, item, target_type="新科目", target_name=item.subject_name, content=f"{'新增' if subject_id is None else '修改'}新科目：{item.subject_name}", diff={"subjectCode": item.subject_code, "certificateId": item.certificate_id, "status": item.status})
    return _subject_snapshot(item, {"certificateName": certificate.certificate_name})


def list_chapters(db: Session, subject_id: int | None, keyword: str | None, page: int, page_size: int, *, active_only: bool = False) -> tuple[list[dict], int]:
    """List independent chapter master data."""
    query = db.query(NewChapter, NewSubject.subject_name).join(NewSubject, NewSubject.id == NewChapter.subject_id).filter(NewChapter.is_deleted.is_(False), NewSubject.is_deleted.is_(False))
    if active_only:
        query = query.filter(NewChapter.status == "ACTIVE", NewSubject.status == "ACTIVE")
    if subject_id: query = query.filter(NewChapter.subject_id == subject_id)
    if keyword: query = query.filter(or_(NewChapter.chapter_code.ilike(f"%{keyword.strip()}%"), NewChapter.chapter_name.ilike(f"%{keyword.strip()}%")))
    total = query.count()
    rows = query.order_by(NewChapter.sort, NewChapter.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    chapter_ids = [item.id for item, _ in rows]
    question_counts = dict(
        db.query(NewQuestion.chapter_id, func.count(NewQuestion.id))
        .filter(NewQuestion.chapter_id.in_(chapter_ids), NewQuestion.is_deleted.is_(False), *( [NewQuestion.status == "ACTIVE"] if active_only else [] ))
        .group_by(NewQuestion.chapter_id)
        .all()
    ) if chapter_ids else {}
    return [_chapter_snapshot(item, name, question_counts.get(item.id, 0)) for item, name in rows], total


def save_chapter(db: Session, payload: NewChapterSaveRequest, operator_id: int, chapter_id: int | None = None) -> dict:
    """Create or update chapter master data."""
    _validate(payload.status, STATUSES, "状态"); subject = _one(db, NewSubject, payload.subject_id, "科目")
    chapter_name = payload.chapter_name.strip()
    duplicate = db.query(NewChapter.id).filter(
        NewChapter.subject_id == payload.subject_id,
        NewChapter.chapter_name == chapter_name,
        NewChapter.is_deleted.is_(False),
        NewChapter.id != (chapter_id or 0),
    ).first()
    if duplicate:
        raise _error("NEW-CHAPTER-NAME-001", "该科目下章节名称已存在，不能重复添加")
    item = (
        NewChapter(
            id=_reserve_id(db, "new_chapters_id_seq"),
            chapter_code="",
            created_by=operator_id,
        )
        if chapter_id is None
        else _one(db, NewChapter, chapter_id, "章节")
    )
    item.subject_id, item.chapter_name, item.sort, item.status, item.remark, item.updated_by = payload.subject_id, chapter_name, payload.sort, payload.status, payload.remark, operator_id
    if chapter_id is None:
        item.chapter_code = _generated_code("ZJ", item.id)
    _commit(db, item, target_type="新章节", target_name=item.chapter_name, content=f"{'新增' if chapter_id is None else '修改'}新章节：{item.chapter_name}", diff={"subjectId": item.subject_id, "chapterCode": item.chapter_code})
    return _chapter_snapshot(item, subject.subject_name)


def _validate_question_scope(db: Session, payload: NewQuestionSaveRequest) -> None:
    """Ensure a question is assigned to an active chapter."""
    _one(db, NewChapter, payload.chapter_id, "章节")


def list_questions(db: Session, keyword: str | None, bank_id: int | None, subject_id: int | None, chapter_id: int | None, page: int, page_size: int) -> tuple[list[dict], int]:
    """List questions with resolved dimension names."""
    query = db.query(NewQuestion, NewSubject.id.label("subject_id"), NewSubject.subject_name, NewChapter.chapter_name).join(NewChapter, NewChapter.id == NewQuestion.chapter_id).join(NewSubject, NewSubject.id == NewChapter.subject_id).filter(NewQuestion.is_deleted.is_(False))
    if keyword: query = query.filter(NewQuestion.title.ilike(f"%{keyword.strip()}%"))
    if bank_id:
        query = query.join(NewQuestionBankChapter, NewQuestionBankChapter.chapter_id == NewQuestion.chapter_id).filter(NewQuestionBankChapter.bank_id == bank_id)
    for column, value in ((NewChapter.subject_id, subject_id), (NewQuestion.chapter_id, chapter_id)):
        if value: query = query.filter(column == value)
    total = query.count(); rows = query.order_by(NewQuestion.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return [_question_snapshot(item, {"subjectId": subject_id, "subjectName": subject, "chapterName": chapter}) for item, subject_id, subject, chapter in rows], total


def save_question(db: Session, payload: NewQuestionSaveRequest, operator_id: int, question_id: int | None = None) -> dict:
    """Create or update a question and fully replace its options."""
    _validate(payload.status, STATUSES, "状态"); _validate(payload.question_type, QUESTION_TYPES, "题型"); _validate_question_scope(db, payload)
    if payload.question_type in {"SINGLE", "MULTIPLE"} and not payload.options: raise _error("NEW-QUESTION-OPTION-001", "选择题至少需要一个选项")
    if len({option.option_key for option in payload.options}) != len(payload.options): raise _error("NEW-QUESTION-OPTION-002", "选项标识不能重复")
    item = NewQuestion(created_by=operator_id) if question_id is None else _one(db, NewQuestion, question_id, "题目")
    for key, value in {"chapter_id": payload.chapter_id, "question_type": payload.question_type, "title": payload.title.strip(), "cover_url": payload.cover_url, "score": payload.score, "correct_answer": payload.correct_answer, "analysis": payload.analysis, "difficulty": payload.difficulty, "is_sprint": payload.is_sprint, "is_exam_enabled": payload.is_exam_enabled, "status": payload.status, "remark": payload.remark, "updated_by": operator_id}.items(): setattr(item, key, value)
    db.add(item); db.flush(); db.query(NewQuestionOption).filter(NewQuestionOption.question_id == item.id).delete(synchronize_session=False)
    db.add_all([NewQuestionOption(question_id=item.id, option_key=option.option_key, option_content=option.option_content, cover_url=option.cover_url, is_correct=option.is_correct, sort=option.sort, created_by=operator_id, updated_by=operator_id) for option in payload.options])
    _commit(db, item, target_type="新题目", target_name=item.title[:64], content=f"{'新增' if question_id is None else '修改'}新题目", diff={"questionType": item.question_type, "optionCount": len(payload.options), "isSprint": item.is_sprint, "isExamEnabled": item.is_exam_enabled})
    return get_question(db, item.id)


def get_question(db: Session, question_id: int) -> dict:
    """Return one question with its options and dimension names."""
    row = db.query(NewQuestion, NewSubject.id.label("subject_id"), NewSubject.subject_name, NewChapter.chapter_name).join(NewChapter, NewChapter.id == NewQuestion.chapter_id).join(NewSubject, NewSubject.id == NewChapter.subject_id).filter(NewQuestion.id == question_id, NewQuestion.is_deleted.is_(False)).first()
    if row is None: raise _error("NEW-QUESTION-NOT-FOUND-001", "题目不存在", 404)
    item, subject_id, subject, chapter = row; options = db.query(NewQuestionOption).filter(NewQuestionOption.question_id == item.id).order_by(NewQuestionOption.sort).all()
    return _question_snapshot(item, {"subjectId": subject_id, "subjectName": subject, "chapterName": chapter}, [{"id": option.id, "optionKey": option.option_key, "optionContent": option.option_content, "coverUrl": option.cover_url, "isCorrect": option.is_correct, "sort": option.sort} for option in options])


def list_rules(db: Session, bank_id: int | None, page: int, page_size: int) -> tuple[list[dict], int]:
    """List new question bank rules."""
    query = db.query(NewQuestionBankRule, NewQuestionBank.bank_name).join(NewQuestionBank, NewQuestionBank.id == NewQuestionBankRule.bank_id).filter(NewQuestionBankRule.is_deleted.is_(False))
    if bank_id: query = query.filter(NewQuestionBankRule.bank_id == bank_id)
    total = query.count(); rows = query.order_by(NewQuestionBankRule.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return [_rule_snapshot(item, name) for item, name in rows], total


def save_rule(db: Session, payload: NewRuleSaveRequest, operator_id: int, rule_id: int | None = None) -> dict:
    """Create or update an isolated operational rule."""
    _validate(payload.status, STATUSES, "状态"); _validate(payload.rule_type, RULE_TYPES, "规则类型"); bank = _one(db, NewQuestionBank, payload.bank_id, "题库")
    if payload.rule_type == "TRIAL" and payload.status == "ACTIVE":
        chapter_ids = [int(item) for item in payload.scope_config.get("chapterIds", [])]
        question_ids = [int(item) for item in payload.scope_config.get("questionIds", [])]
        if not isinstance(chapter_ids, list) or not isinstance(question_ids, list) or not all(isinstance(item, int) for item in [*chapter_ids, *question_ids]):
            raise _error("NEW-QUESTION-BANK-TRIAL-001", "试用范围配置不合法")
        question_limit = payload.scope_config.get("questionLimit")
        is_count_mode = isinstance(question_limit, int) and question_limit > 0 and not chapter_ids and not question_ids
        if not chapter_ids and not question_ids and not is_count_mode:
            raise _error("NEW-QUESTION-BANK-TRIAL-003", "请至少选择一个试用章节或题目")
        bound_count = db.query(NewQuestionBankChapter.chapter_id).filter(
            NewQuestionBankChapter.bank_id == payload.bank_id,
            NewQuestionBankChapter.chapter_id.in_(chapter_ids),
        ).count() if chapter_ids else 0
        if bound_count != len(set(chapter_ids)):
            raise _error("NEW-QUESTION-BANK-TRIAL-002", "试用章节必须属于当前题库")
        question_count = db.query(NewQuestion.id).join(
            NewQuestionBankChapter, NewQuestionBankChapter.chapter_id == NewQuestion.chapter_id,
        ).filter(
            NewQuestionBankChapter.bank_id == payload.bank_id,
            NewQuestion.id.in_(question_ids),
            NewQuestion.is_deleted.is_(False),
        ).count() if question_ids else 0
        if question_count != len(set(question_ids)):
            raise _error("NEW-QUESTION-BANK-TRIAL-004", "试用题目必须属于当前题库")
    if payload.rule_type == "SPRINT" and payload.status == "ACTIVE":
        question_ids = payload.scope_config.get("questionIds", [])
        if not isinstance(question_ids, list) or not all(isinstance(item, int) for item in question_ids):
            raise _error("NEW-QUESTION-BANK-SPRINT-001", "冲刺题目配置不合法")
        if not question_ids:
            raise _error("NEW-QUESTION-BANK-SPRINT-002", "请至少选择一道冲刺题")
        question_count = db.query(NewQuestion.id).join(
            NewQuestionBankChapter, NewQuestionBankChapter.chapter_id == NewQuestion.chapter_id,
        ).filter(
            NewQuestionBankChapter.bank_id == payload.bank_id,
            NewQuestion.id.in_(question_ids),
            NewQuestion.is_deleted.is_(False),
        ).count()
        if question_count != len(set(question_ids)):
            raise _error("NEW-QUESTION-BANK-SPRINT-003", "冲刺题目必须属于当前题库")
    rule_name = payload.rule_name.strip()
    # The database keeps a hard unique key for (bank_id, rule_name), while deletes
    # are soft deletes. Reuse a deleted row when recreating the same rule instead
    # of attempting an insert that would fail with an integrity error.
    if rule_id is None:
        item = db.query(NewQuestionBankRule).filter(
            NewQuestionBankRule.bank_id == payload.bank_id,
            NewQuestionBankRule.rule_name == rule_name,
        ).first()
        is_create = item is None
        if item is None:
            item = NewQuestionBankRule(created_by=operator_id)
        elif not item.is_deleted:
            raise _error("NEW-RULE-NAME-001", "该题库下规则名称已存在")
    else:
        item = _one(db, NewQuestionBankRule, rule_id, "题库规则")
        is_create = False
        duplicate = db.query(NewQuestionBankRule.id).filter(
            NewQuestionBankRule.bank_id == payload.bank_id,
            NewQuestionBankRule.rule_name == rule_name,
            NewQuestionBankRule.is_deleted.is_(False),
            NewQuestionBankRule.id != rule_id,
        ).first()
        if duplicate:
            raise _error("NEW-RULE-NAME-001", "该题库下规则名称已存在")
    item.is_deleted = False
    item.bank_id, item.rule_type, item.rule_name, item.scope_config, item.status, item.remark, item.updated_by = payload.bank_id, payload.rule_type, rule_name, payload.scope_config, payload.status, payload.remark, operator_id
    _commit(db, item, target_type="新题库规则", target_name=item.rule_name, content=f"{'新增' if is_create else '修改'}题库规则：{item.rule_name}", diff={"ruleType": item.rule_type, "scopeConfig": item.scope_config})
    return _rule_snapshot(item, bank.bank_name)


def delete_item(db: Session, model: type, item_id: int, label: str, operator_id: int) -> None:
    """Soft-delete a simple new question bank entity."""
    item = _one(db, model, item_id, label); item.is_deleted = True; item.updated_by = operator_id
    _commit(db, item, target_type=label, target_name=getattr(item, "bank_name", None) or getattr(item, "subject_name", None) or getattr(item, "chapter_name", None) or getattr(item, "rule_name", None) or getattr(item, "title", str(item.id)), content=f"删除{label}", diff={"deleted": True})
