from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.scheduled_job import ScheduledJob, ScheduledJobRun
from app.core.exceptions import AppError
from app.services import scheduled_job_scheduler
from app.services.scheduled_job_scheduler import cleanup_stale_running_scheduled_jobs


class TrackingSession:
    """Wrap a SQLAlchemy session and record commits before job execution."""

    def __init__(self, wrapped):
        """Store the wrapped SQLAlchemy session."""
        self._wrapped = wrapped
        self.commit_count = 0
        self.commits_before_run: list[int] = []

    def commit(self):
        """Record and forward commits."""
        self.commit_count += 1
        return self._wrapped.commit()

    def rollback(self):
        """Forward rollbacks to the wrapped session."""
        return self._wrapped.rollback()

    def query(self, *args, **kwargs):
        """Forward ORM query construction to the wrapped session."""
        return self._wrapped.query(*args, **kwargs)

    def __getattr__(self, name):
        """Forward unimplemented attributes to the wrapped session."""
        return getattr(self._wrapped, name)


def _make_db():
    """Create one isolated in-memory scheduled job database."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_cleanup_releases_job_lock_without_running_run() -> None:
    """Verify stale job-level RUNNING state is released when no run is active."""
    db = _make_db()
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


def test_dispatch_due_scheduled_jobs_releases_scan_lock_before_run(monkeypatch) -> None:
    """Ensure due-job scanning commits before running forked child work."""
    db = _make_db()
    now = datetime.now(UTC)
    db.add(
        ScheduledJob(
            job_code="TEST_JOB",
            job_name="测试任务",
            category="TEST",
            handler_key="test_handler",
            schedule_type="INTERVAL",
            interval_minutes=30,
            lookback_minutes=35,
            enabled=True,
            running_status="IDLE",
            next_run_at=now - timedelta(minutes=1),
            max_concurrency=1,
            batch_size=20,
            retry_count=3,
            timeout_seconds=120,
            settings={},
            status="ACTIVE",
        )
    )
    db.commit()
    tracking_db = TrackingSession(db)

    monkeypatch.setattr(scheduled_job_scheduler, "cleanup_stale_running_scheduled_jobs", lambda session: {"scanned": 0, "closed": 0})

    def fake_run_scheduled_job(session, job_id: int, *, trigger_type: str, operator_id: int | None):
        session.commits_before_run.append(session.commit_count)
        return {"jobId": job_id}

    monkeypatch.setattr(scheduled_job_scheduler, "run_scheduled_job", fake_run_scheduled_job)

    result = scheduled_job_scheduler.dispatch_due_scheduled_jobs(tracking_db, batch_size=10)

    assert result == {"scanned": 1, "sent": 1, "failed": 0, "staleClosed": 0}
    assert tracking_db.commits_before_run == [1]


def test_run_scheduled_job_releases_parent_read_transaction_before_wait(monkeypatch) -> None:
    """Ensure parent process does not keep a DB transaction while waiting."""
    db = _make_db()
    job = ScheduledJob(
        job_code="MANUAL_TEST_JOB",
        job_name="手动测试任务",
        category="TEST",
        handler_key="test_handler",
        schedule_type="INTERVAL",
        interval_minutes=30,
        lookback_minutes=35,
        enabled=True,
        running_status="IDLE",
        max_concurrency=1,
        batch_size=20,
        retry_count=3,
        timeout_seconds=120,
        settings={},
        status="ACTIVE",
    )
    db.add(job)
    db.commit()
    tracking_db = TrackingSession(db)

    class FakeProcess:
        """Provide one completed child process double."""

        def __init__(self, *args, **kwargs):
            """Accept multiprocessing constructor arguments."""

        def start(self):
            """Record process start."""

        def join(self, timeout=None):
            """Record process join."""

        def is_alive(self):
            """Return completed state."""
            return False

    class FakeQueue:
        """Provide an empty queue double."""

        def __init__(self, *args, **kwargs):
            """Accept multiprocessing queue arguments."""

        def get_nowait(self):
            """Simulate a child process that returned no payload."""
            raise scheduled_job_scheduler.Empty()

    class FakeProcessContext:
        """Provide multiprocessing context doubles."""

        Process = FakeProcess
        Queue = FakeQueue

    monkeypatch.setattr(scheduled_job_scheduler, "get_context", lambda _method: FakeProcessContext())

    try:
        try:
            scheduled_job_scheduler.run_scheduled_job(tracking_db, job.id)
        except AppError as exc:
            assert exc.code == "SCHEDULED-JOB-FAILED"
    finally:
        db.close()

    assert tracking_db.commit_count == 1
