#!/usr/bin/env python3
"""Tabs 4 & 5: Separated Antigravity App and Antigravity IDE local installers."""

from __future__ import annotations

import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from .. import antigravity, desktop_icons
from .widgets import ActionRow, HelpBanner, LogConsole, PageBox, RowBox, StatusRow


def _build_antigravity_product_tab(product: str) -> PageBox:
    spec = antigravity.get_product(product)
    preset_key = f"antigravity_{spec.key}"

    if spec.key == "app":
        summary = "Antigravity 앱(데스크톱 앱)의 로컬 설치 파일(.deb, .tar.gz, .zip, .AppImage)이나 압축 해제 폴더를 설치·등록합니다."
        details = (
            f"• .deb 파일은 관리자 권한(pkexec)으로 시스템 설치되며, .tar.*/.zip/AppImage/폴더는 {spec.local_install_dir}에 독립 설치됩니다.\n"
            "• Antigravity IDE와 설치 경로·앱 메뉴(.desktop)·바탕화면 아이콘이 완전히 분리되어 충돌 없이 함께 사용할 수 있습니다.\n"
            "• Ubuntu 24.04/26.04 AppArmor 제한 환경에서 로컬 Electron/AppImage 실행 시 --no-sandbox를 자동 반영합니다."
        )
    else:
        summary = "Antigravity IDE의 로컬 설치 파일(.deb, .tar.gz, .zip, .AppImage)이나 압축 해제 폴더를 설치·등록합니다."
        details = (
            f"• .deb 파일은 관리자 권한(pkexec)으로 시스템 설치되며, .tar.*/.zip/AppImage/폴더는 {spec.local_install_dir}에 독립 설치됩니다.\n"
            "• Antigravity 앱과 설치 경로·앱 메뉴(.desktop)·바탕화면 아이콘이 완전히 분리되어 충돌 없이 함께 사용할 수 있습니다.\n"
            "• Ubuntu 24.04/26.04 AppArmor 제한 환경에서 로컬 Electron/AppImage 실행 시 --no-sandbox를 자동 반영합니다."
        )

    page = PageBox()
    page.pack_start(HelpBanner(summary, details), False, True, 0)
    log = LogConsole(f"{spec.display_name} 설치 로그", height=120)

    st_sec = page.add_section(f"{spec.display_name} 설치 상태")
    st_row = StatusRow("설치 여부")
    path_row = StatusRow("실행 경로")
    desk_row = StatusRow("앱 메뉴 바로가기")
    st_sec.add_row(st_row)
    st_sec.add_row(path_row)
    st_sec.add_row(desk_row)

    src_sec = page.add_section("로컬 파일 / 폴더에서 설치")
    path_box = RowBox()
    src_entry = Gtk.Entry()
    src_entry.set_placeholder_text(f"{spec.display_name} .deb / .tar.gz / .zip / .AppImage 또는 폴더 경로")
    pick_file_btn = Gtk.Button(label="파일 선택")
    pick_dir_btn = Gtk.Button(label="폴더 선택")
    path_box.pack_start(src_entry, True, True, 0)
    path_box.pack_start(pick_file_btn, False, False, 0)
    path_box.pack_start(pick_dir_btn, False, False, 0)
    src_sec.add_row(path_box)

    act = ActionRow("설치 · 실행 · 바탕화면 아이콘", "설치 후 GNOME 앱 메뉴 등록 및 바탕화면 바로가기 생성을 지원합니다.")
    install_btn = Gtk.Button(label="설치")
    install_btn.get_style_context().add_class("suggested-action")
    launch_btn = Gtk.Button(label="실행")
    desktop_btn = Gtk.Button(label="바탕화면 아이콘")
    remove_btn = Gtk.Button(label="로컬 제거")
    remove_btn.get_style_context().add_class("destructive-action")
    for b in (install_btn, launch_btn, desktop_btn, remove_btn):
        act.add_action(b)
    src_sec.add_row(act)

    page.pack_start(log, False, True, 0)

    def refresh(*_args) -> None:
        st = antigravity.get_status(product=spec.key)
        if st.installed:
            sandbox_tag = " · --no-sandbox" if st.needs_no_sandbox else ""
            st_row.set_value(
                f"<span foreground='#2ec27e'><b>설치됨 ({st.install_kind}{sandbox_tag})</b></span>",
                markup=True,
            )
            path_row.set_value(str(st.executable_path or "-"))
        else:
            st_row.set_value("<span foreground='#888888'>미설치</span>", markup=True)
            path_row.set_value("-")
        desk_row.set_value(str(st.desktop_entry) if st.desktop_entry else "-")
        launch_btn.set_sensitive(st.installed)
        desktop_btn.set_sensitive(st.installed)
        remove_btn.set_sensitive(st.install_kind == "local")

    def pick_path(action: Gtk.FileChooserAction, title: str) -> None:
        top = page.get_toplevel()
        dlg = Gtk.FileChooserDialog(
            title=title,
            transient_for=top if isinstance(top, Gtk.Window) else None,
            action=action,
            buttons=("취소", Gtk.ResponseType.CANCEL, "선택", Gtk.ResponseType.ACCEPT),
        )
        if dlg.run() == Gtk.ResponseType.ACCEPT and dlg.get_filename():
            src_entry.set_text(dlg.get_filename())
        dlg.destroy()

    def on_install(*_args) -> None:
        raw = src_entry.get_text().strip()
        if not raw:
            log.log_line("[오류] 먼저 설치할 파일이나 폴더를 선택해 주세요.")
            return
        p = Path(raw).expanduser()
        if p.is_file() and p.suffix.lower() == ".deb":
            log.run_command(
                antigravity.build_install_deb_cmd(p),
                f"{spec.display_name} (.deb) 설치",
                on_complete=lambda _rc: refresh(),
                disable_widgets=[install_btn, remove_btn],
            )
            return

        install_btn.set_sensitive(False)
        log.log_line(f"[진행] {spec.display_name} 로컬 설치 시작: {p}")

        def _worker() -> None:
            ok, msg = antigravity.install_local_source(p, product=spec.key)
            GLib.idle_add(lambda: (log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}"), install_btn.set_sensitive(True), refresh(), False)[3])

        threading.Thread(target=_worker, daemon=True).start()

    def on_create_desktop(*_args) -> None:
        ok, msg, _p = desktop_icons.create_quick_preset(preset_key)
        log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")

    pick_file_btn.connect("clicked", lambda *_: pick_path(Gtk.FileChooserAction.OPEN, f"{spec.display_name} 설치 파일 선택"))
    pick_dir_btn.connect("clicked", lambda *_: pick_path(Gtk.FileChooserAction.SELECT_FOLDER, f"{spec.display_name} 설치 폴더 선택"))
    install_btn.connect("clicked", on_install)
    launch_btn.connect(
        "clicked",
        lambda *_: log.log_line(
            f"[실행] {spec.display_name}" if antigravity.launch_antigravity(product=spec.key) else f"[오류] {spec.display_name} 실행 실패"
        ),
    )
    desktop_btn.connect("clicked", on_create_desktop)
    remove_btn.connect("clicked", lambda *_: (log.log_line(antigravity.uninstall_local(product=spec.key)[1]), refresh()))

    refresh()
    return page


def build_antigravity_app_tab() -> PageBox:
    return _build_antigravity_product_tab("app")


def build_antigravity_ide_tab() -> PageBox:
    return _build_antigravity_product_tab("ide")


# Backward-compatible alias
build_antigravity_tab = build_antigravity_ide_tab
