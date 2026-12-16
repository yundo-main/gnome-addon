#!/usr/bin/env python3
"""Korean/developer font installer and Ubuntu GNOME font preset manager."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .runner import build_privileged_cmd, launch_detached, run_sync

USER_FONTS_DIR = Path.home() / ".local" / "share" / "fonts"
FONT_EXTS = (".ttf", ".otf", ".ttc")

GNOME_INTERFACE_SCHEMA = "org.gnome.desktop.interface"
GNOME_WM_SCHEMA = "org.gnome.desktop.wm.preferences"


@dataclass(frozen=True)
class FontSpec:
    font_id: str
    display_name: str
    family_check: str
    source_kind: str  # "github_zip" or "apt"
    source_target: str
    category: str
    description: str


@dataclass
class FontStatus:
    spec: FontSpec
    installed: bool


@dataclass
class GnomeFontSettings:
    ui_font: str
    doc_font: str
    mono_font: str
    title_font: str


FONT_CATALOG: tuple[FontSpec, ...] = (
    FontSpec("pretendard", "Pretendard (프리텐다드)", "Pretendard", "github_zip", "orioncactus/pretendard", "한글 UI", "깔끔한 한글·영문 모던 고딕 (GitHub 최신)"),
    FontSpec("d2coding", "D2Coding (네이버 개발자 코딩 폰트)", "D2Coding", "github_zip", "naver/d2codingfont", "코딩", "한글·영문 고정폭 개발자 폰트 (GitHub 최신)"),
    FontSpec("nanum", "나눔글꼴 (나눔고딕·나눔바른고딕)", "NanumGothic", "apt", "fonts-nanum", "한글 UI", "Ubuntu 공식 저장소 나눔글꼴 세트"),
    FontSpec("nanum_coding", "나눔고딕코딩 (NanumGothicCoding)", "NanumGothicCoding", "apt", "fonts-nanum-coding", "코딩", "한글 지원 고정폭 코딩 폰트"),
    FontSpec("noto_cjk", "본고딕 (Noto Sans CJK KR)", "Noto Sans CJK KR", "apt", "fonts-noto-cjk", "한글 UI", "Google/Adobe 표준 한중일 고딕"),
    FontSpec("jetbrains_mono", "JetBrains Mono", "JetBrains Mono", "apt", "fonts-jetbrains-mono", "코딩", "개발자용 리가처 지원 영문 코딩 폰트"),
    FontSpec("firacode", "Fira Code", "Fira Code", "apt", "fonts-firacode", "코딩", "프로그래밍 합자(Ligature) 지원 영문 코딩 폰트"),
)

FONT_PRESETS: tuple[tuple[str, str, str, str], ...] = (
    ("pretendard_d2", "Pretendard + D2Coding (추천)", "Pretendard", "D2Coding"),
    ("noto_d2", "Noto Sans CJK KR + D2Coding", "Noto Sans CJK KR", "D2Coding"),
    ("nanum_coding", "나눔고딕 + 나눔고딕코딩", "NanumGothic", "NanumGothicCoding"),
    ("ubuntu_default", "Ubuntu 기본 폰트 복원", "", ""),
)


def list_installed_families() -> set[str]:
    if not shutil.which("fc-list"):
        return set()
    res = run_sync(["fc-list", ":", "family"], timeout=10)
    if not res.ok:
        return set()
    fams: set[str] = set()
    for line in res.stdout.splitlines():
        for part in line.split(","):
            clean = part.strip()
            if clean:
                fams.add(clean.lower())
    return fams


def get_catalog_statuses() -> list[FontStatus]:
    fams = list_installed_families()
    out: list[FontStatus] = []
    for spec in FONT_CATALOG:
        key = spec.family_check.lower()
        found = any(key in f for f in fams)
        if not found and spec.source_kind == "apt":
            pkg = run_sync(["dpkg-query", "-W", "-f=${Status}", spec.source_target])
            found = pkg.ok and "ok installed" in pkg.stdout
        out.append(FontStatus(spec=spec, installed=found))
    return out


def _gsettings_get_str(schema: str, key: str, default: str = "") -> str:
    res = run_sync(["gsettings", "get", schema, key])
    if not res.ok:
        return default
    raw = res.stdout.strip()
    return raw[1:-1] if len(raw) >= 2 and raw[0] == "'" and raw[-1] == "'" else raw


def get_gnome_font_settings() -> GnomeFontSettings:
    return GnomeFontSettings(
        ui_font=_gsettings_get_str(GNOME_INTERFACE_SCHEMA, "font-name", "Ubuntu 11"),
        doc_font=_gsettings_get_str(GNOME_INTERFACE_SCHEMA, "document-font-name", "Sans 11"),
        mono_font=_gsettings_get_str(GNOME_INTERFACE_SCHEMA, "monospace-font-name", "Ubuntu Sans Mono 13"),
        title_font=_gsettings_get_str(GNOME_WM_SCHEMA, "titlebar-font", "Ubuntu Bold 11"),
    )


def apply_gnome_fonts(ui_family: str, mono_family: str, size: int = 11) -> tuple[bool, str]:
    sz = max(8, min(20, int(size)))
    if not ui_family and not mono_family:
        for schema, key in (
            (GNOME_INTERFACE_SCHEMA, "font-name"),
            (GNOME_INTERFACE_SCHEMA, "document-font-name"),
            (GNOME_INTERFACE_SCHEMA, "monospace-font-name"),
            (GNOME_WM_SCHEMA, "titlebar-font"),
        ):
            run_sync(["gsettings", "reset", schema, key])
        return True, "GNOME 폰트 설정을 Ubuntu 기본값으로 복원했습니다."

    ops = [
        (GNOME_INTERFACE_SCHEMA, "font-name", f"{ui_family} {sz}"),
        (GNOME_INTERFACE_SCHEMA, "document-font-name", f"{ui_family} {sz}"),
        (GNOME_INTERFACE_SCHEMA, "monospace-font-name", f"{mono_family} {sz}"),
        (GNOME_WM_SCHEMA, "titlebar-font", f"{ui_family} Bold {sz}"),
    ]
    for schema, key, val in ops:
        res = run_sync(["gsettings", "set", schema, key, val])
        if not res.ok:
            return False, f"GNOME 폰트 적용 실패 ({key}): {res.stderr.strip()}"
    return True, f"GNOME 폰트 프리셋 적용 완료: UI={ui_family} {sz}, 고정폭={mono_family} {sz}"


def refresh_font_cache() -> tuple[bool, str]:
    if not shutil.which("fc-cache"):
        return False, "fc-cache 명령을 찾을 수 없습니다."
    res = run_sync(["fc-cache", "-f"], timeout=30)
    return (True, "폰트 캐시(fc-cache -f)를 갱신했습니다.") if res.ok else (False, res.stderr.strip())


def select_github_zip_asset(release_json: dict) -> Optional[tuple[str, str]]:
    assets = release_json.get("assets", [])
    if not isinstance(assets, list):
        return None
    zips = [
        (str(a.get("name", "")), str(a.get("browser_download_url", "")))
        for a in assets
        if str(a.get("name", "")).lower().endswith(".zip") and a.get("browser_download_url")
    ]
    if not zips:
        return None
    for name, url in zips:
        low = name.lower()
        if "subset" not in low and "web" not in low:
            return name, url
    return zips[0]


def extract_fonts_from_zip(zip_path: Path, dest_dir: Path) -> int:
    dest_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            if member.is_dir():
                continue
            low = member.filename.lower()
            if "__macosx" in low or not low.endswith(FONT_EXTS):
                continue
            if "variable" in low and "pretendard" in low:
                continue
            base = Path(member.filename).name
            if not base or base.startswith("."):
                continue
            target = dest_dir / base
            with zf.open(member, "r") as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
            count += 1
    return count


def install_github_font(spec: FontSpec, fonts_root: Path = USER_FONTS_DIR) -> tuple[bool, str]:
    api_url = f"https://api.github.com/repos/{spec.source_target}/releases/latest"
    req = urllib.request.Request(api_url, headers={"User-Agent": "gnome-addon/0.1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            release_data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        return False, f"GitHub 릴리스 조회 실패: {exc}"

    picked = select_github_zip_asset(release_data)
    if not picked:
        return False, f"{spec.display_name} 릴리스에서 ZIP 파일을 찾지 못했습니다."
    asset_name, dl_url = picked

    with tempfile.TemporaryDirectory(prefix="gnome-addon-font-") as tmp:
        zip_path = Path(tmp) / asset_name
        try:
            dl_req = urllib.request.Request(dl_url, headers={"User-Agent": "gnome-addon/0.1.0"})
            with urllib.request.urlopen(dl_req, timeout=60) as resp, open(zip_path, "wb") as out:
                shutil.copyfileobj(resp, out)
        except Exception as exc:
            return False, f"폰트 ZIP 다운로드 실패: {exc}"

        dest_dir = fonts_root / spec.font_id
        if dest_dir.exists():
            shutil.rmtree(dest_dir)
        count = extract_fonts_from_zip(zip_path, dest_dir)
        if count == 0:
            return False, "압축 파일에서 설치 가능한 폰트(.ttf/.otf/.ttc)를 찾지 못했습니다."
    refresh_font_cache()
    return True, f"{spec.display_name} 설치 완료 ({count}개 파일 → {fonts_root / spec.font_id})"


def remove_github_font(spec: FontSpec, fonts_root: Path = USER_FONTS_DIR) -> tuple[bool, str]:
    dest_dir = fonts_root / spec.font_id
    if dest_dir.exists():
        shutil.rmtree(dest_dir, ignore_errors=True)
        refresh_font_cache()
        return True, f"{spec.display_name} 폰트를 제거했습니다."
    return False, f"제거할 사용자 폰트 폴더가 없습니다: {dest_dir}"


def install_local_fonts(source_path: Path, fonts_root: Path = USER_FONTS_DIR) -> tuple[bool, str]:
    src = source_path.expanduser().resolve()
    if not src.exists():
        return False, f"경로를 찾을 수 없습니다: {src}"
    dest_dir = fonts_root / "local-custom"
    dest_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    if src.is_file() and src.suffix.lower() == ".zip":
        count = extract_fonts_from_zip(src, dest_dir)
    elif src.is_file() and src.suffix.lower() in FONT_EXTS:
        shutil.copy2(src, dest_dir / src.name)
        count = 1
    elif src.is_dir():
        for f in src.rglob("*"):
            if f.is_file() and f.suffix.lower() in FONT_EXTS:
                shutil.copy2(f, dest_dir / f.name)
                count += 1
    if count == 0:
        return False, "설치할 폰트 파일(.ttf/.otf/.ttc/.zip)을 찾지 못했습니다."
    refresh_font_cache()
    return True, f"로컬 폰트 {count}개 설치 완료: {dest_dir}"


def build_install_apt_font_cmd(pkg_name: str) -> list[str]:
    return build_privileged_cmd("install-apt-pkg", pkg_name)


def build_remove_apt_font_cmd(pkg_name: str) -> list[str]:
    return build_privileged_cmd("remove-apt-package", pkg_name)


def open_user_fonts_folder(fonts_root: Path = USER_FONTS_DIR) -> bool:
    fonts_root.mkdir(parents=True, exist_ok=True)
    opener = shutil.which("nautilus") or shutil.which("xdg-open")
    return launch_detached([opener, str(fonts_root)]) if opener else False
