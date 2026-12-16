#!/usr/bin/env python3
"""Task manager shortcut (Ctrl+Shift+Esc) and monitoring tools for Ubuntu GNOME."""

from __future__ import annotations

import shutil
from dataclasses import dataclass

from . import keybindings
from .runner import build_privileged_cmd, launch_detached, run_sync

TASKMGR_BINDING_ID = "gnome-addon-taskmgr"
TASKMGR_ACCEL = "<Control><Shift>Escape"
MISSION_CENTER_FLATPAK_ID = "io.missioncenter.MissionCenter"


@dataclass
class TaskMgrStatus:
    shortcut_enabled: bool
    shortcut_command: str
    shortcut_accel: str
    gnome_monitor_installed: bool
    htop_installed: bool
    btop_installed: bool
    flatpak_installed: bool
    mission_center_installed: bool
    resources_installed: bool = False


def _is_flatpak_installed(app_id: str) -> bool:
    if not shutil.which("flatpak"):
        return False
    return run_sync(["flatpak", "info", app_id]).ok


def _terminal_prefix() -> str:
    for term, flag in (
        ("ptyxis", "--"),
        ("gnome-terminal", "--"),
        ("kgx", "--"),
        ("x-terminal-emulator", "-e"),
        ("xterm", "-e"),
    ):
        if shutil.which(term):
            return f"{term} {flag}"
    return "ptyxis --"


def default_system_monitor_key() -> str:
    """Pick the installed native GUI system monitor (Ubuntu 26.04 uses `resources`, 24.04 uses `gnome-system-monitor`)."""
    if shutil.which("resources") and not shutil.which("gnome-system-monitor"):
        return "resources"
    if shutil.which("gnome-system-monitor"):
        return "gnome_system_monitor"
    if shutil.which("resources"):
        return "resources"
    if _is_flatpak_installed(MISSION_CENTER_FLATPAK_ID):
        return "mission_center"
    if shutil.which("btop"):
        return "btop"
    if shutil.which("htop"):
        return "htop"
    return "resources"


def target_command_for(target_key: str) -> str:
    if target_key == "resources":
        return "resources"
    if target_key == "mission_center":
        return f"flatpak run {MISSION_CENTER_FLATPAK_ID}"
    if target_key == "btop":
        return f"{_terminal_prefix()} btop"
    if target_key == "htop":
        return f"{_terminal_prefix()} htop"
    return "gnome-system-monitor"


def target_key_from_command(command: str) -> str:
    cmd = (command or "").strip()
    if cmd == "resources" or cmd.endswith("/resources"):
        return "resources"
    if MISSION_CENTER_FLATPAK_ID in cmd or "missioncenter" in cmd.lower():
        return "mission_center"
    if "btop" in cmd:
        return "btop"
    if "htop" in cmd:
        return "htop"
    return "gnome_system_monitor"


def get_status() -> TaskMgrStatus:
    binding = keybindings.get_custom_binding(TASKMGR_BINDING_ID)
    registered = keybindings.path_for_id(TASKMGR_BINDING_ID) in keybindings.get_custom_paths()
    default_cmd = target_command_for(default_system_monitor_key())
    return TaskMgrStatus(
        shortcut_enabled=bool(registered and binding and binding.binding),
        shortcut_command=binding.command if binding else default_cmd,
        shortcut_accel=binding.binding if binding else TASKMGR_ACCEL,
        gnome_monitor_installed=shutil.which("gnome-system-monitor") is not None,
        htop_installed=shutil.which("htop") is not None,
        btop_installed=shutil.which("btop") is not None,
        flatpak_installed=shutil.which("flatpak") is not None,
        mission_center_installed=_is_flatpak_installed(MISSION_CENTER_FLATPAK_ID),
        resources_installed=shutil.which("resources") is not None,
    )


def enable_taskmgr_shortcut(target_key: str = "gnome_system_monitor") -> tuple[bool, str]:
    resolved = target_key
    if resolved == "gnome_system_monitor" and not shutil.which("gnome-system-monitor") and shutil.which("resources"):
        resolved = "resources"
    return keybindings.upsert_custom_binding(
        binding_id=TASKMGR_BINDING_ID,
        name="작업관리자 (GNOME Addon)",
        command=target_command_for(resolved),
        binding=TASKMGR_ACCEL,
    )


def disable_taskmgr_shortcut() -> tuple[bool, str]:
    return keybindings.remove_custom_binding(TASKMGR_BINDING_ID)


def launch_target(target_key: str) -> tuple[bool, str]:
    if target_key == "resources":
        if not shutil.which("resources"):
            return False, "리소스(resources) 앱이 설치되어 있지 않습니다."
        ok = launch_detached(["resources"])
        return (True, "리소스(시스템 감시)를 실행했습니다.") if ok else (False, "resources 실행 실패")
    if target_key == "mission_center":
        if not _is_flatpak_installed(MISSION_CENTER_FLATPAK_ID):
            return False, "Mission Center(Flatpak)가 설치되어 있지 않습니다."
        ok = launch_detached(["flatpak", "run", MISSION_CENTER_FLATPAK_ID])
        return (True, "Mission Center를 실행했습니다.") if ok else (False, "Mission Center 실행 실패")
    if target_key in ("btop", "htop"):
        if not shutil.which(target_key):
            return False, f"{target_key}가 설치되어 있지 않습니다."
        parts = _terminal_prefix().split() + [target_key]
        ok = launch_detached(parts)
        return (True, f"{target_key}를 터미널에서 실행했습니다.") if ok else (False, f"{target_key} 실행 실패")
    if shutil.which("gnome-system-monitor"):
        ok = launch_detached(["gnome-system-monitor"])
        return (True, "시스템 감시(작업관리자)를 실행했습니다.") if ok else (False, "gnome-system-monitor 실행 실패")
    if shutil.which("resources"):
        ok = launch_detached(["resources"])
        return (True, "gnome-system-monitor 대신 리소스(resources)를 실행했습니다.") if ok else (False, "resources 실행 실패")
    return False, "설치된 시스템 감시 앱(resources / gnome-system-monitor)을 찾을 수 없습니다."


def build_install_cli_tools_cmd() -> list[str]:
    return build_privileged_cmd("install-taskmgr-tools")


def build_install_mission_center_cmd() -> list[str]:
    return build_privileged_cmd("install-mission-center")


def build_remove_mission_center_cmd() -> list[str]:
    return build_privileged_cmd("remove-mission-center")
