#!/usr/bin/env python3
"""Subprocess helpers (sync, streaming async, detached launch, and pkexec wrapper)."""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Sequence

PROJECT_ROOT = Path(__file__).resolve().parent.parent
HELPER_SCRIPT = PROJECT_ROOT / "scripts" / "privileged-helper.sh"


@dataclass
class CommandResult:
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0


def detect_session_type() -> str:
    """Return 'wayland', 'x11', or 'unknown'."""
    stype = os.environ.get("XDG_SESSION_TYPE", "").strip().lower()
    if stype in ("wayland", "x11"):
        return stype
    if os.environ.get("WAYLAND_DISPLAY"):
        return "wayland"
    if os.environ.get("DISPLAY"):
        return "x11"
    return "unknown"


def run_sync(
    cmd: Sequence[str],
    timeout: Optional[int] = 30,
    env: Optional[dict[str, str]] = None,
) -> CommandResult:
    """Run a command synchronously and capture UTF-8 output."""
    try:
        proc = subprocess.run(
            list(cmd),
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            check=False,
        )
        return CommandResult(proc.returncode, proc.stdout, proc.stderr)
    except FileNotFoundError as exc:
        return CommandResult(127, "", f"명령을 찾을 수 없습니다: {exc.filename or cmd[0]}")
    except subprocess.TimeoutExpired:
        return CommandResult(124, "", f"명령 실행 시간이 초과되었습니다 ({timeout}초).")
    except OSError as exc:
        return CommandResult(1, "", str(exc))


def build_privileged_cmd(action: str, *args: str) -> list[str]:
    """Build a pkexec command targeting our allowlisted privileged helper."""
    helper = str(HELPER_SCRIPT.resolve())
    if os.geteuid() == 0:
        return [helper, action, *args]
    pkexec = shutil.which("pkexec") or "pkexec"
    return [pkexec, helper, action, *args]


def run_async_stream(
    cmd: Sequence[str],
    on_line: Callable[[str], None],
    on_done: Callable[[int], None],
    env: Optional[dict[str, str]] = None,
) -> threading.Thread:
    """Run a command in a background thread, streaming merged stdout/stderr line-by-line."""

    def _worker() -> None:
        rc = 1
        try:
            proc = subprocess.Popen(
                list(cmd),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                env=env,
            )
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                on_line(raw_line.rstrip("\r\n"))
            rc = proc.wait()
        except FileNotFoundError as exc:
            on_line(f"[오류] 명령을 찾을 수 없습니다: {exc.filename or cmd[0]}")
            rc = 127
        except OSError as exc:
            on_line(f"[오류] 실행 실패: {exc}")
            rc = 1
        finally:
            on_done(rc)

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    return thread


def launch_detached(cmd: Sequence[str], env: Optional[dict[str, str]] = None) -> bool:
    """Start an application detached from the current process."""
    try:
        subprocess.Popen(
            list(cmd),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
            env=env,
        )
        return True
    except OSError:
        return False


_DESKTOP_EXEC_RESERVED = set(' \t\n"\'\\><~|&;$*?()#`=')


def format_desktop_exec_arg(arg: str) -> str:
    """Escape a single argument for a FreeDesktop .desktop Exec= line (GKeyFile-safe)."""
    escaped_pct = arg.replace("%", "%%")
    needs_quote = (not escaped_pct) or any(ch in _DESKTOP_EXEC_RESERVED or ord(ch) > 127 for ch in escaped_pct)
    if not needs_quote:
        return escaped_pct
    inner = (
        escaped_pct
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("$", "\\$")
        .replace("`", "\\`")
    )
    return f'"{inner}"'.replace("\\", "\\\\")


def format_desktop_exec_cmd(args: Sequence[str], suffix: str = "") -> str:
    """Format an argv list into a FreeDesktop .desktop Exec= value."""
    joined = " ".join(format_desktop_exec_arg(str(a)) for a in args)
    return f"{joined} {suffix}".strip() if suffix else joined
