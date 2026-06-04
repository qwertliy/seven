from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.scheduled_job import ScheduledJob, ScheduledJobRun
from app.services.scheduled_job_scheduler import cleanup_stale_running_scheduled_jobs


def test_cleanup_releases_job_lock_without_running_run() -> None:
    """Verify stale job-level RUNNING state is released when no run is active."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        job = ScheduledJob(
            job_code="FIRE_AUDIT_SYNC_TEST",
            job_name="鉴定站报名审核同步测试",
            category="EDUCATION",
            handler_key="fire_operator_station_sync",
            enabled=False,
            running_status="RUNNING",
            timeout_seconds=120,
            batch_size=20,
            interval_minutes=30,
            lookback_minutes=35,
            max_concurrency=1,
            retry_count=0,
            status="ACTIVE",
        )
        db.add(job)
        db.flush()
        db.add(
            ScheduledJobRun(
                job_id=job.id,
                job_code=job.job_code,
                job_name=job.job_name,
                handler_key=job.handler_key,
                trigger_type="MANUAL",
                operator_id=1,
                started_at=datetime.now(UTC),
                finished_at=datetime.now(UTC),
                status="FAILED",
                scanned_count=0,
                queued_count=0,
                success_count=0,
                failed_count=1,
            )
        )
        db.commit()

        result = cleanup_stale_running_scheduled_jobs(db, job_id=job.id)

        db.refresh(job)
        assert result["closed"] == 1
        assert job.running_status == "IDLE"
    finally:
        db.close()
