#!/usr/bin/env python3
"""Desktop shortcut (.desktop) creator and manager for Ubuntu GNOME (DING / Nautilus)."""

from __future__ import annotations

import os
import re
import shlex
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .runner import launch_detached, run_sync


@dataclass
class DesktopShortcut:
    file_path: Path
    name: str
    exec_cmd: str
    icon: str
    entry_type: str


@dataclass
class InstalledApp:
    desktop_path: Path
    name: str
    exec_cmd: str
    icon: str


def get_desktop_dir() -> Path:
    if shutil.which("xdg-user-dir"):
        res = run_sync(["xdg-user-dir", "DESKTOP"], timeout=3)
        if res.ok and res.stdout.strip():
            cand = Path(res.stdout.strip())
            if cand.exists():
                return cand
    for name in ("바탕화면", "Desktop"):
        cand = Path.home() / name
        if cand.exists():
            return cand
    return Path.home() / "Desktop"


def _sanitize_filename(name: str) -> str:
    cleaned = re.sub(r"[/\\:*?\"<>|\s]+", "_", name.strip()).strip("._")
    return cleaned or "shortcut"


def _parse_desktop_file(path: Path) -> Optional[dict[str, str]]:
    if not path.is_file():
        return None
    data: dict[str, str] = {}
    in_main = False
    try:
        for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("["):
                in_main = line == "[Desktop Entry]"
                continue
            if in_main and "=" in line:
                k, v = line.split("=", 1)
                data.setdefault(k.strip(), v.strip())
    except OSError:
        return None
    return data


def _mark_trusted(path: Path) -> None:
    path.chmod(0o755)
    if shutil.which("gio"):
        run_sync(["gio", "set", str(path), "metadata::trusted", "true"], timeout=3)


def create_desktop_shortcut(
    name: str,
    kind: str,  # "command", "url", "folder"
    target: str,
    icon: str = "",
    comment: str = "",
    desktop_dir: Optional[Path] = None,
) -> tuple[bool, str, Optional[Path]]:
    clean_name = name.strip()
    clean_target = target.strip()
    if not clean_name:
        return False, "바로가기 이름을 입력해 주세요.", None
    if not clean_target:
        return False, "대상 명령어, URL 또는 폴더 경로를 입력해 주세요.", None

    d_dir = desktop_dir or get_desktop_dir()
    d_dir.mkdir(parents=True, exist_ok=True)
    out_path = d_dir / f"{_sanitize_filename(clean_name)}.desktop"

    if kind == "url":
        exec_line = f"xdg-open {shlex.quote(clean_target)}"
        default_icon = "web-browser"
    elif kind == "folder":
        opener = "nautilus" if shutil.which("nautilus") else "xdg-open"
        exec_line = f"{opener} {shlex.quote(str(Path(clean_target).expanduser()))}"
        default_icon = "folder"
    else:
        exec_line = clean_target
        default_icon = "application-x-executable"

    icon_val = icon.strip() or default_icon
    content = (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        f"Name={clean_name}\n"
        f"Comment={comment.strip() or clean_name}\n"
        f"Exec={exec_line}\n"
        f"Icon={icon_val}\n"
        "Terminal=false\n"
    )
    try:
        out_path.write_text(content, encoding="utf-8")
        _mark_trusted(out_path)
    except OSError as exc:
        return False, f"바탕화면 아이콘 생성 실패: {exc}", None
    return True, f"바탕화면 아이콘 생성 완료: {out_path.name}", out_path


def copy_app_to_desktop(src_desktop: Path, desktop_dir: Optional[Path] = None) -> tuple[bool, str, Optional[Path]]:
    if not src_desktop.is_file():
        return False, f"앱 바로가기 파일을 찾을 수 없습니다: {src_desktop}", None
    d_dir = desktop_dir or get_desktop_dir()
    d_dir.mkdir(parents=True, exist_ok=True)
    dest = d_dir / src_desktop.name
    try:
        shutil.copy2(src_desktop, dest)
        _mark_trusted(dest)
    except OSError as exc:
        return False, f"바탕화면 복사 실패: {exc}", None
    return True, f"바탕화면 아이콘 추가 완료: {dest.name}", dest


def list_desktop_shortcuts(desktop_dir: Optional[Path] = None) -> list[DesktopShortcut]:
    d_dir = desktop_dir or get_desktop_dir()
    if not d_dir.is_dir():
        return []
    items: list[DesktopShortcut] = []
    for p in sorted(d_dir.glob("*.desktop")):
        data = _parse_desktop_file(p)
        if not data:
            continue
        items.append(
            DesktopShortcut(
                file_path=p,
                name=data.get("Name[ko]") or data.get("Name") or p.stem,
                exec_cmd=data.get("Exec") or data.get("URL") or "",
                icon=data.get("Icon", ""),
                entry_type=data.get("Type", "Application"),
            )
        )
    return items


def remove_desktop_shortcut(file_path: Path) -> tuple[bool, str]:
    if not file_path.exists():
        return False, "이미 삭제된 파일입니다."
    try:
        file_path.unlink()
        return True, f"바탕화면 아이콘 삭제 완료: {file_path.name}"
    except OSError as exc:
        return False, f"삭제 실패: {exc}"


def list_installed_apps() -> list[InstalledApp]:
    search_dirs = [
        Path.home() / ".local" / "share" / "applications",
        Path("/usr/share/applications"),
        Path("/var/lib/snapd/desktop/applications"),
        Path("/var/lib/flatpak/exports/share/applications"),
    ]
    seen: set[str] = set()
    apps: list[InstalledApp] = []
    for sdir in search_dirs:
        if not sdir.is_dir():
            continue
        for p in sorted(sdir.glob("*.desktop")):
            data = _parse_desktop_file(p)
            if not data:
                continue
            if data.get("NoDisplay", "").lower() == "true" or data.get("Hidden", "").lower() == "true":
                continue
            name = data.get("Name[ko]") or data.get("Name")
            exec_cmd = data.get("Exec")
            if not name or not exec_cmd:
                continue
            key = f"{name.lower()}::{p.name}"
            if key in seen:
                continue
            seen.add(key)
            apps.append(InstalledApp(desktop_path=p, name=name, exec_cmd=exec_cmd, icon=data.get("Icon", "")))
    apps.sort(key=lambda a: a.name.lower())
    return apps


def create_quick_preset(preset_key: str, desktop_dir: Optional[Path] = None) -> tuple[bool, str, Optional[Path]]:
    if preset_key == "addon":
        return create_desktop_shortcut(
            name="우분투 그놈 애드온",
            kind="command",
            target="gnome-addon",
            icon="gnome-addon",
            comment="Ubuntu GNOME 통합 유틸리티 애드온",
            desktop_dir=desktop_dir,
        )
    if preset_key == "chrome":
        src = Path("/usr/share/applications/google-chrome.desktop")
        return copy_app_to_desktop(src, desktop_dir=desktop_dir) if src.exists() else (False, "Google Chrome이 설치되어 있지 않습니다.", None)
    if preset_key == "whale":
        src = Path("/usr/share/applications/naver-whale.desktop")
        return copy_app_to_desktop(src, desktop_dir=desktop_dir) if src.exists() else (False, "Naver Whale이 설치되어 있지 않습니다.", None)
    if preset_key == "antigravity":
        for cand in (
            Path.home() / ".local" / "share" / "applications" / "antigravity-ide.desktop",
            Path("/usr/share/applications/antigravity.desktop"),
        ):
            if cand.exists():
                return copy_app_to_desktop(cand, desktop_dir=desktop_dir)
        return False, "Antigravity IDE 바로가기를 찾을 수 없습니다.", None
    if preset_key == "gdrive":
        return create_desktop_shortcut(
            name="Google Drive",
            kind="folder",
            target=str(Path.home() / "GoogleDrive"),
            icon="folder-remote",
            comment="Google Drive 마운트 폴더 열기",
            desktop_dir=desktop_dir,
        )
    if preset_key == "taskmgr":
        return create_desktop_shortcut(
            name="시스템 감시 (작업관리자)",
            kind="command",
            target="gnome-system-monitor",
            icon="utilities-system-monitor",
            comment="GNOME 시스템 감시 실행",
            desktop_dir=desktop_dir,
        )
    return False, f"알 수 없는 프리셋입니다: {preset_key}", None


def open_desktop_folder(desktop_dir: Optional[Path] = None) -> bool:
    d_dir = desktop_dir or get_desktop_dir()
    opener = shutil.which("nautilus") or shutil.which("xdg-open")
    return launch_detached([opener, str(d_dir)]) if opener else False
