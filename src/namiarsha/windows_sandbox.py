"""Open approved local text files relative to a verified Windows directory handle."""

import ctypes
import os
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes.wintypes import BOOL, DWORD, FILETIME, HANDLE, LONG, LPCWSTR, USHORT
from dataclasses import dataclass
from pathlib import Path

_DIRECTORY = 0x10
_REPARSE_POINT = 0x400
_MAX_TEXT_BYTES = 4096
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,59}\.txt", re.ASCII | re.IGNORECASE)
_DEVICES = {"CON", "PRN", "AUX", "NUL"} | {
    f"{name}{n}" for name in ("COM", "LPT") for n in range(10)
}


def text_filename(name: str) -> bool:
    stem = name[:-4]
    return bool(_NAME.fullmatch(name)) and not stem.endswith(" ") and stem.upper() not in _DEVICES


@dataclass(frozen=True, slots=True)
class SandboxFolder:
    path: Path
    identity: tuple[int, int, int]


class _FileInformation(ctypes.Structure):
    _fields_ = [
        ("attributes", DWORD),
        ("creation", FILETIME),
        ("access", FILETIME),
        ("write", FILETIME),
        ("volume", DWORD),
        ("size_high", DWORD),
        ("size_low", DWORD),
        ("links", DWORD),
        ("id_high", DWORD),
        ("id_low", DWORD),
    ]


class _UnicodeString(ctypes.Structure):
    _fields_ = [("length", USHORT), ("maximum_length", USHORT), ("buffer", LPCWSTR)]


class _ObjectAttributes(ctypes.Structure):
    _fields_ = [
        ("length", DWORD),
        ("root", HANDLE),
        ("name", ctypes.POINTER(_UnicodeString)),
        ("attributes", DWORD),
        ("security", ctypes.c_void_p),
        ("quality", ctypes.c_void_p),
    ]


class _IoStatus(ctypes.Structure):
    _fields_ = [("status_or_pointer", ctypes.c_void_p), ("information", ctypes.c_size_t)]


class WindowsSandbox:
    def __init__(self) -> None:
        if sys.platform != "win32":
            raise OSError("Windows file access is unavailable.")
        self._api = ctypes.WinDLL("kernel32")
        self._api.GetDriveTypeW.argtypes = [LPCWSTR]
        self._api.GetDriveTypeW.restype = DWORD
        self._api.CreateFileW.argtypes = [
            LPCWSTR,
            DWORD,
            DWORD,
            ctypes.c_void_p,
            DWORD,
            DWORD,
            HANDLE,
        ]
        self._api.CreateFileW.restype = HANDLE
        self._api.CloseHandle.argtypes = [HANDLE]
        self._api.CloseHandle.restype = BOOL
        self._api.GetFileInformationByHandle.argtypes = [HANDLE, ctypes.POINTER(_FileInformation)]
        self._api.GetFileInformationByHandle.restype = BOOL
        self._api.GetFinalPathNameByHandleW.argtypes = [HANDLE, LPCWSTR, DWORD, DWORD]
        self._api.GetFinalPathNameByHandleW.restype = DWORD
        self._open_relative = ctypes.WinDLL("ntdll").NtCreateFile
        self._open_relative.argtypes = [
            ctypes.POINTER(HANDLE),
            DWORD,
            ctypes.POINTER(_ObjectAttributes),
            ctypes.POINTER(_IoStatus),
            ctypes.c_void_p,
            DWORD,
            DWORD,
            DWORD,
            DWORD,
            ctypes.c_void_p,
            DWORD,
        ]
        self._open_relative.restype = LONG
        self._api.ReadFile.argtypes = [
            HANDLE,
            ctypes.c_void_p,
            DWORD,
            ctypes.POINTER(DWORD),
            HANDLE,
        ]
        self._api.ReadFile.restype = BOOL

    def _info(self, handle: int) -> _FileInformation:
        info = _FileInformation()
        if not self._api.GetFileInformationByHandle(handle, ctypes.byref(info)):
            raise OSError("Windows could not verify the file or folder.")
        return info

    @contextmanager
    def _folder(self, path: Path) -> Iterator[tuple[int, SandboxFolder]]:
        if (
            not path.is_absolute()
            or not re.fullmatch(r"[A-Za-z]:", path.drive)
            or len(path.parts) < 2
            or ".." in path.parts
            or self._api.GetDriveTypeW(path.anchor) != 3  # DRIVE_FIXED
        ):
            raise OSError("Select a folder on a fixed local Windows drive.")
        # Read attributes, share read/write, and deny delete sharing while the handle is held.
        handle = self._api.CreateFileW(str(path), 0x80, 3, None, 3, 0x02200000, None)
        if handle is None or handle == ctypes.c_void_p(-1).value:
            raise OSError("Windows could not open the selected folder.")
        try:
            info = self._info(handle)
            final = ctypes.create_unicode_buffer(32768)
            length = self._api.GetFinalPathNameByHandleW(handle, final, len(final), 0)
            if (
                not info.attributes & _DIRECTORY
                or info.attributes & _REPARSE_POINT
                or not 0 < length < len(final)
                or os.path.normcase(final.value.removeprefix("\\\\?\\"))
                != os.path.normcase(str(path))
            ):
                raise OSError("The selected folder is a link, alias, or unavailable.")
            yield handle, SandboxFolder(path, (info.volume, info.id_high, info.id_low))
        finally:
            self._api.CloseHandle(handle)

    def select(self, path: Path) -> SandboxFolder:
        with self._folder(path) as (_, folder):
            return folder

    def operate(self, folder: SandboxFolder, name: str, *, create: bool) -> str:
        if not text_filename(name):
            raise OSError("Enter a simple .txt filename, without a path.")
        with self._folder(folder.path) as (root, current):
            if current != folder:
                raise OSError("The approved folder changed. Select it again.")
            return self._file(root, name, create=create)

    def _file(self, root: int, name: str, *, create: bool) -> str:
        length = len(name) * 2  # The validated filename is ASCII.
        filename = _UnicodeString(length, length + 2, name)
        # OBJ_CASE_INSENSITIVE | OBJ_DONT_REPARSE, relative to the pinned directory.
        attrs = _ObjectAttributes(
            ctypes.sizeof(_ObjectAttributes), root, ctypes.pointer(filename), 0x1040, None, None
        )
        handle, status = HANDLE(), _IoStatus()
        # SYNCHRONIZE | FILE_READ_ATTRIBUTES | FILE_READ_DATA for preview; FILE_CREATE is exclusive.
        access = 0x100080 if create else 0x100081
        disposition = 2 if create else 1
        if (
            self._open_relative(
                ctypes.byref(handle),
                access,
                ctypes.byref(attrs),
                ctypes.byref(status),
                None,
                0x80,
                1,
                disposition,
                0x60,
                None,
                0,
            )
            < 0
            or handle.value is None
        ):
            raise OSError("Windows declined the operation. Check the file name and access.")
        try:
            if create:
                return "Empty text file created."
            info = self._info(handle.value)
            if info.attributes & (_DIRECTORY | _REPARSE_POINT) or info.links != 1:
                raise OSError("Only ordinary, single-link text files can be previewed.")
            return self._read_text(handle.value)
        finally:
            self._api.CloseHandle(handle)

    def _read_text(self, handle: int) -> str:
        data = ctypes.create_string_buffer(_MAX_TEXT_BYTES + 1)
        count = DWORD()
        if not self._api.ReadFile(handle, data, len(data), ctypes.byref(count), None):
            raise OSError("Windows could not read the selected text file.")
        raw = data.raw[: count.value]
        if len(raw) > _MAX_TEXT_BYTES or b"\0" in raw:
            raise OSError("Preview supports UTF-8 text files up to 4 KiB.")
        try:
            return raw.decode("utf-8-sig")
        except UnicodeError as error:
            raise OSError("The selected file is not UTF-8 text.") from error
