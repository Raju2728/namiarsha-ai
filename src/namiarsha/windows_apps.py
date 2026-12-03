"""Resolve and start only fixed local Windows application targets."""

import stat
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from namiarsha.system_metrics import windows_directory


class WindowsApp(StrEnum):
    CALCULATOR = "Calculator"
    NOTEPAD = "Notepad"
    BROWSER = "Microsoft Edge"
    VSCODE = "Visual Studio Code"


@dataclass(frozen=True, slots=True)
class AppTarget:
    app: WindowsApp
    path: Path
    identity: tuple[int, int, int, int]


def _program_folders() -> tuple[Path, ...]:
    import winreg

    folders: list[Path] = []
    registry_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, registry_path) as key:
        for name in ("ProgramFilesDir", "ProgramFilesDir (x86)"):
            try:
                value, kind = winreg.QueryValueEx(key, name)
            except FileNotFoundError:
                continue
            if kind == winreg.REG_SZ and isinstance(value, str):
                folders.append(Path(value))
    return tuple(folders)


def _candidates(app: WindowsApp, user_data: Path | None) -> tuple[Path, ...]:
    windows = windows_directory()
    if windows is None:
        return ()
    if app is WindowsApp.CALCULATOR:
        return (windows / "System32" / "calc.exe",)
    if app is WindowsApp.NOTEPAD:
        return (windows / "System32" / "notepad.exe",)
    if app is WindowsApp.BROWSER:
        return tuple(
            folder / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            for folder in _program_folders()
        )
    if app is WindowsApp.VSCODE:
        relative = Path("Microsoft VS Code/Code.exe")
        system = tuple(folder / relative for folder in _program_folders())
        return system if user_data is None else (*system, user_data / "Programs" / relative)
    return ()


def _target(app: WindowsApp, path: Path) -> AppTarget | None:
    try:
        if (
            not path.is_absolute()
            or not path.drive.endswith(":")
            or path.resolve(strict=True) != path
        ):
            return None
        for segment in (path, *path.parents):
            info = segment.lstat()
            if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                return None
        binary = path.stat()
    except OSError:
        return None
    if not stat.S_ISREG(binary.st_mode):
        return None
    return AppTarget(app, path, (binary.st_dev, binary.st_ino, binary.st_size, binary.st_mtime_ns))


def find_app(app: WindowsApp, user_data: Path | None) -> AppTarget | None:
    if not isinstance(app, WindowsApp):
        return None
    try:
        candidates = _candidates(app, user_data)
    except OSError:
        return None
    return next((target for path in candidates if (target := _target(app, path)) is not None), None)


def start_app(
    reviewed: AppTarget,
    user_data: Path | None,
    launcher: Callable[[Path], None] | None = None,
) -> None:
    if find_app(reviewed.app, user_data) != reviewed:
        raise OSError("The application changed or is unavailable. Review it again.")
    if launcher is not None:
        launcher(reviewed.path)
        return
    subprocess.Popen([str(reviewed.path)], executable=reviewed.path, cwd=reviewed.path.parent)
