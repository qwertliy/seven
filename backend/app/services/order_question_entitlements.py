"""Create and query immutable order question-bank entitlement snapshots."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.auth import UnifiedUser
from app.models.business import COrder, Student
from app.models.new_question_bank import (
    NewChapter,
    NewQuestion,
    NewQuestionBank,
    NewQuestionBankChapter,
    NewQuestionBankSubject,
    NewSubject,
)
from app.models.order_question_entitlement import COrderQuestionEntitlementSnapshot
from app.models.product import (
    CourseProduct,
    CourseProductSku,
    CourseProductSkuScope,
    CourseSku,
)
from app.models.certificate import Certificate


def _paid_at(order: COrder) -> datetime:
    """Return the order payment time as an aware datetime."""
    if isinstance(order.paid_at, datetime):
        return order.paid_at if order.paid_at.tzinfo else order.paid_at.replace(tzinfo=UTC)
    if order.paid_at:
        try:
            value = datetime.fromisoformat(str(order.paid_at).replace("Z", "+00:00"))
            return value if value.tzinfo else value.replace(tzinfo=UTC)
        except ValueError:
            pass
    return datetime.now(UTC)


def _active_bank_subject_ids(db: Session, bank_id: int) -> set[int]:
    """Return active subject IDs belonging to one question bank."""
    return {
        int(row[0])
        for row in db.query(NewQuestionBankSubject.subject_id)
        .join(NewSubject, NewQuestionBankSubject.subject_id == NewSubject.id)
        .filter(
            NewQuestionBankSubject.bank_id == bank_id,
            NewSubject.status == "ACTIVE",
            NewSubject.is_deleted.is_(False),
        )
        .all()
    }


def _active_bank_chapters(db: Session, bank_id: int) -> dict[int, int]:
    """Return active chapter IDs and their subject IDs for one question bank."""
    rows = (
        db.query(NewChapter.id, NewChapter.subject_id)
        .join(NewQuestionBankChapter, NewQuestionBankChapter.chapter_id == NewChapter.id)
        .filter(
            NewQuestionBankChapter.bank_id == bank_id,
            NewChapter.status == "ACTIVE",
            NewChapter.is_deleted.is_(False),
        )
        .all()
    )
    return {int(chapter_id): int(subject_id) for chapter_id, subject_id in rows}


def _fixed_scope_ids(db: Session, scope: CourseProductSkuScope) -> tuple[list[int], list[int]]:
    """Expand dynamic product ranges into fixed IDs for an order snapshot."""
    subject_ids = sorted(_active_bank_subject_ids(db, scope.question_bank_id)) if scope.subject_scope_type == "ALL" else sorted(set(scope.subject_ids or []))
    bank_chapters = _active_bank_chapters(db, scope.question_bank_id)
    if scope.chapter_scope_type == "ALL":
        chapter_ids = sorted(
            chapter_id
            for chapter_id, subject_id in bank_chapters.items()
            if not subject_ids or subject_id in set(subject_ids)
        )
    else:
        chapter_ids = sorted(set(scope.chapter_ids or []))
    if not subject_ids or not chapter_ids:
        raise AppError("ORDER-QUESTION-ENTITLEMENT-SCOPE-EMPTY", "产品题库权益没有可固化的科目或章节", 400)
    if not set(subject_ids).issuperset({bank_chapters[chapter_id] for chapter_id in chapter_ids if chapter_id in bank_chapters}):
        chapter_ids = [chapter_id for chapter_id in chapter_ids if bank_chapters.get(chapter_id) in set(subject_ids)]
    if not chapter_ids:
        raise AppError("ORDER-QUESTION-ENTITLEMENT-CHAPTER-EMPTY", "产品题库权益没有可固化的章节", 400)
    return subject_ids, chapter_ids


def create_order_question_entitlement_snapshots(
    db: Session,
    order: COrder,
    operator: UnifiedUser | None = None,
) -> list[COrderQuestionEntitlementSnapshot]:
    """Create immutable question-bank snapshots after a product order is paid."""
    if order.payment_status != "PAID" or order.product_id is None:
        return []
    product = db.query(CourseProduct).filter(CourseProduct.id == order.product_id, CourseProduct.is_deleted.is_(False)).first()
    if product is None:
        return []
    existing = {
        row.product_sku_id: row
        for row in db.query(COrderQuestionEntitlementSnapshot).filter(
            COrderQuestionEntitlementSnapshot.order_id == order.id,
            COrderQuestionEntitlementSnapshot.is_deleted.is_(False),
        ).all()
    }
    rows = (
        db.query(CourseProductSku, CourseSku, CourseProductSkuScope, NewQuestionBank)
        .join(CourseSku, CourseProductSku.sku_id == CourseSku.id)
        .join(CourseProductSkuScope, CourseProductSkuScope.product_sku_id == CourseProductSku.id)
        .join(NewQuestionBank, NewQuestionBank.id == CourseProductSkuScope.question_bank_id)
        .filter(
            CourseProductSku.product_id == product.id,
            CourseProductSku.status == "ACTIVE",
            CourseSku.category == "QUESTION_BANK",
            CourseSku.is_deleted.is_(False),
            CourseProductSkuScope.status == "ACTIVE",
            NewQuestionBank.status == "ACTIVE",
            NewQuestionBank.is_deleted.is_(False),
        )
        .order_by(CourseProductSku.sort.asc(), CourseProductSku.id.asc())
        .all()
    )
    certificate_name = db.query(Certificate.certificate_name).filter(Certificate.id == product.certificate_id).scalar()
    operator_id = operator.id if operator else (order.updated_by or order.created_by or 1)
    created: list[COrderQuestionEntitlementSnapshot] = []
    for product_sku, sku, scope, bank in rows:
        if product_sku.id in existing:
            created.append(existing[product_sku.id])
            continue
        subject_ids, chapter_ids = _fixed_scope_ids(db, scope)
        question_scope_type = sku.question_scope_type or "NORMAL"
        snapshot = {
            "orderId": order.id,
            "productId": product.id,
            "productSkuId": product_sku.id,
            "skuId": sku.id,
            "questionScopeType": question_scope_type,
            "certificateId": product.certificate_id,
            "questionBankId": bank.id,
            "subjectIds": subject_ids,
            "chapterIds": chapter_ids,
            "validFrom": _paid_at(order).isoformat(),
            "validTo": order.expire_at.isoformat() if order.expire_at else None,
        }
        item = COrderQuestionEntitlementSnapshot(
            order_id=order.id,
            product_id=product.id,
            product_sku_id=product_sku.id,
            sku_id=sku.id,
            sku_code_snapshot=sku.sku_code,
            sku_name_snapshot=sku.sku_name,
            question_scope_type=question_scope_type,
            certificate_id=product.certificate_id,
            certificate_name_snapshot=certificate_name,
            question_bank_id=bank.id,
            question_bank_code_snapshot=bank.bank_code,
            question_bank_name_snapshot=bank.bank_name,
            subject_scope_type="SELECTED",
            subject_ids=subject_ids,
            chapter_scope_type="SELECTED",
            chapter_ids=chapter_ids,
            valid_from=_paid_at(order),
            valid_to=order.expire_at,
            entitlement_status="ACTIVE",
            snapshot_json=snapshot,
            created_by=operator_id,
            updated_by=operator_id,
        )
        db.add(item)
        created.append(item)
    if created:
        db.flush()
    return created


def list_student_question_entitlements(
    db: Session,
    student: Student,
    order_id: int | None = None,
) -> list[COrderQuestionEntitlementSnapshot]:
    """Return active question entitlements for one student's selected order."""
    query = (
        db.query(COrderQuestionEntitlementSnapshot)
        .join(COrder, COrderQuestionEntitlementSnapshot.order_id == COrder.id)
        .filter(
            COrder.student_id == student.id,
            COrder.payment_status == "PAID",
            COrder.order_effect_status == "VALID",
            COrder.is_deleted.is_(False),
            COrderQuestionEntitlementSnapshot.entitlement_status == "ACTIVE",
            COrderQuestionEntitlementSnapshot.is_deleted.is_(False),
            COrderQuestionEntitlementSnapshot.valid_from <= datetime.now(UTC),
            (COrderQuestionEntitlementSnapshot.valid_to.is_(None) | (COrderQuestionEntitlementSnapshot.valid_to > datetime.now(UTC))),
        )
    )
    if order_id is not None:
        query = query.filter(COrder.id == order_id)
    else:
        query = query.order_by(COrder.created_at.desc().nullslast(), COrder.id.desc())
    rows = query.all()
    if order_id is not None and not rows:
        order_exists = db.query(COrder.id).filter(COrder.id == order_id, COrder.student_id == student.id, COrder.is_deleted.is_(False)).first()
        if order_exists is None:
            raise AppError("STUDENT-PORTAL-ORDER-NOT-FOUND", "未找到当前学员的报名服务", 404)
    return rows


def serialize_question_entitlement_snapshot(item: COrderQuestionEntitlementSnapshot) -> dict[str, Any]:
    """Serialize one order question entitlement for administrative detail views."""
    return {
        "id": item.id,
        "orderId": item.order_id,
        "productId": item.product_id,
        "productSkuId": item.product_sku_id,
        "skuId": item.sku_id,
        "skuCode": item.sku_code_snapshot,
        "skuName": item.sku_name_snapshot,
        "questionScopeType": item.question_scope_type,
        "certificateId": item.certificate_id,
        "certificateName": item.certificate_name_snapshot,
        "questionBankId": item.question_bank_id,
        "questionBankCode": item.question_bank_code_snapshot,
        "questionBankName": item.question_bank_name_snapshot,
        "subjectScopeType": item.subject_scope_type,
        "subjectIds": item.subject_ids or [],
        "chapterScopeType": item.chapter_scope_type,
        "chapterIds": item.chapter_ids or [],
        "validFrom": item.valid_from.isoformat() if item.valid_from else None,
        "validTo": item.valid_to.isoformat() if item.valid_to else None,
        "entitlementStatus": item.entitlement_status,
        "snapshot": item.snapshot_json or {},
    }
