#!/usr/bin/env python3
"""Tab 11: Desktop shortcut creator and manager for Ubuntu GNOME."""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango

from .. import desktop_icons
from .widgets import ActionRow, HelpBanner, LogConsole, PageBox, RowBox


def build_desktop_icons_tab() -> PageBox:
    page = PageBox()
    page.pack_start(
        HelpBanner(
            "바탕화면(.desktop) 바로가기를 원클릭 생성하고 실행 권한 및 Ubuntu DING 신뢰 속성을 자동 부여합니다.",
            "• 생성 직후 우클릭 '실행 허용'을 따로 누르지 않아도 되도록 +x 권한과 metadata::trusted 속성을 함께 설정합니다.",
        ),
        False,
        True,
        0,
    )
    log = LogConsole("바탕화면 아이콘 로그", height=110)

    quick_sec = page.add_section("주요 앱 원클릭 바탕화면 추가")
    flow = Gtk.FlowBox()
    flow.set_selection_mode(Gtk.SelectionMode.NONE)
    flow.set_max_children_per_line(3)
    flow.set_row_spacing(6)
    flow.set_column_spacing(6)
    for key, label in (
        ("addon", "우분투 그놈 애드온"),
        ("chrome", "Google Chrome"),
        ("whale", "Naver Whale"),
        ("antigravity", "Antigravity IDE"),
        ("gdrive", "Google Drive 폴더"),
        ("taskmgr", "시스템 감시 (작업관리자)"),
    ):
        btn = Gtk.Button(label=f"+ {label}")
        btn.connect("clicked", lambda *_a, k=key: (log.log_line(desktop_icons.create_quick_preset(k)[1]), refresh()))
        flow.add(btn)
    quick_sec.add_row(flow)

    custom_sec = page.add_section("사용자 지정 바로가기 만들기")
    kind_row = RowBox()
    kind_combo = Gtk.ComboBoxText()
    kind_combo.append("command", "프로그램 / 명령어")
    kind_combo.append("url", "웹사이트 / 웹앱 (URL)")
    kind_combo.append("folder", "폴더 열기")
    kind_combo.set_active_id("command")
    kind_row.pack_start(Gtk.Label(label="유형"), False, False, 0)
    kind_row.pack_end(kind_combo, False, False, 0)
    custom_sec.add_row(kind_row)

    name_row = RowBox()
    name_entry = Gtk.Entry()
    name_entry.set_placeholder_text("예: 내 프로젝트 폴더")
    name_row.pack_start(Gtk.Label(label="이름"), False, False, 0)
    name_row.pack_end(name_entry, True, True, 0)
    custom_sec.add_row(name_row)

    target_row = RowBox()
    target_entry = Gtk.Entry()
    target_entry.set_placeholder_text("명령어, https://... 또는 폴더 경로")
    target_row.pack_start(Gtk.Label(label="대상"), False, False, 0)
    target_row.pack_end(target_entry, True, True, 0)
    custom_sec.add_row(target_row)

    icon_row = RowBox()
    icon_entry = Gtk.Entry()
    icon_entry.set_placeholder_text("비워 두면 기본 아이콘 자동 지정 (또는 PNG/SVG 경로)")
    icon_row.pack_start(Gtk.Label(label="아이콘"), False, False, 0)
    icon_row.pack_end(icon_entry, True, True, 0)
    custom_sec.add_row(icon_row)

    c_act = ActionRow("바로가기 생성", "바탕화면 폴더에 즉시 생성합니다.")
    create_btn = Gtk.Button(label="바탕화면에 만들기")
    create_btn.get_style_context().add_class("suggested-action")
    open_dir_btn = Gtk.Button(label="바탕화면 폴더 열기")
    c_act.add_action(create_btn)
    c_act.add_action(open_dir_btn)
    custom_sec.add_row(c_act)

    list_sec = page.add_section("현재 바탕화면 아이콘 목록")
    store = Gtk.ListStore(str, str, str)
    tree = Gtk.TreeView(model=store)
    for idx, title in enumerate(["이름", "실행 대상"]):
        rend = Gtk.CellRendererText()
        if idx == 1:
            rend.set_property("ellipsize", Pango.EllipsizeMode.END)
        col = Gtk.TreeViewColumn(title, rend, text=idx + 1)
        col.set_expand(idx == 1)
        tree.append_column(col)
    sc = Gtk.ScrolledWindow()
    sc.set_min_content_height(130)
    sc.set_shadow_type(Gtk.ShadowType.IN)
    sc.add(tree)
    list_sec.add_row(sc)

    l_act = ActionRow("목록 제어", "선택한 바탕화면 아이콘을 삭제하거나 목록을 새로고침합니다.")
    del_btn = Gtk.Button(label="선택 삭제")
    del_btn.get_style_context().add_class("destructive-action")
    ref_btn = Gtk.Button(label="새로고침")
    l_act.add_action(del_btn)
    l_act.add_action(ref_btn)
    list_sec.add_row(l_act)

    page.pack_start(log, False, True, 0)

    def refresh(*_args) -> None:
        store.clear()
        for item in desktop_icons.list_desktop_shortcuts():
            store.append([str(item.file_path), item.name, item.exec_cmd])

    def on_create(*_args) -> None:
        ok, msg, _p = desktop_icons.create_desktop_shortcut(
            name=name_entry.get_text(),
            kind=kind_combo.get_active_id() or "command",
            target=target_entry.get_text(),
            icon=icon_entry.get_text(),
        )
        log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")
        if ok:
            name_entry.set_text("")
            target_entry.set_text("")
            icon_entry.set_text("")
            refresh()

    def on_delete(*_args) -> None:
        model, it = tree.get_selection().get_selected()
        if it is None:
            return
        ok, msg = desktop_icons.remove_desktop_shortcut(Path(model.get_value(it, 0)))
        log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")
        refresh()

    create_btn.connect("clicked", on_create)
    open_dir_btn.connect("clicked", lambda *_: desktop_icons.open_desktop_folder())
    del_btn.connect("clicked", on_delete)
    ref_btn.connect("clicked", refresh)

    refresh()
    return page
