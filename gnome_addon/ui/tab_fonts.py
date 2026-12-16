#!/usr/bin/env python3
"""Tab 10: Korean/developer font installer and GNOME font preset manager."""

from __future__ import annotations

import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from .. import fonts
from .widgets import ActionRow, HelpBanner, LogConsole, PageBox, RowBox, StatusRow


def build_fonts_tab() -> PageBox:
    page = PageBox()
    page.pack_start(
        HelpBanner(
            "Pretendard·D2Coding·나눔·본고딕·JetBrains Mono 폰트를 설치하고 Ubuntu GNOME 시스템 폰트에 바로 적용합니다.",
            "• Pretendard·D2Coding은 GitHub 공식 최신 릴리스를 사용자 폰트(~/.local/share/fonts)에 자동 설치합니다.\n"
            "• 프리셋 적용 시 org.gnome.desktop.interface의 UI·문서·고정폭·제목표시줄 폰트가 즉시 갱신됩니다.",
        ),
        False,
        True,
        0,
    )
    log = LogConsole("폰트 관리 로그", height=120)

    cur_sec = page.add_section("현재 GNOME 시스템 폰트 및 프리셋 적용")
    ui_row = StatusRow("인터페이스 / 문서 폰트")
    mono_row = StatusRow("고정폭(터미널/코드) 폰트")
    cur_sec.add_row(ui_row)
    cur_sec.add_row(mono_row)

    preset_row = RowBox(spacing=8)
    preset_combo = Gtk.ComboBoxText()
    for pid, label, _ui, _mono in fonts.FONT_PRESETS:
        preset_combo.append(pid, label)
    preset_combo.set_active(0)
    size_spin = Gtk.SpinButton.new_with_range(8, 20, 1)
    size_spin.set_value(11)
    apply_preset_btn = Gtk.Button(label="GNOME 폰트 적용")
    apply_preset_btn.get_style_context().add_class("suggested-action")
    preset_row.pack_start(Gtk.Label(label="추천 프리셋 / 크기"), False, False, 0)
    preset_row.pack_end(apply_preset_btn, False, False, 0)
    preset_row.pack_end(size_spin, False, False, 0)
    preset_row.pack_end(preset_combo, False, False, 0)
    cur_sec.add_row(preset_row)

    cat_sec = page.add_section("추천 한글 · 개발자 폰트 설치")
    cat_widgets: dict[str, tuple[StatusRow, Gtk.Button, Gtk.Button]] = {}
    for spec in fonts.FONT_CATALOG:
        row = ActionRow(f"{spec.display_name} [{spec.category}]", spec.description)
        st_lbl = Gtk.Label(label="-")
        inst_btn = Gtk.Button(label="설치")
        rem_btn = Gtk.Button(label="제거")
        row.add_action(st_lbl)
        row.add_action(inst_btn)
        row.add_action(rem_btn)
        cat_sec.add_row(row)
        cat_widgets[spec.font_id] = (st_lbl, inst_btn, rem_btn)  # type: ignore[assignment]

    loc_sec = page.add_section("로컬 폰트 설치 및 캐시")
    loc_act = ActionRow("로컬 폰트 파일/ZIP/폴더 설치", "직접 가진 .ttf/.otf/.ttc/.zip 폰트를 사용자 폰트에 추가합니다.")
    pick_btn = Gtk.Button(label="폰트 파일 설치")
    open_btn = Gtk.Button(label="폰트 폴더 열기")
    cache_btn = Gtk.Button(label="캐시 갱신")
    ref_btn = Gtk.Button(label="새로고침")
    for b in (pick_btn, open_btn, cache_btn, ref_btn):
        loc_act.add_action(b)
    loc_sec.add_row(loc_act)

    page.pack_start(log, False, True, 0)

    def refresh(*_args) -> None:
        gfs = fonts.get_gnome_font_settings()
        ui_row.set_value(f"{gfs.ui_font} / {gfs.doc_font}")
        mono_row.set_value(gfs.mono_font)
        for st in fonts.get_catalog_statuses():
            lbl, ib, rb = cat_widgets[st.spec.font_id]
            lbl.set_markup("<span foreground='#2ec27e'><b>설치됨</b></span>" if st.installed else "<span foreground='#888888'>미설치</span>")
            ib.set_sensitive(not st.installed)
            rb.set_sensitive(st.installed)

    def on_apply_preset(*_args) -> None:
        pid = preset_combo.get_active_id()
        for code, _lbl, ui_f, mono_f in fonts.FONT_PRESETS:
            if code == pid:
                ok, msg = fonts.apply_gnome_fonts(ui_f, mono_f, int(size_spin.get_value()))
                log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")
                refresh()
                return

    for spec in fonts.FONT_CATALOG:
        _lbl, ib, rb = cat_widgets[spec.font_id]
        if spec.source_kind == "github_zip":
            def _bind_gh(sp: fonts.FontSpec = spec, b_i: Gtk.Button = ib, b_r: Gtk.Button = rb) -> None:
                def _do_inst(*_a) -> None:
                    b_i.set_sensitive(False)
                    log.log_line(f"[진행] {sp.display_name} GitHub 최신 릴리스 다운로드 중...")

                    def _w() -> None:
                        ok, msg = fonts.install_github_font(sp)
                        GLib.idle_add(lambda: (log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}"), refresh(), False)[2])

                    threading.Thread(target=_w, daemon=True).start()

                b_i.connect("clicked", _do_inst)
                b_r.connect("clicked", lambda *_: (log.log_line(fonts.remove_github_font(sp)[1]), refresh()))

            _bind_gh()
        else:
            ib.connect("clicked", lambda *_a, sp=spec: log.run_command(fonts.build_install_apt_font_cmd(sp.source_target), f"{sp.display_name} 설치", on_complete=lambda _rc: refresh()))
            rb.connect("clicked", lambda *_a, sp=spec: log.run_command(fonts.build_remove_apt_font_cmd(sp.source_target), f"{sp.display_name} 제거", on_complete=lambda _rc: refresh()))

    def on_pick_local(*_args) -> None:
        top = page.get_toplevel()
        dlg = Gtk.FileChooserDialog(
            title="설치할 폰트 파일 또는 ZIP 선택",
            transient_for=top if isinstance(top, Gtk.Window) else None,
            action=Gtk.FileChooserAction.OPEN,
            buttons=("취소", Gtk.ResponseType.CANCEL, "설치", Gtk.ResponseType.ACCEPT),
        )
        if dlg.run() == Gtk.ResponseType.ACCEPT and dlg.get_filename():
            ok, msg = fonts.install_local_fonts(Path(dlg.get_filename()))
            log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")
            refresh()
        dlg.destroy()

    apply_preset_btn.connect("clicked", on_apply_preset)
    pick_btn.connect("clicked", on_pick_local)
    open_btn.connect("clicked", lambda *_: fonts.open_user_fonts_folder())
    cache_btn.connect("clicked", lambda *_: (log.log_line(fonts.refresh_font_cache()[1]), refresh()))
    ref_btn.connect("clicked", refresh)

    GLib.idle_add(lambda: (refresh(), False)[1])
    return page
