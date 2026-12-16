#!/usr/bin/env python3
"""Safe program uninstaller for Ubuntu GNOME: APT (.deb), Snap, Flatpak, and local user apps."""

from __future__ import annotations

import os
import re
import shlex
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .runner import build_privileged_cmd, run_sync

PROTECTED_APT_PREFIXES = (
    "ubuntu-desktop",
    "ubuntu-minimal",
    "ubuntu-standard",
    "ubuntu-session",
    "gnome-shell",
    "gnome-session",
    "gnome-control-center",
    "gnome-settings-daemon",
    "gdm3",
    "nautilus",
    "mutter",
    "xorg",
    "xserver-",
    "wayland",
    "linux-image",
    "linux-headers",
    "linux-generic",
    "systemd",
    "network-manager",
    "dbus",
    "polkit",
    "policykit",
    "pkexec",
    "sudo",
    "apt",
    "dpkg",
    "libc6",
    "bash",
    "coreutils",
    "python3",
    "snapd",
    "init",
    "grub",
)

PROTECTED_SNAP_NAMES = {
    "bare",
    "core",
    "core18",
    "core20",
    "core22",
    "core24",
    "snapd",
    "gtk-common-themes",
    "icon-themes",
    "sound-themes",
    "snapd-desktop-integration",
}

VALID_APT_PKG_RE = re.compile(r"^[a-z0-9][a-z0-9+.-]{1,120}$")
VALID_SNAP_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,60}$")
VALID_FLATPAK_RE = re.compile(r"^[A-Za-z0-9_.-]{3,160}$")


@dataclass
class InstalledProgram:
    kind: str  # "apt", "snap", "flatpak", "local"
    identifier: str
    display_name: str
    version: str
    size_label: str
    description: str
    desktop_path: Optional[Path] = None
    exec_path: Optional[Path] = None


def is_protected_apt_package(pkg_name: str) -> bool:
    low = pkg_name.strip().lower()
    return any(low == p or low.startswith(p) for p in PROTECTED_APT_PREFIXES)


def is_protected_snap(snap_name: str) -> bool:
    low = snap_name.strip().lower()
    return low in PROTECTED_SNAP_NAMES or low.startswith("gnome-")


def list_apt_programs() -> list[InstalledProgram]:
    man = run_sync(["apt-mark", "showmanual"], timeout=15)
    manual_pkgs = {line.strip() for line in man.stdout.splitlines() if line.strip()} if man.ok else set()
    res = run_sync(
        ["dpkg-query", "-W", "-f=${Package}\t${Status}\t${Version}\t${Installed-Size}\t${binary:Summary}\n"],
        timeout=20,
    )
    if not res.ok:
        return []
    items: list[InstalledProgram] = []
    for line in res.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 5:
            continue
        pkg, status, ver, size_kb_str, summary = parts[:5]
        if "ok installed" not in status:
            continue
        if manual_pkgs and pkg not in manual_pkgs:
            continue
        if pkg.startswith(("lib", "gir1.2-", "fonts-", "linux-")) or is_protected_apt_package(pkg):
            continue
        try:
            mb = int(size_kb_str) / 1024.0
            size_lbl = f"{mb:.1f} MB" if mb >= 1.0 else f"{size_kb_str} KB"
        except ValueError:
            size_lbl = "-"
        items.append(InstalledProgram("apt", pkg, pkg, ver, size_lbl, summary))
    items.sort(key=lambda p: p.display_name.lower())
    return items


def parse_snap_list(output: str) -> list[InstalledProgram]:
    items: list[InstalledProgram] = []
    for idx, line in enumerate(output.splitlines()):
        if idx == 0 and line.lower().startswith("name"):
            continue
        parts = line.split()
        if len(parts) < 4:
            continue
        name, ver, _rev, track = parts[:4]
        if is_protected_snap(name):
            continue
        items.append(InstalledProgram("snap", name, name, ver, "-", f"Snap ({track})"))
    items.sort(key=lambda p: p.display_name.lower())
    return items


def list_snap_programs() -> list[InstalledProgram]:
    if not shutil.which("snap"):
        return []
    res = run_sync(["snap", "list"], timeout=10)
    return parse_snap_list(res.stdout) if res.ok else []


def parse_flatpak_list(output: str) -> list[InstalledProgram]:
    items: list[InstalledProgram] = []
    for line in output.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        app_id = parts[0].strip()
        name = parts[1].strip() or app_id
        ver = parts[2].strip() if len(parts) > 2 else "-"
        if app_id:
            items.append(InstalledProgram("flatpak", app_id, name, ver, "-", f"Flatpak ({app_id})"))
    items.sort(key=lambda p: p.display_name.lower())
    return items


def list_flatpak_programs() -> list[InstalledProgram]:
    if not shutil.which("flatpak"):
        return []
    res = run_sync(["flatpak", "list", "--app", "--columns=application,name,version"], timeout=10)
    return parse_flatpak_list(res.stdout) if res.ok else []


def list_local_programs(local_apps_dir: Path = Path.home() / ".local" / "share" / "applications") -> list[InstalledProgram]:
    if not local_apps_dir.is_dir():
        return []
    items: list[InstalledProgram] = []
    for p in sorted(local_apps_dir.glob("*.desktop")):
        name = p.stem
        exec_cmd = ""
        for raw_line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            if raw_line.startswith("Name[ko]="):
                name = raw_line.split("=", 1)[1].strip()
            elif raw_line.startswith("Name=") and name == p.stem:
                name = raw_line.split("=", 1)[1].strip()
            elif raw_line.startswith("Exec="):
                exec_cmd = raw_line.split("=", 1)[1].strip()
        exe_path: Optional[Path] = None
        if exec_cmd:
            try:
                tok0 = shlex.split(exec_cmd)[0]
            except ValueError:
                tok0 = exec_cmd.split()[0]
            cand = Path(tok0).expanduser()
            if cand.is_absolute() and cand.exists():
                exe_path = cand
        items.append(InstalledProgram("local", p.name, name, "로컬", "-", exec_cmd, desktop_path=p, exec_path=exe_path))
    return items


def list_all_programs() -> list[InstalledProgram]:
    return list_apt_programs() + list_snap_programs() + list_flatpak_programs() + list_local_programs()


def build_remove_apt_cmd(pkg_name: str, purge: bool = False) -> list[str]:
    clean = pkg_name.strip()
    if not VALID_APT_PKG_RE.match(clean):
        raise ValueError(f"유효하지 않은 패키지 이름입니다: {pkg_name}")
    if is_protected_apt_package(clean):
        raise ValueError(f"핵심 시스템 보호 패키지는 삭제할 수 없습니다: {clean}")
    return build_privileged_cmd("purge-apt-package" if purge else "remove-apt-package", clean)


def build_remove_snap_cmd(snap_name: str) -> list[str]:
    clean = snap_name.strip()
    if not VALID_SNAP_RE.match(clean):
        raise ValueError(f"유효하지 않은 Snap 패키지 이름입니다: {snap_name}")
    if is_protected_snap(clean):
        raise ValueError(f"보호된 Snap 런타임은 삭제할 수 없습니다: {clean}")
    return build_privileged_cmd("remove-snap-package", clean)


def build_remove_flatpak_cmd(app_id: str) -> list[str]:
    clean = app_id.strip()
    if not VALID_FLATPAK_RE.match(clean):
        raise ValueError(f"유효하지 않은 Flatpak 앱 ID입니다: {app_id}")
    return ["flatpak", "uninstall", "-y", "--delete-data", clean]


def build_autoremove_cmd() -> list[str]:
    return build_privileged_cmd("apt-autoremove")


def remove_local_program(
    prog: InstalledProgram,
    local_opt_root: Path = Path.home() / ".local" / "opt",
) -> tuple[bool, str]:
    removed: list[str] = []
    if prog.desktop_path and prog.desktop_path.exists():
        prog.desktop_path.unlink(missing_ok=True)
        removed.append(prog.desktop_path.name)
    if prog.exec_path and prog.exec_path.exists():
        try:
            opt_resolved = local_opt_root.resolve()
            exe_resolved = prog.exec_path.resolve()
            if str(exe_resolved).startswith(str(opt_resolved) + os.sep):
                rel = exe_resolved.relative_to(opt_resolved)
                top_dir = opt_resolved / rel.parts[0]
                if top_dir.is_dir():
                    shutil.rmtree(top_dir, ignore_errors=True)
                    removed.append(str(top_dir))
        except OSError:
            pass
    return (True, f"로컬 앱 제거 완료: {', '.join(removed)}") if removed else (False, "제거할 파일이 없습니다.")
