#!/usr/bin/env python3
"""Ubuntu GNOME Remote Desktop backend: GNOME RDP (grdctl), Chrome Remote Desktop (:20 & :0), and GDM3 auto-login/Xorg."""

from __future__ import annotations

import getpass
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .runner import build_privileged_cmd, detect_session_type, launch_detached, run_sync

GDM_CUSTOM_CONF = Path("/etc/gdm3/custom.conf")
LOCK_ON_LOGIN_AUTOSTART_NAME = "gnome-addon-lock-on-login.desktop"
CRD_SHARED_LIB = Path("/opt/google/chrome-remote-desktop/shared_lib.py")
CRD_SESSION_FILE = Path.home() / ".chrome-remote-desktop-session"
CRD_CONFIG_DIR = Path.home() / ".config" / "chrome-remote-desktop"
DISPLAY0_PATCH_MARKER = "Attaching Chrome Remote Desktop directly to existing display :0."

CRD_ACCESS_URL = "https://remotedesktop.google.com/access"
CRD_HEADLESS_URL = "https://remotedesktop.google.com/headless"


@dataclass
class RemoteDesktopStatus:
    username: str
    session_type: str
    grd_installed: bool
    grdctl_available: bool
    rdp_enabled: bool
    rdp_view_only: bool
    user_service_active: bool
    system_service_active: bool
    gdm_autologin_enabled: bool
    gdm_wayland_disabled: bool
    lock_on_login_enabled: bool
    local_ips: list[str]
    crd_installed: bool = False
    crd_version: Optional[str] = None
    crd_held: bool = False
    crd_service_active: bool = False
    crd_service_enabled: bool = False
    crd_host_registered: bool = False
    crd_display0_patched: bool = False
    crd_active_display: Optional[str] = None
    xorg_session_available: bool = False


def has_gnome_xorg_session(xsessions_dir: Path = Path("/usr/share/xsessions")) -> bool:
    """Return True if a GNOME/Ubuntu Xorg desktop session file exists (absent on Ubuntu 26.04+ Wayland-only)."""
    if not xsessions_dir.is_dir():
        return False
    return any(
        (xsessions_dir / name).is_file()
        for name in ("ubuntu.desktop", "ubuntu-xorg.desktop", "gnome-xorg.desktop")
    )


def current_username() -> str:
    return getpass.getuser()


def _detect_pkg(pkg: str) -> tuple[bool, Optional[str], bool]:
    res = run_sync(["dpkg-query", "-W", "-f=${Status}\t${Version}\n", pkg])
    if not res.ok or "\t" not in res.stdout:
        return False, None, False
    st, ver = res.stdout.strip().split("\t", 1)
    installed = "ok installed" in st
    held = st.startswith("hold ")
    return installed, (ver.strip() if installed else None), held


def parse_grdctl_status(raw: str) -> tuple[bool, bool]:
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


def parse_gdm_wayland_disabled(conf_text: str) -> bool:
    """Return True if GDM3 explicitly sets WaylandEnable=false under [daemon]."""
    in_daemon = False
    for raw_line in conf_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            in_daemon = line.lower() == "[daemon]"
            continue
        if in_daemon and "=" in line:
            k, v = [p.strip() for p in line.split("=", 1)]
            if k == "WaylandEnable":
                return v.lower() in ("false", "no", "0")
    return False


def is_gdm_autologin_enabled(username: Optional[str] = None, conf_path: Path = GDM_CUSTOM_CONF) -> bool:
    if not conf_path.is_file():
        return False
    try:
        return parse_gdm_autologin(conf_path.read_text(encoding="utf-8", errors="ignore"), username=username)
    except OSError:
        return False


def is_gdm_wayland_disabled(conf_path: Path = GDM_CUSTOM_CONF) -> bool:
    if not conf_path.is_file():
        return False
    try:
        return parse_gdm_wayland_disabled(conf_path.read_text(encoding="utf-8", errors="ignore"))
    except OSError:
        return False


def is_crd_display0_patched(shared_lib_path: Path = CRD_SHARED_LIB) -> bool:
    if not shared_lib_path.is_file():
        return False
    try:
        return DISPLAY0_PATCH_MARKER in shared_lib_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False


def _detect_crd_active_display() -> Optional[str]:
    res = run_sync(["pgrep", "-f", "chrome-remote-desktop-host"])
    if not res.ok:
        return None
    for pid_str in res.stdout.splitlines():
        pid_str = pid_str.strip()
        if not pid_str.isdigit():
            continue
        env_path = Path(f"/proc/{pid_str}/environ")
        if not env_path.is_file():
            continue
        try:
            for item in env_path.read_bytes().decode("utf-8", errors="ignore").split("\0"):
                if item.startswith("DISPLAY="):
                    return item.split("=", 1)[1]
        except OSError:
            continue
    return None


def ensure_crd_session_script(session_file: Path = CRD_SESSION_FILE) -> tuple[bool, str]:
    """Write ~/.chrome-remote-desktop-session for isolated GNOME virtual :20 fallback."""
    content = (
        "unset DBUS_SESSION_BUS_ADDRESS\n"
        "unset XDG_SESSION_ID\n"
        "export XDG_CURRENT_DESKTOP=ubuntu:GNOME\n"
        "export GNOME_SHELL_SESSION_MODE=ubuntu\n"
        "exec dbus-run-session -- /usr/bin/gnome-session --session=ubuntu\n"
    )
    try:
        session_file.write_text(content, encoding="utf-8")
        session_file.chmod(0o755)
        return True, f"GNOME 가상 세션(:20) 스크립트 저장 완료: {session_file}"
    except OSError as exc:
        return False, f"세션 스크립트 저장 실패: {exc}"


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
    crd_shared_lib: Path = CRD_SHARED_LIB,
    crd_config_dir: Path = CRD_CONFIG_DIR,
) -> RemoteDesktopStatus:
    user = username or current_username()
    grd_inst, _grd_v, _grd_h = _detect_pkg("gnome-remote-desktop")
    crd_inst, crd_ver, crd_held = _detect_pkg("chrome-remote-desktop")
    grdctl = shutil.which("grdctl") is not None
    rdp_enabled, view_only = False, False
    if grdctl:
        st_res = run_sync(["grdctl", "status"], timeout=5)
        if st_res.ok:
            rdp_enabled, view_only = parse_grdctl_status(st_res.stdout)

    user_svc = run_sync(["systemctl", "--user", "is-active", "gnome-remote-desktop.service"]).stdout.strip() == "active"
    sys_svc = run_sync(["systemctl", "is-active", "gnome-remote-desktop.service"]).stdout.strip() == "active"
    crd_svc = f"chrome-remote-desktop@{user}.service"
    crd_active = run_sync(["systemctl", "is-active", crd_svc]).stdout.strip() == "active"
    crd_enabled = run_sync(["systemctl", "is-enabled", crd_svc]).stdout.strip() == "enabled"
    crd_registered = crd_config_dir.is_dir() and any(crd_config_dir.glob("host#*.json"))

    return RemoteDesktopStatus(
        username=user,
        session_type=detect_session_type(),
        grd_installed=grd_inst,
        grdctl_available=grdctl,
        rdp_enabled=rdp_enabled,
        rdp_view_only=view_only,
        user_service_active=user_svc,
        system_service_active=sys_svc,
        gdm_autologin_enabled=is_gdm_autologin_enabled(user, conf_path=gdm_conf),
        gdm_wayland_disabled=is_gdm_wayland_disabled(conf_path=gdm_conf),
        lock_on_login_enabled=is_lock_on_login_enabled(home_dir),
        local_ips=_get_local_ips(),
        crd_installed=crd_inst,
        crd_version=crd_ver,
        crd_held=crd_held,
        crd_service_active=crd_active,
        crd_service_enabled=crd_enabled,
        crd_host_registered=crd_registered,
        crd_display0_patched=is_crd_display0_patched(crd_shared_lib),
        crd_active_display=_detect_crd_active_display(),
        xorg_session_available=has_gnome_xorg_session(),
    )


def toggle_user_rdp(enable: bool, view_only: bool = False) -> tuple[bool, str]:
    if not shutil.which("grdctl"):
        return False, "grdctl을 찾을 수 없습니다. 먼저 gnome-remote-desktop을 설치해 주세요."
    if enable:
        r1 = run_sync(["grdctl", "rdp", "enable"], timeout=10)
        if not r1.ok:
            return False, f"GNOME RDP 활성화 실패: {(r1.stderr or r1.stdout).strip()}"
        run_sync(["grdctl", "rdp", "enable-view-only" if view_only else "disable-view-only"], timeout=5)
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
    return (True, f"GNOME RDP 접속 계정({clean_u})을 설정했습니다.") if res.ok else (False, (res.stderr or res.stdout).strip())


def open_gnome_sharing_settings() -> bool:
    return launch_detached(["gnome-control-center", "system", "remote-desktop"]) if shutil.which("gnome-control-center") else False


def open_url(url: str) -> bool:
    opener = shutil.which("google-chrome-stable") or shutil.which("xdg-open")
    return launch_detached([opener, url]) if opener else False


def build_install_grd_cmd() -> list[str]:
    return build_privileged_cmd("install-apt-pkg", "gnome-remote-desktop")


def build_gdm_autologin_cmd(enabled: bool, username: Optional[str] = None) -> list[str]:
    return build_privileged_cmd("set-gdm-autologin", "enable" if enabled else "disable", username or current_username())


def build_gdm_wayland_cmd(enable_wayland: bool) -> list[str]:
    return build_privileged_cmd("set-gdm-wayland", "enable" if enable_wayland else "disable")


def build_install_crd_cmd(username: Optional[str] = None) -> list[str]:
    return build_privileged_cmd("install-crd", username or current_username())


def build_remove_crd_cmd(username: Optional[str] = None) -> list[str]:
    return build_privileged_cmd("remove-crd", username or current_username())


def build_patch_crd_display0_cmd(username: Optional[str] = None) -> list[str]:
    return build_privileged_cmd("patch-crd-display0", username or current_username())


def build_restore_crd_virtual_cmd(username: Optional[str] = None) -> list[str]:
    return build_privileged_cmd("restore-crd-virtual", username or current_username())


def build_crd_service_cmd(action: str, username: Optional[str] = None) -> list[str]:
    if action not in ("start", "restart", "stop", "enable", "disable", "enable-now"):
        raise ValueError(f"지원하지 않는 서비스 동작입니다: {action}")
    return build_privileged_cmd("crd-service", action, username or current_username())
