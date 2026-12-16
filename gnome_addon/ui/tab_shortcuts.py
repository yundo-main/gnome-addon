#!/usr/bin/env python3
"""Tab 2: GNOME system shortcuts, Windows-style presets, and custom shortcuts."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango

from .. import keybindings, shortcuts, taskmgr
from .widgets import ActionRow, HelpBanner, LogConsole, PageBox, RowBox, ShortcutCaptureButton, SwitchRow, format_accel_label


def build_shortcuts_tab() -> PageBox:
    page = PageBox()
    page.pack_start(
        HelpBanner(
            "Ubuntu GNOME의 Windows 호환 추천 단축키, 시스템 단축키, 사용자 앱 단축키를 관리합니다.",
            "• 키 캡처: 단축키 버튼을 클릭한 뒤 키 조합을 누르세요 (ESC: 취소, BackSpace: 해제).\n"
            "• GNOME GSettings에 영구 저장되므로 그놈 애드온 창을 닫아도 계속 동작합니다.",
        ),
        False,
        True,
        0,
    )
    log = LogConsole("단축키 설정 로그", height=110)

    win_sec = page.add_section("Windows 호환 추천 단축키")
    preset_switches: list[tuple[shortcuts.WindowsPresetSpec, SwitchRow]] = []
    for preset in shortcuts.WINDOWS_PRESETS:
        sw = SwitchRow(preset.label, preset.description)
        win_sec.add_row(sw)
        preset_switches.append((preset, sw))

    taskmgr_sw = SwitchRow("Ctrl + Shift + Esc  →  작업관리자 (시스템 감시)", "GNOME 사용자 단축키로 작업관리자 실행")
    win_sec.add_row(taskmgr_sw)

    win_act = ActionRow("추천 단축키 일괄 적용", "기존 Ubuntu 단축키를 유지하면서 Windows 스타일 단축키를 추가합니다.")
    apply_all_btn = Gtk.Button(label="모두 켜기")
    apply_all_btn.get_style_context().add_class("suggested-action")
    refresh_btn = Gtk.Button(label="새로고침")
    win_act.add_action(apply_all_btn)
    win_act.add_action(refresh_btn)
    win_sec.add_row(win_act)

    sys_sec = page.add_section("주요 GNOME 시스템 단축키 편집")
    sys_controls: list[tuple[shortcuts.SystemShortcutSpec, ShortcutCaptureButton]] = []
    syncing = {"flag": False}

    for spec in shortcuts.SYSTEM_SHORTCUTS:
        row = ActionRow(spec.label, spec.description)
        cap = ShortcutCaptureButton()
        reset_btn = Gtk.Button(label="기본값")
        row.add_action(cap)
        row.add_action(reset_btn)
        sys_sec.add_row(row)
        sys_controls.append((spec, cap))

        def _bind(s: shortcuts.SystemShortcutSpec = spec, c: ShortcutCaptureButton = cap, r: Gtk.Button = reset_btn) -> None:
            def _changed(acc: str) -> None:
                if syncing["flag"]:
                    return
                ok, msg = shortcuts.set_primary_system_shortcut(s, acc)
                log.log_line(f"{'[완료]' if ok else '[오류]'} {s.label}: {msg}")
                refresh_all()

            c._on_changed = _changed
            r.connect("clicked", lambda *_: (log.log_line(shortcuts.reset_binding(s.schema, s.gsettings_key)[1]), refresh_all()))

        _bind()

    custom_sec = page.add_section("사용자 지정 앱·명령 단축키")
    store = Gtk.ListStore(str, str, str, str)
    tree = Gtk.TreeView(model=store)
    for idx, (col_title, expand) in enumerate([("이름", False), ("단축키", False), ("실행 명령", True)], start=1):
        rend = Gtk.CellRendererText()
        if expand:
            rend.set_property("ellipsize", Pango.EllipsizeMode.END)
        col = Gtk.TreeViewColumn(col_title, rend, text=idx)
        col.set_expand(expand)
        tree.append_column(col)

    sc = Gtk.ScrolledWindow()
    sc.set_min_content_height(115)
    sc.set_shadow_type(Gtk.ShadowType.IN)
    sc.add(tree)
    custom_sec.add_row(sc)

    name_row = RowBox()
    name_entry = Gtk.Entry()
    name_entry.set_placeholder_text("예: 그놈 애드온 열기")
    name_row.pack_start(Gtk.Label(label="이름"), False, False, 0)
    name_row.pack_end(name_entry, True, True, 0)
    custom_sec.add_row(name_row)

    cmd_row = RowBox()
    cmd_entry = Gtk.Entry()
    cmd_entry.set_placeholder_text("예: gnome-addon 또는 gnome-terminal")
    browse_btn = Gtk.Button(label="찾아보기")
    cmd_row.pack_start(Gtk.Label(label="명령"), False, False, 0)
    cmd_row.pack_start(cmd_entry, True, True, 0)
    cmd_row.pack_end(browse_btn, False, False, 0)
    custom_sec.add_row(cmd_row)

    key_row = RowBox()
    custom_cap = ShortcutCaptureButton()
    key_row.pack_start(Gtk.Label(label="단축키"), False, False, 0)
    key_row.pack_end(custom_cap, False, False, 0)
    custom_sec.add_row(key_row)

    c_act = ActionRow("사용자 단축키 관리", "GNOME 전역 단축키에 즉시 반영됩니다.")
    new_btn = Gtk.Button(label="새로 입력")
    save_btn = Gtk.Button(label="저장 및 적용")
    save_btn.get_style_context().add_class("suggested-action")
    del_btn = Gtk.Button(label="삭제")
    del_btn.get_style_context().add_class("destructive-action")
    c_act.add_action(new_btn)
    c_act.add_action(save_btn)
    c_act.add_action(del_btn)
    custom_sec.add_row(c_act)

    page.pack_start(log, False, True, 0)

    state: dict[str, object] = {"selected_id": None, "by_id": {}}

    def refresh_custom(select_id: Optional[str] = None) -> None:
        store.clear()
        items = shortcuts.list_user_custom_shortcuts()
        state["by_id"] = {b.binding_id: b for b in items}
        target_it = None
        for b in items:
            it = store.append([b.binding_id, b.name, format_accel_label(b.binding), b.command])
            if select_id and b.binding_id == select_id:
                target_it = it
        if target_it is not None:
            tree.get_selection().select_iter(target_it)
        del_btn.set_sensitive(state["selected_id"] in state["by_id"])  # type: ignore[operator]

    def refresh_all(*_args) -> None:
        syncing["flag"] = True
        try:
            for preset, sw in preset_switches:
                sw.switch.set_active(shortcuts.is_windows_preset_enabled(preset))
            taskmgr_sw.switch.set_active(taskmgr.get_status().shortcut_enabled)
            for spec, cap in sys_controls:
                cur = shortcuts.get_binding_list(spec.schema, spec.gsettings_key)
                cap.set_accel(cur[0] if cur else "", notify=False)
            refresh_custom(state["selected_id"])  # type: ignore[arg-type]
        finally:
            syncing["flag"] = False

    def on_sel_changed(sel: Gtk.TreeSelection) -> None:
        model, it = sel.get_selected()
        if it is None:
            del_btn.set_sensitive(False)
            return
        bid = model.get_value(it, 0)
        item: Optional[keybindings.CustomBinding] = state["by_id"].get(bid)  # type: ignore[union-attr]
        if item:
            state["selected_id"] = bid
            name_entry.set_text(item.name)
            cmd_entry.set_text(item.command)
            custom_cap.set_accel(item.binding, notify=False)
            del_btn.set_sensitive(True)

    def on_new(*_args) -> None:
        state["selected_id"] = None
        tree.get_selection().unselect_all()
        name_entry.set_text("")
        cmd_entry.set_text("")
        custom_cap.set_accel("", notify=False)
        del_btn.set_sensitive(False)

    def on_browse(*_args) -> None:
        top = page.get_toplevel()
        dlg = Gtk.FileChooserDialog(
            title="실행할 프로그램 선택",
            transient_for=top if isinstance(top, Gtk.Window) else None,
            action=Gtk.FileChooserAction.OPEN,
            buttons=("취소", Gtk.ResponseType.CANCEL, "선택", Gtk.ResponseType.ACCEPT),
        )
        if dlg.run() == Gtk.ResponseType.ACCEPT and dlg.get_filename():
            chosen = dlg.get_filename()
            cmd_entry.set_text(chosen)
            if not name_entry.get_text().strip():
                name_entry.set_text(Path(chosen).stem)
        dlg.destroy()

    for preset, sw in preset_switches:
        sw.switch.connect(
            "notify::active",
            lambda *_a, p=preset, s=sw: None if syncing["flag"] else (
                log.log_line(shortcuts.set_windows_preset(p, s.switch.get_active())[1]),
                refresh_all(),
            ),
        )

    taskmgr_sw.switch.connect(
        "notify::active",
        lambda *_: None if syncing["flag"] else (
            log.log_line((taskmgr.enable_taskmgr_shortcut() if taskmgr_sw.switch.get_active() else taskmgr.disable_taskmgr_shortcut())[1]),
            refresh_all(),
        ),
    )
    apply_all_btn.connect("clicked", lambda *_: ([log.log_line(m) for m in shortcuts.apply_all_windows_presets()[1]], refresh_all()))
    refresh_btn.connect("clicked", refresh_all)
    tree.get_selection().connect("changed", on_sel_changed)
    new_btn.connect("clicked", on_new)
    browse_btn.connect("clicked", on_browse)
    save_btn.connect(
        "clicked",
        lambda *_: (
            lambda ok, msg, nid: (log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}"), state.__setitem__("selected_id", nid) if ok else None, refresh_custom(nid) if ok else None)
        )(*shortcuts.save_user_custom_shortcut(name_entry.get_text(), cmd_entry.get_text(), custom_cap.get_accel(), state["selected_id"])),  # type: ignore[arg-type]
    )
    del_btn.connect(
        "clicked",
        lambda *_: (
            log.log_line(shortcuts.delete_user_custom_shortcut(str(state["selected_id"]))[1]),
            on_new(),
            refresh_custom(),
        ) if state["selected_id"] else None,
    )

    refresh_all()
    return page
