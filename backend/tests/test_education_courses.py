from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.certificate import Certificate, WorkType
from app.services.education_courses import list_course_system_tree


def _db_session():
    """Create an isolated in-memory database session."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_local = sessionmaker(bind=engine)
    return session_local()


def test_course_system_tree_excludes_disabled_certificates() -> None:
    """Verify course system tree only returns enabled certificates."""
    db = _db_session()
    work_type = WorkType(id=1, name="消防设施操作员", status="ACTIVE", is_deleted=False)
    active_certificate = Certificate(
        id=1,
        certificate_name="启用证书",
        certificate_code="CERTACTIVE",
        work_type_id=1,
        status="ACTIVE",
        is_deleted=False,
    )
    disabled_certificate = Certificate(
        id=2,
        certificate_name="禁用证书",
        certificate_code="CERTDISABLED",
        work_type_id=1,
        status="DISABLED",
        is_deleted=False,
    )
    db.add_all([work_type, active_certificate, disabled_certificate])
    db.commit()

    result = list_course_system_tree(db)

    assert [item["certificateName"] for item in result["items"]] == ["启用证书"]
