#!/usr/bin/env python3
"""Lightweight translucent GTK3+Cairo system monitor widget (Wayland & X11 compatible)."""

from __future__ import annotations

import atexit
import collections
import math
import os
import signal
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo

from gnome_addon import monitor
from gnome_addon.runner import detect_session_type, launch_detached


def _usage_color(pct: float) -> tuple[float, float, float]:
    if pct >= 85.0:
        return (0.96, 0.34, 0.34)
    if pct >= 60.0:
        return (0.96, 0.72, 0.24)
    return (0.95, 0.48, 0.28)


def _battery_color(pct: float, status: str) -> tuple[float, float, float]:
    if status == "Charging":
        return (0.30, 0.86, 0.96)
    if pct <= 20.0:
        return (0.96, 0.34, 0.34)
    if pct <= 45.0:
        return (0.96, 0.72, 0.24)
    return (0.24, 0.84, 0.56)


def _format_remaining(minutes: int) -> str:
    hrs, mins = divmod(minutes, 60)
    if hrs > 0:
        return f"{hrs}시간 {mins}분" if mins > 0 else f"{hrs}시간"
    return f"{mins}분"


def _format_battery_text(bat: monitor.BatteryInfo) -> str:
    pct_str = f"{bat.percent:.0f}%"
    if bat.status == "Charging":
        if bat.remaining_min:
            return f"⚡ {pct_str} (완충 {_format_remaining(bat.remaining_min)})"
        return f"⚡ {pct_str} (충전 중)"
    if bat.status == "Full":
        return f"⚡ {pct_str} (완충)"
    if bat.status == "Not charging":
        return f"⚡ {pct_str} (전원 연결)" if bat.ac_online else f"{pct_str} (대기)"
    if bat.status == "Discharging":
        if bat.remaining_min:
            return f"{pct_str} (남음 {_format_remaining(bat.remaining_min)})"
        return f"{pct_str} (배터리 사용)"
    return pct_str


def _rounded_rect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    r = min(r, w / 2.0, h / 2.0)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2.0, 0.0)
    cr.arc(x + w - r, y + h - r, r, 0.0, math.pi / 2.0)
    cr.arc(x + r, y + h - r, r, math.pi / 2.0, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3.0 * math.pi / 2.0)
    cr.close_path()


class SystemMonitorWindow(Gtk.Window):
    WIDTH = 256
    PADDING = 14
    MARGIN = 22

    def __init__(self) -> None:
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.cfg = monitor.load_config()
        self.is_wayland = detect_session_type() == "wayland"
        self.sampler = monitor.MetricsSampler()
        self.metrics = self.sampler.sample()
        self.cpu_history: collections.deque[float] = collections.deque([0.0] * 36, maxlen=36)
        self.mem_history: collections.deque[float] = collections.deque([self.metrics.mem_pct] * 36, maxlen=36)

        self._dragging = False
        self._drag_offset_x = 0
        self._drag_offset_y = 0

        self.set_title("GNOME System Monitor Widget")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_app_paintable(True)
        self.stick()

        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual is not None and screen.is_composited():
            self.set_visual(visual)

        self._apply_layer()

        self.canvas = Gtk.DrawingArea()
        self.canvas.connect("draw", self._on_draw)
        self.add(self.canvas)

        self.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
        )
        self.connect("button-press-event", self._on_button_press)
        self.connect("button-release-event", self._on_button_release)
        self.connect("motion-notify-event", self._on_motion)
        self.connect("destroy", Gtk.main_quit)

        self._update_size()
        self.show_all()
        if not self.is_wayland:
            self._apply_position()

        GLib.timeout_add(max(500, int(self.cfg.interval_sec * 1000)), self._on_tick)

    def _compute_height(self) -> int:
        h = 34 + self.PADDING * 2
        if self.cfg.show_cpu:
            h += 58
        if self.cfg.show_memory:
            h += 58
        if self.cfg.show_disk:
            h += 38
        if self.cfg.show_battery and self.metrics.battery is not None:
            h += 38
        return max(92, h)

    def _update_size(self) -> None:
        height = self._compute_height()
        self.canvas.set_size_request(self.WIDTH, height)
        self.resize(self.WIDTH, height)

    def _apply_layer(self) -> None:
        if self.cfg.layer == "above":
            self.set_keep_below(False)
            self.set_keep_above(True)
            self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        elif self.cfg.layer == "desktop" and not self.is_wayland:
            self.set_keep_above(False)
            self.set_keep_below(True)
            self.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
        else:
            self.set_keep_above(False)
            self.set_keep_below(False)
            self.set_type_hint(Gdk.WindowTypeHint.NORMAL)

    def _apply_position(self) -> None:
        display = Gdk.Display.get_default()
        mon = display.get_primary_monitor() or display.get_monitor(0)
        geo = mon.get_workarea() if mon else Gdk.Rectangle()
        if geo.width <= 0 or geo.height <= 0:
            geo.x, geo.y, geo.width, geo.height = 0, 0, 1280, 720
        win_w, win_h = self.WIDTH, self._compute_height()
        pos = self.cfg.position
        if pos == "custom":
            x = max(geo.x, min(geo.x + geo.width - win_w, self.cfg.custom_x))
            y = max(geo.y, min(geo.y + geo.height - win_h, self.cfg.custom_y))
        elif pos == "top-left":
            x, y = geo.x + self.MARGIN, geo.y + self.MARGIN
        elif pos == "bottom-left":
            x, y = geo.x + self.MARGIN, geo.y + geo.height - win_h - self.MARGIN
        elif pos == "bottom-right":
            x, y = geo.x + geo.width - win_w - self.MARGIN, geo.y + geo.height - win_h - self.MARGIN
        else:
            x, y = geo.x + geo.width - win_w - self.MARGIN, geo.y + self.MARGIN
        self.move(x, y)

    def _on_tick(self) -> bool:
        had_bat = self.metrics.battery is not None
        self.metrics = self.sampler.sample()
        if (self.metrics.battery is not None) != had_bat and self.cfg.show_battery:
            self._update_size()
        self.cpu_history.append(self.metrics.cpu_pct)
        self.mem_history.append(self.metrics.mem_pct)
        self.canvas.queue_draw()
        return True

    def _draw_text(
        self,
        cr: cairo.Context,
        text: str,
        x: float,
        y: float,
        font_desc: str,
        rgba: tuple[float, float, float, float],
        align_right: bool = False,
        max_width: float = 0.0,
    ) -> None:
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(Pango.FontDescription(font_desc))
        layout.set_text(text, -1)
        w, _h = layout.get_pixel_size()
        draw_x = (x + max_width - w) if align_right else x
        cr.set_source_rgba(*rgba)
        cr.move_to(draw_x, y)
        PangoCairo.show_layout(cr, layout)

    def _draw_metric_block(
        self,
        cr: cairo.Context,
        x: float,
        y: float,
        w: float,
        title: str,
        right_text: str,
        pct: float,
        history: collections.deque[float],
    ) -> float:
        r, g, b = _usage_color(pct)
        self._draw_text(cr, title, x, y, "Sans Bold 9.5", (0.92, 0.94, 0.98, 0.95))
        self._draw_text(cr, right_text, x, y, "Monospace Bold 9.5", (r, g, b, 1.0), align_right=True, max_width=w)

        bar_y = y + 19
        _rounded_rect(cr, x, bar_y, w, 6, 3)
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.12)
        cr.fill()
        fill_w = max(4.0, w * min(100.0, max(0.0, pct)) / 100.0) if pct > 0.2 else 0.0
        if fill_w > 0:
            _rounded_rect(cr, x, bar_y, fill_w, 6, 3)
            cr.set_source_rgba(r, g, b, 0.95)
            cr.fill()

        graph_y = bar_y + 11
        graph_h = 20
        _rounded_rect(cr, x, graph_y, w, graph_h, 4)
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.05)
        cr.fill()

        pts = list(history)
        if len(pts) >= 2:
            step = w / float(len(pts) - 1)
            cr.new_path()
            for idx, val in enumerate(pts):
                px = x + idx * step
                py = graph_y + graph_h - 2 - ((graph_h - 4) * min(100.0, max(0.0, val)) / 100.0)
                cr.move_to(px, py) if idx == 0 else cr.line_to(px, py)
            cr.save()
            cr.line_to(x + w, graph_y + graph_h)
            cr.line_to(x, graph_y + graph_h)
            cr.close_path()
            cr.set_source_rgba(r, g, b, 0.18)
            cr.fill()
            cr.restore()

            cr.new_path()
            for idx, val in enumerate(pts):
                px = x + idx * step
                py = graph_y + graph_h - 2 - ((graph_h - 4) * min(100.0, max(0.0, val)) / 100.0)
                cr.move_to(px, py) if idx == 0 else cr.line_to(px, py)
            cr.set_line_width(1.6)
            cr.set_source_rgba(r, g, b, 0.95)
            cr.stroke()

        return y + 58

    def _on_draw(self, widget: Gtk.Widget, cr: cairo.Context) -> bool:
        w = float(widget.get_allocated_width())
        h = float(widget.get_allocated_height())
        alpha = max(0.20, min(0.95, self.cfg.opacity_pct / 100.0))

        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)

        _rounded_rect(cr, 1.0, 1.0, w - 2.0, h - 2.0, 12.0)
        cr.set_source_rgba(0.11, 0.09, 0.13, alpha)
        cr.fill_preserve()
        cr.set_line_width(1.0)
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.16)
        cr.stroke()

        x = float(self.PADDING)
        inner_w = w - 2.0 * self.PADDING
        y = float(self.PADDING)

        self._draw_text(cr, "시스템 모니터", x, y, "Sans Bold 10", (0.96, 0.96, 0.99, 0.95))
        if self.cfg.show_temp and self.metrics.temp_c is not None:
            tc = self.metrics.temp_c
            t_col = (0.96, 0.34, 0.34, 1.0) if tc >= 80 else (0.96, 0.72, 0.24, 1.0) if tc >= 65 else (0.60, 0.85, 1.0, 0.95)
            self._draw_text(cr, f"{tc:.0f}°C", x, y, "Monospace Bold 9.5", t_col, align_right=True, max_width=inner_w)

        y += 24
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.10)
        cr.set_line_width(1.0)
        cr.move_to(x, y)
        cr.line_to(x + inner_w, y)
        cr.stroke()
        y += 10

        if self.cfg.show_cpu:
            y = self._draw_metric_block(cr, x, y, inner_w, "CPU", f"{self.metrics.cpu_pct:4.1f}%", self.metrics.cpu_pct, self.cpu_history)
        if self.cfg.show_memory:
            mem_txt = f"{self.metrics.mem_used_gb:.1f}/{self.metrics.mem_total_gb:.1f}G ({self.metrics.mem_pct:.0f}%)"
            y = self._draw_metric_block(cr, x, y, inner_w, "MEM", mem_txt, self.metrics.mem_pct, self.mem_history)
        if self.cfg.show_disk:
            dr, dg, db = _usage_color(self.metrics.disk_pct)
            disk_txt = f"{self.metrics.disk_used_gb:.0f}/{self.metrics.disk_total_gb:.0f}G ({self.metrics.disk_pct:.0f}%)"
            self._draw_text(cr, "DISK /", x, y, "Sans Bold 9", (0.90, 0.92, 0.98, 0.90))
            self._draw_text(cr, disk_txt, x, y, "Monospace Bold 9", (dr, dg, db, 1.0), align_right=True, max_width=inner_w)
            bar_y = y + 18
            _rounded_rect(cr, x, bar_y, inner_w, 5, 2.5)
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.12)
            cr.fill()
            fill_w = max(4.0, inner_w * min(100.0, max(0.0, self.metrics.disk_pct)) / 100.0)
            _rounded_rect(cr, x, bar_y, fill_w, 5, 2.5)
            cr.set_source_rgba(dr, dg, db, 0.95)
            cr.fill()
            y += 38
        if self.cfg.show_battery and self.metrics.battery is not None:
            bat = self.metrics.battery
            br, bg, bb = _battery_color(bat.percent, bat.status)
            self._draw_text(cr, "BAT", x, y, "Sans Bold 9", (0.90, 0.92, 0.98, 0.90))
            self._draw_text(cr, _format_battery_text(bat), x, y, "Monospace Bold 9", (br, bg, bb, 1.0), align_right=True, max_width=inner_w)
            bar_y = y + 18
            _rounded_rect(cr, x, bar_y, inner_w, 5, 2.5)
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.12)
            cr.fill()
            fill_w = max(4.0, inner_w * min(100.0, max(0.0, bat.percent)) / 100.0) if bat.percent > 0.2 else 0.0
            if fill_w > 0:
                _rounded_rect(cr, x, bar_y, fill_w, 5, 2.5)
                cr.set_source_rgba(br, bg, bb, 0.95)
                cr.fill()
        return False

    def _on_button_press(self, _widget: Gtk.Widget, event: Gdk.EventButton) -> bool:
        if event.button == 3:
            self._show_context_menu(event)
            return True
        if event.button == 1 and not self.cfg.locked:
            if self.is_wayland:
                # Wayland compositor-managed interactive drag
                self.begin_move_drag(event.button, int(event.x_root), int(event.y_root), event.time)
                return True
            self._dragging = True
            win_x, win_y = self.get_position()
            self._drag_offset_x = int(event.x_root - win_x)
            self._drag_offset_y = int(event.y_root - win_y)
            return True
        return False

    def _on_motion(self, _widget: Gtk.Widget, event: Gdk.EventMotion) -> bool:
        if self._dragging:
            self.move(int(event.x_root - self._drag_offset_x), int(event.y_root - self._drag_offset_y))
            return True
        return False

    def _on_button_release(self, _widget: Gtk.Widget, event: Gdk.EventButton) -> bool:
        if event.button == 1 and self._dragging:
            self._dragging = False
            x, y = self.get_position()
            self.cfg.position = "custom"
            self.cfg.custom_x = max(0, int(x))
            self.cfg.custom_y = max(0, int(y))
            monitor.save_config(self.cfg)
            return True
        return False

    def _show_context_menu(self, event: Gdk.EventButton) -> None:
        menu = Gtk.Menu()
        lock_item = Gtk.CheckMenuItem(label="위치 잠금 (드래그 방지)")
        lock_item.set_active(self.cfg.locked)
        lock_item.connect("toggled", lambda item: (setattr(self.cfg, "locked", item.get_active()), monitor.save_config(self.cfg)))
        menu.append(lock_item)

        above_item = Gtk.CheckMenuItem(label="항상 위에 표시")
        above_item.set_active(self.cfg.layer == "above")
        above_item.connect("toggled", lambda item: (setattr(self.cfg, "layer", "above" if item.get_active() else "normal"), monitor.save_config(self.cfg), self._apply_layer()))
        menu.append(above_item)

        menu.append(Gtk.SeparatorMenuItem())
        open_item = Gtk.MenuItem(label="그놈 애드온 열기")
        open_item.connect("activate", lambda *_: launch_detached(["gnome-addon"]))
        menu.append(open_item)

        quit_item = Gtk.MenuItem(label="위젯 닫기")
        quit_item.connect("activate", lambda *_: Gtk.main_quit())
        menu.append(quit_item)
        menu.show_all()
        menu.popup_at_pointer(event)


def _write_pid() -> None:
    monitor.MONITOR_PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    monitor.MONITOR_PID_FILE.write_text(str(os.getpid()), encoding="utf-8")


def _cleanup_pid() -> None:
    try:
        if monitor.MONITOR_PID_FILE.is_file() and monitor.MONITOR_PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
            monitor.MONITOR_PID_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def main() -> int:
    _write_pid()
    atexit.register(_cleanup_pid)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda *_: (Gtk.main_quit(), False)[1])
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, lambda *_: (Gtk.main_quit(), False)[1])
    SystemMonitorWindow()
    Gtk.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
