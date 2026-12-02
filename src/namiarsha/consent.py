"""In-memory action review and single-use consent for dry runs."""

from collections.abc import Callable
from dataclasses import dataclass, field
from secrets import compare_digest, token_bytes, token_urlsafe
from threading import Lock
from time import monotonic

from namiarsha.tool_policy import Decision, ToolRequest, decide

REVIEW_TTL_SECONDS = 60
MAX_OPEN_REVIEWS = 32


@dataclass(frozen=True, slots=True)
class ToolReview:
    """One occurrence of a normalized proposal presented for human review."""

    review_id: str
    request: ToolRequest


@dataclass(slots=True)
class _OpenReview:
    review: ToolReview
    deadline: float
    grant: bytes | None = field(default=None, repr=False)


class ConsentPolicy:
    """Keep trusted review operations separate from untrusted proposal parsing."""

    def __init__(self, clock: Callable[[], float] = monotonic) -> None:
        self._clock = clock
        self._lock = Lock()
        self._stopped = False
        self._open_reviews: dict[str, _OpenReview] = {}

    def request_review(self, request: ToolRequest) -> ToolReview | None:
        with self._lock:
            if decide(request, emergency_stop=self._stopped) is not Decision.CONSENT_REQUIRED:
                return None
            now = self._clock()
            for review_id, state in tuple(self._open_reviews.items()):
                if now >= state.deadline:
                    del self._open_reviews[review_id]
            if len(self._open_reviews) >= MAX_OPEN_REVIEWS:
                return None
            review_id = token_urlsafe(24)
            if review_id in self._open_reviews:
                return None
            review = ToolReview(review_id, request)
            self._open_reviews[review_id] = _OpenReview(review, now + REVIEW_TTL_SECONDS)
            return review

    def approve(self, review: ToolReview) -> bytes | None:
        """Issue an opaque grant after the trusted reviewer approves this review."""
        with self._lock:
            state = self._active_review(review)
            if state is None or state.grant is not None:
                return None
            state.grant = token_bytes(32)
            return state.grant

    def deny(self, review: ToolReview) -> None:
        with self._lock:
            if self._active_review(review) is not None:
                del self._open_reviews[review.review_id]

    def consume_for_dry_run(self, review: ToolReview, grant: bytes) -> Decision:
        with self._lock:
            state = self._active_review(review)
            if (
                state is None
                or state.grant is None
                or not isinstance(grant, bytes)
                or not compare_digest(state.grant, grant)
            ):
                return Decision.DENIED
            del self._open_reviews[review.review_id]
            return Decision.DRY_RUN

    def stop(self) -> None:
        """Refuse new reviews and invalidate all pending work and grants."""
        with self._lock:
            self._stopped = True
            self._open_reviews.clear()

    def reset_stop(self) -> None:
        with self._lock:
            self._stopped = False

    def _active_review(self, review: ToolReview) -> _OpenReview | None:
        if not isinstance(review, ToolReview) or not isinstance(review.review_id, str):
            return None
        if decide(review.request, emergency_stop=self._stopped) is not Decision.CONSENT_REQUIRED:
            return None
        state = self._open_reviews.get(review.review_id)
        if state is None or state.review != review:
            return None
        if self._clock() >= state.deadline:
            del self._open_reviews[review.review_id]
            return None
        return state
