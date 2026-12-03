import os
import sys
from pathlib import Path

import pytest

from namiarsha import windows_apps
from namiarsha.windows_apps import WindowsApp, find_app, start_app
from namiarsha.windows_sandbox import WindowsSandbox, text_filename


@pytest.mark.parametrize(
    "name", ["../a.txt", r"a\b.txt", "C:a.txt", "a.txt:stream", "NUL.txt", "COM1.txt", "a .txt",
             "file.exe", "a.txt\n", "x" * 70 + ".txt"],
)
def test_sandbox_rejects_paths_streams_and_devices(name: str) -> None:
    assert not text_filename(name)


@pytest.mark.skipif(sys.platform != "win32", reason="uses Windows file handles")
def test_native_sandbox_create_preview_and_refuse_overwrite(tmp_path: Path) -> None:
    sandbox = WindowsSandbox()
    folder = sandbox.select(tmp_path.resolve())
    assert sandbox.operate(folder, "Test note.txt", create=True) == "Empty text file created."
    assert sandbox.operate(folder, "Test note.txt", create=False) == ""
    file = tmp_path / "Test note.txt"
    file.write_bytes(b"Synthetic note\r\n")
    assert sandbox.operate(folder, file.name, create=False) == "Synthetic note\r\n"
    with pytest.raises(OSError):
        sandbox.operate(folder, file.name, create=True)
    assert file.read_text(encoding="utf-8") == "Synthetic note\n"
    file.write_bytes(b"a" * 4097)
    with pytest.raises(OSError, match="4 KiB"):
        sandbox.operate(folder, file.name, create=False)


@pytest.mark.skipif(sys.platform != "win32", reason="uses Windows file handles")
def test_sandbox_rejects_hard_links_and_replaced_folder(tmp_path: Path) -> None:
    sandbox = WindowsSandbox()
    root = tmp_path / "root"
    root.mkdir()
    folder = sandbox.select(root.resolve())
    outside = tmp_path / "outside.txt"
    outside.write_text("outside", encoding="utf-8")
    os.link(outside, root / "alias.txt")
    with pytest.raises(OSError, match="single-link"):
        sandbox.operate(folder, "alias.txt", create=False)
    root.rename(tmp_path / "old")
    root.mkdir()
    with pytest.raises(OSError, match="changed"):
        sandbox.operate(folder, "new.txt", create=True)
    assert not (root / "new.txt").exists()


@pytest.mark.skipif(sys.platform != "win32", reason="uses Windows path semantics")
def test_fixed_app_launch_rechecks_reviewed_installation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = tmp_path.resolve() / "System32"
    fake.mkdir()
    executable = fake / "notepad.exe"
    executable.write_bytes(b"synthetic")
    monkeypatch.setattr(windows_apps, "windows_directory", lambda: fake.parent)
    target = find_app(WindowsApp.NOTEPAD, None)
    assert target is not None and target.path == executable
    calls: list[Path] = []
    start_app(target, None, calls.append)
    executable.write_bytes(b"replacement")
    with pytest.raises(OSError, match="changed"):
        start_app(target, None, calls.append)
    assert calls == [executable]
    assert find_app(WindowsApp.CALCULATOR, None) is None
