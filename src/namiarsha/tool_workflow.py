"""Verified mock actions with a bounded, redacted local audit."""

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from threading import Lock

from namiarsha.consent import ConsentPolicy, ToolReview
from namiarsha.tool_policy import Decision, ToolId, ToolRequest, decide

AUDIT_LIMIT = 100


class AuditUnavailable(RuntimeError):
    """The local audit could not be accessed safely."""


class AuditOutcome(StrEnum):
    REVIEWED = "Review opened"
    SIMULATED = "Dry run verified"
    DENIED = "Denied"
    STOPPED = "Emergency stop"
    RESET = "Stop reset"
    DESKTOP_APPROVED = "Desktop action approved"


@dataclass(frozen=True, slots=True)
class AuditEntry:
    timestamp: str
    tool: ToolId | None
    outcome: AuditOutcome


class ToolAudit:
    def __init__(self, path: Path) -> None:
        self._path = path

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self._path, timeout=0.05)) as connection, connection:
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS tool_events ("
                    "id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, tool TEXT, "
                    "outcome TEXT NOT NULL)"
                )
                yield connection
        except (OSError, sqlite3.Error, TypeError, ValueError) as error:
            raise AuditUnavailable("Local audit is unavailable.") from error

    def append(self, outcome: AuditOutcome, tool: ToolId | None = None) -> None:
        if not isinstance(outcome, AuditOutcome):
            raise ValueError("Unsupported audit outcome.")
        with self._transaction() as connection:
            timestamp = datetime.now(UTC).isoformat(timespec="seconds")
            connection.execute(
                "INSERT INTO tool_events (timestamp, tool, outcome) VALUES (?, ?, ?)",
                (timestamp, tool.value if isinstance(tool, ToolId) else None, outcome.value),
            )
            connection.execute(
                "DELETE FROM tool_events WHERE id NOT IN "
                "(SELECT id FROM tool_events ORDER BY id DESC LIMIT ?)",
                (AUDIT_LIMIT,),
            )

    def recent(self) -> tuple[AuditEntry, ...]:
        with self._transaction() as connection:
            rows = connection.execute(
                "SELECT timestamp, tool, outcome FROM tool_events ORDER BY id DESC LIMIT ?",
                (AUDIT_LIMIT,),
            )
            return tuple(
                AuditEntry(
                    datetime.fromisoformat(timestamp).astimezone(UTC).isoformat(timespec="seconds"),
                    ToolId(tool) if tool is not None else None,
                    AuditOutcome(outcome),
                )
                for timestamp, tool, outcome in rows
            )


@dataclass(frozen=True, slots=True)
class MockResult:
    tool: ToolId
    message: str


def simulate(request: ToolRequest) -> MockResult | None:
    match request.tool:
        case ToolId.ASSISTANT_STATUS:
            return MockResult(request.tool, "Mock assistant status: ready.")
        case ToolId.OPEN_CALCULATOR:
            return MockResult(request.tool, "Dry run verified: open Calculator simulation.")
        case _:
            return None


class MockToolWorkflow:
    def __init__(
        self,
        audit: ToolAudit,
        consent: ConsentPolicy | None = None,
        adapter: Callable[[ToolRequest], MockResult | None] = simulate,
    ) -> None:
        self.audit = audit
        self._consent = ConsentPolicy() if consent is None else consent
        self._adapter = adapter
        self._lock = Lock()
        self._stopped = False
        self._desktop_epoch = 0

    @property
    def stopped(self) -> bool:
        with self._lock:
            return self._stopped

    def preview(self, request: ToolRequest) -> MockResult | None:
        with self._lock:
            if decide(request, emergency_stop=self._stopped) is Decision.DRY_RUN:
                return self._simulate_verified(request)
            self.audit.append(AuditOutcome.DENIED)
            return None

    def request_review(self, request: ToolRequest) -> ToolReview | None:
        with self._lock:
            review = self._consent.request_review(request)
            if review is None:
                self.audit.append(AuditOutcome.DENIED)
                return None
            try:
                self.audit.append(AuditOutcome.REVIEWED, review.request.tool)
            except AuditUnavailable:
                self._consent.deny(review)
                raise
            return review

    def approve(self, review: ToolReview) -> MockResult | None:
        with self._lock:
            grant = self._consent.approve(review)
            if grant is not None:
                if self._consent.consume_for_dry_run(review, grant) is Decision.DRY_RUN:
                    return self._simulate_verified(review.request)
            self.audit.append(AuditOutcome.DENIED)
            return None

    def deny(self, review: ToolReview) -> None:
        with self._lock:
            self._consent.deny(review)
            self.audit.append(AuditOutcome.DENIED, review.request.tool)

    def stop(self) -> None:
        with self._lock:
            self._stopped = True
            self._desktop_epoch += 1
            self._consent.stop()
            self.audit.append(AuditOutcome.STOPPED)

    def desktop_review_epoch(self) -> int | None:
        with self._lock:
            return None if self._stopped else self._desktop_epoch

    @contextmanager
    def approved_desktop_action(self, review_epoch: int) -> Iterator[bool]:
        """Serialize a confirmed action with Emergency Stop without logging the target."""
        with self._lock:
            allowed = not self._stopped and self._desktop_epoch == review_epoch
            if allowed:
                self.audit.append(AuditOutcome.DESKTOP_APPROVED)
            yield allowed

    def reset_stop(self) -> None:
        with self._lock:
            self.audit.append(AuditOutcome.RESET)
            self._consent.reset_stop()
            self._stopped = False

    def _simulate_verified(self, request: ToolRequest) -> MockResult | None:
        result = self._adapter(request)
        if result is None or result.tool is not request.tool:
            self.audit.append(AuditOutcome.DENIED, request.tool)
            return None
        self.audit.append(AuditOutcome.SIMULATED, request.tool)
        return result
