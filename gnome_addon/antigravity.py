#!/usr/bin/env python3
"""Antigravity App & Antigravity IDE local installer (.deb, .tar.*, .zip, .AppImage, or folder) for Ubuntu GNOME."""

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

from .runner import build_privileged_cmd, format_desktop_exec_cmd, launch_detached, run_sync


@dataclass(frozen=True)
class AntigravityProduct:
    key: str  # "app" or "ide"
    display_name: str
    desktop_name: str
    desktop_name_ko: str
    comment: str
    categories: str
    local_install_dir: Path
    local_desktop_file: Path
    system_install_dirs: tuple[Path, ...]
    apt_packages: tuple[str, ...]
    snap_packages: tuple[str, ...]
    desktop_filenames: tuple[str, ...]
    preferred_bins: tuple[str, ...]
    preferred_icons: tuple[str, ...]
    exec_suffix: str


PRODUCTS: dict[str, AntigravityProduct] = {
    "app": AntigravityProduct(
        key="app",
        display_name="Antigravity 앱",
        desktop_name="Antigravity App",
        desktop_name_ko="Antigravity 앱",
        comment="Google Antigravity Desktop App",
        categories="Development;Utility;",
        local_install_dir=Path.home() / ".local" / "opt" / "antigravity-app",
        local_desktop_file=Path.home() / ".local" / "share" / "applications" / "antigravity-app.desktop",
        system_install_dirs=(
            Path("/opt/antigravity-app"),
            Path("/opt/google/antigravity-app"),
            Path("/opt/antigravity"),
            Path("/opt/Antigravity"),
        ),
        apt_packages=("antigravity-app", "google-antigravity-app", "antigravity"),
        snap_packages=("antigravity-app",),
        desktop_filenames=(
            "antigravity-app.desktop",
            "google-antigravity-app.desktop",
            "antigravity-app_antigravity-app.desktop",
            "antigravity.desktop",
        ),
        preferred_bins=(
            "antigravity-app",
            "Antigravity-App",
            "bin/antigravity-app",
            "antigravity",
            "Antigravity",
            "Antigravity.AppImage",
            "bin/antigravity",
        ),
        preferred_icons=(
            "resources/app/assets/icon.png",
            "resources/app/assets/icon.svg",
            "resources/app/out/media/antigravity-gradient-logo.svg",
            "icon.png",
            "icon.svg",
        ),
        exec_suffix="%U",
    ),
    "ide": AntigravityProduct(
        key="ide",
        display_name="Antigravity IDE",
        desktop_name="Antigravity IDE",
        desktop_name_ko="Antigravity IDE",
        comment="Google Antigravity Agentic IDE",
        categories="Development;IDE;",
        local_install_dir=Path.home() / ".local" / "opt" / "antigravity-ide",
        local_desktop_file=Path.home() / ".local" / "share" / "applications" / "antigravity-ide.desktop",
        system_install_dirs=(Path("/opt/antigravity-ide"), Path("/usr/share/antigravity")),
        apt_packages=("antigravity-ide", "antigravity"),
        snap_packages=("antigravity-ide",),
        desktop_filenames=(
            "antigravity-ide.desktop",
            "antigravity-ide_antigravity-ide.desktop",
            "antigravity.desktop",
        ),
        preferred_bins=(
            "antigravity-ide",
            "bin/antigravity-ide",
            "antigravity",
            "Antigravity",
            "Antigravity.AppImage",
            "bin/antigravity",
        ),
        preferred_icons=(
            "resources/app/resources/linux/code.png",
            "resources/app/out/media/antigravity-gradient-logo.svg",
            "icon.png",
            "icon.svg",
        ),
        exec_suffix="%F",
    ),
}

# Backward-compatible module constants
DEFAULT_APP_INSTALL_DIR = PRODUCTS["app"].local_install_dir
DEFAULT_APP_DESKTOP_FILE = PRODUCTS["app"].local_desktop_file
DEFAULT_LOCAL_INSTALL_DIR = PRODUCTS["ide"].local_install_dir
DEFAULT_DESKTOP_FILE = PRODUCTS["ide"].local_desktop_file

_EXCLUDED_EXEC_NAMES = {
    "chrome-sandbox",
    "chrome_crashpad_handler",
    "crashpad_handler",
    "xdg-open",
    "xdg-mime",
    "xdg-settings",
    "uninstall",
    "uninstall.sh",
}
_EXCLUDED_SUFFIXES = {".so", ".pak", ".bin", ".dat", ".json", ".node", ".png", ".svg", ".ico", ".txt", ".md"}


@dataclass
class AntigravityStatus:
    installed: bool
    install_kind: str
    executable_path: Optional[Path]
    desktop_entry: Optional[Path]
    product: str = "ide"
    icon_path: Optional[Path] = None
    needs_no_sandbox: bool = False


def get_product(product: str = "ide") -> AntigravityProduct:
    key = (product or "ide").strip().lower()
    if key not in PRODUCTS:
        raise ValueError(f"지원하지 않는 Antigravity 제품 유형입니다: {product}")
    return PRODUCTS[key]


def is_apparmor_userns_restricted(sysctl_path: Path = Path("/proc/sys/kernel/apparmor_restrict_unprivileged_userns")) -> bool:
    try:
        return sysctl_path.read_text(encoding="utf-8").strip() == "1"
    except OSError:
        return False


def needs_no_sandbox(
    exe_path: Optional[Path],
    sysctl_path: Path = Path("/proc/sys/kernel/apparmor_restrict_unprivileged_userns"),
) -> bool:
    """Return True when an Electron/AppImage binary needs --no-sandbox under Ubuntu AppArmor userns restriction."""
    if exe_path is None or not is_apparmor_userns_restricted(sysctl_path):
        return False
    if exe_path.name.lower().endswith(".appimage"):
        return True
    for parent in (exe_path.parent, exe_path.parent.parent):
        sb = parent / "chrome-sandbox"
        if sb.is_file():
            try:
                st = sb.stat()
                if not (st.st_uid == 0 and bool(st.st_mode & stat.S_ISUID)):
                    return True
            except OSError:
                return True
    return False


def _is_candidate_executable(cand: Path) -> bool:
    if not cand.is_file() or not os.access(cand, os.X_OK):
        return False
    low = cand.name.lower()
    if low in _EXCLUDED_EXEC_NAMES or ".so." in low:
        return False
    if cand.suffix.lower() in _EXCLUDED_SUFFIXES:
        return False
    return True


def _find_executable_in_dir(root: Path, product: str = "ide") -> Optional[Path]:
    if not root.is_dir():
        return None
    spec = get_product(product)
    for rel in spec.preferred_bins:
        cand = root / rel
        if _is_candidate_executable(cand):
            return cand
    for cand in sorted(root.iterdir()):
        if cand.is_file() and cand.name.lower().endswith(".appimage"):
            try:
                cand.chmod(cand.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            except OSError:
                pass
            if _is_candidate_executable(cand):
                return cand
    for cand in sorted(root.iterdir()):
        if _is_candidate_executable(cand):
            return cand
    return None


def _find_icon_in_dir(root: Path, product: str = "ide") -> Optional[Path]:
    spec = get_product(product)
    if root.is_dir():
        for rel in spec.preferred_icons:
            cand = root / rel
            if cand.is_file():
                return cand
        for pat in ("*.png", "*.svg"):
            for cand in sorted(root.rglob(pat)):
                if any(tok in cand.name.lower() for tok in ("antigravity", "icon", "logo", "code")):
                    return cand
    # Fallback to system pixmaps / hicolor icons installed alongside package
    icon_names = (
        ("antigravity-app", "antigravity")
        if spec.key == "app"
        else ("antigravity-ide", "antigravity")
    )
    for icon_name in icon_names:
        for sys_icon in (
            Path(f"/usr/share/icons/hicolor/scalable/apps/{icon_name}.svg"),
            Path(f"/usr/share/icons/hicolor/256x256/apps/{icon_name}.png"),
            Path(f"/usr/share/icons/hicolor/128x128/apps/{icon_name}.png"),
            Path(f"/usr/share/pixmaps/{icon_name}.png"),
            Path(f"/usr/share/pixmaps/{icon_name}.svg"),
        ):
            if sys_icon.is_file():
                return sys_icon
    return None


def _classify_install_dir(root: Path) -> Optional[str]:
    """Heuristically classify an install root directory as 'app' or 'ide'."""
    name_low = root.name.lower()
    if "antigravity-app" in name_low:
        return "app"
    if "antigravity-ide" in name_low:
        return "ide"
    if (root / "antigravity-ide").is_file() or (root / "resources/app/resources/linux/code.png").is_file():
        return "ide"
    if (root / "antigravity-app").is_file() or (root / "resources/app/assets/icon.png").is_file():
        return "app"
    return None


def _read_desktop_fields(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    if not path.is_file():
        return data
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
        return {}
    return data


def _classify_desktop_entry(path: Path) -> Optional[str]:
    """Classify an antigravity*.desktop file as 'app' or 'ide' based on filename/fields."""
    fname = path.name.lower()
    if "url-handler" in fname:
        return None
    fields = _read_desktop_fields(path)
    if fields.get("NoDisplay", "").lower() == "true" or fields.get("Hidden", "").lower() == "true":
        return None
    if "antigravity-app" in fname or "antigravity_app" in fname:
        return "app"
    if "antigravity-ide" in fname or "antigravity_ide" in fname:
        return "ide"
    name = (fields.get("Name") or "").lower()
    comment = (fields.get("Comment") or "").lower()
    cats = [c.strip() for c in (fields.get("Categories") or "").lower().split(";") if c.strip()]
    exec_cmd = (fields.get("Exec") or "").lower()
    if "antigravity-app" in exec_cmd or "antigravity app" in name or "desktop app" in comment or "agent desktop" in comment:
        return "app"
    if "ide" in cats or "texteditor" in cats or "ide" in name or "ide" in comment:
        return "ide"
    exe = _extract_exec_path(fields.get("Exec", ""))
    if exe is not None:
        dir_kind = _classify_install_dir(exe.parent)
        if dir_kind is not None:
            return dir_kind
    if "antigravity" in fname:
        return "app"
    return None


def _extract_exec_path(exec_cmd: str) -> Optional[Path]:
    if not exec_cmd:
        return None
    try:
        tokens = shlex.split(exec_cmd)
    except ValueError:
        tokens = exec_cmd.split()
    for tok in tokens:
        if tok == "env" or ("=" in tok and not tok.startswith("/")):
            continue
        p = Path(tok).expanduser()
        if p.is_absolute() and p.is_file():
            return p
        found = shutil.which(tok)
        if found:
            return Path(found)
        return None
    return None


def _desktop_search_dirs() -> tuple[Path, ...]:
    return (
        Path.home() / ".local" / "share" / "applications",
        Path("/usr/share/applications"),
        Path("/var/lib/snapd/desktop/applications"),
        Path("/var/lib/flatpak/exports/share/applications"),
    )


def find_desktop_entry(product: str = "ide", local_desktop_file: Optional[Path] = None) -> Optional[Path]:
    spec = get_product(product)
    if local_desktop_file and local_desktop_file.is_file():
        return local_desktop_file
    if spec.local_desktop_file.is_file():
        return spec.local_desktop_file

    for d in _desktop_search_dirs():
        if not d.is_dir():
            continue
        for fname in spec.desktop_filenames:
            cand = d / fname
            if cand.is_file():
                classified = _classify_desktop_entry(cand)
                if classified is None or classified == spec.key:
                    return cand

    # Fallback scan for any antigravity*.desktop matching this product
    for d in _desktop_search_dirs():
        if not d.is_dir():
            continue
        for cand in sorted(d.glob("*antigravity*.desktop")):
            if _classify_desktop_entry(cand) == spec.key:
                return cand
    return None


def _detect_apt_install(product: str = "ide") -> Optional[tuple[Path, Optional[Path]]]:
    spec = get_product(product)
    for pkg in spec.apt_packages:
        res = run_sync(["dpkg-query", "-W", "-f=${Status}", pkg])
        if res.ok and "ok installed" in res.stdout:
            desk = find_desktop_entry(product)
            if pkg == "antigravity" and desk is not None and _classify_desktop_entry(desk) != spec.key:
                continue
            for b in spec.preferred_bins:
                if "/" in b:
                    continue
                found = shutil.which(b)
                if found:
                    return Path(found), desk
            if desk is not None:
                exe = _extract_exec_path(_read_desktop_fields(desk).get("Exec", ""))
                if exe is not None:
                    return exe, desk
    return None


def _detect_snap_install(product: str = "ide") -> Optional[tuple[Path, Optional[Path]]]:
    spec = get_product(product)
    for snap_name in spec.snap_packages:
        snap_bin = Path("/snap/bin") / snap_name
        if snap_bin.exists():
            desk = Path("/var/lib/snapd/desktop/applications") / f"{snap_name}_{snap_name}.desktop"
            return snap_bin, desk if desk.is_file() else find_desktop_entry(product)
    return None


def _detect_system_dir_install(product: str = "ide") -> Optional[tuple[Path, Optional[Path]]]:
    spec = get_product(product)
    for sdir in spec.system_install_dirs:
        if not sdir.is_dir():
            continue
        dir_kind = _classify_install_dir(sdir)
        if dir_kind is not None and dir_kind != spec.key:
            continue
        exe = _find_executable_in_dir(sdir, product=product)
        if exe is not None:
            return exe, find_desktop_entry(product)
    return None


def get_status(
    install_dir: Optional[Path] = None,
    desktop_file: Optional[Path] = None,
    product: str = "ide",
) -> AntigravityStatus:
    spec = get_product(product)
    explicit_local = install_dir is not None or desktop_file is not None
    inst_dir = install_dir if install_dir is not None else spec.local_install_dir
    desk_file = desktop_file if desktop_file is not None else spec.local_desktop_file

    # Check local install first if explicit paths were provided (useful for tests & local overrides)
    local_exe = _find_executable_in_dir(inst_dir, product=spec.key)
    if explicit_local:
        if local_exe is not None:
            return AntigravityStatus(
                installed=True,
                install_kind="local",
                executable_path=local_exe,
                desktop_entry=desk_file if desk_file.is_file() else None,
                product=spec.key,
                icon_path=_find_icon_in_dir(inst_dir, product=spec.key),
                needs_no_sandbox=needs_no_sandbox(local_exe),
            )
        return AntigravityStatus(
            installed=False,
            install_kind="none",
            executable_path=None,
            desktop_entry=desk_file if desk_file.is_file() else None,
            product=spec.key,
        )

    apt_found = _detect_apt_install(spec.key)
    if apt_found is not None:
        exe, desk = apt_found
        return AntigravityStatus(
            installed=True,
            install_kind="apt",
            executable_path=exe,
            desktop_entry=desk,
            product=spec.key,
            icon_path=_find_icon_in_dir(exe.parent, product=spec.key),
            needs_no_sandbox=needs_no_sandbox(exe),
        )

    snap_found = _detect_snap_install(spec.key)
    if snap_found is not None:
        exe, desk = snap_found
        return AntigravityStatus(
            installed=True,
            install_kind="snap",
            executable_path=exe,
            desktop_entry=desk,
            product=spec.key,
            needs_no_sandbox=False,
        )

    if local_exe is not None:
        return AntigravityStatus(
            installed=True,
            install_kind="local",
            executable_path=local_exe,
            desktop_entry=desk_file if desk_file.is_file() else None,
            product=spec.key,
            icon_path=_find_icon_in_dir(inst_dir, product=spec.key),
            needs_no_sandbox=needs_no_sandbox(local_exe),
        )

    sys_found = _detect_system_dir_install(spec.key)
    if sys_found is not None:
        exe, desk = sys_found
        return AntigravityStatus(
            installed=True,
            install_kind="system",
            executable_path=exe,
            desktop_entry=desk,
            product=spec.key,
            icon_path=_find_icon_in_dir(exe.parent, product=spec.key),
            needs_no_sandbox=needs_no_sandbox(exe),
        )

    # Check if a matching .desktop entry exists whose executable is valid
    desk = find_desktop_entry(spec.key, local_desktop_file=desk_file)
    if desk is not None:
        exe = _extract_exec_path(_read_desktop_fields(desk).get("Exec", ""))
        if exe is not None:
            return AntigravityStatus(
                installed=True,
                install_kind="system",
                executable_path=exe,
                desktop_entry=desk,
                product=spec.key,
                icon_path=_find_icon_in_dir(exe.parent, product=spec.key),
                needs_no_sandbox=needs_no_sandbox(exe),
            )

    return AntigravityStatus(
        installed=False,
        install_kind="none",
        executable_path=None,
        desktop_entry=desk_file if desk_file.is_file() else None,
        product=spec.key,
    )


def build_exec_argv(exe_path: Path, force_no_sandbox: Optional[bool] = None) -> list[str]:
    use_no_sandbox = needs_no_sandbox(exe_path) if force_no_sandbox is None else force_no_sandbox
    argv = [str(exe_path)]
    if use_no_sandbox:
        argv.append("--no-sandbox")
    return argv


def _write_desktop_entry(
    exe_path: Path,
    icon_path: Optional[Path],
    desktop_file: Path,
    product: str = "ide",
) -> Path:
    spec = get_product(product)
    desktop_file.parent.mkdir(parents=True, exist_ok=True)
    icon_val = str(icon_path) if icon_path else "applications-development"
    exec_line = format_desktop_exec_cmd(build_exec_argv(exe_path), suffix=spec.exec_suffix)
    content = (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        f"Name={spec.desktop_name}\n"
        f"Name[ko]={spec.desktop_name_ko}\n"
        f"Comment={spec.comment}\n"
        f"Exec={exec_line}\n"
        f"Icon={icon_val}\n"
        "Terminal=false\n"
        f"Categories={spec.categories}\n"
        "StartupNotify=true\n"
    )
    desktop_file.write_text(content, encoding="utf-8")
    desktop_file.chmod(0o755)
    if shutil.which("update-desktop-database"):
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
    install_dir: Optional[Path] = None,
    desktop_file: Optional[Path] = None,
    product: str = "ide",
) -> tuple[bool, str]:
    spec = get_product(product)
    inst_dir = install_dir if install_dir is not None else spec.local_install_dir
    desk_file = desktop_file if desktop_file is not None else spec.local_desktop_file

    src = source_path.expanduser().resolve()
    if not src.exists():
        return False, f"파일 또는 폴더를 찾을 수 없습니다: {src}"

    if inst_dir.exists():
        shutil.rmtree(inst_dir)
    inst_dir.mkdir(parents=True, exist_ok=True)

    lower = src.name.lower()
    try:
        if src.is_dir():
            shutil.copytree(src, inst_dir, dirs_exist_ok=True)
        elif lower.endswith((".tar.gz", ".tgz", ".tar.xz", ".txz", ".tar.bz2", ".tar")):
            with tarfile.open(src, "r:*") as tf:
                tf.extractall(inst_dir, filter="data")
            _unwrap_single_root_dir(inst_dir)
        elif lower.endswith(".zip"):
            _safe_extract_zip(src, inst_dir)
            _unwrap_single_root_dir(inst_dir)
        else:
            dest_file = inst_dir / src.name
            shutil.copy2(src, dest_file)
            dest_file.chmod(dest_file.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    except Exception as exc:
        return False, f"압축 해제/복사 실패: {exc}"

    exe = _find_executable_in_dir(inst_dir, product=spec.key)
    if exe is None:
        return False, f"설치 폴더에서 실행 파일을 찾지 못했습니다: {inst_dir}"

    icon = _find_icon_in_dir(inst_dir, product=spec.key)
    _write_desktop_entry(exe, icon, desk_file, product=spec.key)
    sandbox_note = " (--no-sandbox 자동 적용)" if needs_no_sandbox(exe) else ""
    return True, f"{spec.display_name} 로컬 설치 완료: {exe}{sandbox_note}"


def uninstall_local(
    install_dir: Optional[Path] = None,
    desktop_file: Optional[Path] = None,
    product: str = "ide",
) -> tuple[bool, str]:
    spec = get_product(product)
    inst_dir = install_dir if install_dir is not None else spec.local_install_dir
    desk_file = desktop_file if desktop_file is not None else spec.local_desktop_file

    removed = False
    if inst_dir.exists():
        shutil.rmtree(inst_dir, ignore_errors=True)
        removed = True
    if desk_file.exists():
        desk_file.unlink(missing_ok=True)
        removed = True
    return (
        (True, f"{spec.display_name} 로컬 설치를 제거했습니다.")
        if removed
        else (False, f"제거할 {spec.display_name} 로컬 설치가 없습니다.")
    )


def launch_antigravity(status: Optional[AntigravityStatus] = None, product: str = "ide") -> bool:
    st = status or get_status(product=product)
    if st.executable_path and st.executable_path.exists():
        return launch_detached(build_exec_argv(st.executable_path))
    return False
