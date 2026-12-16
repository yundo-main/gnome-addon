#!/usr/bin/env python3
"""GNOME custom global keybinding manager (org.gnome.settings-daemon.plugins.media-keys)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Optional

from .runner import run_sync

MEDIA_KEYS_SCHEMA = "org.gnome.settings-daemon.plugins.media-keys"
CUSTOM_LIST_KEY = "custom-keybindings"
CUSTOM_BINDING_SCHEMA = "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding"
CUSTOM_PATH_PREFIX = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"


@dataclass
class CustomBinding:
    binding_id: str
    name: str
    command: str
    binding: str  # GNOME custom-keybinding uses a single accelerator string


def _parse_gsettings_strv(raw: str) -> list[str]:
    cleaned = raw.strip()
    if cleaned in ("@as []", "[]", ""):
        return []
    return re.findall(r"'([^']*)'", cleaned)


def _format_gsettings_strv(values: Iterable[str]) -> str:
    items = [v.replace("'", "\\'") for v in values]
    return "[" + ", ".join(f"'{v}'" for v in items) + "]"


def _safe_id(binding_id: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_-]", "-", binding_id).strip("-")
    return safe or "binding"


def path_for_id(binding_id: str) -> str:
    return f"{CUSTOM_PATH_PREFIX}{_safe_id(binding_id)}/"


def id_from_path(path: str) -> str:
    return path.rstrip("/").rsplit("/", 1)[-1]


def get_custom_paths() -> list[str]:
    res = run_sync(["gsettings", "get", MEDIA_KEYS_SCHEMA, CUSTOM_LIST_KEY])
    if not res.ok:
        return []
    return _parse_gsettings_strv(res.stdout)


def set_custom_paths(paths: Iterable[str]) -> tuple[bool, str]:
    deduped: list[str] = []
    for p in paths:
        norm = p if p.endswith("/") else f"{p}/"
        if norm and norm not in deduped:
            deduped.append(norm)
    res = run_sync(
        ["gsettings", "set", MEDIA_KEYS_SCHEMA, CUSTOM_LIST_KEY, _format_gsettings_strv(deduped)]
    )
    if res.ok:
        return True, "GNOME 사용자 지정 단축키 목록을 업데이트했습니다."
    return False, f"GNOME 단축키 목록 저장 실패: {res.stderr.strip()}"


def _gsettings_rel_get(path: str, key: str) -> Optional[str]:
    res = run_sync(["gsettings", "get", f"{CUSTOM_BINDING_SCHEMA}:{path}", key])
    if not res.ok:
        return None
    val = res.stdout.strip()
    if len(val) >= 2 and val[0] == "'" and val[-1] == "'":
        return val[1:-1]
    return val


def _gsettings_rel_set(path: str, key: str, value: str) -> bool:
    res = run_sync(["gsettings", "set", f"{CUSTOM_BINDING_SCHEMA}:{path}", key, value])
    return res.ok


def get_custom_binding(binding_id: str) -> Optional[CustomBinding]:
    path = path_for_id(binding_id)
    name = _gsettings_rel_get(path, "name")
    command = _gsettings_rel_get(path, "command")
    binding = _gsettings_rel_get(path, "binding")
    if name is None and command is None:
        return None
    return CustomBinding(
        binding_id=_safe_id(binding_id),
        name=name or "",
        command=command or "",
        binding=binding or "",
    )


def upsert_custom_binding(
    binding_id: str,
    name: str,
    command: str,
    binding: str,
) -> tuple[bool, str]:
    bid = _safe_id(binding_id)
    path = path_for_id(bid)
    ok_n = _gsettings_rel_set(path, "name", name)
    ok_c = _gsettings_rel_set(path, "command", command)
    ok_b = _gsettings_rel_set(path, "binding", binding.strip())
    if not (ok_n and ok_c and ok_b):
        return False, "GNOME 사용자 단축키 스키마 저장 실패 (GNOME 세션인지 확인해 주세요)."

    paths = get_custom_paths()
    if path not in paths:
        paths.append(path)
    ok_list, msg = set_custom_paths(paths)
    if not ok_list:
        return False, msg
    return True, f"GNOME 단축키 등록 완료: {name} ({binding.strip() or '미지정'})"


def remove_custom_binding(binding_id: str) -> tuple[bool, str]:
    bid = _safe_id(binding_id)
    path = path_for_id(bid)
    paths = [p for p in get_custom_paths() if p.rstrip("/") != path.rstrip("/")]
    ok, msg = set_custom_paths(paths)
    run_sync(["gsettings", "reset-recursively", f"{CUSTOM_BINDING_SCHEMA}:{path}"])
    if ok:
        return True, f"GNOME 단축키를 제거했습니다: {bid}"
    return False, msg


def list_prefixed_bindings(prefix: str) -> list[CustomBinding]:
    items: list[CustomBinding] = []
    for p in get_custom_paths():
        bid = id_from_path(p)
        if not bid.startswith(prefix):
            continue
        item = get_custom_binding(bid)
        if item is not None:
            items.append(item)
    items.sort(key=lambda b: b.name.lower())
    return items
