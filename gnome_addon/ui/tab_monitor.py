#!/usr/bin/env python3
"""Tab 9: Desktop CPU/Memory/Temp/Disk/Battery monitor widget controller."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from .. import desktop_icons, monitor
from .widgets import ActionRow, HelpBanner, LogConsole, PageBox, RowBox, StatusRow, SwitchRow


def build_monitor_tab() -> PageBox:
    page = PageBox()
    page.pack_start(
        HelpBanner(
            "CPU·메모리 미니 그래프, 온도, 디스크, 배터리 잔량·남은 시간을 반투명 위젯으로 표시합니다.",
            "• 드래그 이동: 위젯을 마우스 왼쪽 버튼으로 끌어 원하는 위치에 놓으세요 (Wayland/X11 모두 지원).\n"
            "• 우클릭 메뉴: 위젯 위에서 우클릭하면 위치 잠금, 항상 위에 표시 전환, 닫기를 바로 실행할 수 있습니다.",
        ),
        False,
        True,
        0,
    )
    log = LogConsole("시스템 모니터 위젯 로그", height=110)

    ctrl_sec = page.add_section("시스템 모니터 위젯 실행 제어")
    run_row = StatusRow("위젯 상태")
    ctrl_sec.add_row(run_row)
    auto_sw = SwitchRow("로그인 시 자동 실행", "~/.config/autostart/gnome-addon-monitor.desktop 생성")
    ctrl_sec.add_row(auto_sw)

    act = ActionRow("위젯 제어", "설정 변경 후 '위젯 시작/재시작'을 누르면 즉시 반영됩니다.")
    start_btn = Gtk.Button(label="위젯 시작")
    start_btn.get_style_context().add_class("suggested-action")
    stop_btn = Gtk.Button(label="중지")
    stop_btn.get_style_context().add_class("destructive-action")
    desk_btn = Gtk.Button(label="바탕화면 아이콘")
    ref_btn = Gtk.Button(label="새로고침")
    for b in (start_btn, stop_btn, desk_btn, ref_btn):
        act.add_action(b)
    ctrl_sec.add_row(act)

    cfg_sec = page.add_section("표시 위치 · 투명도 · 항목 설정")
    pos_row = RowBox()
    pos_combo = Gtk.ComboBoxText()
    for code, label in monitor.POSITION_CHOICES:
        pos_combo.append(code, label)
    pos_row.pack_start(Gtk.Label(label="표시 위치 (X11)"), False, False, 0)
    pos_row.pack_end(pos_combo, False, False, 0)
    cfg_sec.add_row(pos_row)

    layer_row = RowBox()
    layer_combo = Gtk.ComboBoxText()
    for code, label in monitor.LAYER_CHOICES:
        layer_combo.append(code, label)
    layer_row.pack_start(Gtk.Label(label="창 표시 방식"), False, False, 0)
    layer_row.pack_end(layer_combo, False, False, 0)
    cfg_sec.add_row(layer_row)

    op_row = RowBox()
    op_spin = Gtk.SpinButton.new_with_range(20, 95, 5)
    op_row.pack_start(Gtk.Label(label="배경 불투명도 (%)"), False, False, 0)
    op_row.pack_end(op_spin, False, False, 0)
    cfg_sec.add_row(op_row)

    int_row = RowBox()
    int_spin = Gtk.SpinButton.new_with_range(0.5, 5.0, 0.5)
    int_spin.set_digits(1)
    int_row.pack_start(Gtk.Label(label="갱신 주기 (초)"), False, False, 0)
    int_row.pack_end(int_spin, False, False, 0)
    cfg_sec.add_row(int_row)

    cpu_sw = SwitchRow("CPU 사용률 및 미니 그래프 표시")
    mem_sw = SwitchRow("메모리 사용률 (GB / %) 표시")
    temp_sw = SwitchRow("CPU 온도 (°C) 표시")
    disk_sw = SwitchRow("루트 디스크(/) 사용률 표시")
    bat_sw = SwitchRow("배터리 상태 (잔량 % · 충전/남은 시간) 표시")
    lock_sw = SwitchRow("위치 잠금 (드래그 이동 방지)")
    for s in (cpu_sw, mem_sw, temp_sw, disk_sw, bat_sw, lock_sw):
        cfg_sec.add_row(s)

    apply_act = ActionRow("설정 저장 및 반영", "monitor.json에 저장하고 실행 중인 위젯에 즉시 적용합니다.")
    apply_btn = Gtk.Button(label="설정 저장 및 적용")
    apply_btn.get_style_context().add_class("suggested-action")
    apply_act.add_action(apply_btn)
    cfg_sec.add_row(apply_act)

    page.pack_start(log, False, True, 0)

    syncing = {"flag": False}

    def read_form() -> monitor.MonitorConfig:
        base = monitor.load_config()
        base.position = pos_combo.get_active_id() or "top-right"
        base.layer = layer_combo.get_active_id() or "above"
        base.opacity_pct = int(op_spin.get_value())
        base.interval_sec = round(float(int_spin.get_value()), 1)
        base.show_cpu = cpu_sw.switch.get_active()
        base.show_memory = mem_sw.switch.get_active()
        base.show_temp = temp_sw.switch.get_active()
        base.show_disk = disk_sw.switch.get_active()
        base.show_battery = bat_sw.switch.get_active()
        base.locked = lock_sw.switch.get_active()
        return base

    def refresh(*_args) -> None:
        syncing["flag"] = True
        try:
            st = monitor.get_status()
            if st.running and st.pid:
                run_row.set_value(f"<span foreground='#2ec27e'><b>실행 중 (PID {st.pid})</b></span>", markup=True)
                start_btn.set_label("위젯 재시작")
                stop_btn.set_sensitive(True)
            else:
                run_row.set_value("<span foreground='#888888'>중지됨</span>", markup=True)
                start_btn.set_label("위젯 시작")
                stop_btn.set_sensitive(False)
            auto_sw.switch.set_active(st.autostart_enabled)
            c = st.config
            pos_combo.set_active_id(c.position)
            layer_combo.set_active_id(c.layer)
            op_spin.set_value(c.opacity_pct)
            int_spin.set_value(c.interval_sec)
            cpu_sw.switch.set_active(c.show_cpu)
            mem_sw.switch.set_active(c.show_memory)
            temp_sw.switch.set_active(c.show_temp)
            disk_sw.switch.set_active(c.show_disk)
            bat_sw.switch.set_active(c.show_battery)
            lock_sw.switch.set_active(c.locked)
        finally:
            syncing["flag"] = False

    def on_apply(*_args) -> None:
        cfg = read_form()
        if not (cfg.show_cpu or cfg.show_memory or cfg.show_disk or cfg.show_battery):
            cfg.show_cpu = cfg.show_memory = True
        monitor.save_config(cfg)
        if monitor.get_running_pid() is not None:
            log.log_line(monitor.start_monitor()[1])
            GLib.timeout_add(450, lambda: (refresh(), False)[1])
        else:
            log.log_line("[완료] 설정을 저장했습니다.")
            refresh()

    auto_sw.switch.connect("notify::active", lambda *_: None if syncing["flag"] else log.log_line(monitor.set_autostart(auto_sw.switch.get_active())[1]))
    start_btn.connect("clicked", lambda *_: (monitor.save_config(read_form()), log.log_line(monitor.start_monitor()[1]), GLib.timeout_add(450, lambda: (refresh(), False)[1])))
    stop_btn.connect("clicked", lambda *_: (log.log_line(monitor.stop_monitor()[1]), GLib.timeout_add(300, lambda: (refresh(), False)[1])))
    desk_btn.connect("clicked", lambda *_: (lambda r: log.log_line(f"{'[완료]' if r[0] else '[오류]'} {r[1]}"))(desktop_icons.create_quick_preset("monitor")))
    apply_btn.connect("clicked", on_apply)
    ref_btn.connect("clicked", refresh)

    refresh()
    return page
