#!/usr/bin/env python3
"""Tab 6: Ubuntu GNOME Remote Desktop — both Chrome Remote Desktop (:20 Wayland / :0 Xorg) & GNOME RDP."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from .. import desktop_icons, remote_desktop
from .widgets import ActionRow, HelpBanner, LogConsole, PageBox, RowBox, StatusRow, SwitchRow


def build_remote_tab() -> PageBox:
    page = PageBox()
    page.pack_start(
        HelpBanner(
            "Ubuntu 26.04 LTS (Wayland) 네이티브 GNOME RDP(포트 3389 · 로그인 화면 원격 로그인 지원)와 Chrome 원격 데스크톱을 모두 관리합니다.",
            "• Ubuntu 26.04 추천: GNOME 내장 RDP(포트 3389)는 Wayland 현재 화면을 그대로 실시간 공유하며, GDM3 로그인 전 원격 로그인도 기본 지원합니다.\n"
            "• Chrome 원격 방식 1 (가상 세션 :20): Ubuntu 26.04 Wayland 환경에서 Google 계정으로 외부 접속합니다.\n"
            "• Chrome 원격 방식 2 (현재 화면 :0 실시간 공유): Xorg 세션이 존재하는 환경(예: Ubuntu 24.04 Xorg)에서만 활성화되며, 26.04 Wayland 전용 환경에서는 안전을 위해 Xorg 전환을 차단합니다.",
        ),
        False,
        True,
        0,
    )
    log = LogConsole("원격 데스크톱 로그", height=120)

    # Section 1: Summary Status
    st_sec = page.add_section("원격 데스크톱 현재 상태")
    sess_row = StatusRow("현재 디스플레이 세션 / GDM3 설정")
    crd_row = StatusRow("Chrome Remote Desktop 상태 · 모드")
    rdp_row = StatusRow("GNOME 내장 RDP (포트 3389)")
    boot_row = StatusRow("부팅 원격 준비 (GDM3 자동 로그인 / 잠금)")
    for r in (sess_row, crd_row, rdp_row, boot_row):
        st_sec.add_row(r)

    # Section 2: Chrome Remote Desktop (Mode 1 & Mode 2 selectable)
    crd_sec = page.add_section("Chrome Remote Desktop (Google 계정 원격 접속)")

    crd_pkg_act = ActionRow(
        "패키지 설치 및 서비스 제어",
        "Ubuntu 26.04에서는 공식 .deb를 그대로 설치하고, 구버전 libxtst6 환경에서는 자동 호환 리패키징합니다.",
    )
    crd_inst_btn = Gtk.Button(label="CRD 설치")
    crd_inst_btn.get_style_context().add_class("suggested-action")
    crd_start_btn = Gtk.Button(label="서비스 시작/재시작")
    crd_stop_btn = Gtk.Button(label="중지")
    crd_rem_btn = Gtk.Button(label="제거")
    crd_rem_btn.get_style_context().add_class("destructive-action")
    for b in (crd_inst_btn, crd_start_btn, crd_stop_btn, crd_rem_btn):
        crd_pkg_act.add_action(b)
    crd_sec.add_row(crd_pkg_act)

    crd_mode_act = ActionRow(
        "방식 선택: 1) 가상 세션(:20 · Wayland 유지)  vs  2) 현재 화면(:0 · Xorg 실시간 공유)",
        "원하는 동작 방식을 클릭 한 번으로 전환할 수 있습니다.",
    )
    mode1_btn = Gtk.Button(label="방식 1: 가상 세션(:20 · Wayland)")
    mode1_btn.set_tooltip_text("Wayland 세션을 유지한 채 독립 가상 세션(:20)으로 접속하도록 설정합니다.")
    mode2_btn = Gtk.Button(label="방식 2: 현재 화면(:0 · Xorg 공유)")
    mode2_btn.set_tooltip_text("현재 화면(:0) 실시간 공유 패치 + 부팅 재시도 설정을 적용합니다. (아래 'Xorg 세션 전환' 필요)")
    mode2_btn.get_style_context().add_class("suggested-action")
    crd_mode_act.add_action(mode1_btn)
    crd_mode_act.add_action(mode2_btn)
    crd_sec.add_row(crd_mode_act)

    xorg_act = ActionRow(
        "GDM3 디스플레이 세션 전환 (방식 2 :0 공유용)",
        "방식 2(:0 실시간 공유)를 사용하려면 Xorg(WaylandEnable=false)로 전환 후 재로그인하세요.",
    )
    to_xorg_btn = Gtk.Button(label="Xorg 세션으로 전환")
    to_wayland_btn = Gtk.Button(label="기본 Wayland 복원")
    headless_btn = Gtk.Button(label="Google 등록 페이지")
    access_btn = Gtk.Button(label="접속 페이지")
    desk_btn = Gtk.Button(label="바탕화면 아이콘")
    for b in (to_xorg_btn, to_wayland_btn, headless_btn, access_btn, desk_btn):
        xorg_act.add_action(b)
    crd_sec.add_row(xorg_act)

    # Section 3: GNOME Native RDP
    rdp_sec = page.add_section("GNOME 내장 원격 데스크톱 (RDP · Wayland 네이티브)")
    rdp_act = ActionRow("RDP 서비스 제어", "포트 3389 표준 RDP로 Wayland 현재 화면을 바로 공유합니다.")
    inst_grd_btn = Gtk.Button(label="패키지 설치")
    enable_rdp_btn = Gtk.Button(label="RDP 켜기")
    enable_rdp_btn.get_style_context().add_class("suggested-action")
    disable_rdp_btn = Gtk.Button(label="RDP 끄기")
    open_set_btn = Gtk.Button(label="GNOME 설정 열기")
    ref_btn = Gtk.Button(label="새로고침")
    for b in (inst_grd_btn, enable_rdp_btn, disable_rdp_btn, open_set_btn, ref_btn):
        rdp_act.add_action(b)
    rdp_sec.add_row(rdp_act)

    cred_row = RowBox(spacing=8)
    user_entry = Gtk.Entry()
    user_entry.set_text(remote_desktop.current_username())
    pass_entry = Gtk.Entry()
    pass_entry.set_visibility(False)
    pass_entry.set_placeholder_text("RDP 비밀번호")
    set_cred_btn = Gtk.Button(label="RDP 계정 저장")
    cred_row.pack_start(Gtk.Label(label="RDP 접속 계정"), False, False, 0)
    cred_row.pack_start(user_entry, True, True, 0)
    cred_row.pack_start(pass_entry, True, True, 0)
    cred_row.pack_end(set_cred_btn, False, False, 0)
    rdp_sec.add_row(cred_row)

    # Section 4: Boot-time GDM3 Auto-login & Auto-lock
    boot_sec = page.add_section("부팅 직후 원격 접속 설정 (GDM3 자동 로그인 / 자동 잠금)")
    gdm_act = ActionRow(
        "GDM3 부팅 자동 로그인 (/etc/gdm3/custom.conf)",
        "PC 전원을 켜면 자동으로 사용자 세션을 열어 원격 대기 상태로 만들고, 필요 시 2초 뒤 화면을 잠급니다.",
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
    busy = [
        crd_inst_btn, crd_start_btn, crd_stop_btn, crd_rem_btn,
        mode1_btn, mode2_btn, to_xorg_btn, to_wayland_btn,
        inst_grd_btn, auto_lock_btn, auto_only_btn, auto_off_btn,
    ]

    def refresh(*_args) -> None:
        syncing["flag"] = True
        try:
            st = remote_desktop.get_status()
            gdm_mode = "GDM3=Xorg 고정" if st.gdm_wayland_disabled else ("Wayland 전용 (26.04+)" if not st.xorg_session_available else "GDM3=Wayland 기본")
            sess_row.set_value(f"{st.session_type.upper()} · {gdm_mode}")

            if st.crd_installed:
                mode_lbl = "방식 2: 현재화면(:0)" if st.crd_display0_patched else "방식 1: 가상세션(:20)"
                run_lbl = f"실행 중({st.crd_active_display or 'ON'})" if st.crd_service_active else "중지됨"
                color = "#2ec27e" if st.crd_service_active else "#e5a50a"
                reg_lbl = "등록됨" if st.crd_host_registered else "미등록"
                crd_row.set_value(
                    f"<span foreground='{color}'><b>{GLib.markup_escape_text(run_lbl)}</b></span> · {mode_lbl} · {reg_lbl}",
                    markup=True,
                )
            else:
                crd_row.set_value("<span foreground='#888888'>미설치</span>", markup=True)

            ips = ", ".join(f"{ip}:3389" for ip in st.local_ips) if st.local_ips else "-"
            if st.rdp_enabled and st.user_service_active:
                rdp_row.set_value(f"<span foreground='#2ec27e'><b>실행 중 ({GLib.markup_escape_text(ips)})</b></span>", markup=True)
            elif st.grd_installed:
                rdp_row.set_value(f"비활성 ({ips})")
            else:
                rdp_row.set_value("<span foreground='#888888'>미설치</span>", markup=True)

            if st.gdm_autologin_enabled and st.lock_on_login_enabled:
                boot_row.set_value("<span foreground='#2ec27e'><b>GDM3 자동 로그인 ON · 자동 잠금 ON</b></span>", markup=True)
            elif st.gdm_autologin_enabled:
                boot_row.set_value("<span foreground='#e5a50a'><b>GDM3 자동 로그인 ON · 잠금 OFF</b></span>", markup=True)
            else:
                boot_row.set_value("<span foreground='#888888'>자동 로그인 OFF</span>", markup=True)

            lock_sw.switch.set_active(st.lock_on_login_enabled)
            crd_start_btn.set_sensitive(st.crd_installed)
            crd_stop_btn.set_sensitive(st.crd_service_active)
            crd_rem_btn.set_sensitive(st.crd_installed)
            mode1_btn.set_sensitive(st.crd_installed)
            mode2_btn.set_sensitive(st.crd_installed and st.xorg_session_available)
            to_xorg_btn.set_sensitive(st.xorg_session_available)
            enable_rdp_btn.set_sensitive(st.grdctl_available)
            disable_rdp_btn.set_sensitive(st.grdctl_available)
            auto_off_btn.set_sensitive(st.gdm_autologin_enabled)
        finally:
            syncing["flag"] = False

    def on_crd_install(*_args) -> None:
        remote_desktop.ensure_crd_session_script()
        log.run_command(remote_desktop.build_install_crd_cmd(), "Chrome Remote Desktop 설치", on_complete=lambda _rc: refresh(), disable_widgets=busy)

    def on_mode1(*_args) -> None:
        ok, msg = remote_desktop.ensure_crd_session_script()
        log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")
        log.run_command(remote_desktop.build_restore_crd_virtual_cmd(), "CRD 방식 1 (가상 세션 :20) 전환", on_complete=lambda _rc: refresh(), disable_widgets=busy)

    def on_mode2(*_args) -> None:
        remote_desktop.ensure_crd_session_script()
        log.run_command(remote_desktop.build_patch_crd_display0_cmd(), "CRD 방식 2 (현재 화면 :0 실시간 공유) 적용", on_complete=lambda _rc: refresh(), disable_widgets=busy)

    def on_crd_start(*_args) -> None:
        st = remote_desktop.get_status()
        act = "restart" if st.crd_service_active else "enable-now"
        log.run_command(remote_desktop.build_crd_service_cmd(act), "Chrome Remote Desktop 서비스 시작/재시작", on_complete=lambda _rc: refresh(), disable_widgets=busy)

    def on_gdm(enable: bool, lock: bool, label: str) -> None:
        def _after(rc: int) -> None:
            if rc == 0:
                ok, msg = remote_desktop.set_lock_on_login(lock)
                log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")
            refresh()

        log.run_command(remote_desktop.build_gdm_autologin_cmd(enable), label, on_complete=_after, disable_widgets=busy)

    crd_inst_btn.connect("clicked", on_crd_install)
    crd_start_btn.connect("clicked", on_crd_start)
    crd_stop_btn.connect("clicked", lambda *_: log.run_command(remote_desktop.build_crd_service_cmd("stop"), "CRD 서비스 중지", on_complete=lambda _rc: refresh(), disable_widgets=busy))
    crd_rem_btn.connect("clicked", lambda *_: log.run_command(remote_desktop.build_remove_crd_cmd(), "CRD 제거", on_complete=lambda _rc: refresh(), disable_widgets=busy))
    mode1_btn.connect("clicked", on_mode1)
    mode2_btn.connect("clicked", on_mode2)
    to_xorg_btn.connect("clicked", lambda *_: log.run_command(remote_desktop.build_gdm_wayland_cmd(False), "GDM3 Xorg 세션 전환", on_complete=lambda _rc: refresh(), disable_widgets=busy))
    to_wayland_btn.connect("clicked", lambda *_: log.run_command(remote_desktop.build_gdm_wayland_cmd(True), "GDM3 기본 Wayland 복원", on_complete=lambda _rc: refresh(), disable_widgets=busy))
    headless_btn.connect("clicked", lambda *_: remote_desktop.open_url(remote_desktop.CRD_HEADLESS_URL))
    access_btn.connect("clicked", lambda *_: remote_desktop.open_url(remote_desktop.CRD_ACCESS_URL))
    desk_btn.connect("clicked", lambda *_: (lambda r: log.log_line(f"{'[완료]' if r[0] else '[오류]'} {r[1]}"))(desktop_icons.create_quick_preset("remote")))

    inst_grd_btn.connect("clicked", lambda *_: log.run_command(remote_desktop.build_install_grd_cmd(), "gnome-remote-desktop 설치", on_complete=lambda _rc: refresh(), disable_widgets=busy))
    enable_rdp_btn.connect("clicked", lambda *_: (log.log_line(remote_desktop.toggle_user_rdp(True)[1]), refresh()))
    disable_rdp_btn.connect("clicked", lambda *_: (log.log_line(remote_desktop.toggle_user_rdp(False)[1]), refresh()))
    set_cred_btn.connect("clicked", lambda *_: (log.log_line(remote_desktop.set_rdp_credentials(user_entry.get_text(), pass_entry.get_text())[1]), pass_entry.set_text("")))
    open_set_btn.connect("clicked", lambda *_: remote_desktop.open_gnome_sharing_settings())
    auto_lock_btn.connect("clicked", lambda *_: on_gdm(True, True, "GDM3 자동 로그인 + 잠금 활성화"))
    auto_only_btn.connect("clicked", lambda *_: on_gdm(True, False, "GDM3 자동 로그인 활성화"))
    auto_off_btn.connect("clicked", lambda *_: on_gdm(False, False, "GDM3 자동 로그인 해제"))
    lock_sw.switch.connect("notify::active", lambda *_: None if syncing["flag"] else (log.log_line(remote_desktop.set_lock_on_login(lock_sw.switch.get_active())[1]), refresh()))
    ref_btn.connect("clicked", refresh)

    refresh()
    return page
