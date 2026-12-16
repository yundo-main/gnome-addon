#!/usr/bin/env python3
"""Antigravity IDE local installer (.deb, .tar.*, .zip, .AppImage, or folder) for Ubuntu GNOME."""

from __future__ import annotations

import os
import shlex
import shutil
import stat
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .runner import build_privileged_cmd, launch_detached, run_sync

DEFAULT_LOCAL_INSTALL_DIR = Path.home() / ".local" / "opt" / "antigravity-ide"
DEFAULT_DESKTOP_FILE = Path.home() / ".local" / "share" / "applications" / "antigravity-ide.desktop"


@dataclass
class AntigravityStatus:
    installed: bool
    install_kind: str
    executable_path: Optional[Path]
    desktop_entry: Optional[Path]


def _find_executable_in_dir(root: Path) -> Optional[Path]:
    if not root.is_dir():
        return None
    preferred = (
        "antigravity-ide",
        "antigravity",
        "Antigravity",
        "Antigravity.AppImage",
        "bin/antigravity-ide",
        "bin/antigravity",
    )
    for rel in preferred:
        cand = root / rel
        if cand.is_file() and os.access(cand, os.X_OK):
            return cand
    for cand in sorted(root.iterdir()):
        if cand.is_file() and os.access(cand, os.X_OK) and not cand.suffix.lower() in (".so", ".pak", ".bin"):
            return cand
    return None


def _find_icon_in_dir(root: Path) -> Optional[Path]:
    for rel in (
        "resources/app/resources/linux/code.png",
        "resources/app/out/media/antigravity-gradient-logo.svg",
        "icon.png",
        "icon.svg",
    ):
        cand = root / rel
        if cand.is_file():
            return cand
    for pat in ("*.png", "*.svg"):
        for cand in sorted(root.rglob(pat)):
            if any(tok in cand.name.lower() for tok in ("antigravity", "icon", "logo", "code")):
                return cand
    return None


def _detect_apt_install() -> Optional[Path]:
    for pkg in ("antigravity", "antigravity-ide"):
        res = run_sync(["dpkg-query", "-W", "-f=${Status}", pkg])
        if res.ok and "ok installed" in res.stdout:
            for b in ("antigravity", "antigravity-ide"):
                found = shutil.which(b)
                if found:
                    return Path(found)
    return None


def get_status(
    install_dir: Path = DEFAULT_LOCAL_INSTALL_DIR,
    desktop_file: Path = DEFAULT_DESKTOP_FILE,
) -> AntigravityStatus:
    apt_bin = _detect_apt_install()
    if apt_bin is not None:
        return AntigravityStatus(True, "apt", apt_bin, None)

    exe = _find_executable_in_dir(install_dir)
    if exe is not None:
        return AntigravityStatus(
            True,
            "local",
            exe,
            desktop_file if desktop_file.is_file() else None,
        )
    return AntigravityStatus(False, "none", None, desktop_file if desktop_file.is_file() else None)


def _write_desktop_entry(exe_path: Path, icon_path: Optional[Path], desktop_file: Path) -> Path:
    desktop_file.parent.mkdir(parents=True, exist_ok=True)
    icon_val = str(icon_path) if icon_path else "applications-development"
    content = (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        "Name=Antigravity IDE\n"
        "Comment=Google Antigravity Agentic IDE\n"
        f"Exec={shlex.quote(str(exe_path))} %F\n"
        f"Icon={icon_val}\n"
        "Terminal=false\n"
        "Categories=Development;IDE;\n"
        "StartupNotify=true\n"
    )
    desktop_file.write_text(content, encoding="utf-8")
    desktop_file.chmod(0o755)
    run_sync(["update-desktop-database", str(desktop_file.parent)])
    return desktop_file


def _safe_extract_zip(archive: Path, dest: Path) -> None:
    dest_resolved = dest.resolve()
    with zipfile.ZipFile(archive, "r") as zf:
        for member in zf.infolist():
            target = (dest / member.filename).resolve()
            if not str(target).startswith(str(dest_resolved) + os.sep) and target != dest_resolved:
                raise ValueError(f"안전하지 않은 ZIP 경로가 감지되었습니다: {member.filename}")
        zf.extractall(dest)


def _unwrap_single_root_dir(dest: Path) -> None:
    entries = [p for p in dest.iterdir() if p.name != "__MACOSX"]
    if len(entries) == 1 and entries[0].is_dir():
        inner = entries[0]
        for child in list(inner.iterdir()):
            shutil.move(str(child), str(dest / child.name))
        inner.rmdir()


def build_install_deb_cmd(deb_path: Path) -> list[str]:
    return build_privileged_cmd("install-local-deb", str(deb_path.resolve()))


def install_local_source(
    source_path: Path,
    install_dir: Path = DEFAULT_LOCAL_INSTALL_DIR,
    desktop_file: Path = DEFAULT_DESKTOP_FILE,
) -> tuple[bool, str]:
    src = source_path.expanduser().resolve()
    if not src.exists():
        return False, f"파일 또는 폴더를 찾을 수 없습니다: {src}"

    if install_dir.exists():
        shutil.rmtree(install_dir)
    install_dir.mkdir(parents=True, exist_ok=True)

    lower = src.name.lower()
    try:
        if src.is_dir():
            shutil.copytree(src, install_dir, dirs_exist_ok=True)
        elif lower.endswith((".tar.gz", ".tgz", ".tar.xz", ".txz", ".tar.bz2", ".tar")):
            with tarfile.open(src, "r:*") as tf:
                tf.extractall(install_dir, filter="data")
            _unwrap_single_root_dir(install_dir)
        elif lower.endswith(".zip"):
            _safe_extract_zip(src, install_dir)
            _unwrap_single_root_dir(install_dir)
        else:
            dest_file = install_dir / src.name
            shutil.copy2(src, dest_file)
            dest_file.chmod(dest_file.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    except Exception as exc:
        return False, f"압축 해제/복사 실패: {exc}"

    exe = _find_executable_in_dir(install_dir)
    if exe is None:
        return False, f"설치 폴더에서 실행 파일을 찾지 못했습니다: {install_dir}"

    icon = _find_icon_in_dir(install_dir)
    _write_desktop_entry(exe, icon, desktop_file)
    return True, f"Antigravity IDE 로컬 설치 완료: {exe}"


def uninstall_local(
    install_dir: Path = DEFAULT_LOCAL_INSTALL_DIR,
    desktop_file: Path = DEFAULT_DESKTOP_FILE,
) -> tuple[bool, str]:
    removed = False
    if install_dir.exists():
        shutil.rmtree(install_dir, ignore_errors=True)
        removed = True
    if desktop_file.exists():
        desktop_file.unlink(missing_ok=True)
        removed = True
    return (True, "Antigravity IDE 로컬 설치를 제거했습니다.") if removed else (False, "제거할 로컬 설치가 없습니다.")


def launch_antigravity(status: Optional[AntigravityStatus] = None) -> bool:
    st = status or get_status()
    if st.executable_path and st.executable_path.exists():
        return launch_detached([str(st.executable_path)])
    return False
