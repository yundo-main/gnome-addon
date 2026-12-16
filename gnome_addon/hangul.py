#!/usr/bin/env python3
"""Ubuntu GNOME Korean/English input method, XKB options, fcitx5 optimization, and key repeat."""

from __future__ import annotations

import os
import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from .runner import CommandResult, build_privileged_cmd, detect_session_type, launch_detached, run_sync

GNOME_INPUT_SOURCES_SCHEMA = "org.gnome.desktop.input-sources"
GNOME_KB_SCHEMA = "org.gnome.desktop.peripherals.keyboard"
IBUS_HANGUL_SCHEMA = "org.freedesktop.ibus.engine.hangul"

OPT_RALT_HANGUL = "korean:ralt_hangul"
OPT_RCTRL_HANJA = "korean:rctrl_hanja"


@dataclass
class HangulStatus:
    session_type: str
    active_im_config: str
    running_im: str
    fcitx5_installed: bool
    fcitx5_hangul_installed: bool
    ibus_hangul_installed: bool
    gnome_ibus_hangul_source: bool
    ralt_hangul_enabled: bool
    rctrl_hanja_enabled: bool
    fcitx5_optimized: bool
    key_repeat_enabled: bool
    key_repeat_delay: int
    key_repeat_interval: int


def _is_pkg_installed(pkg_name: str) -> bool:
    res = run_sync(["dpkg-query", "-W", "-f=${Status}", pkg_name])
    return res.ok and "ok installed" in res.stdout


def _parse_strv(raw: str) -> list[str]:
    cleaned = raw.strip()
    if cleaned in ("@as []", "[]", ""):
        return []
    return re.findall(r"'([^']*)'", cleaned)


def get_xkb_options() -> list[str]:
    res = run_sync(["gsettings", "get", GNOME_INPUT_SOURCES_SCHEMA, "xkb-options"])
    if not res.ok:
        return []
    return _parse_strv(res.stdout)


def set_xkb_options(options: Iterable[str]) -> tuple[bool, str]:
    deduped: list[str] = []
    for opt in options:
        clean = opt.strip()
        if clean and clean not in deduped:
            deduped.append(clean)
    formatted = "[" + ", ".join(f"'{o}'" for o in deduped) + "]"
    res = run_sync(["gsettings", "set", GNOME_INPUT_SOURCES_SCHEMA, "xkb-options", formatted])
    if not res.ok:
        return False, f"GNOME XKB 옵션 저장 실패: {res.stderr.strip()}"
    # On X11 sessions, also apply immediately via setxkbmap if available
    if detect_session_type() == "x11" and shutil.which("setxkbmap") and os.environ.get("DISPLAY"):
        cmd = ["setxkbmap", "-option", ""]
        for flag in deduped:
            cmd.extend(["-option", flag])
        run_sync(cmd)
    return True, "GNOME XKB 한영/한자 키 매핑을 적용했습니다."


def update_korean_xkb_keys(ralt_hangul: bool, rctrl_hanja: bool) -> tuple[bool, str]:
    current = [o for o in get_xkb_options() if o not in (OPT_RALT_HANGUL, OPT_RCTRL_HANJA)]
    if ralt_hangul:
        current.append(OPT_RALT_HANGUL)
    if rctrl_hanja:
        current.append(OPT_RCTRL_HANJA)
    return set_xkb_options(current)


def is_gnome_ibus_hangul_enabled() -> bool:
    res = run_sync(["gsettings", "get", GNOME_INPUT_SOURCES_SCHEMA, "sources"])
    return res.ok and "('ibus', 'hangul')" in res.stdout


def enable_gnome_ibus_hangul() -> tuple[bool, str]:
    if not _is_pkg_installed("ibus-hangul"):
        return False, "ibus-hangul 패키지가 설치되어 있지 않습니다. 먼저 설치해 주세요."
    run_sync(["gsettings", "set", IBUS_HANGUL_SCHEMA, "switch-keys", "Hangul"])
    run_sync(["gsettings", "set", IBUS_HANGUL_SCHEMA, "initial-input-mode", "latin"])
    res = run_sync(
        ["gsettings", "set", GNOME_INPUT_SOURCES_SCHEMA, "sources", "[('ibus', 'hangul')]"]
    )
    if not res.ok:
        return False, f"GNOME IBus Hangul 입력 소스 설정 실패: {res.stderr.strip()}"
    opts = get_xkb_options()
    if OPT_RALT_HANGUL not in opts:
        opts.append(OPT_RALT_HANGUL)
        set_xkb_options(opts)
    return True, "GNOME 기본 입력 소스(IBus Hangul) + 오른쪽 Alt 한영키를 활성화했습니다."


def get_key_repeat_settings() -> tuple[bool, int, int]:
    rep_res = run_sync(["gsettings", "get", GNOME_KB_SCHEMA, "repeat"])
    del_res = run_sync(["gsettings", "get", GNOME_KB_SCHEMA, "delay"])
    int_res = run_sync(["gsettings", "get", GNOME_KB_SCHEMA, "repeat-interval"])
    repeat = rep_res.stdout.strip().lower() == "true" if rep_res.ok else True
    try:
        delay = int(del_res.stdout.strip().split()[-1])
    except (ValueError, IndexError):
        delay = 500
    try:
        interval = int(int_res.stdout.strip().split()[-1])
    except (ValueError, IndexError):
        interval = 30
    return repeat, delay, interval


def set_key_repeat_settings(enabled: bool, delay_ms: int, interval_ms: int) -> tuple[bool, str]:
    delay = max(100, min(2000, int(delay_ms)))
    interval = max(10, min(500, int(interval_ms)))
    r1 = run_sync(["gsettings", "set", GNOME_KB_SCHEMA, "repeat", "true" if enabled else "false"])
    r2 = run_sync(["gsettings", "set", GNOME_KB_SCHEMA, "delay", str(delay)])
    r3 = run_sync(["gsettings", "set", GNOME_KB_SCHEMA, "repeat-interval", str(interval)])
    if r1.ok and r2.ok and r3.ok:
        return True, f"키 길게 누르기 반복 설정 적용 완료 (활성: {enabled}, 지연: {delay}ms, 간격: {interval}ms)"
    return False, f"GNOME 키 반복 설정 저장 실패: {(r1.stderr or r2.stderr or r3.stderr).strip()}"


def detect_im_config() -> str:
    if not shutil.which("im-config"):
        return "미설치"
    res = run_sync(["im-config", "-m"])
    if not res.ok:
        return "알 수 없음"
    lines = [line.strip() for line in res.stdout.splitlines() if line.strip()]
    if len(lines) >= 2 and lines[1] and lines[1] != "missing":
        return lines[1]
    return lines[0] if lines else "default"


def detect_running_im() -> str:
    for proc_name, label in (
        ("fcitx5", "fcitx5"),
        ("ibus-daemon", "IBus"),
        ("kime", "kime"),
    ):
        res = run_sync(["pgrep", "-x", proc_name])
        if res.ok and res.stdout.strip():
            return label
    return "실행 중이 아님"


def _backup_file(path: Path) -> Optional[Path]:
    if not path.exists():
        return None
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = path.with_name(f"{path.name}.{stamp}.bak")
    shutil.copy2(path, backup)
    return backup


def update_ini_sections(
    text: str,
    updates: dict[str, dict[str, Optional[str]]],
) -> str:
    lines = text.splitlines()
    result: list[str] = []
    current_section = ""
    handled: dict[str, set[str]] = {sec: set() for sec in updates}

    def flush_missing(section: str) -> None:
        if section not in updates:
            return
        for key, value in updates[section].items():
            if value is not None and key not in handled[section]:
                result.append(f"{key}={value}")
                handled[section].add(key)

    for line in lines:
        stripped = line.strip()
        sec_match = re.match(r"^\[(.+)\]$", stripped)
        if sec_match:
            flush_missing(current_section)
            current_section = sec_match.group(1)
            result.append(line)
            continue

        if current_section in updates and stripped and not stripped.startswith("#") and "=" in line:
            key = line.split("=", 1)[0].strip()
            if key in updates[current_section]:
                new_val = updates[current_section][key]
                handled[current_section].add(key)
                if new_val is not None:
                    result.append(f"{key}={new_val}")
                continue

        result.append(line)

    flush_missing(current_section)

    for section, kv in updates.items():
        if section == "":
            continue
        remaining = {k: v for k, v in kv.items() if v is not None and k not in handled[section]}
        if remaining:
            if result and result[-1].strip() != "":
                result.append("")
            result.append(f"[{section}]")
            for k, v in remaining.items():
                result.append(f"{k}={v}")

    return "\n".join(result) + "\n"


def _fcitx5_is_optimized(config_dir: Path) -> bool:
    cfg = config_dir / "config"
    if not cfg.exists():
        return False
    content = cfg.read_text(encoding="utf-8", errors="ignore")
    return (
        "ShowInputMethodInformation=False" in content
        and "PreloadInputMethod=True" in content
        and "0=Hangul" in content
    )


def ensure_fcitx5_profile(home_dir: Optional[Path] = None) -> Optional[str]:
    home = home_dir or Path.home()
    cfg_dir = home / ".config" / "fcitx5"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    profile_cfg = cfg_dir / "profile"
    if profile_cfg.exists() and "Name=hangul" in profile_cfg.read_text(encoding="utf-8", errors="ignore"):
        return None
    if profile_cfg.exists():
        _backup_file(profile_cfg)
    profile_text = (
        "[Groups/0]\n"
        "Name=Default\n"
        "Default Layout=us\n"
        "DefaultIM=hangul\n\n"
        "[Groups/0/Items/0]\n"
        "Name=keyboard-us\n"
        "Layout=\n\n"
        "[Groups/0/Items/1]\n"
        "Name=hangul\n"
        "Layout=\n\n"
        "[GroupOrder]\n"
        "0=Default\n"
    )
    profile_cfg.write_text(profile_text, encoding="utf-8")
    return f"fcitx5 한글 프로필 구성 완료: {profile_cfg}"


def optimize_fcitx5_config(
    home_dir: Optional[Path] = None,
    single_hangul_trigger: bool = True,
    disable_switch_popup: bool = True,
    share_state: str = "Program",
) -> tuple[bool, list[str]]:
    home = home_dir or Path.home()
    cfg_dir = home / ".config" / "fcitx5"
    conf_dir = cfg_dir / "conf"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    conf_dir.mkdir(parents=True, exist_ok=True)

    logs: list[str] = []
    main_cfg = cfg_dir / "config"
    old_main = main_cfg.read_text(encoding="utf-8", errors="ignore") if main_cfg.exists() else ""
    if main_cfg.exists():
        bak = _backup_file(main_cfg)
        if bak:
            logs.append(f"기존 설정 백업: {bak}")

    trigger_updates: dict[str, Optional[str]] = {"0": "Hangul"}
    if single_hangul_trigger:
        trigger_updates["1"] = None
        trigger_updates["2"] = None
    else:
        trigger_updates["1"] = "Control+space"

    behavior_updates: dict[str, Optional[str]] = {
        "ActiveByDefault": "False",
        "ShareInputState": share_state,
        "PreloadInputMethod": "True",
        "ShowInputMethodInformation": "False" if disable_switch_popup else "True",
        "showInputMethodInformationWhenFocusIn": "False",
        "CompactInputMethodInformation": "True",
        "ShowFirstInputMethodInformation": "False" if disable_switch_popup else "True",
    }

    new_main = update_ini_sections(
        old_main,
        {"Hotkey/TriggerKeys": trigger_updates, "Behavior": behavior_updates},
    )
    main_cfg.write_text(new_main, encoding="utf-8")
    logs.append(f"fcitx5 메인 설정 최적화 완료: {main_cfg}")

    hangul_cfg = conf_dir / "hangul.conf"
    old_hangul = hangul_cfg.read_text(encoding="utf-8", errors="ignore") if hangul_cfg.exists() else ""
    if hangul_cfg.exists():
        _backup_file(hangul_cfg)
    hangul_updates: dict[str, Optional[str]] = {
        "AutoReorder": "True",
        "WordCommit": "False",
        "NonUSKeyboard": "False",
    }
    if "Keyboard=" not in old_hangul:
        hangul_updates["Keyboard"] = "Dubeolsik"
    hangul_cfg.write_text(update_ini_sections(old_hangul, {"": hangul_updates}), encoding="utf-8")
    logs.append(f"fcitx5-hangul 설정 최적화 완료: {hangul_cfg}")

    profile_msg = ensure_fcitx5_profile(home_dir=home)
    if profile_msg:
        logs.append(profile_msg)
    return True, logs


def get_status(home_dir: Optional[Path] = None) -> HangulStatus:
    home = home_dir or Path.home()
    xkb_opts = get_xkb_options()
    repeat, delay, interval = get_key_repeat_settings()
    return HangulStatus(
        session_type=detect_session_type(),
        active_im_config=detect_im_config(),
        running_im=detect_running_im(),
        fcitx5_installed=_is_pkg_installed("fcitx5"),
        fcitx5_hangul_installed=_is_pkg_installed("fcitx5-hangul"),
        ibus_hangul_installed=_is_pkg_installed("ibus-hangul"),
        gnome_ibus_hangul_source=is_gnome_ibus_hangul_enabled(),
        ralt_hangul_enabled=OPT_RALT_HANGUL in xkb_opts,
        rctrl_hanja_enabled=OPT_RCTRL_HANJA in xkb_opts,
        fcitx5_optimized=_fcitx5_is_optimized(home / ".config" / "fcitx5"),
        key_repeat_enabled=repeat,
        key_repeat_delay=delay,
        key_repeat_interval=interval,
    )


def build_install_fcitx5_cmd() -> list[str]:
    return build_privileged_cmd("install-fcitx5")


def build_install_ibus_hangul_cmd() -> list[str]:
    return build_privileged_cmd("install-ibus-hangul")


def switch_im_to_fcitx5() -> CommandResult:
    if not shutil.which("im-config"):
        return CommandResult(127, "", "im-config 명령을 찾을 수 없습니다.")
    return run_sync(["im-config", "-n", "fcitx5"])


def switch_im_to_ibus() -> CommandResult:
    if not shutil.which("im-config"):
        return CommandResult(127, "", "im-config 명령을 찾을 수 없습니다.")
    return run_sync(["im-config", "-n", "ibus"])


def restart_fcitx5() -> tuple[bool, str]:
    if shutil.which("fcitx5") and _is_pkg_installed("fcitx5"):
        ensure_fcitx5_profile()
        if launch_detached(["fcitx5", "-r", "-d"]):
            return True, "fcitx5 입력기를 재시작했습니다."
        return False, "fcitx5 재시작에 실패했습니다."
    return False, "fcitx5가 설치되어 있지 않습니다."
