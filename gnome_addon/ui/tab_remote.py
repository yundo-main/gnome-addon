#!/usr/bin/env python3
"""Tab 6: Ubuntu GNOME native Remote Desktop (RDP / grdctl) and GDM3 boot auto-login/lock."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from .. import remote_desktop
from .widgets import ActionRow, HelpBanner, LogConsole, PageBox, RowBox, StatusRow, SwitchRow


def build_remote_tab() -> PageBox:
    page = PageBox()
    page.pack_start(
        HelpBanner(
            "Ubuntu 24.04+ GNOME 내장 원격 데스크톱(RDP, 포트 3389)과 부팅 직후 자동 로그인·화면 잠금을 관리합니다.",
            "• Wayland 네이티브: Windows '원격 데스크톱 연결(mstsc)', macOS Windows App, Remmina 등에서 바로 접속할 수 있습니다.\n"
            "• 로그인 전 원격 접속: Ubuntu 24.04 GNOME 설정 → 시스템 → 원격 데스크톱의 '원격 로그인(Remote Login)' 또는 아래 'GDM3 자동 로그인 + 자동 잠금'을 사용하세요.",
        ),
        False,
        True,
        0,
    )
    log = LogConsole("GNOME 원격 데스크톱 로그", height=120)

    st_sec = page.add_section("원격 데스크톱 현재 상태")
    pkg_row = StatusRow("gnome-remote-desktop 패키지")
    rdp_row = StatusRow("GNOME RDP 상태")
    ip_row = StatusRow("로컬 접속 IP (포트 3389)")
    boot_row = StatusRow("부팅 원격 준비 (GDM3 자동 로그인 / 잠금)")
    for r in (pkg_row, rdp_row, ip_row, boot_row):
        st_sec.add_row(r)

    rdp_sec = page.add_section("GNOME 내장 RDP 제어 (grdctl)")
    rdp_act = ActionRow("RDP 서비스 제어", "Wayland/X11 현재 화면을 표준 RDP(3389)로 실시간 공유합니다.")
    inst_btn = Gtk.Button(label="패키지 설치")
    enable_btn = Gtk.Button(label="RDP 켜기")
    enable_btn.get_style_context().add_class("suggested-action")
    disable_btn = Gtk.Button(label="RDP 끄기")
    open_set_btn = Gtk.Button(label="GNOME 설정 열기")
    ref_btn = Gtk.Button(label="새로고침")
    for b in (inst_btn, enable_btn, disable_btn, open_set_btn, ref_btn):
        rdp_act.add_action(b)
    rdp_sec.add_row(rdp_act)

    cred_row = RowBox(spacing=8)
    user_entry = Gtk.Entry()
    user_entry.set_placeholder_text("RDP 아이디")
    user_entry.set_text(remote_desktop.current_username())
    pass_entry = Gtk.Entry()
    pass_entry.set_visibility(False)
    pass_entry.set_placeholder_text("RDP 비밀번호")
    set_cred_btn = Gtk.Button(label="접속 계정 저장")
    cred_row.pack_start(Gtk.Label(label="RDP 접속 계정"), False, False, 0)
    cred_row.pack_start(user_entry, True, True, 0)
    cred_row.pack_start(pass_entry, True, True, 0)
    cred_row.pack_end(set_cred_btn, False, False, 0)
    rdp_sec.add_row(cred_row)

    boot_sec = page.add_section("부팅 직후 원격 접속 설정 (GDM3 자동 로그인 / 자동 잠금)")
    gdm_act = ActionRow(
        "GDM3 부팅 자동 로그인 (/etc/gdm3/custom.conf)",
        "부팅 시 자동으로 사용자 세션을 열어 원격 대기 상태로 만들고, 필요 시 2초 뒤 화면을 자동 잠금합니다.",
    )
    auto_lock_btn = Gtk.Button(label="자동 로그인 + 잠금 켜기 (추천)")
    auto_lock_btn.get_style_context().add_class("suggested-action")
    auto_only_btn = Gtk.Button(label="자동 로그인만 켜기")
    auto_off_btn = Gtk.Button(label="자동 로그인 끄기")
    for b in (auto_lock_btn, auto_only_btn, auto_off_btn):
        gdm_act.add_action(b)
    boot_sec.add_row(gdm_act)

    lock_sw = SwitchRow(
        "로그인 직후 자동 화면 잠금 (loginctl lock-session)",
        "자동 로그인 직후 잠금 화면으로 전환해 물리적 보안을 유지합니다.",
    )
    boot_sec.add_row(lock_sw)

    page.pack_start(log, False, True, 0)

    syncing = {"flag": False}
    busy = [inst_btn, auto_lock_btn, auto_only_btn, auto_off_btn]

    def refresh(*_args) -> None:
        syncing["flag"] = True
        try:
            st = remote_desktop.get_status()
            pkg_row.set_value(
                "<span foreground='#2ec27e'><b>설치됨</b></span>" if st.grd_installed else "<span foreground='#e5a50a'>미설치</span>",
                markup=True,
            )
            if st.rdp_enabled and st.user_service_active:
                rdp_row.set_value("<span foreground='#2ec27e'><b>활성 (실행 중)</b></span>", markup=True)
            elif st.rdp_enabled:
                rdp_row.set_value("<span foreground='#e5a50a'>설정 켜짐 (서비스 대기)</span>", markup=True)
            else:
                rdp_row.set_value("<span foreground='#888888'>비활성</span>", markup=True)

            ip_row.set_value(", ".join(f"{ip}:3389" for ip in st.local_ips) if st.local_ips else "-")

            if st.gdm_autologin_enabled and st.lock_on_login_enabled:
                boot_row.set_value("<span foreground='#2ec27e'><b>GDM3 자동 로그인 ON · 자동 잠금 ON</b></span>", markup=True)
            elif st.gdm_autologin_enabled:
                boot_row.set_value("<span foreground='#e5a50a'><b>GDM3 자동 로그인 ON · 잠금 OFF</b></span>", markup=True)
            else:
                boot_row.set_value("<span foreground='#888888'>자동 로그인 OFF</span>", markup=True)

            lock_sw.switch.set_active(st.lock_on_login_enabled)
            enable_btn.set_sensitive(st.grdctl_available)
            disable_btn.set_sensitive(st.grdctl_available)
            auto_off_btn.set_sensitive(st.gdm_autologin_enabled)
        finally:
            syncing["flag"] = False

    def on_gdm(enable: bool, lock: bool, label: str) -> None:
        def _after(rc: int) -> None:
            if rc == 0:
                ok, msg = remote_desktop.set_lock_on_login(lock)
                log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")
            refresh()

        log.run_command(remote_desktop.build_gdm_autologin_cmd(enable), label, on_complete=_after, disable_widgets=busy)

    inst_btn.connect("clicked", lambda *_: log.run_command(remote_desktop.build_install_grd_cmd(), "gnome-remote-desktop 설치", on_complete=lambda _rc: refresh(), disable_widgets=busy))
    enable_btn.connect("clicked", lambda *_: (log.log_line(remote_desktop.toggle_user_rdp(True)[1]), refresh()))
    disable_btn.connect("clicked", lambda *_: (log.log_line(remote_desktop.toggle_user_rdp(False)[1]), refresh()))
    set_cred_btn.connect("clicked", lambda *_: (log.log_line(remote_desktop.set_rdp_credentials(user_entry.get_text(), pass_entry.get_text())[1]), pass_entry.set_text("")))
    open_set_btn.connect("clicked", lambda *_: remote_desktop.open_gnome_sharing_settings())
    auto_lock_btn.connect("clicked", lambda *_: on_gdm(True, True, "GDM3 자동 로그인 + 잠금 활성화"))
    auto_only_btn.connect("clicked", lambda *_: on_gdm(True, False, "GDM3 자동 로그인 활성화"))
    auto_off_btn.connect("clicked", lambda *_: on_gdm(False, False, "GDM3 자동 로그인 해제"))
    lock_sw.switch.connect("notify::active", lambda *_: None if syncing["flag"] else (log.log_line(remote_desktop.set_lock_on_login(lock_sw.switch.get_active())[1]), refresh()))
    ref_btn.connect("clicked", refresh)

    refresh()
    return page
