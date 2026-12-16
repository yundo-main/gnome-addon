#!/usr/bin/env python3
"""Tab 5: Google Drive automatic mount via rclone + systemd --user + Nautilus bookmark."""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from .. import desktop_icons, gdrive
from .widgets import ActionRow, HelpBanner, LogConsole, PageBox, RowBox, StatusRow, SwitchRow


def build_gdrive_tab() -> PageBox:
    page = PageBox()
    page.pack_start(
        HelpBanner(
            "rclone + systemd --user 단일 방식으로 Google Drive를 ~/GoogleDrive에 마운트하고 파일 탐색기(Nautilus) 사이드바에 연결합니다.",
            "• 순서: ① 'rclone / fuse3 설치' → ② 'Google 계정 인증' → ③ 리모트 선택 후 '마운트 연결'.\n"
            "• 로그인 시 자동 마운트를 켜 두면 재부팅 후에도 탐색기에서 바로 Google Drive 파일을 열 수 있습니다.",
        ),
        False,
        True,
        0,
    )
    log = LogConsole("Google Drive 마운트 로그", height=120)

    st_sec = page.add_section("연결 상태")
    tool_row = StatusRow("rclone / fuse3")
    mount_row = StatusRow("마운트 상태")
    svc_row = StatusRow("systemd 자동 연결")
    for r in (tool_row, mount_row, svc_row):
        st_sec.add_row(r)

    cfg_sec = page.add_section("Google Drive 계정 연결 및 마운트")
    tool_act = ActionRow("필수 도구 및 Google OAuth 인증", "rclone/fuse3를 설치하고 브라우저로 Google Drive 계정을 연결합니다.")
    inst_btn = Gtk.Button(label="rclone 설치")
    auth_btn = Gtk.Button(label="Google 계정 인증")
    ref_btn = Gtk.Button(label="새로고침")
    for b in (inst_btn, auth_btn, ref_btn):
        tool_act.add_action(b)
    cfg_sec.add_row(tool_act)

    rem_row = RowBox()
    rem_combo = Gtk.ComboBoxText()
    rem_row.pack_start(Gtk.Label(label="연결된 rclone 리모트"), False, False, 0)
    rem_row.pack_end(rem_combo, False, False, 0)
    cfg_sec.add_row(rem_row)

    dir_row = RowBox()
    dir_entry = Gtk.Entry()
    dir_entry.set_text(str(gdrive.DEFAULT_MOUNT_DIR))
    dir_row.pack_start(Gtk.Label(label="마운트 경로"), False, False, 0)
    dir_row.pack_end(dir_entry, True, True, 0)
    cfg_sec.add_row(dir_row)

    auto_sw = SwitchRow("로그인 시 Google Drive 자동 마운트", "systemd --user (rclone-gdrive.service) 활성화")
    auto_sw.switch.set_active(True)
    cfg_sec.add_row(auto_sw)

    mnt_act = ActionRow("마운트 제어", "마운트 시 Nautilus 왼쪽 사이드바 북마크가 자동 등록됩니다.")
    mnt_btn = Gtk.Button(label="마운트 연결")
    mnt_btn.get_style_context().add_class("suggested-action")
    open_btn = Gtk.Button(label="탐색기 열기")
    desk_btn = Gtk.Button(label="바탕화면 아이콘")
    unmnt_btn = Gtk.Button(label="연결 해제")
    unmnt_btn.get_style_context().add_class("destructive-action")
    for b in (mnt_btn, open_btn, desk_btn, unmnt_btn):
        mnt_act.add_action(b)
    cfg_sec.add_row(mnt_act)

    page.pack_start(log, False, True, 0)

    def refresh(*_args) -> None:
        st = gdrive.get_status()
        tool_row.set_value(
            "<span foreground='#2ec27e'><b>설치됨</b></span>" if (st.rclone_installed and st.fuse_installed) else "<span foreground='#e5a50a'>미설치</span>",
            markup=True,
        )
        mount_row.set_value(
            f"<span foreground='#2ec27e'><b>연결됨 ({st.mount_dir})</b></span>" if st.mounted else "<span foreground='#888888'>연결 안 됨</span>",
            markup=True,
        )
        svc_row.set_value(f"{'활성' if st.service_active else '중지'} · {'자동실행 ON' if st.service_enabled else '자동실행 OFF'}")

        rem_combo.remove_all()
        for r in st.remotes:
            rem_combo.append(r, f"{r}:")
        if st.configured_remote and st.configured_remote in st.remotes:
            rem_combo.set_active_id(st.configured_remote)
        elif st.remotes:
            rem_combo.set_active(0)
        dir_entry.set_text(str(st.mount_dir))
        mnt_btn.set_sensitive(bool(st.remotes))
        open_btn.set_sensitive(st.mounted)
        unmnt_btn.set_sensitive(st.mounted or st.service_active)

    def on_mount(*_args) -> None:
        rem = rem_combo.get_active_id()
        if not rem:
            log.log_line("[오류] 먼저 'Google 계정 인증'으로 rclone 리모트를 생성해 주세요.")
            return
        ok, msg = gdrive.mount_gdrive(rem, Path(dir_entry.get_text().strip() or str(gdrive.DEFAULT_MOUNT_DIR)), auto_sw.switch.get_active())
        log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")
        refresh()

    inst_btn.connect("clicked", lambda *_: log.run_command(gdrive.build_install_rclone_cmd(), "rclone / fuse3 설치", on_complete=lambda _rc: refresh(), disable_widgets=[inst_btn]))
    auth_btn.connect("clicked", lambda *_: log.log_line("[안내] 터미널 인증 마법사를 열었습니다. 완료 후 '새로고침'을 누르세요." if gdrive.launch_oauth_wizard() else "[오류] 터미널 실행 실패"))
    mnt_btn.connect("clicked", on_mount)
    open_btn.connect("clicked", lambda *_: gdrive.open_mount_folder(Path(dir_entry.get_text().strip() or str(gdrive.DEFAULT_MOUNT_DIR))))
    desk_btn.connect(
        "clicked",
        lambda *_: (lambda r: log.log_line(f"{'[완료]' if r[0] else '[오류]'} {r[1]}"))(
            desktop_icons.create_quick_preset("gdrive", mount_dir=Path(dir_entry.get_text().strip() or str(gdrive.DEFAULT_MOUNT_DIR)))
        ),
    )
    unmnt_btn.connect("clicked", lambda *_: (log.log_line(gdrive.unmount_gdrive(disable_autostart=not auto_sw.switch.get_active())[1]), refresh()))
    ref_btn.connect("clicked", refresh)

    refresh()
    return page
