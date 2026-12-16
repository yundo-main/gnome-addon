#!/usr/bin/env python3
"""Google Drive automatic mount via rclone + systemd --user + Nautilus sidebar bookmark."""

from __future__ import annotations

import re
import shlex
import shutil
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .runner import build_privileged_cmd, launch_detached, run_sync

DEFAULT_MOUNT_DIR = Path.home() / "GoogleDrive"
SERVICE_NAME = "rclone-gdrive.service"
USER_SYSTEMD_DIR = Path.home() / ".config" / "systemd" / "user"
GTK_BOOKMARKS_FILE = Path.home() / ".config" / "gtk-3.0" / "bookmarks"


@dataclass
class GDriveStatus:
    rclone_installed: bool
    fuse_installed: bool
    remotes: list[str]
    configured_remote: Optional[str]
    mount_dir: Path
    mounted: bool
    service_active: bool
    service_enabled: bool
    bookmark_exists: bool


def _is_pkg_installed(pkg: str) -> bool:
    res = run_sync(["dpkg-query", "-W", "-f=${Status}", pkg])
    return res.ok and "ok installed" in res.stdout


def list_rclone_remotes() -> list[str]:
    if not shutil.which("rclone"):
        return []
    res = run_sync(["rclone", "listremotes"], timeout=5)
    if not res.ok:
        return []
    return [line.strip().rstrip(":") for line in res.stdout.splitlines() if line.strip()]


def parse_service_unit(unit_text: str) -> tuple[Optional[str], Optional[Path]]:
    for line in unit_text.splitlines():
        if line.strip().startswith("ExecStart="):
            raw = line.strip().split("=", 1)[1]
            try:
                tokens = shlex.split(raw)
            except ValueError:
                tokens = raw.split()
            if "mount" in tokens:
                idx = tokens.index("mount")
                if idx + 2 < len(tokens):
                    return tokens[idx + 1].rstrip(":"), Path(tokens[idx + 2])
    return None, None


def render_systemd_unit(
    remote_name: str,
    mount_dir: Path,
    vfs_cache_mode: str = "full",
    rclone_bin: Optional[str] = None,
    fusermount_bin: Optional[str] = None,
) -> str:
    clean_remote = remote_name.strip().rstrip(":")
    if not re.match(r"^[A-Za-z0-9._-]+$", clean_remote):
        raise ValueError(f"유효하지 않은 rclone 리모트 이름입니다: {remote_name}")
    rclone_exe = rclone_bin or shutil.which("rclone") or "/usr/bin/rclone"
    fuse_exe = fusermount_bin or shutil.which("fusermount3") or shutil.which("fusermount") or "/usr/bin/fusermount3"
    m_dir = str(mount_dir.expanduser())
    return (
        "[Unit]\n"
        f"Description=Google Drive Mount ({clean_remote}: -> {m_dir})\n"
        "After=network-online.target\n"
        "Wants=network-online.target\n\n"
        "[Service]\n"
        "Type=notify\n"
        f"ExecStartPre=/bin/mkdir -p {shlex.quote(m_dir)}\n"
        f"ExecStart={shlex.quote(rclone_exe)} mount {clean_remote}: {shlex.quote(m_dir)} "
        f"--vfs-cache-mode {vfs_cache_mode} --vfs-cache-max-age 24h --dir-cache-time 5m "
        "--poll-interval 15s --vfs-read-chunk-size 32M --vfs-read-chunk-size-limit 256M --log-level INFO\n"
        f"ExecStop={shlex.quote(fuse_exe)} -uz {shlex.quote(m_dir)}\n"
        "Restart=on-failure\n"
        "RestartSec=10\n\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )


def has_nautilus_bookmark(mount_dir: Path, bookmarks_file: Path = GTK_BOOKMARKS_FILE) -> bool:
    if not bookmarks_file.is_file():
        return False
    uri = "file://" + urllib.parse.quote(str(mount_dir.expanduser()))
    return any(line.strip().startswith(uri) for line in bookmarks_file.read_text(encoding="utf-8", errors="ignore").splitlines())


def ensure_nautilus_bookmark(
    mount_dir: Path,
    label: str = "Google Drive",
    bookmarks_file: Path = GTK_BOOKMARKS_FILE,
) -> tuple[bool, str]:
    bookmarks_file.parent.mkdir(parents=True, exist_ok=True)
    uri = "file://" + urllib.parse.quote(str(mount_dir.expanduser()))
    lines = bookmarks_file.read_text(encoding="utf-8", errors="ignore").splitlines() if bookmarks_file.is_file() else []
    if any(line.strip().startswith(uri) for line in lines):
        return True, "이미 파일 탐색기 북마크가 등록되어 있습니다."
    lines.append(f"{uri} {label}")
    bookmarks_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return True, f"파일 탐색기(Nautilus) 사이드바 북마크 추가 완료: {label}"


def _is_mounted(mount_dir: Path) -> bool:
    res = run_sync(["mountpoint", "-q", str(mount_dir.expanduser())])
    return res.ok


def get_status(
    unit_dir: Path = USER_SYSTEMD_DIR,
    bookmarks_file: Path = GTK_BOOKMARKS_FILE,
) -> GDriveStatus:
    unit_file = unit_dir / SERVICE_NAME
    cfg_remote: Optional[str] = None
    mount_dir = DEFAULT_MOUNT_DIR
    if unit_file.is_file():
        r, m = parse_service_unit(unit_file.read_text(encoding="utf-8", errors="ignore"))
        if r:
            cfg_remote = r
        if m:
            mount_dir = m

    active = run_sync(["systemctl", "--user", "is-active", SERVICE_NAME]).stdout.strip() == "active"
    enabled = run_sync(["systemctl", "--user", "is-enabled", SERVICE_NAME]).stdout.strip() == "enabled"

    return GDriveStatus(
        rclone_installed=shutil.which("rclone") is not None,
        fuse_installed=shutil.which("fusermount3") is not None or _is_pkg_installed("fuse3"),
        remotes=list_rclone_remotes(),
        configured_remote=cfg_remote,
        mount_dir=mount_dir,
        mounted=_is_mounted(mount_dir),
        service_active=active,
        service_enabled=enabled,
        bookmark_exists=has_nautilus_bookmark(mount_dir, bookmarks_file=bookmarks_file),
    )


def mount_gdrive(
    remote_name: str,
    mount_dir: Path = DEFAULT_MOUNT_DIR,
    enable_autostart: bool = True,
    unit_dir: Path = USER_SYSTEMD_DIR,
    bookmarks_file: Path = GTK_BOOKMARKS_FILE,
) -> tuple[bool, str]:
    unit_dir.mkdir(parents=True, exist_ok=True)
    mount_dir.expanduser().mkdir(parents=True, exist_ok=True)
    unit_text = render_systemd_unit(remote_name=remote_name, mount_dir=mount_dir)
    (unit_dir / SERVICE_NAME).write_text(unit_text, encoding="utf-8")

    run_sync(["systemctl", "--user", "daemon-reload"])
    if enable_autostart:
        run_sync(["systemctl", "--user", "enable", SERVICE_NAME])
    res = run_sync(["systemctl", "--user", "restart", SERVICE_NAME], timeout=20)
    if not res.ok:
        return False, f"Google Drive 마운트 서비스 시작 실패: {res.stderr.strip()}"
    ensure_nautilus_bookmark(mount_dir, bookmarks_file=bookmarks_file)
    return True, f"Google Drive({remote_name}:)를 {mount_dir}에 마운트했습니다."


def unmount_gdrive(disable_autostart: bool = False) -> tuple[bool, str]:
    run_sync(["systemctl", "--user", "stop", SERVICE_NAME], timeout=15)
    if disable_autostart:
        run_sync(["systemctl", "--user", "disable", SERVICE_NAME])
    return True, "Google Drive 마운트를 해제했습니다."


def launch_oauth_wizard(remote_name: str = "gdrive") -> bool:
    clean = re.sub(r"[^A-Za-z0-9._-]", "", remote_name.strip()) or "gdrive"
    script = (
        f"rclone config create {shlex.quote(clean)} drive; "
        "echo ''; echo '인증이 완료되면 Enter를 눌러 창을 닫으세요.'; read -r _"
    )
    for term, flag in (("ptyxis", "--"), ("gnome-terminal", "--"), ("kgx", "--"), ("x-terminal-emulator", "-e"), ("xterm", "-e")):
        if shutil.which(term):
            return launch_detached([term, flag, "bash", "-lc", script])
    return False


def open_mount_folder(mount_dir: Path = DEFAULT_MOUNT_DIR) -> bool:
    opener = shutil.which("nautilus") or shutil.which("xdg-open")
    if not opener:
        return False
    return launch_detached([opener, str(mount_dir.expanduser())])


def build_install_rclone_cmd() -> list[str]:
    return build_privileged_cmd("install-gdrive-tools")
