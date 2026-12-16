#!/usr/bin/env python3
"""Tab 4: Antigravity IDE local installer."""

from __future__ import annotations

import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from .. import antigravity
from .widgets import ActionRow, HelpBanner, LogConsole, PageBox, RowBox, StatusRow


def build_antigravity_tab() -> PageBox:
    page = PageBox()
    page.pack_start(
        HelpBanner(
            "Antigravity IDE의 로컬 설치 파일(.deb, .tar.gz, .zip, .AppImage)이나 압축 해제 폴더를 설치·등록합니다.",
            "• .deb 파일은 관리자 권한(pkexec)으로 시스템 설치되며, .tar.*/.zip/AppImage/폴더는 ~/.local/opt/antigravity-ide에 설치되고 앱 메뉴에 자동 등록됩니다.",
        ),
        False,
        True,
        0,
    )
    log = LogConsole("Antigravity IDE 설치 로그", height=120)

    st_sec = page.add_section("설치 상태")
    st_row = StatusRow("설치 여부")
    path_row = StatusRow("실행 경로")
    st_sec.add_row(st_row)
    st_sec.add_row(path_row)

    src_sec = page.add_section("로컬 파일 / 폴더에서 설치")
    path_box = RowBox()
    src_entry = Gtk.Entry()
    src_entry.set_placeholder_text("설치할 .deb / .tar.gz / .zip / .AppImage 또는 폴더 경로")
    pick_file_btn = Gtk.Button(label="파일 선택")
    pick_dir_btn = Gtk.Button(label="폴더 선택")
    path_box.pack_start(src_entry, True, True, 0)
    path_box.pack_start(pick_file_btn, False, False, 0)
    path_box.pack_start(pick_dir_btn, False, False, 0)
    src_sec.add_row(path_box)

    act = ActionRow("설치 및 실행", "선택한 경로를 설치하고 GNOME 앱 메뉴에 바로가기를 등록합니다.")
    install_btn = Gtk.Button(label="설치")
    install_btn.get_style_context().add_class("suggested-action")
    launch_btn = Gtk.Button(label="실행")
    remove_btn = Gtk.Button(label="로컬 제거")
    remove_btn.get_style_context().add_class("destructive-action")
    for b in (install_btn, launch_btn, remove_btn):
        act.add_action(b)
    src_sec.add_row(act)

    page.pack_start(log, False, True, 0)

    def refresh(*_args) -> None:
        st = antigravity.get_status()
        if st.installed:
            st_row.set_value(f"<span foreground='#2ec27e'><b>설치됨 ({st.install_kind})</b></span>", markup=True)
            path_row.set_value(str(st.executable_path or "-"))
        else:
            st_row.set_value("<span foreground='#888888'>미설치</span>", markup=True)
            path_row.set_value("-")
        launch_btn.set_sensitive(st.installed)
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
                "Antigravity IDE (.deb) 설치",
                on_complete=lambda _rc: refresh(),
                disable_widgets=[install_btn, remove_btn],
            )
            return

        install_btn.set_sensitive(False)
        log.log_line(f"[진행] 로컬 설치 시작: {p}")

        def _worker() -> None:
            ok, msg = antigravity.install_local_source(p)
            GLib.idle_add(lambda: (log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}"), install_btn.set_sensitive(True), refresh(), False)[3])

        threading.Thread(target=_worker, daemon=True).start()

    pick_file_btn.connect("clicked", lambda *_: pick_path(Gtk.FileChooserAction.OPEN, "설치 파일 선택"))
    pick_dir_btn.connect("clicked", lambda *_: pick_path(Gtk.FileChooserAction.SELECT_FOLDER, "설치 폴더 선택"))
    install_btn.connect("clicked", on_install)
    launch_btn.connect("clicked", lambda *_: log.log_line("[실행] Antigravity IDE" if antigravity.launch_antigravity() else "[오류] 실행 실패"))
    remove_btn.connect("clicked", lambda *_: (log.log_line(antigravity.uninstall_local()[1]), refresh()))

    refresh()
    return page
