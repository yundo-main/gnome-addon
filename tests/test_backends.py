#!/usr/bin/env python3
"""Unit tests for gnome_addon backend modules."""

from __future__ import annotations

import io
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

from gnome_addon import (
    antigravity,
    browsers,
    desktop_icons,
    fonts,
    gdrive,
    hangul,
    keybindings,
    memory_opt,
    monitor,
    remote_desktop,
    shortcuts,
    taskmgr,
    uninstaller,
)


class TestGnomeKeybindingsAndShortcuts(unittest.TestCase):
    def test_custom_path_helpers(self) -> None:
        p = keybindings.path_for_id("gnome-addon-taskmgr")
        self.assertEqual(p, "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/gnome-addon-taskmgr/")
        self.assertEqual(keybindings.id_from_path(p), "gnome-addon-taskmgr")

    def test_toggle_accel_and_delete_guard(self) -> None:
        base = ["<Control><Shift>Print"]
        added = shortcuts.toggle_accel_in_list(base, "<Shift><Super>s", True)
        self.assertEqual(added, ["<Control><Shift>Print", "<Shift><Super>s"])
        dedup = shortcuts.toggle_accel_in_list(added, "<super><shift>S", True)
        self.assertEqual(len(dedup), 2)
        removed = shortcuts.toggle_accel_in_list(added, "<Shift><Super>s", False)
        self.assertEqual(removed, ["<Control><Shift>Print"])

        ok, _ = shortcuts.delete_user_custom_shortcut("custom0")
        self.assertFalse(ok)


class TestHangulBackend(unittest.TestCase):
    def test_optimize_fcitx5_and_profile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            ok, logs = hangul.optimize_fcitx5_config(home_dir=home)
            self.assertTrue(ok)
            self.assertGreaterEqual(len(logs), 2)
            self.assertTrue(hangul._fcitx5_is_optimized(home / ".config" / "fcitx5"))
            self.assertIn("Name=hangul", (home / ".config" / "fcitx5" / "profile").read_text(encoding="utf-8"))


class TestRemoteDesktopBackend(unittest.TestCase):
    def test_parse_grdctl_and_gdm_autologin_and_lock(self) -> None:
        sample_grd = (
            "Overall:\n"
            "  Unit status: active\n"
            "RDP:\n"
            "  Status: enabled\n"
            "  Port: 3389\n"
            "  View-only: no\n"
        )
        self.assertEqual(remote_desktop.parse_grdctl_status(sample_grd), (True, False))

        gdm_on = "[daemon]\nAutomaticLoginEnable = true\nAutomaticLogin = alice\n"
        self.assertTrue(remote_desktop.parse_gdm_autologin(gdm_on, "alice"))
        self.assertFalse(remote_desktop.parse_gdm_autologin(gdm_on, "bob"))

        gdm_off = "[daemon]\n#AutomaticLoginEnable = true\nAutomaticLogin = alice\n"
        self.assertFalse(remote_desktop.parse_gdm_autologin(gdm_off, "alice"))

        self.assertTrue(remote_desktop.parse_gdm_wayland_disabled("[daemon]\nWaylandEnable=false\n"))
        self.assertFalse(remote_desktop.parse_gdm_wayland_disabled("[daemon]\n#WaylandEnable=false\n"))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            self.assertFalse(remote_desktop.is_lock_on_login_enabled(home))
            ok_on, _ = remote_desktop.set_lock_on_login(True, home_dir=home)
            self.assertTrue(ok_on)
            self.assertIn("loginctl lock-session", remote_desktop.get_lock_on_login_path(home).read_text(encoding="utf-8"))
            ok_off, _ = remote_desktop.set_lock_on_login(False, home_dir=home)
            self.assertTrue(ok_off)
            self.assertFalse(remote_desktop.is_lock_on_login_enabled(home))

            sess_file = root / ".chrome-remote-desktop-session"
            ok_s, _ = remote_desktop.ensure_crd_session_script(sess_file)
            self.assertTrue(ok_s)
            self.assertIn("gnome-session", sess_file.read_text(encoding="utf-8"))

            fake_lib = root / "shared_lib.py"
            fake_lib.write_text("# orig\n", encoding="utf-8")
            self.assertFalse(remote_desktop.is_crd_display0_patched(fake_lib))
            fake_lib.write_text(f"# {remote_desktop.DISPLAY0_PATCH_MARKER}\n", encoding="utf-8")
            self.assertTrue(remote_desktop.is_crd_display0_patched(fake_lib))

        with self.assertRaises(ValueError):
            remote_desktop.build_crd_service_cmd("bad-action")
        self.assertIn("set-gdm-wayland", remote_desktop.build_gdm_wayland_cmd(False))

        with tempfile.TemporaryDirectory() as tmp:
            xs = Path(tmp)
            self.assertFalse(remote_desktop.has_gnome_xorg_session(xs))
            (xs / "ubuntu-xorg.desktop").write_text("[Desktop Entry]\n", encoding="utf-8")
            self.assertTrue(remote_desktop.has_gnome_xorg_session(xs))


class TestBrowsersAndAntigravity(unittest.TestCase):
    def test_apt_policy_parser(self) -> None:
        self.assertEqual(
            browsers.parse_apt_policy("google-chrome-stable:\n  Installed: 130.0\n  Candidate: 131.0\n"),
            ("130.0", "131.0"),
        )
        self.assertEqual(
            browsers.parse_apt_policy("naver-whale-stable:\n  설치: (없음)\n  후보: 5.0\n"),
            (None, "5.0"),
        )

    def test_antigravity_local_tar_install_and_uninstall(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "ag.tar.gz"
            inst_dir = root / "opt" / "ag"
            desk = root / "apps" / "ag.desktop"
            with tarfile.open(archive, "w:gz") as tf:
                data = b"#!/bin/sh\necho ok\n"
                info = tarfile.TarInfo("ag/antigravity-ide")
                info.size = len(data)
                info.mode = 0o755
                tf.addfile(info, io.BytesIO(data))

            ok, _ = antigravity.install_local_source(archive, install_dir=inst_dir, desktop_file=desk)
            self.assertTrue(ok)
            self.assertTrue(desk.is_file())
            st = antigravity.get_status(install_dir=inst_dir, desktop_file=desk)
            self.assertTrue(st.installed)
            ok_rm, _ = antigravity.uninstall_local(install_dir=inst_dir, desktop_file=desk)
            self.assertTrue(ok_rm)
            self.assertFalse(desk.exists())


class TestGDriveAndTaskMgr(unittest.TestCase):
    def test_gdrive_unit_and_bookmark(self) -> None:
        unit = gdrive.render_systemd_unit("mydrive", Path("/tmp/gd"), rclone_bin="/usr/bin/rclone", fusermount_bin="/usr/bin/fusermount3")
        self.assertIn("mount mydrive: /tmp/gd", unit)
        self.assertEqual(gdrive.parse_service_unit(unit), ("mydrive", Path("/tmp/gd")))
        with self.assertRaises(ValueError):
            gdrive.render_systemd_unit("bad;rm", Path("/tmp/gd"))

        with tempfile.TemporaryDirectory() as tmp:
            bm = Path(tmp) / "bookmarks"
            ok, _ = gdrive.ensure_nautilus_bookmark(Path(tmp) / "GoogleDrive", bookmarks_file=bm)
            self.assertTrue(ok)
            self.assertTrue(gdrive.has_nautilus_bookmark(Path(tmp) / "GoogleDrive", bookmarks_file=bm))

    def test_taskmgr_target_roundtrip(self) -> None:
        self.assertEqual(taskmgr.target_key_from_command("gnome-system-monitor"), "gnome_system_monitor")
        self.assertEqual(taskmgr.target_key_from_command(taskmgr.target_command_for("mission_center")), "mission_center")


class TestMonitorAndMemory(unittest.TestCase):
    def test_monitor_parsers_battery_and_upower(self) -> None:
        p1 = monitor.parse_proc_stat_cpu("cpu 100 0 100 800 0 0 0 0\n")
        p2 = monitor.parse_proc_stat_cpu("cpu 150 0 150 900 0 0 0 0\n")
        self.assertEqual(monitor.compute_cpu_percent(p1, p2), 50.0)

        with tempfile.TemporaryDirectory() as tmp:
            ps = Path(tmp)
            self.assertIsNone(monitor.read_battery_info(ps))
            bat = ps / "BAT0"
            bat.mkdir()
            (bat / "type").write_text("Battery\n", encoding="utf-8")
            (bat / "present").write_text("1\n", encoding="utf-8")
            (bat / "status").write_text("Discharging\n", encoding="utf-8")
            (bat / "energy_now").write_text("20000000\n", encoding="utf-8")
            (bat / "energy_full").write_text("40000000\n", encoding="utf-8")
            (bat / "power_now").write_text("10000000\n", encoding="utf-8")
            info = monitor.read_battery_info(ps)
            assert info is not None
            self.assertEqual(info.percent, 50.0)
            self.assertEqual(info.remaining_min, 120)

        self.assertEqual(monitor.parse_upower_remaining_minutes("  time to empty: 2.5 hours\n", "Discharging"), 150)
        self.assertEqual(monitor.parse_upower_remaining_minutes("  time to full: 18 minutes\n", "Charging"), 18)

    def test_memory_validation(self) -> None:
        with self.assertRaises(ValueError):
            memory_opt.build_apply_sysctl_cmd(150, 50)
        with self.assertRaises(ValueError):
            memory_opt.build_enable_zram_cmd(5)


class TestFontsDesktopIconsAndUninstaller(unittest.TestCase):
    def test_font_zip_extract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            z = root / "f.zip"
            with zipfile.ZipFile(z, "w") as zf:
                zf.writestr("Demo-Regular.ttf", b"fake-ttf")
            self.assertEqual(fonts.extract_fonts_from_zip(z, root / "out"), 1)

    def test_desktop_icons_crud(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            desk = Path(tmp) / "Desktop"
            ok, _, p = desktop_icons.create_desktop_shortcut("테스트", "url", "https://ubuntu.com", desktop_dir=desk)
            self.assertTrue(ok)
            assert p is not None
            self.assertEqual(len(desktop_icons.list_desktop_shortcuts(desk)), 1)
            self.assertTrue(desktop_icons.remove_desktop_shortcut(p)[0])

    def test_uninstaller_apt_snap_flatpak_guards(self) -> None:
        self.assertTrue(uninstaller.is_protected_apt_package("ubuntu-desktop"))
        self.assertTrue(uninstaller.is_protected_apt_package("gnome-shell"))
        self.assertTrue(uninstaller.is_protected_snap("core24"))
        self.assertTrue(uninstaller.is_protected_snap("gnome-42-2204"))
        self.assertFalse(uninstaller.is_protected_snap("firefox"))

        with self.assertRaises(ValueError):
            uninstaller.build_remove_apt_cmd("gnome-shell")
        with self.assertRaises(ValueError):
            uninstaller.build_remove_snap_cmd("snapd")

        snaps = uninstaller.parse_snap_list(
            "Name     Version  Rev  Tracking       Publisher  Notes\n"
            "core24   2024     10   latest/stable  canonical  base\n"
            "firefox  132.0    50   latest/stable  mozilla    -\n"
        )
        self.assertEqual([s.identifier for s in snaps], ["firefox"])


if __name__ == "__main__":
    unittest.main()
