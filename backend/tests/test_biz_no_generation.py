from __future__ import annotations

from types import SimpleNamespace

from app.models.business import CPaymentOrder
from app.services import crm_c


class _FakeColumn:
    """Provide the minimal column operations used by business number generation."""

    def like(self, pattern: str) -> tuple[str, str]:
        """Return one inspectable LIKE expression placeholder."""
        return ("like", pattern)

    def desc(self) -> str:
        """Return one inspectable DESC ordering placeholder."""
        return "desc"


class _FakeQuery:
    """Return one latest business number for the generator."""

    def __init__(self, latest_no: str | None) -> None:
        self._latest_no = latest_no

    def filter(self, *_args, **_kwargs) -> "_FakeQuery":
        """Keep the fake query chainable."""
        return self

    def order_by(self, *_args, **_kwargs) -> "_FakeQuery":
        """Keep the fake query chainable."""
        return self

    def first(self) -> tuple[str] | None:
        """Return the configured latest business number."""
        return (self._latest_no,) if self._latest_no else None


class _FakePostgresSession:
    """Capture advisory lock SQL emitted by the generator."""

    def __init__(self, latest_no: str | None = None) -> None:
        self._bind = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
        self.latest_no = latest_no
        self.executed: list[tuple[object, dict]] = []

    def get_bind(self):
        """Return the fake PostgreSQL bind."""
        return self._bind

    def execute(self, statement, params: dict) -> None:
        """Record one SQL execution request."""
        self.executed.append((statement, params))

    def query(self, *_args, **_kwargs) -> _FakeQuery:
        """Return one fake query object."""
        return _FakeQuery(self.latest_no)


def test_generate_biz_no_locks_postgres_daily_sequence(monkeypatch) -> None:
    """Verify PostgreSQL business number generation serializes one daily sequence."""
    monkeypatch.setattr(crm_c, "_today_compact", lambda: "20260701")
    monkeypatch.setattr(CPaymentOrder, "payment_no", _FakeColumn())
    db = _FakePostgresSession(latest_no="PO202607010007")

    result = crm_c._generate_biz_no(db, CPaymentOrder, "payment_no", "PO")

    assert result == "PO202607010008"
    assert len(db.executed) == 1
    statement, params = db.executed[0]
    assert "pg_advisory_xact_lock" in str(statement)
    assert isinstance(params["lock_key"], int)
