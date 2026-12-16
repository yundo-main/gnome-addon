#!/usr/bin/env python3
"""GNOME system shortcuts, Windows-style presets, and custom shortcut management."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from typing import Iterable, Optional

from . import keybindings, taskmgr
from .runner import run_sync

SCHEMA_MEDIA_KEYS = "org.gnome.settings-daemon.plugins.media-keys"
SCHEMA_WM = "org.gnome.desktop.wm.keybindings"
SCHEMA_SHELL = "org.gnome.shell.keybindings"
CUSTOM_SHORTCUT_PREFIX = "gnome-addon-sc-"


@dataclass(frozen=True)
class SystemShortcutSpec:
    key_id: str
    label: str
    schema: str
    gsettings_key: str
    description: str


@dataclass(frozen=True)
class WindowsPresetSpec:
    preset_id: str
    label: str
    description: str
    schema: str
    gsettings_key: str
    accel: str


SYSTEM_SHORTCUTS: tuple[SystemShortcutSpec, ...] = (
    SystemShortcutSpec(
        key_id="screenshot_ui",
        label="스크린샷 UI 열기 (영역/창/화면)",
        schema=SCHEMA_SHELL,
        gsettings_key="show-screenshot-ui",
        description="GNOME 내장 스크린샷 도구 열기 (영역 캡처·클립보드 복사)",
    ),
    SystemShortcutSpec(
        key_id="screen_lock",
        label="화면 잠금",
        schema=SCHEMA_MEDIA_KEYS,
        gsettings_key="screensaver",
        description="GNOME 데스크톱 즉시 잠금",
    ),
    SystemShortcutSpec(
        key_id="files",
        label="파일 탐색기(Nautilus) 열기",
        schema=SCHEMA_MEDIA_KEYS,
        gsettings_key="home",
        description="홈 폴더 파일 탐색기 열기",
    ),
    SystemShortcutSpec(
        key_id="terminal",
        label="터미널 열기",
        schema=SCHEMA_MEDIA_KEYS,
        gsettings_key="terminal",
        description="기본 터미널 실행",
    ),
    SystemShortcutSpec(
        key_id="run_dialog",
        label="명령 실행 창",
        schema=SCHEMA_WM,
        gsettings_key="panel-run-dialog",
        description="빠른 명령 실행 대화상자 열기",
    ),
    SystemShortcutSpec(
        key_id="show_desktop",
        label="바탕화면 보기",
        schema=SCHEMA_WM,
        gsettings_key="show-desktop",
        description="열린 창 최소화 및 바탕화면 표시",
    ),
)

WINDOWS_PRESETS: tuple[WindowsPresetSpec, ...] = (
    WindowsPresetSpec(
        preset_id="win_shift_s",
        label="Win + Shift + S  →  GNOME 스크린샷 도구 (영역 캡처)",
        description="Windows와 동일하게 Win+Shift+S로 GNOME 스크린샷 UI를 엽니다.",
        schema=SCHEMA_SHELL,
        gsettings_key="show-screenshot-ui",
        accel="<Shift><Super>s",
    ),
    WindowsPresetSpec(
        preset_id="win_e",
        label="Win + E  →  파일 탐색기 (Nautilus)",
        description="Windows와 동일하게 Win+E로 파일 탐색기를 엽니다.",
        schema=SCHEMA_MEDIA_KEYS,
        gsettings_key="home",
        accel="<Super>e",
    ),
    WindowsPresetSpec(
        preset_id="win_l",
        label="Win + L  →  화면 잠금",
        description="Win+L 화면 잠금을 활성화합니다.",
        schema=SCHEMA_MEDIA_KEYS,
        gsettings_key="screensaver",
        accel="<Super>l",
    ),
    WindowsPresetSpec(
        preset_id="win_r",
        label="Win + R  →  명령 실행 창",
        description="Alt+F2와 함께 Windows와 동일한 Win+R 실행 창을 추가합니다.",
        schema=SCHEMA_WM,
        gsettings_key="panel-run-dialog",
        accel="<Super>r",
    ),
)


def _parse_strv(raw: str) -> list[str]:
    cleaned = raw.strip()
    if cleaned in ("@as []", "[]", ""):
        return []
    return re.findall(r"'([^']*)'", cleaned)


def get_binding_list(schema: str, key: str) -> list[str]:
    res = run_sync(["gsettings", "get", schema, key])
    return _parse_strv(res.stdout) if res.ok else []


def set_binding_list(schema: str, key: str, values: Iterable[str]) -> tuple[bool, str]:
    deduped: list[str] = []
    for v in values:
        clean = v.strip()
        if clean and clean not in deduped:
            deduped.append(clean)
    formatted = "[" + ", ".join(f"'{v}'" for v in deduped) + "]"
    res = run_sync(["gsettings", "set", schema, key, formatted])
    if res.ok:
        return True, f"단축키 적용 완료 ({key}: {', '.join(deduped) or '미지정'})"
    return False, f"단축키 저장 실패 ({schema} {key}): {res.stderr.strip()}"


def reset_binding(schema: str, key: str) -> tuple[bool, str]:
    res = run_sync(["gsettings", "reset", schema, key])
    return (True, f"기본값으로 복원했습니다: {key}") if res.ok else (False, res.stderr.strip())


def _normalize_accel_key(accel: str) -> str:
    mods = sorted(m.lower() for m in re.findall(r"<[^>]+>", accel))
    key = re.sub(r"<[^>]+>", "", accel).strip().lower()
    return "".join(mods) + key


def toggle_accel_in_list(current: list[str], accel: str, enabled: bool) -> list[str]:
    target_norm = _normalize_accel_key(accel)
    filtered = [item for item in current if _normalize_accel_key(item) != target_norm]
    if enabled:
        filtered.append(accel)
    return filtered


def is_windows_preset_enabled(preset: WindowsPresetSpec) -> bool:
    current = get_binding_list(preset.schema, preset.gsettings_key)
    target_norm = _normalize_accel_key(preset.accel)
    return any(_normalize_accel_key(item) == target_norm for item in current)


def set_windows_preset(preset: WindowsPresetSpec, enabled: bool) -> tuple[bool, str]:
    current = get_binding_list(preset.schema, preset.gsettings_key)
    updated = toggle_accel_in_list(current, preset.accel, enabled)
    ok, msg = set_binding_list(preset.schema, preset.gsettings_key, updated)
    if not ok:
        return False, msg
    return True, f"{preset.label} — {'활성화' if enabled else '해제'} 완료"


def apply_all_windows_presets() -> tuple[bool, list[str]]:
    logs: list[str] = []
    all_ok = True
    for preset in WINDOWS_PRESETS:
        ok, msg = set_windows_preset(preset, True)
        logs.append(msg)
        if not ok:
            all_ok = False
    ok_tm, msg_tm = taskmgr.enable_taskmgr_shortcut()
    logs.append(msg_tm)
    if not ok_tm:
        all_ok = False
    return all_ok, logs


def set_primary_system_shortcut(spec: SystemShortcutSpec, accel: str) -> tuple[bool, str]:
    current = get_binding_list(spec.schema, spec.gsettings_key)
    clean = accel.strip()
    if not clean:
        return set_binding_list(spec.schema, spec.gsettings_key, [])
    others = [item for item in current[1:] if item.lower() != clean.lower()]
    return set_binding_list(spec.schema, spec.gsettings_key, [clean, *others])


def list_user_custom_shortcuts() -> list[keybindings.CustomBinding]:
    return keybindings.list_prefixed_bindings(CUSTOM_SHORTCUT_PREFIX)


def save_user_custom_shortcut(
    name: str,
    command: str,
    accel: str,
    binding_id: Optional[str] = None,
) -> tuple[bool, str, Optional[str]]:
    clean_name = name.strip()
    clean_cmd = command.strip()
    if not clean_name:
        return False, "단축키 이름을 입력해 주세요.", None
    if not clean_cmd:
        return False, "실행할 명령어 또는 앱 경로를 입력해 주세요.", None
    bid = binding_id or f"{CUSTOM_SHORTCUT_PREFIX}{uuid.uuid4().hex[:8]}"
    ok, msg = keybindings.upsert_custom_binding(
        binding_id=bid,
        name=clean_name,
        command=clean_cmd,
        binding=accel.strip(),
    )
    return ok, msg, (bid if ok else None)


def delete_user_custom_shortcut(binding_id: str) -> tuple[bool, str]:
    if not binding_id.startswith(CUSTOM_SHORTCUT_PREFIX):
        return False, "이 탭에서 생성한 사용자 단축키만 삭제할 수 있습니다."
    return keybindings.remove_custom_binding(binding_id)
