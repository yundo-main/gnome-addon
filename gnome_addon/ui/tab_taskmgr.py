#!/usr/bin/env python3
"""Tab 7: Task manager shortcut (Ctrl+Shift+Esc) and monitoring tools."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from .. import desktop_icons, taskmgr
from .widgets import ActionRow, HelpBanner, LogConsole, PageBox, RowBox, StatusRow, SwitchRow


def build_taskmgr_tab() -> PageBox:
    page = PageBox()
    page.pack_start(
        HelpBanner(
            "Windows처럼 Ctrl+Shift+Esc 단축키로 작업관리자를 실행하고, Mission Center / btop / htop 도구를 관리합니다.",
            "• GNOME 사용자 지정 단축키에 등록되므로 Wayland와 X11 모두에서 즉시 동작합니다.",
        ),
        False,
        True,
        0,
    )
    log = LogConsole("작업관리자 로그", height=120)

    sc_sec = page.add_section("Ctrl + Shift + Esc 전역 단축키")
    sc_sw = SwitchRow("Ctrl + Shift + Esc로 작업관리자 열기", "GNOME custom-keybindings 등록")
    sc_sec.add_row(sc_sw)

    tgt_row = RowBox()
    tgt_combo = Gtk.ComboBoxText()
    tgt_combo.append("resources", "리소스 (Ubuntu 26.04 기본)")
    tgt_combo.append("gnome_system_monitor", "GNOME 시스템 감시 (24.04 기본)")
    tgt_combo.append("mission_center", "Mission Center (Windows 11 스타일 + GPU)")
    tgt_combo.append("btop", "btop (터미널 모던 모니터)")
    tgt_combo.append("htop", "htop (터미널 경량 모니터)")
    run_btn = Gtk.Button(label="지금 실행")
    run_btn.get_style_context().add_class("suggested-action")
    desk_btn = Gtk.Button(label="바탕화면 아이콘")
    tgt_row.pack_start(Gtk.Label(label="실행 대상"), False, False, 0)
    tgt_row.pack_end(desk_btn, False, False, 0)
    tgt_row.pack_end(run_btn, False, False, 0)
    tgt_row.pack_end(tgt_combo, False, False, 0)
    sc_sec.add_row(tgt_row)

    tool_sec = page.add_section("모니터링 도구 설치")
    gui_st = StatusRow("기본 그래픽 모니터")
    cli_st = StatusRow("htop / btop 상태")
    mc_st = StatusRow("Mission Center (Flatpak)")
    tool_sec.add_row(gui_st)
    tool_sec.add_row(cli_st)
    tool_sec.add_row(mc_st)

    tool_act = ActionRow("도구 설치 및 제거", "터미널 도구(htop/btop) 또는 그래픽 GPU 모니터(Mission Center)를 설치합니다.")
    inst_cli_btn = Gtk.Button(label="htop/btop 설치")
    inst_mc_btn = Gtk.Button(label="Mission Center 설치")
    rem_mc_btn = Gtk.Button(label="Mission Center 제거")
    ref_btn = Gtk.Button(label="새로고침")
    for b in (inst_cli_btn, inst_mc_btn, rem_mc_btn, ref_btn):
        tool_act.add_action(b)
    tool_sec.add_row(tool_act)

    page.pack_start(log, False, True, 0)

    syncing = {"flag": False}

    def refresh(*_args) -> None:
        syncing["flag"] = True
        try:
            st = taskmgr.get_status()
            sc_sw.switch.set_active(st.shortcut_enabled)
            tgt_combo.set_active_id(taskmgr.target_key_from_command(st.shortcut_command))
            gui_st.set_value(f"리소스(resources): {'설치됨' if st.resources_installed else '미설치'} · 시스템 감시: {'설치됨' if st.gnome_monitor_installed else '미설치'}")
            cli_st.set_value(f"htop: {'설치됨' if st.htop_installed else '미설치'} · btop: {'설치됨' if st.btop_installed else '미설치'}")
            mc_st.set_value("<span foreground='#2ec27e'><b>설치됨</b></span>" if st.mission_center_installed else "미설치", markup=True)
            rem_mc_btn.set_sensitive(st.mission_center_installed)
        finally:
            syncing["flag"] = False

    def on_toggle(*_args) -> None:
        if syncing["flag"]:
            return
        if sc_sw.switch.get_active():
            ok, msg = taskmgr.enable_taskmgr_shortcut(tgt_combo.get_active_id() or "gnome_system_monitor")
        else:
            ok, msg = taskmgr.disable_taskmgr_shortcut()
        log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")

    sc_sw.switch.connect("notify::active", on_toggle)
    tgt_combo.connect("changed", lambda *_: on_toggle() if sc_sw.switch.get_active() and not syncing["flag"] else None)
    run_btn.connect("clicked", lambda *_: log.log_line(taskmgr.launch_target(tgt_combo.get_active_id() or taskmgr.default_system_monitor_key())[1]))
    desk_btn.connect(
        "clicked",
        lambda *_: (lambda r: log.log_line(f"{'[완료]' if r[0] else '[오류]'} {r[1]}"))(
            desktop_icons.create_quick_preset("taskmgr", taskmgr_target=tgt_combo.get_active_id() or taskmgr.default_system_monitor_key())
        ),
    )
    inst_cli_btn.connect("clicked", lambda *_: log.run_command(taskmgr.build_install_cli_tools_cmd(), "htop / btop 설치", on_complete=lambda _rc: refresh(), disable_widgets=[inst_cli_btn, inst_mc_btn]))
    inst_mc_btn.connect("clicked", lambda *_: log.run_command(taskmgr.build_install_mission_center_cmd(), "Mission Center 설치", on_complete=lambda _rc: refresh(), disable_widgets=[inst_cli_btn, inst_mc_btn]))
    rem_mc_btn.connect("clicked", lambda *_: log.run_command(taskmgr.build_remove_mission_center_cmd(), "Mission Center 제거", on_complete=lambda _rc: refresh(), disable_widgets=[rem_mc_btn]))
    ref_btn.connect("clicked", refresh)

    refresh()
    return page
