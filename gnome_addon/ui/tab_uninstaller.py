#!/usr/bin/env python3
"""Tab 12: Safe program uninstaller (APT, Snap, Flatpak, and local user apps)."""

from __future__ import annotations

import threading
from typing import Optional

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango

from .. import uninstaller
from .widgets import ActionRow, HelpBanner, LogConsole, PageBox, RowBox


def build_uninstaller_tab() -> PageBox:
    page = PageBox()
    page.pack_start(
        HelpBanner(
            "Ubuntu에 설치된 APT(.deb), Snap, Flatpak, 로컬 앱을 한곳에서 검색하고 안전하게 제거합니다.",
            "• ubuntu-desktop, gnome-shell, gdm3, snapd, core22/24 등 핵심 시스템 패키지는 목록과 삭제 명령 모두에서 자동 보호됩니다.",
        ),
        False,
        True,
        0,
    )
    log = LogConsole("프로그램 삭제 로그", height=120)

    filter_sec = page.add_section("설치된 프로그램 검색 (APT / Snap / Flatpak / 로컬)")
    frow = RowBox(spacing=8)
    search_entry = Gtk.SearchEntry()
    search_entry.set_placeholder_text("프로그램 이름 또는 설명 검색...")
    kind_combo = Gtk.ComboBoxText()
    kind_combo.append("all", "전체 유형")
    kind_combo.append("apt", "APT (.deb)")
    kind_combo.append("snap", "Snap")
    kind_combo.append("flatpak", "Flatpak")
    kind_combo.append("local", "로컬 앱")
    kind_combo.set_active_id("all")
    ref_btn = Gtk.Button(label="새로고침")
    frow.pack_start(search_entry, True, True, 0)
    frow.pack_start(kind_combo, False, False, 0)
    frow.pack_end(ref_btn, False, False, 0)
    filter_sec.add_row(frow)

    store = Gtk.ListStore(int, str, str, str, str, str)
    tree = Gtk.TreeView(model=store)
    for idx, (title, expand) in enumerate([("유형", False), ("이름", False), ("버전", False), ("크기", False), ("설명", True)], start=1):
        rend = Gtk.CellRendererText()
        if expand:
            rend.set_property("ellipsize", Pango.EllipsizeMode.END)
        col = Gtk.TreeViewColumn(title, rend, text=idx)
        col.set_expand(expand)
        tree.append_column(col)

    sc = Gtk.ScrolledWindow()
    sc.set_min_content_height(190)
    sc.set_shadow_type(Gtk.ShadowType.IN)
    sc.add(tree)
    filter_sec.add_row(sc)

    act = ActionRow("선택 프로그램 제거", "삭제 전 확인 대화상자가 표시됩니다.")
    rem_btn = Gtk.Button(label="삭제")
    rem_btn.get_style_context().add_class("destructive-action")
    purge_btn = Gtk.Button(label="완전 삭제 (APT purge)")
    purge_btn.get_style_context().add_class("destructive-action")
    autorem_btn = Gtk.Button(label="미사용 의존성 정리")
    for b in (rem_btn, purge_btn, autorem_btn):
        act.add_action(b)
    filter_sec.add_row(act)

    page.pack_start(log, False, True, 0)

    state: dict[str, object] = {"all": []}

    def apply_filter(*_args) -> None:
        store.clear()
        q = search_entry.get_text().strip().lower()
        k = kind_combo.get_active_id() or "all"
        items: list[uninstaller.InstalledProgram] = state["all"]  # type: ignore[assignment]
        for idx, p in enumerate(items):
            if k != "all" and p.kind != k:
                continue
            if q and q not in p.display_name.lower() and q not in p.identifier.lower() and q not in p.description.lower():
                continue
            store.append([idx, p.kind.upper(), p.display_name, p.version, p.size_label, p.description])

    def reload_async(*_args) -> None:
        ref_btn.set_sensitive(False)

        def _w() -> None:
            items = uninstaller.list_all_programs()
            GLib.idle_add(lambda: (state.__setitem__("all", items), apply_filter(), ref_btn.set_sensitive(True), False)[3])

        threading.Thread(target=_w, daemon=True).start()

    def get_selected() -> Optional[uninstaller.InstalledProgram]:
        model, it = tree.get_selection().get_selected()
        if it is None:
            return None
        idx = model.get_value(it, 0)
        items: list[uninstaller.InstalledProgram] = state["all"]  # type: ignore[assignment]
        return items[idx] if 0 <= idx < len(items) else None

    def confirm_delete(prog: uninstaller.InstalledProgram, purge: bool) -> bool:
        top = page.get_toplevel()
        dlg = Gtk.MessageDialog(
            transient_for=top if isinstance(top, Gtk.Window) else None,
            modal=True,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.OK_CANCEL,
            text=f"'{prog.display_name}' ({prog.kind.upper()})를 삭제하시겠습니까?",
        )
        dlg.format_secondary_text(f"대상: {prog.identifier}\n{'설정 파일까지 완전히 삭제(purge)합니다.' if purge else '프로그램을 제거합니다.'}")
        resp = dlg.run()
        dlg.destroy()
        return resp == Gtk.ResponseType.OK

    def on_remove(purge: bool) -> None:
        prog = get_selected()
        if prog is None:
            log.log_line("[안내] 삭제할 프로그램을 먼저 선택해 주세요.")
            return
        if not confirm_delete(prog, purge=purge):
            return
        if prog.kind == "local":
            ok, msg = uninstaller.remove_local_program(prog)
            log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")
            reload_async()
            return
        try:
            if prog.kind == "apt":
                cmd = uninstaller.build_remove_apt_cmd(prog.identifier, purge=purge)
            elif prog.kind == "snap":
                cmd = uninstaller.build_remove_snap_cmd(prog.identifier)
            else:
                cmd = uninstaller.build_remove_flatpak_cmd(prog.identifier)
        except ValueError as exc:
            log.log_line(f"[차단] {exc}")
            return
        log.run_command(cmd, f"{prog.display_name} 삭제", on_complete=lambda _rc: reload_async(), disable_widgets=[rem_btn, purge_btn, autorem_btn])

    search_entry.connect("search-changed", apply_filter)
    kind_combo.connect("changed", apply_filter)
    ref_btn.connect("clicked", reload_async)
    rem_btn.connect("clicked", lambda *_: on_remove(False))
    purge_btn.connect("clicked", lambda *_: on_remove(True))
    autorem_btn.connect("clicked", lambda *_: log.run_command(uninstaller.build_autoremove_cmd(), "APT 미사용 의존성 정리", on_complete=lambda _rc: reload_async(), disable_widgets=[rem_btn, purge_btn, autorem_btn]))

    GLib.idle_add(lambda: (reload_async(), False)[1])
    return page
