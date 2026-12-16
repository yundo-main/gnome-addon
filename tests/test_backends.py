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

    def test_antigravity_app_and_ide_separation_and_sandbox_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app_src = root / "app_pkg"
            ide_src = root / "ide_pkg"
            app_src.mkdir()
            ide_src.mkdir()

            # Include chrome-sandbox (non-SUID) so executable discovery must skip it and detect sandbox need
            for pkg_dir, exe_name in ((app_src, "antigravity-app"), (ide_src, "antigravity-ide")):
                sb = pkg_dir / "chrome-sandbox"
                sb.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                sb.chmod(0o755)
                exe = pkg_dir / exe_name
                exe.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
                exe.chmod(0o755)

            app_dir, app_desk = root / "opt" / "app", root / "apps" / "antigravity-app.desktop"
            ide_dir, ide_desk = root / "opt" / "ide", root / "apps" / "antigravity-ide.desktop"

            ok_app, _ = antigravity.install_local_source(app_src, install_dir=app_dir, desktop_file=app_desk, product="app")
            ok_ide, _ = antigravity.install_local_source(ide_src, install_dir=ide_dir, desktop_file=ide_desk, product="ide")
            self.assertTrue(ok_app)
            self.assertTrue(ok_ide)

            st_app = antigravity.get_status(install_dir=app_dir, desktop_file=app_desk, product="app")
            st_ide = antigravity.get_status(install_dir=ide_dir, desktop_file=ide_desk, product="ide")
            self.assertEqual(st_app.product, "app")
            self.assertEqual(st_ide.product, "ide")
            assert st_app.executable_path is not None and st_ide.executable_path is not None
            self.assertEqual(st_app.executable_path.name, "antigravity-app")
            self.assertEqual(st_ide.executable_path.name, "antigravity-ide")
            self.assertIn("Name[ko]=Antigravity 앱", app_desk.read_text(encoding="utf-8"))
            self.assertIn("Name[ko]=Antigravity IDE", ide_desk.read_text(encoding="utf-8"))

            # Verify AppArmor userns restriction triggers --no-sandbox detection
            fake_sysctl = root / "userns_restrict"
            fake_sysctl.write_text("1\n", encoding="utf-8")
            self.assertTrue(antigravity.needs_no_sandbox(st_app.executable_path, sysctl_path=fake_sysctl))
            fake_sysctl.write_text("0\n", encoding="utf-8")
            self.assertFalse(antigravity.needs_no_sandbox(st_app.executable_path, sysctl_path=fake_sysctl))

            # Uninstalling App does not affect IDE
            ok_rm_app, _ = antigravity.uninstall_local(install_dir=app_dir, desktop_file=app_desk, product="app")
            self.assertTrue(ok_rm_app)
            self.assertFalse(antigravity.get_status(install_dir=app_dir, desktop_file=app_desk, product="app").installed)
            self.assertTrue(antigravity.get_status(install_dir=ide_dir, desktop_file=ide_desk, product="ide").installed)

            # Desktop classification skips url-handler/NoDisplay and separates App vs IDE
            url_h = root / "antigravity-url-handler.desktop"
            url_h.write_text("[Desktop Entry]\nType=Application\nName=URL\nExec=antigravity %U\nNoDisplay=true\n", encoding="utf-8")
            self.assertIsNone(antigravity._classify_desktop_entry(url_h))

            app_only = root / "antigravity.desktop"
            app_only.write_text(
                "[Desktop Entry]\nType=Application\nName=Antigravity\nComment=Google Antigravity Desktop App\nExec=antigravity\nCategories=Development;Utility;\n",
                encoding="utf-8",
            )
            self.assertEqual(antigravity._classify_desktop_entry(app_only), "app")

            ide_only = root / "antigravity-2.desktop"
            ide_only.write_text(
                "[Desktop Entry]\nType=Application\nName=Antigravity\nComment=Agentic IDE\nExec=antigravity\nCategories=Development;IDE;\n",
                encoding="utf-8",
            )
            self.assertEqual(antigravity._classify_desktop_entry(ide_only), "ide")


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
        self.assertEqual(taskmgr.target_key_from_command("resources"), "resources")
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

    def test_desktop_icons_escaping_validation_and_presets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            desk = root / "바탕화면"
            desk.mkdir()
            kor_dir = root / "문서 폴더"
            kor_dir.mkdir()

            # 1) URL with query params, percent encoding, and missing scheme
            ok_u, _, p_u = desktop_icons.create_desktop_shortcut(
                "웹 검색",
                "url",
                "example.com/search?q=한글%20테스트&a=1",
                desktop_dir=desk,
            )
            self.assertTrue(ok_u)
            assert p_u is not None
            txt_u = p_u.read_text(encoding="utf-8")
            self.assertIn("https://example.com/search?q=한글%%20테스트&a=1", txt_u)
            self.assertTrue(desktop_icons.diagnose_desktop_shortcut(p_u, check_trust=False).ok)

            # 2) Folder with Korean characters & space (must exist and pass validation)
            ok_f, _, p_f = desktop_icons.create_desktop_shortcut("내 폴더", "folder", str(kor_dir), desktop_dir=desk)
            self.assertTrue(ok_f)
            assert p_f is not None
            self.assertTrue(desktop_icons.diagnose_desktop_shortcut(p_f, check_trust=False).ok)

            # Missing folder must be rejected
            ok_missing_f, _, _ = desktop_icons.create_desktop_shortcut("없는 폴더", "folder", str(root / "no_such_dir"), desktop_dir=desk)
            self.assertFalse(ok_missing_f)

            # 3) Missing command must be rejected; shell command must be wrapped in sh -c
            ok_bad_cmd, _, _ = desktop_icons.create_desktop_shortcut("없는 앱", "command", "definitely-not-a-real-binary-xyz", desktop_dir=desk)
            self.assertFalse(ok_bad_cmd)

            ok_sh, _, p_sh = desktop_icons.create_desktop_shortcut("셸 작업", "command", "echo hello && echo world", desktop_dir=desk)
            self.assertTrue(ok_sh)
            assert p_sh is not None
            self.assertIn(" -c ", p_sh.read_text(encoding="utf-8"))
            self.assertTrue(desktop_icons.diagnose_desktop_shortcut(p_sh, check_trust=False).ok)

            # 4) Diagnose catches broken desktop file (missing binary, unescaped %, o+w, Exec=/usr/bin/true)
            broken = desk / "broken.desktop"
            broken.write_text(
                "[Desktop Entry]\nType=Application\nName=Broken\nExec=no-such-bin-xyz %20\n",
                encoding="utf-8",
            )
            broken.chmod(0o666)
            diag = desktop_icons.diagnose_desktop_shortcut(broken, check_trust=False)
            self.assertFalse(diag.ok)
            self.assertEqual(diag.status, "broken")
            self.assertTrue(any("실행 권한" in i for i in diag.issues))
            self.assertTrue(any("o+w" in i for i in diag.issues))
            self.assertTrue(any("%2" in i for i in diag.issues))

            dummy = desk / "dummy.desktop"
            dummy.write_text("[Desktop Entry]\nType=Application\nName=Dummy\nExec=/usr/bin/true\n", encoding="utf-8")
            dummy.chmod(0o755)
            self.assertFalse(desktop_icons.diagnose_desktop_shortcut(dummy, check_trust=False).ok)

            # 5) Presets: addon, gdrive, remote, taskmgr, monitor must produce valid launchable .desktop files
            for key in ("addon", "gdrive", "remote", "taskmgr", "monitor"):
                extra = {"mount_dir": root / "MyGoogleDrive"} if key == "gdrive" else {}
                ok_p, msg_p, out_p = desktop_icons.create_quick_preset(key, desktop_dir=desk, **extra)
                self.assertTrue(ok_p, f"preset {key} failed: {msg_p}")
                assert out_p is not None
                d_res = desktop_icons.diagnose_desktop_shortcut(out_p, check_trust=False)
                self.assertTrue(d_res.ok, f"preset {key} diagnosis failed: {d_res.summary}")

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
