#!/usr/bin/env python3
"""Pure GTK3 reusable widgets for GNOME Addon (zero xapp/cinnamon dependency)."""

from __future__ import annotations

from typing import Callable, Iterable, Optional, Sequence

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango

from ..runner import run_async_stream

_MODIFIER_KEYVALS = {
    Gdk.KEY_Shift_L, Gdk.KEY_Shift_R,
    Gdk.KEY_Control_L, Gdk.KEY_Control_R,
    Gdk.KEY_Alt_L, Gdk.KEY_Alt_R,
    Gdk.KEY_Super_L, Gdk.KEY_Super_R,
    Gdk.KEY_Meta_L, Gdk.KEY_Meta_R,
    Gdk.KEY_Hyper_L, Gdk.KEY_Hyper_R,
    Gdk.KEY_Caps_Lock, Gdk.KEY_Num_Lock,
}


def format_accel_label(accel: str) -> str:
    clean = (accel or "").strip()
    if not clean:
        return "미지정 (클릭하여 입력)"
    keyval, mods = Gtk.accelerator_parse(clean)
    if keyval != 0:
        label = Gtk.accelerator_get_label(keyval, mods)
        if label:
            return label
    return clean


class PageBox(Gtk.Box):
    """Vertical scrollable settings page container."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.set_border_width(16)

    def add_section(self, title: str) -> "SectionBox":
        sec = SectionBox(title)
        self.pack_start(sec, False, True, 0)
        return sec


class SectionBox(Gtk.Box):
    """GNOME PreferencesGroup-like titled section with framed row list."""

    def __init__(self, title: str) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        lbl = Gtk.Label()
        lbl.set_markup(f"<b>{GLib.markup_escape_text(title)}</b>")
        lbl.set_xalign(0.0)
        self.pack_start(lbl, False, False, 0)

        frame = Gtk.Frame()
        frame.set_shadow_type(Gtk.ShadowType.IN)
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        frame.add(self.listbox)
        self.pack_start(frame, False, True, 0)

    def add_row(self, widget: Gtk.Widget) -> None:
        row = Gtk.ListBoxRow()
        row.set_activatable(False)
        row.set_selectable(False)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.set_border_width(10)
        box.pack_start(widget, True, True, 0)
        row.add(box)
        self.listbox.add(row)

    def add_note(self, text: str) -> None:
        lbl = Gtk.Label(label=text)
        lbl.set_xalign(0.0)
        lbl.set_line_wrap(True)
        lbl.get_style_context().add_class("dim-label")
        self.pack_start(lbl, False, False, 0)


class RowBox(Gtk.Box):
    """Simple horizontal row widget."""

    def __init__(self, spacing: int = 8) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=spacing)


class SwitchRow(Gtk.Box):
    """Label + Gtk.Switch row with optional tooltip."""

    def __init__(self, title: str, subtitle: str = "", tooltip: str = "") -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        lbl = Gtk.Label(label=title)
        lbl.set_xalign(0.0)
        lbl.set_line_wrap(True)
        text_box.pack_start(lbl, False, False, 0)
        if subtitle:
            sub = Gtk.Label(label=subtitle)
            sub.set_xalign(0.0)
            sub.set_line_wrap(True)
            sub.get_style_context().add_class("dim-label")
            text_box.pack_start(sub, False, False, 0)

        self.switch = Gtk.Switch()
        self.switch.set_valign(Gtk.Align.CENTER)
        self.pack_start(text_box, True, True, 0)
        self.pack_end(self.switch, False, False, 0)
        if tooltip:
            self.set_tooltip_text(tooltip)


class StatusRow(Gtk.Box):
    """Key-value status display row."""

    def __init__(self, title: str, initial_value: str = "-", tooltip: str = "") -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.label = Gtk.Label(label=title)
        self.label.set_xalign(0.0)
        self.value_label = Gtk.Label()
        self.value_label.set_xalign(1.0)
        self.value_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.value_label.set_selectable(True)
        self.set_value(initial_value)
        self.pack_start(self.label, False, False, 0)
        self.pack_end(self.value_label, True, True, 0)
        if tooltip:
            self.set_tooltip_text(tooltip)

    def set_value(self, text: str, markup: bool = False) -> None:
        if markup:
            self.value_label.set_markup(text)
        else:
            self.value_label.set_text(text)


class ActionRow(Gtk.Box):
    """Title + subtitle on left, action buttons on right."""

    def __init__(self, title: str, subtitle: str = "") -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title_lbl = Gtk.Label()
        title_lbl.set_markup(f"<b>{GLib.markup_escape_text(title)}</b>")
        title_lbl.set_xalign(0.0)
        title_lbl.set_line_wrap(True)
        text_box.pack_start(title_lbl, False, False, 0)
        if subtitle:
            sub_lbl = Gtk.Label(label=subtitle)
            sub_lbl.set_xalign(0.0)
            sub_lbl.set_line_wrap(True)
            sub_lbl.get_style_context().add_class("dim-label")
            text_box.pack_start(sub_lbl, False, False, 0)

        self.button_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.button_box.set_valign(Gtk.Align.CENTER)
        self.pack_start(text_box, True, True, 0)
        self.pack_end(self.button_box, False, False, 0)

    def add_action(self, widget: Gtk.Widget) -> None:
        self.button_box.pack_start(widget, False, False, 0)


class ShortcutCaptureButton(Gtk.Box):
    """Interactive shortcut capture toggle button + clear button."""

    def __init__(
        self,
        initial_accel: str = "",
        on_changed: Optional[Callable[[str], None]] = None,
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._accel = initial_accel.strip()
        self._capturing = False
        self._on_changed = on_changed

        self.button = Gtk.ToggleButton()
        self.button.set_size_request(195, -1)
        self.button.set_tooltip_text("클릭한 뒤 원하는 키 조합을 누르세요. (ESC: 취소, BackSpace: 해제)")
        self.button.connect("toggled", self._on_toggled)
        self.button.connect("key-press-event", self._on_key_press)
        self.button.connect("focus-out-event", self._on_focus_out)

        self.clear_btn = Gtk.Button(label="해제")
        self.clear_btn.set_tooltip_text("단축키 지정을 해제합니다.")
        self.clear_btn.connect("clicked", lambda *_: self.set_accel("", notify=True))

        self.pack_start(self.button, False, False, 0)
        self.pack_start(self.clear_btn, False, False, 0)
        self._refresh_label()

    def get_accel(self) -> str:
        return self._accel

    def set_accel(self, accel: str, notify: bool = False) -> None:
        self._accel = (accel or "").strip()
        self._capturing = False
        if self.button.get_active():
            self.button.set_active(False)
        self._refresh_label()
        if notify and self._on_changed:
            self._on_changed(self._accel)

    def _refresh_label(self) -> None:
        self.button.set_label("원하는 키 조합을 누르세요..." if self._capturing else format_accel_label(self._accel))
        self.clear_btn.set_sensitive(bool(self._accel) and not self._capturing)

    def _on_toggled(self, btn: Gtk.ToggleButton) -> None:
        self._capturing = btn.get_active()
        if self._capturing:
            btn.grab_focus()
        self._refresh_label()

    def _on_focus_out(self, *_args) -> bool:
        if self._capturing:
            self._capturing = False
            self.button.set_active(False)
            self._refresh_label()
        return False

    def _on_key_press(self, _widget: Gtk.Widget, event: Gdk.EventKey) -> bool:
        if not self._capturing:
            return False
        if event.keyval in _MODIFIER_KEYVALS:
            return True
        mods = event.state & Gtk.accelerator_get_default_mod_mask()
        if mods == 0 and event.keyval == Gdk.KEY_Escape:
            self._capturing = False
            self.button.set_active(False)
            self._refresh_label()
            return True
        if mods == 0 and event.keyval == Gdk.KEY_BackSpace:
            self.set_accel("", notify=True)
            return True
        accel = Gtk.accelerator_name(event.keyval, mods)
        if accel:
            self.set_accel(accel, notify=True)
        return True


class HelpBanner(Gtk.Frame):
    """Expandable Korean help banner."""

    def __init__(self, summary: str, details: str) -> None:
        super().__init__()
        self.set_shadow_type(Gtk.ShadowType.ETCHED_IN)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        inner.set_border_width(10)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        icon = Gtk.Image.new_from_icon_name("dialog-information-symbolic", Gtk.IconSize.MENU)
        summary_lbl = Gtk.Label()
        summary_lbl.set_markup(f"<b>안내</b>  {GLib.markup_escape_text(summary)}")
        summary_lbl.set_xalign(0.0)
        summary_lbl.set_line_wrap(True)

        toggle_btn = Gtk.ToggleButton(label="도움말")
        toggle_btn.set_valign(Gtk.Align.CENTER)
        header.pack_start(icon, False, False, 0)
        header.pack_start(summary_lbl, True, True, 0)
        header.pack_end(toggle_btn, False, False, 0)

        revealer = Gtk.Revealer()
        revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        revealer.set_transition_duration(150)

        detail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        detail_box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
        detail_lbl = Gtk.Label(label=details)
        detail_lbl.set_xalign(0.0)
        detail_lbl.set_line_wrap(True)
        detail_lbl.set_selectable(True)
        detail_lbl.get_style_context().add_class("dim-label")
        detail_box.pack_start(detail_lbl, False, False, 0)
        revealer.add(detail_box)

        def _on_toggled(btn: Gtk.ToggleButton) -> None:
            opened = btn.get_active()
            revealer.set_reveal_child(opened)
            btn.set_label("닫기" if opened else "도움말")

        toggle_btn.connect("toggled", _on_toggled)
        inner.pack_start(header, False, False, 0)
        inner.pack_start(revealer, False, False, 0)
        self.add(inner)


class LogConsole(Gtk.Box):
    """Scrollable monospace log viewer with async streaming runner."""

    def __init__(self, title: str = "작업 로그", height: int = 125) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl = Gtk.Label()
        lbl.set_markup(f"<b>{GLib.markup_escape_text(title)}</b>")
        lbl.set_xalign(0.0)
        self.spinner = Gtk.Spinner()
        self.status_label = Gtk.Label(label="대기 중")
        self.status_label.get_style_context().add_class("dim-label")
        clear_btn = Gtk.Button(label="지우기")
        clear_btn.connect("clicked", lambda *_: self.clear())

        header.pack_start(lbl, False, False, 0)
        header.pack_start(self.spinner, False, False, 0)
        header.pack_start(self.status_label, False, False, 0)
        header.pack_end(clear_btn, False, False, 0)
        self.pack_start(header, False, False, 0)

        self.buffer = Gtk.TextBuffer()
        self.textview = Gtk.TextView(buffer=self.buffer)
        self.textview.set_editable(False)
        self.textview.set_cursor_visible(False)
        self.textview.set_monospace(True)
        self.textview.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.textview.set_left_margin(6)
        self.textview.set_right_margin(6)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroller.set_min_content_height(height)
        scroller.set_shadow_type(Gtk.ShadowType.IN)
        scroller.add(self.textview)
        self.pack_start(scroller, True, True, 0)
        self._running = False

    def clear(self) -> None:
        self.buffer.set_text("")

    def log_line(self, line: str) -> None:
        end_iter = self.buffer.get_end_iter()
        self.buffer.insert(end_iter, line + "\n")
        mark = self.buffer.create_mark(None, self.buffer.get_end_iter(), False)
        self.textview.scroll_to_mark(mark, 0.0, True, 0.0, 1.0)
        self.buffer.delete_mark(mark)

    def run_command(
        self,
        cmd: Sequence[str],
        task_name: str,
        on_complete: Optional[Callable[[int], None]] = None,
        disable_widgets: Optional[Iterable[Gtk.Widget]] = None,
    ) -> None:
        if self._running:
            self.log_line("[안내] 이미 다른 작업이 실행 중입니다.")
            return
        self._running = True
        widgets = list(disable_widgets or [])
        for w in widgets:
            w.set_sensitive(False)
        self.spinner.start()
        self.status_label.set_text(f"실행 중: {task_name}")
        self.log_line(f"=== {task_name} 시작 ===")

        def _on_line(text: str) -> None:
            GLib.idle_add(self.log_line, text)

        def _on_done(rc: int) -> None:
            def _finish() -> bool:
                self._running = False
                self.spinner.stop()
                for w in widgets:
                    w.set_sensitive(True)
                if rc == 0:
                    self.status_label.set_text(f"완료: {task_name}")
                    self.log_line(f"=== {task_name} 완료 (성공) ===\n")
                else:
                    self.status_label.set_text(f"실패 (코드 {rc}): {task_name}")
                    self.log_line(f"=== {task_name} 실패 (종료 코드 {rc}) ===\n")
                if on_complete:
                    on_complete(rc)
                return False

            GLib.idle_add(_finish)

        run_async_stream(cmd, on_line=_on_line, on_done=_on_done)
