"""Bounded aggregate evidence from the local Windows System event channel."""

import ctypes
import sys
from collections.abc import Callable
from ctypes.wintypes import BOOL, DWORD, HANDLE, LPCWSTR
from dataclasses import dataclass
from enum import StrEnum
from math import ceil
from time import monotonic

_LIMIT = 32
_READ_TIMEOUT_S = 0.75
_QUERY = (
    "*[System[(Level=1 or Level=2 or Level=3) and "
    "TimeCreated[timediff(@SystemTime) <= 86400000]]]"
)


class Coverage(StrEnum):
    COMPLETE = "complete"
    CAPPED = "capped"
    PARTIAL = "partial"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True, slots=True)
class EventEvidence:
    count: int
    coverage: Coverage

    def describe(self) -> str:
        label = "Windows System critical, error, or warning events in the last 24 hours"
        if self.coverage is Coverage.UNAVAILABLE:
            return f"{label}: unavailable."
        if self.coverage is Coverage.COMPLETE:
            return f"{label}: {self.count}."
        reason = "sample limit reached" if self.coverage is Coverage.CAPPED else "incomplete read"
        return f"{label}: at least {self.count} ({reason})."


def count_event_window(
    read_batch: Callable[[int, int], int],
    clock: Callable[[], float] = monotonic,
    *,
    cancelled: Callable[[], bool] | None = None,
) -> EventEvidence:
    deadline = clock() + _READ_TIMEOUT_S
    count = 0
    while count <= _LIMIT:
        size = _LIMIT + 1 - count
        remaining_ms = ceil((deadline - clock()) * 1000)
        if remaining_ms <= 0 or (cancelled is not None and cancelled()):
            break
        try:
            batch = read_batch(size, min(ceil(_READ_TIMEOUT_S * 1000), remaining_ms))
        except OSError:
            break
        if batch == 0:
            return EventEvidence(count, Coverage.COMPLETE)
        if not 0 < batch <= size:
            break
        count += batch
        if count > _LIMIT:
            return EventEvidence(_LIMIT, Coverage.CAPPED)
    return EventEvidence(count, Coverage.PARTIAL if count else Coverage.UNAVAILABLE)


def read_system_events(cancelled: Callable[[], bool] | None = None) -> EventEvidence:
    if sys.platform != "win32" or (cancelled is not None and cancelled()):
        return EventEvidence(0, Coverage.UNAVAILABLE)
    try:
        api = ctypes.WinDLL("wevtapi", use_last_error=True)
    except OSError:
        return EventEvidence(0, Coverage.UNAVAILABLE)
    api.EvtQuery.argtypes = [HANDLE, LPCWSTR, LPCWSTR, DWORD]
    api.EvtQuery.restype = HANDLE
    api.EvtNext.argtypes = [
        HANDLE, DWORD, ctypes.POINTER(HANDLE), DWORD, DWORD, ctypes.POINTER(DWORD),
    ]
    api.EvtNext.restype = BOOL
    api.EvtClose.argtypes = [HANDLE]
    api.EvtClose.restype = BOOL
    handle = api.EvtQuery(None, "System", _QUERY, 0x201)  # Channel path, newest events first.
    if not handle:
        return EventEvidence(0, Coverage.UNAVAILABLE)

    def read_batch(size: int, timeout_ms: int) -> int:
        events, returned = (HANDLE * size)(), DWORD()
        try:
            if api.EvtNext(handle, size, events, timeout_ms, 0, ctypes.byref(returned)):
                if not returned.value:
                    raise OSError("Windows returned an empty successful event batch.")
                return returned.value
            if ctypes.get_last_error() == 259:  # ERROR_NO_MORE_ITEMS
                return 0
            raise OSError("The Windows Event Log read did not complete.")
        finally:
            for event in events:
                if event:
                    api.EvtClose(event)

    try:
        return count_event_window(read_batch, cancelled=cancelled)
    finally:
        api.EvtClose(handle)
