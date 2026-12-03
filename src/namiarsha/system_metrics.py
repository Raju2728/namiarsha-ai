"""Read-only aggregate Windows resource counters."""

import ctypes
import sys
from ctypes.wintypes import BOOL, DWORD, FILETIME, LPCWSTR, WORD
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from shutil import disk_usage
from typing import Protocol


@dataclass(frozen=True, slots=True)
class CpuTimes:
    idle: int
    kernel: int
    user: int
    primary_group_only: bool = False


@dataclass(frozen=True, slots=True)
class PhysicalMemory:
    total_bytes: int
    available_bytes: int

    @property
    def used_bytes(self) -> int:
        return self.total_bytes - self.available_bytes


@dataclass(frozen=True, slots=True)
class ResourceSnapshot:
    sampled_at: datetime
    cpu_percent: float | None
    primary_group_only: bool
    memory: PhysicalMemory | None
    storage: PhysicalMemory | None


class MetricsSource(Protocol):
    def cpu_times(self) -> CpuTimes | None: ...

    def physical_memory(self) -> PhysicalMemory | None: ...

    def windows_storage(self) -> PhysicalMemory | None: ...


def cpu_usage_percent(before: CpuTimes, after: CpuTimes) -> float | None:
    idle = after.idle - before.idle
    kernel = after.kernel - before.kernel
    user = after.user - before.user
    total = kernel + user
    if (
        before.primary_group_only != after.primary_group_only
        or not 0 <= idle <= kernel
        or user < 0
        or total <= 0
    ):
        return None
    return 100 * (total - idle) / total


class _MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", DWORD),
        ("memory_load", DWORD),
        ("total_physical", ctypes.c_uint64),
        ("available_physical", ctypes.c_uint64),
        ("total_page_file", ctypes.c_uint64),
        ("available_page_file", ctypes.c_uint64),
        ("total_virtual", ctypes.c_uint64),
        ("available_virtual", ctypes.c_uint64),
        ("available_extended_virtual", ctypes.c_uint64),
    ]


def _ticks(value: FILETIME) -> int:
    return (value.dwHighDateTime << 32) | value.dwLowDateTime


class WindowsMetrics:
    def __init__(self) -> None:
        self._api = ctypes.WinDLL("kernel32") if sys.platform == "win32" else None
        if self._api is not None:
            self._api.GetSystemTimes.argtypes = [ctypes.POINTER(FILETIME)] * 3
            self._api.GetSystemTimes.restype = BOOL
            self._api.GetActiveProcessorGroupCount.argtypes = []
            self._api.GetActiveProcessorGroupCount.restype = WORD
            self._api.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_MemoryStatus)]
            self._api.GlobalMemoryStatusEx.restype = BOOL

    def windows_storage(self) -> PhysicalMemory | None:
        directory = windows_directory()
        if directory is None:
            return None
        try:
            total, _, free = disk_usage(directory)
        except OSError:
            return None
        return PhysicalMemory(total, free) if total > 0 and 0 <= free <= total else None

    def cpu_times(self) -> CpuTimes | None:
        if self._api is None:
            return None
        idle, kernel, user = FILETIME(), FILETIME(), FILETIME()
        if not self._api.GetSystemTimes(
            ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
        ):
            return None
        return CpuTimes(
            _ticks(idle), _ticks(kernel), _ticks(user), self._api.GetActiveProcessorGroupCount() > 1
        )

    def physical_memory(self) -> PhysicalMemory | None:
        if self._api is None:
            return None
        state = _MemoryStatus()
        state.length = ctypes.sizeof(state)
        if not self._api.GlobalMemoryStatusEx(ctypes.byref(state)):
            return None
        total, available = state.total_physical, state.available_physical
        if total <= 0 or not 0 <= available <= total:
            return None
        return PhysicalMemory(total, available)


def windows_directory() -> Path | None:
    if sys.platform != "win32":
        return None
    query = ctypes.WinDLL("kernel32").GetSystemWindowsDirectoryW
    query.argtypes = [LPCWSTR, DWORD]
    query.restype = DWORD
    buffer = ctypes.create_unicode_buffer(32768)
    length = query(buffer, len(buffer))
    return Path(buffer.value) if 0 < length < len(buffer) else None
