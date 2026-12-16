#!/usr/bin/env python3
"""Desktop shortcut (.desktop) creator, validator, repairer, and manager for Ubuntu GNOME (DING / Nautilus)."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import stat
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from . import antigravity, gdrive, monitor, remote_desktop, taskmgr
from .runner import PROJECT_ROOT, format_desktop_exec_cmd, launch_detached, run_sync

_VALID_FIELD_CODES = set("fFuUdDnNickvm%")
_SHELL_META_RE = re.compile(r"(\&\&|\|\||[|;<>`]|(?<!\\)\$\(|\$[A-Za-z_])")
_ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.*$")


@dataclass
class DesktopShortcut:
    file_path: Path
    name: str
    exec_cmd: str
    icon: str
    entry_type: str
    terminal: bool = False


@dataclass
class InstalledApp:
    desktop_path: Path
    name: str
    exec_cmd: str
    icon: str


@dataclass
class ShortcutDiagnosis:
    file_path: Path
    ok: bool
    status: str  # "ok", "warning", "broken"
    issues: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def summary(self) -> str:
        if self.issues:
            return "; ".join(self.issues)
        if self.warnings:
            return "; ".join(self.warnings)
        return "정상 실행 가능"


def get_desktop_dir() -> Path:
    if shutil.which("xdg-user-dir"):
        res = run_sync(["xdg-user-dir", "DESKTOP"], timeout=3)
        if res.ok and res.stdout.strip():
            cand = Path(res.stdout.strip())
            if cand.exists():
                return cand
    for name in ("바탕화면", "Desktop"):
        cand = Path.home() / name
        if cand.exists():
            return cand
    return Path.home() / "Desktop"


def _sanitize_filename(name: str) -> str:
    cleaned = re.sub(r"[/\\:*?\"<>|\s]+", "_", name.strip()).strip("._")
    return cleaned or "shortcut"


def _parse_desktop_file(path: Path) -> Optional[dict[str, str]]:
    if not path.is_file():
        return None
    data: dict[str, str] = {}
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
        return None
    return data


def _unescape_gkeyfile_string(raw: str) -> str:
    out: list[str] = []
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch == "\\" and i + 1 < n:
            nxt = raw[i + 1]
            if nxt == "s":
                out.append(" ")
            elif nxt == "n":
                out.append("\n")
            elif nxt == "t":
                out.append("\t")
            elif nxt == "r":
                out.append("\r")
            elif nxt == "\\":
                out.append("\\")
            else:
                out.append("\\")
                out.append(nxt)
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _find_invalid_field_codes(exec_raw: str) -> list[str]:
    invalid: list[str] = []
    i = 0
    n = len(exec_raw)
    while i < n:
        if exec_raw[i] == "%":
            if i + 1 >= n:
                invalid.append("%")
                break
            nxt = exec_raw[i + 1]
            if nxt not in _VALID_FIELD_CODES:
                invalid.append(f"%{nxt}")
            i += 2
            continue
        i += 1
    return invalid


def _parse_exec_argv(exec_raw: str) -> list[str]:
    unescaped = _unescape_gkeyfile_string(exec_raw.strip())
    if not unescaped:
        return []
    tokens: list[str]
    try:
        import gi

        gi.require_version("GLib", "2.0")
        from gi.repository import GLib

        ok, parsed = GLib.shell_parse_argv(unescaped)
        tokens = list(parsed) if ok else shlex.split(unescaped)
    except Exception:
        try:
            tokens = shlex.split(unescaped)
        except ValueError:
            tokens = unescaped.split()

    cleaned: list[str] = []
    for tok in tokens:
        if len(tok) == 2 and tok.startswith("%") and tok[1] in _VALID_FIELD_CODES and tok[1] != "%":
            continue
        cleaned.append(tok.replace("%%", "%"))
    return cleaned


def _load_desktop_app_info(path: Path) -> Optional[object]:
    """Load GioUnix.DesktopAppInfo (matching Ubuntu GNOME DING), or return sentinel if GI unavailable."""
    try:
        import gi

        try:
            gi.require_version("GioUnix", "2.0")
            from gi.repository import GioUnix

            return GioUnix.DesktopAppInfo.new_from_filename(str(path))
        except (ValueError, ImportError):
            gi.require_version("Gio", "2.0")
            from gi.repository import Gio

            return Gio.DesktopAppInfo.new_from_filename(str(path))
    except TypeError:
        # PyGObject raises TypeError("constructor returned NULL") when GLib rejects the .desktop file
        return None
    except Exception:
        return False  # GI not available in headless/minimal Python environment


def _get_metadata_trusted(path: Path) -> Optional[bool]:
    """Query metadata::trusted via gio or Gio.File. Returns None when GVFS metadata is unavailable."""
    if shutil.which("gio"):
        res = run_sync(["gio", "info", "-a", "metadata::trusted", str(path)], timeout=3)
        if res.ok:
            for line in res.stdout.splitlines():
                if "metadata::trusted:" in line:
                    val = line.split("metadata::trusted:", 1)[1].strip().lower()
                    return val == "true"
            # gio info succeeded; check if GVFS metadata is writable on this filesystem by testing Desktop dir
            return False
    try:
        import gi

        gi.require_version("Gio", "2.0")
        from gi.repository import Gio

        gfile = Gio.File.new_for_path(str(path))
        info = gfile.query_info("metadata::trusted", Gio.FileQueryInfoFlags.NONE, None)
        val = info.get_attribute_as_string("metadata::trusted")
        return val == "true" if val is not None else None
    except Exception:
        return None


def _mark_trusted(path: Path) -> tuple[bool, str]:
    """Set +x (0755, not world-writable), metadata::trusted=true, and touch mtime so GNOME DING reloads immediately."""
    path.chmod(0o755)
    gio_ok = False
    err_msg = ""
    if shutil.which("gio"):
        res = run_sync(["gio", "set", "-t", "string", str(path), "metadata::trusted", "true"], timeout=3)
        if res.ok:
            gio_ok = True
        else:
            err_msg = res.stderr.strip()
    if not gio_ok:
        try:
            import gi

            gi.require_version("Gio", "2.0")
            from gi.repository import Gio

            gfile = Gio.File.new_for_path(str(path))
            info = Gio.FileInfo()
            info.set_attribute_string("metadata::trusted", "true")
            gfile.set_attributes_from_info(info, Gio.FileQueryInfoFlags.NONE, None)
            gio_ok = True
        except Exception as exc:
            err_msg = err_msg or str(exc)
    # Trigger Gio.FileMonitorEvent.ATTRIBUTE_CHANGED in Ubuntu GNOME DING AFTER GVFS metadata is written
    try:
        os.utime(path, None)
    except OSError:
        pass
    return gio_ok, err_msg


def _resolve_binary(tok: str) -> Optional[Path]:
    if not tok:
        return None
    p = Path(tok).expanduser()
    if "/" in tok:
        return p if p.is_file() and os.access(p, os.X_OK) else None
    found = shutil.which(tok)
    return Path(found) if found else None


def _strip_env_prefix(argv: list[str]) -> list[str]:
    idx = 0
    if argv and Path(argv[0]).name == "env":
        idx = 1
        while idx < len(argv) and (argv[idx].startswith("-") or _ENV_ASSIGN_RE.match(argv[idx])):
            idx += 1
    else:
        while idx < len(argv) and _ENV_ASSIGN_RE.match(argv[idx]):
            idx += 1
    return argv[idx:]


def diagnose_desktop_shortcut(file_path: Path, check_trust: bool = True) -> ShortcutDiagnosis:
    """Inspect a .desktop shortcut for DING trust, permissions, DesktopAppInfo validity, and launchability."""
    issues: list[str] = []
    warnings: list[str] = []

    if not file_path.is_file():
        return ShortcutDiagnosis(file_path, False, "broken", [f"파일이 존재하지 않습니다: {file_path}"])

    data = _parse_desktop_file(file_path)
    if not data:
        return ShortcutDiagnosis(file_path, False, "broken", ["[Desktop Entry] 형식을 읽을 수 없습니다."])

    # File permissions (DING checks +x, not o+w, and parent dir not o+w)
    try:
        st = file_path.stat()
        if not os.access(file_path, os.X_OK):
            issues.append("실행 권한(+x) 없음")
        if bool(st.st_mode & stat.S_IWOTH):
            issues.append("기타 사용자 쓰기 권한(o+w)이 있어 GNOME DING이 실행을 차단함")
        parent_st = file_path.parent.stat()
        if check_trust and bool(parent_st.st_mode & stat.S_IWOTH) and not bool(parent_st.st_mode & stat.S_ISVTX):
            issues.append("바탕화면 폴더에 기타 사용자 쓰기 권한(o+w)이 있어 DING이 실행을 차단함")
    except OSError as exc:
        issues.append(f"권한 확인 실패: {exc}")

    entry_type = data.get("Type", "").strip()
    if entry_type not in ("Application", "Link"):
        issues.append(f"지원하지 않는 Type 값입니다: {entry_type or '(비어 있음)'}")

    if data.get("Hidden", "").lower() == "true":
        issues.append("Hidden=true로 설정되어 실행되지 않습니다")
    if data.get("NoDisplay", "").lower() == "true":
        warnings.append("NoDisplay=true 설정됨")

    # TryExec check
    try_exec = data.get("TryExec", "").strip()
    if try_exec and _resolve_binary(try_exec) is None:
        issues.append(f"TryExec 대상 실행 파일 없음: {try_exec}")

    if entry_type == "Application":
        exec_raw = data.get("Exec", "").strip()
        if not exec_raw:
            issues.append("Exec 명령이 비어 있습니다")
        else:
            bad_codes = _find_invalid_field_codes(exec_raw)
            if bad_codes:
                issues.append(f"이스케이프되지 않은 % 필드 코드 감지({', '.join(bad_codes)}) — URL/경로가 깨질 수 있음")

            argv = _parse_exec_argv(exec_raw)
            core = _strip_env_prefix(argv)
            if not core:
                issues.append("Exec에서 실행할 프로그램을 찾을 수 없습니다")
            else:
                exe_tok = core[0]
                if exe_tok.startswith("~"):
                    issues.append(f"Exec 경로에 확장되지 않은 '~'가 포함되어 실행 불가: {exe_tok}")
                exe_path = _resolve_binary(exe_tok)
                if exe_path is None:
                    issues.append(f"실행 파일을 찾을 수 없음: {exe_tok}")
                else:
                    exe_name = exe_path.name
                    if exe_name == "true":
                        issues.append("실제 앱을 실행하지 않는 더미(Exec=true) 바로가기입니다")
                    elif exe_name == "flatpak" and len(core) >= 3 and core[1] == "run":
                        app_id = next((a for a in core[2:] if not a.startswith("-")), "")
                        if app_id and not run_sync(["flatpak", "info", app_id], timeout=4).ok:
                            issues.append(f"Flatpak 앱이 설치되어 있지 않음: {app_id}")
                    elif exe_name in ("nautilus", "xdg-open") and len(core) >= 2:
                        target_arg = next((a for a in core[1:] if not a.startswith("-")), "")
                        if target_arg and "://" not in target_arg and not target_arg.startswith("mailto:"):
                            tp = Path(target_arg)
                            if tp.is_absolute() and not tp.exists():
                                issues.append(f"대상 폴더/파일이 존재하지 않음: {target_arg}")
                    elif exe_name.startswith("python") and len(core) >= 2:
                        script_arg = next((a for a in core[1:] if not a.startswith("-")), "")
                        if script_arg and script_arg.startswith("/") and not Path(script_arg).is_file():
                            issues.append(f"실행 스크립트 파일이 존재하지 않음: {script_arg}")
                    elif exe_name in ("ptyxis", "gnome-terminal", "kgx", "x-terminal-emulator", "xterm") and len(core) >= 3:
                        sep_idx = next((i for i, a in enumerate(core[1:], start=1) if a in ("--", "-e", "-x")), None)
                        if sep_idx is not None and sep_idx + 1 < len(core):
                            inner_bin = core[sep_idx + 1]
                            if _resolve_binary(inner_bin) is None:
                                issues.append(f"터미널 내부 실행 파일을 찾을 수 없음: {inner_bin}")
                    elif exe_name in ("sh", "bash") and len(core) >= 2 and core[1] != "-c":
                        script_arg = next((a for a in core[1:] if not a.startswith("-")), "")
                        if script_arg and script_arg.startswith("/") and not Path(script_arg).is_file():
                            issues.append(f"셸 스크립트 파일이 존재하지 않음: {script_arg}")

                    if antigravity.needs_no_sandbox(exe_path) and "--no-sandbox" not in core[1:]:
                        issues.append("Ubuntu AppArmor 제한으로 --no-sandbox 없이 실행 시 중단될 수 있음")

        # Validate using GioUnix.DesktopAppInfo (exact parser used by GNOME DING)
        app_info = _load_desktop_app_info(file_path)
        if app_info is None:
            issues.append("GNOME DesktopAppInfo 파싱 실패 (손상된 .desktop 파일 또는 실행 파일 없음)")

    # Check Icon file if absolute path
    icon_val = data.get("Icon", "").strip()
    if icon_val.startswith("/") and not Path(icon_val).exists():
        warnings.append(f"아이콘 파일 없음: {icon_val}")

    # Check GNOME DING metadata::trusted (only enforce inside actual Desktop dir or when GVFS reports False)
    if check_trust:
        trusted = _get_metadata_trusted(file_path)
        if trusted is False:
            # Verify GVFS metadata actually works in this directory (e.g., skip false negative in sandboxed /tmp)
            if file_path.parent.resolve() == get_desktop_dir().resolve():
                issues.append("실행 허용(metadata::trusted) 미설정 — '권한·신뢰 복구' 필요")
            else:
                warnings.append("metadata::trusted 미설정")

    if issues:
        return ShortcutDiagnosis(file_path, False, "broken", issues, warnings)
    if warnings:
        return ShortcutDiagnosis(file_path, True, "warning", [], warnings)
    return ShortcutDiagnosis(file_path, True, "ok", [], [])


def _normalize_url(target: str) -> str:
    clean = target.strip()
    if "://" not in clean and not clean.startswith("mailto:"):
        clean = "https://" + clean
    return clean


def _normalize_command_exec(target: str) -> tuple[bool, str, str]:
    clean = target.strip()
    if not clean:
        return False, "대상 명령어를 입력해 주세요.", ""

    # Direct file path (handles Korean/space paths cleanly)
    direct = Path(clean).expanduser()
    if direct.is_file():
        if not os.access(direct, os.X_OK):
            return False, f"실행 권한(+x)이 없는 파일입니다: {direct}", ""
        argv = antigravity.build_exec_argv(direct) if antigravity.needs_no_sandbox(direct) else [str(direct)]
        return True, "", format_desktop_exec_cmd(argv)

    # Shell operators or leading ENV=VAL -> wrap in `sh -c` so Exec= actually works
    if _SHELL_META_RE.search(clean) or _ENV_ASSIGN_RE.match(clean.split()[0]):
        sh_bin = shutil.which("sh") or "/bin/sh"
        return True, "", format_desktop_exec_cmd([sh_bin, "-c", clean])

    try:
        tokens = shlex.split(clean)
    except ValueError as exc:
        return False, f"명령어 따옴표 구문이 올바르지 않습니다: {exc}", ""
    if not tokens:
        return False, "대상 명령어를 입력해 주세요.", ""

    # Expand ~ in tokens (.desktop Exec= does NOT expand ~)
    expanded = [str(Path(tok).expanduser()) if (tok == "~" or tok.startswith("~/")) else tok for tok in tokens]
    exe = _resolve_binary(expanded[0])
    if exe is None:
        return False, f"실행할 명령을 찾을 수 없습니다: {expanded[0]}", ""

    if antigravity.needs_no_sandbox(exe) and "--no-sandbox" not in expanded[1:]:
        expanded.insert(1, "--no-sandbox")
    return True, "", format_desktop_exec_cmd(expanded)


def create_desktop_shortcut(
    name: str,
    kind: str,  # "command", "url", "folder"
    target: str,
    icon: str = "",
    comment: str = "",
    desktop_dir: Optional[Path] = None,
    terminal: bool = False,
    ensure_dir: bool = False,
    filename_override: Optional[str] = None,
    exec_argv: Optional[list[str]] = None,
) -> tuple[bool, str, Optional[Path]]:
    clean_name = name.strip()
    clean_target = target.strip()
    if not clean_name:
        return False, "바로가기 이름을 입력해 주세요.", None
    if not clean_target:
        return False, "대상 명령어, URL 또는 폴더 경로를 입력해 주세요.", None

    d_dir = desktop_dir or get_desktop_dir()
    existed = d_dir.exists()
    d_dir.mkdir(parents=True, exist_ok=True)
    if not existed:
        try:
            d_dir.chmod(0o755)
        except OSError:
            pass
    fname = filename_override if filename_override else f"{_sanitize_filename(clean_name)}.desktop"
    out_path = d_dir / fname

    if kind == "url":
        if not shutil.which("xdg-open"):
            return False, "xdg-open 명령을 찾을 수 없어 URL 바로가기를 실행할 수 없습니다.", None
        url = _normalize_url(clean_target)
        exec_line = format_desktop_exec_cmd(["xdg-open", url])
        default_icon = "web-browser"
    elif kind == "folder":
        folder_path = Path(clean_target).expanduser()
        if ensure_dir:
            try:
                folder_path.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                return False, f"대상 폴더 생성 실패: {exc}", None
        if not folder_path.is_dir():
            return False, f"대상 폴더가 존재하지 않습니다: {folder_path}", None
        opener = "nautilus" if shutil.which("nautilus") else ("xdg-open" if shutil.which("xdg-open") else "")
        if not opener:
            return False, "폴더를 열 파일 관리자(nautilus/xdg-open)를 찾을 수 없습니다.", None
        exec_line = format_desktop_exec_cmd([opener, str(folder_path)])
        default_icon = "folder"
    else:
        if exec_argv:
            exe = _resolve_binary(exec_argv[0])
            if exe is None:
                return False, f"실행할 명령을 찾을 수 없습니다: {exec_argv[0]}", None
            exec_line = format_desktop_exec_cmd(exec_argv)
        else:
            ok_cmd, err_cmd, exec_line = _normalize_command_exec(clean_target)
            if not ok_cmd:
                return False, err_cmd, None
        default_icon = "application-x-executable"

    icon_val = icon.strip() or default_icon
    content = (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        f"Name={clean_name}\n"
        f"Comment={comment.strip() or clean_name}\n"
        f"Exec={exec_line}\n"
        f"Icon={icon_val}\n"
        f"Terminal={'true' if terminal else 'false'}\n"
        "StartupNotify=true\n"
    )
    try:
        if out_path.is_symlink():
            out_path.unlink()
        out_path.write_text(content, encoding="utf-8")
        _mark_trusted(out_path)
    except OSError as exc:
        return False, f"바탕화면 아이콘 생성 실패: {exc}", None

    diag = diagnose_desktop_shortcut(out_path, check_trust=False)
    if not diag.ok:
        return False, f"바탕화면 아이콘 생성은 되었으나 실행 검증 실패: {diag.summary}", out_path
    return True, f"바탕화면 아이콘 생성 완료: {out_path.name}", out_path


def _patch_desktop_exec_no_sandbox(desktop_file: Path) -> bool:
    """Ensure local Electron desktop entry includes --no-sandbox when Ubuntu AppArmor blocks userns."""
    data = _parse_desktop_file(desktop_file)
    if not data:
        return False
    exec_raw = data.get("Exec", "").strip()
    if not exec_raw or "--no-sandbox" in exec_raw:
        return False
    argv = _parse_exec_argv(exec_raw)
    core = _strip_env_prefix(argv)
    if not core:
        return False
    exe_path = _resolve_binary(core[0])
    if not antigravity.needs_no_sandbox(exe_path):
        return False

    lines = desktop_file.read_text(encoding="utf-8", errors="ignore").splitlines()
    new_lines: list[str] = []
    in_main = False
    patched = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("["):
            in_main = stripped == "[Desktop Entry]"
            new_lines.append(line)
            continue
        if in_main and stripped.startswith("Exec=") and not patched:
            # Preserve trailing field code if present
            suffix = ""
            for fc in ("%F", "%f", "%U", "%u"):
                if exec_raw.endswith(f" {fc}"):
                    suffix = fc
                    break
            new_argv = [str(exe_path), "--no-sandbox", *core[1:]]
            new_lines.append(f"Exec={format_desktop_exec_cmd(new_argv, suffix=suffix)}")
            patched = True
        else:
            new_lines.append(line)
    if patched:
        desktop_file.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    return patched


def copy_app_to_desktop(src_desktop: Path, desktop_dir: Optional[Path] = None) -> tuple[bool, str, Optional[Path]]:
    if not src_desktop.is_file():
        return False, f"앱 바로가기 파일을 찾을 수 없습니다: {src_desktop}", None
    src_data = _parse_desktop_file(src_desktop)
    if not src_data:
        return False, f"올바른 .desktop 파일이 아닙니다: {src_desktop.name}", None
    if src_data.get("Hidden", "").lower() == "true":
        return False, f"숨김 처리된(Hidden) 바로가기는 복사할 수 없습니다: {src_desktop.name}", None

    d_dir = desktop_dir or get_desktop_dir()
    existed = d_dir.exists()
    d_dir.mkdir(parents=True, exist_ok=True)
    if not existed:
        try:
            d_dir.chmod(0o755)
        except OSError:
            pass
    dest = d_dir / src_desktop.name
    try:
        if dest.exists() or dest.is_symlink():
            dest.unlink()
        shutil.copy2(src_desktop, dest)
        _patch_desktop_exec_no_sandbox(dest)
        _mark_trusted(dest)
    except OSError as exc:
        return False, f"바탕화면 복사 실패: {exc}", None

    diag = diagnose_desktop_shortcut(dest, check_trust=False)
    if not diag.ok:
        return False, f"바탕화면 아이콘 복사 완료({dest.name})했으나 실행 문제 감지: {diag.summary}", dest
    return True, f"바탕화면 아이콘 추가 완료: {dest.name}", dest


def list_desktop_shortcuts(desktop_dir: Optional[Path] = None) -> list[DesktopShortcut]:
    d_dir = desktop_dir or get_desktop_dir()
    if not d_dir.is_dir():
        return []
    items: list[DesktopShortcut] = []
    for p in sorted(d_dir.glob("*.desktop")):
        data = _parse_desktop_file(p)
        if not data:
            items.append(DesktopShortcut(file_path=p, name=p.stem, exec_cmd="", icon="", entry_type="Broken"))
            continue
        items.append(
            DesktopShortcut(
                file_path=p,
                name=data.get("Name[ko]") or data.get("Name") or p.stem,
                exec_cmd=data.get("Exec") or data.get("URL") or "",
                icon=data.get("Icon", ""),
                entry_type=data.get("Type", "Application"),
                terminal=data.get("Terminal", "").lower() == "true",
            )
        )
    return items


def remove_desktop_shortcut(file_path: Path) -> tuple[bool, str]:
    if not file_path.exists():
        return False, "이미 삭제된 파일입니다."
    try:
        file_path.unlink()
        return True, f"바탕화면 아이콘 삭제 완료: {file_path.name}"
    except OSError as exc:
        return False, f"삭제 실패: {exc}"


def repair_desktop_shortcut(file_path: Path) -> tuple[bool, str]:
    """Repair permissions (+x, o-w), parent dir o-w, AppArmor --no-sandbox, and DING metadata::trusted."""
    if not file_path.is_file():
        return False, f"파일을 찾을 수 없습니다: {file_path}"
    actions: list[str] = []
    try:
        parent_mode = file_path.parent.stat().st_mode
        if bool(parent_mode & stat.S_IWOTH):
            file_path.parent.chmod(parent_mode & ~stat.S_IWOTH)
            actions.append("바탕화면 폴더 권한 정리(o-w)")
        if _patch_desktop_exec_no_sandbox(file_path):
            actions.append("--no-sandbox 적용")
        gio_ok, err = _mark_trusted(file_path)
        actions.append("실행 권한(0755)")
        if gio_ok:
            actions.append("DING 신뢰(metadata::trusted=true)")
        elif err:
            actions.append(f"신뢰 설정 경고({err})")
    except OSError as exc:
        return False, f"복구 실패: {exc}"

    diag = diagnose_desktop_shortcut(file_path, check_trust=True)
    if diag.ok:
        return True, f"복구 완료 ({', '.join(actions)}): {file_path.name}"
    return False, f"권한/신뢰 적용 후에도 실행 불가 ({diag.summary})"


def launch_desktop_shortcut(file_path: Path) -> tuple[bool, str]:
    """Launch a .desktop shortcut using GioUnix.DesktopAppInfo (same path as GNOME DING) with diagnostics."""
    diag = diagnose_desktop_shortcut(file_path, check_trust=False)
    if not diag.ok:
        return False, f"실행 불가: {diag.summary}"

    app_info = _load_desktop_app_info(file_path)
    if app_info not in (None, False):
        try:
            ok = app_info.launch_uris([], None)  # type: ignore[attr-defined]
            if ok:
                return True, f"바탕화면 아이콘 실행 성공: {file_path.name}"
        except Exception as exc:
            return False, f"DesktopAppInfo 실행 실패: {exc}"

    data = _parse_desktop_file(file_path) or {}
    argv = _parse_exec_argv(data.get("Exec", ""))
    if not argv:
        return False, "실행 명령이 비어 있습니다."
    if data.get("Terminal", "").lower() == "true":
        argv = taskmgr._terminal_prefix().split() + argv
    ok = launch_detached(argv)
    return (True, f"실행 성공: {file_path.name}") if ok else (False, f"프로세스 실행 실패: {' '.join(argv)}")


def list_installed_apps() -> list[InstalledApp]:
    search_dirs = [
        Path.home() / ".local" / "share" / "applications",
        Path("/usr/share/applications"),
        Path("/var/lib/snapd/desktop/applications"),
        Path("/var/lib/flatpak/exports/share/applications"),
    ]
    seen: set[str] = set()
    apps: list[InstalledApp] = []
    for sdir in search_dirs:
        if not sdir.is_dir():
            continue
        for p in sorted(sdir.glob("*.desktop")):
            data = _parse_desktop_file(p)
            if not data:
                continue
            if data.get("NoDisplay", "").lower() == "true" or data.get("Hidden", "").lower() == "true":
                continue
            name = data.get("Name[ko]") or data.get("Name")
            exec_cmd = data.get("Exec")
            if not name or not exec_cmd:
                continue
            core = _strip_env_prefix(_parse_exec_argv(exec_cmd))
            if not core or _resolve_binary(core[0]) is None or Path(core[0]).name == "true":
                continue
            try_exec = data.get("TryExec", "").strip()
            if try_exec and _resolve_binary(try_exec) is None:
                continue
            key = f"{name.lower()}::{p.name}"
            if key in seen:
                continue
            seen.add(key)
            apps.append(InstalledApp(desktop_path=p, name=name, exec_cmd=exec_cmd, icon=data.get("Icon", "")))
    apps.sort(key=lambda a: a.name.lower())
    return apps


def _find_first_desktop(*filenames: str) -> Optional[Path]:
    dirs = (
        Path.home() / ".local" / "share" / "applications",
        Path("/usr/share/applications"),
        Path("/var/lib/snapd/desktop/applications"),
        Path("/var/lib/flatpak/exports/share/applications"),
    )
    for fname in filenames:
        for d in dirs:
            cand = d / fname
            if cand.is_file():
                return cand
    return None


def _create_antigravity_preset(product: str, desktop_dir: Optional[Path] = None) -> tuple[bool, str, Optional[Path]]:
    spec = antigravity.get_product(product)
    st = antigravity.get_status(product=spec.key)
    if not st.installed:
        return False, f"{spec.display_name}이(가) 설치되어 있지 않습니다. '{spec.display_name}' 메뉴에서 먼저 설치해 주세요.", None

    if st.desktop_entry and st.desktop_entry.is_file():
        ok, msg, dest = copy_app_to_desktop(st.desktop_entry, desktop_dir=desktop_dir)
        if ok:
            return ok, msg, dest

    if st.executable_path and st.executable_path.exists():
        argv = antigravity.build_exec_argv(st.executable_path)
        icon_val = str(st.icon_path) if st.icon_path else "applications-development"
        return create_desktop_shortcut(
            name=spec.desktop_name_ko,
            kind="command",
            target=str(st.executable_path),
            icon=icon_val,
            comment=spec.comment,
            desktop_dir=desktop_dir,
            filename_override=f"antigravity-{spec.key}.desktop",
            exec_argv=argv,
        )
    return False, f"{spec.display_name} 실행 파일을 찾을 수 없습니다.", None


def create_taskmgr_preset(
    target_key: Optional[str] = None,
    desktop_dir: Optional[Path] = None,
) -> tuple[bool, str, Optional[Path]]:
    key = target_key
    if not key:
        st = taskmgr.get_status()
        key = taskmgr.target_key_from_command(st.shortcut_command) if st.shortcut_enabled else taskmgr.default_system_monitor_key()

    # Auto-fallback between gnome-system-monitor (24.04) and resources (26.04)
    if key == "gnome_system_monitor" and not shutil.which("gnome-system-monitor") and shutil.which("resources"):
        key = "resources"
    elif key == "resources" and not shutil.which("resources") and shutil.which("gnome-system-monitor"):
        key = "gnome_system_monitor"

    if key == "resources":
        if not shutil.which("resources"):
            return False, "리소스(resources) 앱이 설치되어 있지 않습니다.", None
        src = _find_first_desktop("net.nokyan.Resources.desktop")
        if src:
            return copy_app_to_desktop(src, desktop_dir=desktop_dir)
        return create_desktop_shortcut(
            name="리소스 (작업관리자)",
            kind="command",
            target="resources",
            icon="net.nokyan.Resources",
            comment="Ubuntu 시스템 리소스 및 작업관리자",
            desktop_dir=desktop_dir,
        )

    if key == "gnome_system_monitor":
        if not shutil.which("gnome-system-monitor"):
            return False, "시스템 감시(gnome-system-monitor)가 설치되어 있지 않습니다.", None
        src = _find_first_desktop("org.gnome.SystemMonitor.desktop", "gnome-system-monitor.desktop")
        if src:
            return copy_app_to_desktop(src, desktop_dir=desktop_dir)
        return create_desktop_shortcut(
            name="시스템 감시 (작업관리자)",
            kind="command",
            target="gnome-system-monitor",
            icon="utilities-system-monitor",
            comment="GNOME 시스템 감시 실행",
            desktop_dir=desktop_dir,
        )

    if key == "mission_center":
        if not taskmgr._is_flatpak_installed(taskmgr.MISSION_CENTER_FLATPAK_ID):
            return False, "Mission Center(Flatpak)가 설치되어 있지 않습니다.", None
        src = _find_first_desktop(f"{taskmgr.MISSION_CENTER_FLATPAK_ID}.desktop")
        if src:
            return copy_app_to_desktop(src, desktop_dir=desktop_dir)
        return create_desktop_shortcut(
            name="Mission Center (작업관리자)",
            kind="command",
            target=taskmgr.target_command_for("mission_center"),
            icon="utilities-system-monitor",
            comment="Mission Center 작업관리자 실행",
            desktop_dir=desktop_dir,
        )

    if key in ("btop", "htop"):
        if not shutil.which(key):
            return False, f"{key}가 설치되어 있지 않습니다.", None
        return create_desktop_shortcut(
            name=f"{key} (작업관리자)",
            kind="command",
            target=taskmgr.target_command_for(key),
            icon=key if shutil.which(key) else "utilities-terminal",
            comment=f"{key} 터미널 시스템 모니터 실행",
            desktop_dir=desktop_dir,
            terminal=False,
        )

    return False, f"알 수 없는 작업관리자 대상입니다: {key}", None


def create_quick_preset(
    preset_key: str,
    desktop_dir: Optional[Path] = None,
    mount_dir: Optional[Path] = None,
    taskmgr_target: Optional[str] = None,
) -> tuple[bool, str, Optional[Path]]:
    if preset_key == "addon":
        app_script = (PROJECT_ROOT / "gnome_addon_app.py").resolve()
        icon_svg = (PROJECT_ROOT / "assets" / "gnome-addon.svg").resolve()
        installed_bin = shutil.which("gnome-addon")
        matches_installed = False
        if installed_bin:
            try:
                matches_installed = Path(installed_bin).resolve() == app_script
            except OSError:
                matches_installed = False

        if installed_bin and matches_installed:
            src = _find_first_desktop("gnome-addon.desktop")
            if src:
                return copy_app_to_desktop(src, desktop_dir=desktop_dir)
            return create_desktop_shortcut(
                name="우분투 그놈 애드온",
                kind="command",
                target="gnome-addon",
                icon="gnome-addon",
                comment="Ubuntu GNOME 통합 유틸리티 애드온",
                desktop_dir=desktop_dir,
            )
        py = shutil.which("python3") or sys.executable or "/usr/bin/python3"
        return create_desktop_shortcut(
            name="우분투 그놈 애드온",
            kind="command",
            target=str(app_script),
            icon=str(icon_svg) if icon_svg.is_file() else "gnome-addon",
            comment="Ubuntu GNOME 통합 유틸리티 애드온",
            desktop_dir=desktop_dir,
            filename_override="gnome-addon.desktop",
            exec_argv=[py, str(app_script)],
        )

    if preset_key == "chrome":
        src = _find_first_desktop("google-chrome.desktop", "com.google.Chrome.desktop")
        if src:
            return copy_app_to_desktop(src, desktop_dir=desktop_dir)
        chrome_bin = shutil.which("google-chrome-stable") or shutil.which("google-chrome")
        if chrome_bin:
            return create_desktop_shortcut(
                name="Google Chrome",
                kind="command",
                target=chrome_bin,
                icon="google-chrome",
                comment="Google Chrome 웹 브라우저",
                desktop_dir=desktop_dir,
            )
        return False, "Google Chrome이 설치되어 있지 않습니다.", None

    if preset_key == "whale":
        src = _find_first_desktop("naver-whale.desktop", "naver-whale-stable.desktop")
        if src:
            return copy_app_to_desktop(src, desktop_dir=desktop_dir)
        whale_bin = shutil.which("naver-whale-stable") or shutil.which("naver-whale")
        if whale_bin:
            return create_desktop_shortcut(
                name="Naver Whale",
                kind="command",
                target=whale_bin,
                icon="naver-whale",
                comment="Naver Whale 웹 브라우저",
                desktop_dir=desktop_dir,
            )
        return False, "Naver Whale이 설치되어 있지 않습니다.", None

    if preset_key == "antigravity_app":
        return _create_antigravity_preset("app", desktop_dir=desktop_dir)

    if preset_key in ("antigravity_ide", "antigravity"):
        return _create_antigravity_preset("ide", desktop_dir=desktop_dir)

    if preset_key == "gdrive":
        st = gdrive.get_status()
        target_dir = (mount_dir or st.mount_dir or gdrive.DEFAULT_MOUNT_DIR).expanduser()
        ok, msg, out_p = create_desktop_shortcut(
            name="Google Drive",
            kind="folder",
            target=str(target_dir),
            icon="folder-remote",
            comment="Google Drive 마운트 폴더 열기",
            desktop_dir=desktop_dir,
            ensure_dir=True,
        )
        if ok and not st.mounted:
            msg += " (안내: 현재 Google Drive 마운트 해제 상태이므로 Google Drive 메뉴에서 연결하세요)"
        return ok, msg, out_p

    if preset_key == "remote":
        return create_desktop_shortcut(
            name="Chrome 원격 데스크톱",
            kind="url",
            target=remote_desktop.CRD_ACCESS_URL,
            icon="preferences-desktop-remote-desktop",
            comment="Chrome 원격 데스크톱 접속 페이지 열기",
            desktop_dir=desktop_dir,
        )

    if preset_key == "taskmgr":
        return create_taskmgr_preset(target_key=taskmgr_target, desktop_dir=desktop_dir)

    if preset_key == "monitor":
        script_path = monitor.MONITOR_SCRIPT.resolve()
        if not script_path.is_file():
            return False, f"시스템 모니터 스크립트를 찾을 수 없습니다: {script_path}", None
        py = shutil.which("python3") or sys.executable or "/usr/bin/python3"
        return create_desktop_shortcut(
            name="시스템 모니터 위젯",
            kind="command",
            target=str(script_path),
            icon="utilities-system-monitor",
            comment="CPU·메모리·배터리 실시간 상태 위젯 실행",
            desktop_dir=desktop_dir,
            exec_argv=[py, str(script_path)],
        )

    return False, f"알 수 없는 프리셋입니다: {preset_key}", None


def open_desktop_folder(desktop_dir: Optional[Path] = None) -> bool:
    d_dir = desktop_dir or get_desktop_dir()
    opener = shutil.which("nautilus") or shutil.which("xdg-open")
    return launch_detached([opener, str(d_dir)]) if opener else False
