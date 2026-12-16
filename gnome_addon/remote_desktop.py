#!/usr/bin/env python3
"""GNOME Remote Desktop (RDP / grdctl) and GDM3 boot auto-login / auto-lock backend."""

from __future__ import annotations

import getpass
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .runner import build_privileged_cmd, launch_detached, run_sync

GDM_CUSTOM_CONF = Path("/etc/gdm3/custom.conf")
LOCK_ON_LOGIN_AUTOSTART_NAME = "gnome-addon-lock-on-login.desktop"


@dataclass
class RemoteDesktopStatus:
    username: str
    grd_installed: bool
    grdctl_available: bool
    rdp_enabled: bool
    rdp_view_only: bool
    user_service_active: bool
    system_service_active: bool
    gdm_autologin_enabled: bool
    lock_on_login_enabled: bool
    local_ips: list[str]


def current_username() -> str:
    return getpass.getuser()


def _is_pkg_installed(pkg: str) -> bool:
    res = run_sync(["dpkg-query", "-W", "-f=${Status}", pkg])
    return res.ok and "ok installed" in res.stdout


def parse_grdctl_status(raw: str) -> tuple[bool, bool]:
    """Parse `grdctl status` output into (rdp_enabled, view_only)."""
    in_rdp = False
    rdp_enabled = False
    view_only = False
    for raw_line in raw.splitlines():
        line = raw_line.strip()
        if line.upper().startswith("RDP:"):
            in_rdp = True
            continue
        if line.upper().startswith("VNC:"):
            in_rdp = False
            continue
        if in_rdp:
            if re.match(r"^Status\s*:\s*enabled$", line, re.IGNORECASE):
                rdp_enabled = True
            elif re.match(r"^View-only\s*:\s*yes$", line, re.IGNORECASE):
                view_only = True
    return rdp_enabled, view_only


def parse_gdm_autologin(conf_text: str, username: Optional[str] = None) -> bool:
    """Detect whether GDM3 AutomaticLoginEnable=True and AutomaticLogin=<user> are active."""
    in_daemon = False
    enabled = False
    login_user = ""
    for raw_line in conf_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            in_daemon = line.lower() == "[daemon]"
            continue
        if in_daemon and "=" in line:
            k, v = [p.strip() for p in line.split("=", 1)]
            if k == "AutomaticLoginEnable":
                enabled = v.lower() in ("true", "yes", "1")
            elif k == "AutomaticLogin":
                login_user = v
    if not enabled or not login_user:
        return False
    return (login_user == username) if username else True


def is_gdm_autologin_enabled(
    username: Optional[str] = None,
    conf_path: Path = GDM_CUSTOM_CONF,
) -> bool:
    if not conf_path.is_file():
        return False
    try:
        return parse_gdm_autologin(conf_path.read_text(encoding="utf-8", errors="ignore"), username=username)
    except OSError:
        return False


def get_lock_on_login_path(home_dir: Optional[Path] = None) -> Path:
    home = home_dir or Path.home()
    return home / ".config" / "autostart" / LOCK_ON_LOGIN_AUTOSTART_NAME


def is_lock_on_login_enabled(home_dir: Optional[Path] = None) -> bool:
    return get_lock_on_login_path(home_dir).exists()


def set_lock_on_login(enabled: bool, home_dir: Optional[Path] = None) -> tuple[bool, str]:
    path = get_lock_on_login_path(home_dir)
    try:
        if enabled:
            path.parent.mkdir(parents=True, exist_ok=True)
            entry = (
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=GNOME Addon - Lock Screen on Login\n"
                "Comment=Lock GNOME screen right after auto-login to keep physical access protected\n"
                "Exec=sh -c 'sleep 2 && loginctl lock-session'\n"
                "X-GNOME-Autostart-enabled=true\n"
                "NoDisplay=true\n"
            )
            path.write_text(entry, encoding="utf-8")
            path.chmod(0o644)
            return True, f"로그인 직후 자동 화면 잠금을 활성화했습니다: {path}"
        if path.exists():
            path.unlink()
        return True, "로그인 직후 자동 화면 잠금을 해제했습니다."
    except OSError as exc:
        return False, f"자동 화면 잠금 설정 실패: {exc}"


def _get_local_ips() -> list[str]:
    res = run_sync(["hostname", "-I"], timeout=3)
    if not res.ok:
        return []
    return [tok for tok in res.stdout.split() if ":" not in tok]


def get_status(
    username: Optional[str] = None,
    gdm_conf: Path = GDM_CUSTOM_CONF,
    home_dir: Optional[Path] = None,
) -> RemoteDesktopStatus:
    user = username or current_username()
    grd_inst = _is_pkg_installed("gnome-remote-desktop")
    grdctl = shutil.which("grdctl") is not None
    rdp_enabled, view_only = False, False
    if grdctl:
        st_res = run_sync(["grdctl", "status"], timeout=5)
        if st_res.ok:
            rdp_enabled, view_only = parse_grdctl_status(st_res.stdout)

    user_svc = run_sync(["systemctl", "--user", "is-active", "gnome-remote-desktop.service"]).stdout.strip() == "active"
    sys_svc = run_sync(["systemctl", "is-active", "gnome-remote-desktop.service"]).stdout.strip() == "active"

    return RemoteDesktopStatus(
        username=user,
        grd_installed=grd_inst,
        grdctl_available=grdctl,
        rdp_enabled=rdp_enabled,
        rdp_view_only=view_only,
        user_service_active=user_svc,
        system_service_active=sys_svc,
        gdm_autologin_enabled=is_gdm_autologin_enabled(user, conf_path=gdm_conf),
        lock_on_login_enabled=is_lock_on_login_enabled(home_dir),
        local_ips=_get_local_ips(),
    )


def toggle_user_rdp(enable: bool, view_only: bool = False) -> tuple[bool, str]:
    if not shutil.which("grdctl"):
        return False, "grdctl을 찾을 수 없습니다. 먼저 gnome-remote-desktop을 설치해 주세요."
    if enable:
        r1 = run_sync(["grdctl", "rdp", "enable"], timeout=10)
        if not r1.ok:
            return False, f"GNOME RDP 활성화 실패: {(r1.stderr or r1.stdout).strip()}"
        if view_only:
            run_sync(["grdctl", "rdp", "enable-view-only"], timeout=5)
        else:
            run_sync(["grdctl", "rdp", "disable-view-only"], timeout=5)
        run_sync(["systemctl", "--user", "enable", "--now", "gnome-remote-desktop.service"], timeout=10)
        return True, "GNOME 내장 원격 데스크톱(RDP, 포트 3389)을 활성화했습니다."

    run_sync(["grdctl", "rdp", "disable"], timeout=10)
    run_sync(["systemctl", "--user", "stop", "gnome-remote-desktop.service"], timeout=10)
    return True, "GNOME 원격 데스크톱(RDP)을 비활성화했습니다."


def set_rdp_credentials(username: str, password: str) -> tuple[bool, str]:
    clean_u = username.strip()
    if not clean_u or not password:
        return False, "RDP 접속 아이디와 비밀번호를 모두 입력해 주세요."
    if not shutil.which("grdctl"):
        return False, "grdctl을 찾을 수 없습니다."
    res = run_sync(["grdctl", "rdp", "set-credentials", clean_u, password], timeout=10)
    if res.ok:
        return True, f"GNOME RDP 접속 계정({clean_u})을 설정했습니다."
    return False, f"RDP 계정 설정 실패: {(res.stderr or res.stdout).strip()}"


def open_gnome_sharing_settings() -> bool:
    if shutil.which("gnome-control-center"):
        return launch_detached(["gnome-control-center", "system", "remote-desktop"])
    return False


def build_install_grd_cmd() -> list[str]:
    return build_privileged_cmd("install-apt-pkg", "gnome-remote-desktop")


def build_gdm_autologin_cmd(enabled: bool, username: Optional[str] = None) -> list[str]:
    return build_privileged_cmd("set-gdm-autologin", "enable" if enabled else "disable", username or current_username())
