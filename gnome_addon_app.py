#!/usr/bin/env python3
"""Standalone GTK3 desktop application: Ubuntu GNOME Addon (우분투 그놈 애드온)."""

from __future__ import annotations

import os
import sys

_APP_DIR = os.path.dirname(os.path.realpath(__file__))
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, Gtk

from gnome_addon import __version__
from gnome_addon.runner import detect_session_type
from gnome_addon.ui.tab_antigravity import build_antigravity_app_tab, build_antigravity_ide_tab
from gnome_addon.ui.tab_browsers import build_browsers_tab
from gnome_addon.ui.tab_desktop_icons import build_desktop_icons_tab
from gnome_addon.ui.tab_fonts import build_fonts_tab
from gnome_addon.ui.tab_gdrive import build_gdrive_tab
from gnome_addon.ui.tab_hangul import build_hangul_tab
from gnome_addon.ui.tab_memory import build_memory_tab
from gnome_addon.ui.tab_monitor import build_monitor_tab
from gnome_addon.ui.tab_remote import build_remote_tab
from gnome_addon.ui.tab_shortcuts import build_shortcuts_tab
from gnome_addon.ui.tab_taskmgr import build_taskmgr_tab
from gnome_addon.ui.tab_uninstaller import build_uninstaller_tab


def _wrap_scrollable(widget: Gtk.Widget) -> Gtk.ScrolledWindow:
    scroller = Gtk.ScrolledWindow()
    scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroller.set_shadow_type(Gtk.ShadowType.NONE)
    scroller.add(widget)
    return scroller


class GnomeAddonWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application) -> None:
        super().__init__(application=app, title="우분투 그놈 애드온")
        self.set_default_size(980, 680)
        self.set_position(Gtk.WindowPosition.CENTER)

        assets_dir = os.path.join(_APP_DIR, "assets")
        if os.path.isdir(assets_dir):
            theme = Gtk.IconTheme.get_default()
            if theme is not None:
                theme.append_search_path(assets_dir)
        icon_file = os.path.join(assets_dir, "gnome-addon.svg")
        if os.path.isfile(icon_file):
            try:
                self.set_icon_from_file(icon_file)
            except Exception:
                self.set_icon_name("gnome-addon")
        else:
            self.set_icon_name("gnome-addon")

        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.set_title("우분투 그놈 애드온")
        header.set_subtitle(f"Ubuntu / GNOME 유틸리티 v{__version__} · {detect_session_type().upper()}")
        self.set_titlebar(header)

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)

        stack = Gtk.Stack()
        stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        stack.set_transition_duration(120)
        stack.set_hexpand(True)
        stack.set_vexpand(True)

        sidebar = Gtk.StackSidebar()
        sidebar.set_stack(stack)
        sidebar.set_size_request(180, -1)

        sections = [
            ("hangul", "한영키 최적화", build_hangul_tab),
            ("shortcuts", "단축키 관리", build_shortcuts_tab),
            ("browsers", "브라우저", build_browsers_tab),
            ("antigravity_app", "Antigravity 앱", build_antigravity_app_tab),
            ("antigravity_ide", "Antigravity IDE", build_antigravity_ide_tab),
            ("gdrive", "Google Drive", build_gdrive_tab),
            ("remote", "원격 데스크톱", build_remote_tab),
            ("taskmgr", "작업관리자", build_taskmgr_tab),
            ("memory", "메모리 최적화", build_memory_tab),
            ("monitor", "시스템 모니터", build_monitor_tab),
            ("fonts", "폰트 관리", build_fonts_tab),
            ("desktop", "바탕화면 아이콘", build_desktop_icons_tab),
            ("uninstaller", "프로그램 삭제", build_uninstaller_tab),
        ]
        for page_id, title, builder in sections:
            stack.add_titled(_wrap_scrollable(builder()), page_id, title)

        root.pack_start(sidebar, False, False, 0)
        root.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
        root.pack_start(stack, True, True, 0)

        self.add(root)
        self.show_all()


class GnomeAddonApp(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(application_id="io.github.yundo_main.gnome_addon", flags=Gio.ApplicationFlags.FLAGS_NONE)

    def do_activate(self) -> None:
        win = self.props.active_window
        if not win:
            win = GnomeAddonWindow(self)
        win.present()


def main() -> int:
    app = GnomeAddonApp()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
