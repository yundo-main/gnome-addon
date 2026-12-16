#!/usr/bin/env python3
"""Tab 1: Ubuntu GNOME Korean/English input method, XKB options, fcitx5 optimization, and key repeat."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from .. import hangul
from .widgets import ActionRow, HelpBanner, LogConsole, PageBox, RowBox, StatusRow, SwitchRow


def build_hangul_tab() -> PageBox:
    page = PageBox()
    page.pack_start(
        HelpBanner(
            "Ubuntu GNOME의 오른쪽 Alt 한영키, IBus Hangul / fcitx5 최적화, 키 길게 누르기 반복 속도를 설정합니다.",
            "• Wayland/X11 공통: GNOME 입력 소스(org.gnome.desktop.input-sources)에 korean:ralt_hangul을 직접 저장합니다.\n"
            "• fcitx5 설치 완료 시 im-config -n fcitx5 전환과 한글 프로필 등록을 자동으로 처리합니다.\n"
            "• Ubuntu GNOME 기본 IBus를 유지하려면 'IBus Hangul 활성화' 버튼으로 바로 설정할 수 있습니다.",
        ),
        False,
        True,
        0,
    )
    log = LogConsole("한영키·입력기 작업 로그", height=120)

    status_sec = page.add_section("현재 한영 입력기 상태")
    sess_row = StatusRow("세션 유형")
    im_cfg_row = StatusRow("im-config 설정 입력기")
    im_run_row = StatusRow("현재 실행 중인 입력기")
    fcitx5_row = StatusRow("fcitx5 + fcitx5-hangul")
    ibus_row = StatusRow("GNOME IBus Hangul 소스")
    for r in (sess_row, im_cfg_row, im_run_row, fcitx5_row, ibus_row):
        status_sec.add_row(r)

    xkb_sec = page.add_section("한영 / 한자 키 매핑 및 키 반복 (GNOME)")
    ralt_sw = SwitchRow("오른쪽 Alt 키를 한영(Hangul) 키로 사용", "org.gnome.desktop.input-sources → korean:ralt_hangul")
    rctrl_sw = SwitchRow("오른쪽 Ctrl 키를 한자(Hanja) 키로 사용", "org.gnome.desktop.input-sources → korean:rctrl_hanja")
    repeat_sw = SwitchRow("키 길게 누르기 연속 입력 (백스페이스 등)", "org.gnome.desktop.peripherals.keyboard repeat")
    xkb_sec.add_row(ralt_sw)
    xkb_sec.add_row(rctrl_sw)
    xkb_sec.add_row(repeat_sw)

    rep_speed = RowBox(spacing=10)
    rep_lbl = Gtk.Label(label="키 반복 시작 지연(ms) / 간격(ms)")
    rep_lbl.set_xalign(0.0)
    delay_spin = Gtk.SpinButton.new_with_range(150, 1500, 50)
    interval_spin = Gtk.SpinButton.new_with_range(15, 200, 5)
    apply_rep_btn = Gtk.Button(label="속도 적용")
    rep_speed.pack_start(rep_lbl, True, True, 0)
    rep_speed.pack_end(apply_rep_btn, False, False, 0)
    rep_speed.pack_end(interval_spin, False, False, 0)
    rep_speed.pack_end(delay_spin, False, False, 0)
    xkb_sec.add_row(rep_speed)

    im_sec = page.add_section("입력기 설치 및 전환 (fcitx5 / IBus)")
    fcitx_row = ActionRow(
        "fcitx5 + fcitx5-hangul (추천)",
        "설치 완료 시 im-config 자동 전환 및 전환 지연 최적화까지 함께 적용할 수 있습니다.",
    )
    inst_fcitx_btn = Gtk.Button(label="fcitx5 설치")
    inst_fcitx_btn.get_style_context().add_class("suggested-action")
    opt_fcitx_btn = Gtk.Button(label="지연 최적화 적용")
    restart_fcitx_btn = Gtk.Button(label="fcitx5 재시작")
    fcitx_row.add_action(inst_fcitx_btn)
    fcitx_row.add_action(opt_fcitx_btn)
    fcitx_row.add_action(restart_fcitx_btn)
    im_sec.add_row(fcitx_row)

    ibus_action = ActionRow(
        "Ubuntu 기본 IBus Hangul",
        "Wayland 환경에서 가장 안정적인 GNOME 내장 IBus 한글 입력기를 구성합니다.",
    )
    inst_ibus_btn = Gtk.Button(label="ibus-hangul 설치")
    enable_ibus_btn = Gtk.Button(label="GNOME IBus Hangul 활성화")
    refresh_btn = Gtk.Button(label="새로고침")
    ibus_action.add_action(inst_ibus_btn)
    ibus_action.add_action(enable_ibus_btn)
    ibus_action.add_action(refresh_btn)
    im_sec.add_row(ibus_action)

    page.pack_start(log, False, True, 0)

    syncing = {"flag": False}

    def refresh_status(*_args) -> None:
        syncing["flag"] = True
        try:
            st = hangul.get_status()
            sess_row.set_value(st.session_type.upper())
            im_cfg_row.set_value(st.active_im_config)
            im_run_row.set_value(st.running_im)
            if st.fcitx5_installed and st.fcitx5_hangul_installed:
                opt_txt = " · 최적화됨" if st.fcitx5_optimized else ""
                fcitx5_row.set_value(f"<span foreground='#2ec27e'><b>설치됨{opt_txt}</b></span>", markup=True)
            else:
                fcitx5_row.set_value("<span foreground='#e5a50a'>미설치</span>", markup=True)
            ibus_row.set_value(
                "<span foreground='#2ec27e'><b>활성화됨</b></span>" if st.gnome_ibus_hangul_source else "비활성",
                markup=True,
            )
            ralt_sw.switch.set_active(st.ralt_hangul_enabled)
            rctrl_sw.switch.set_active(st.rctrl_hanja_enabled)
            repeat_sw.switch.set_active(st.key_repeat_enabled)
            delay_spin.set_value(st.key_repeat_delay)
            interval_spin.set_value(st.key_repeat_interval)
        finally:
            syncing["flag"] = False

    def on_xkb_toggled(*_args) -> None:
        if syncing["flag"]:
            return
        ok, msg = hangul.update_korean_xkb_keys(ralt_sw.switch.get_active(), rctrl_sw.switch.get_active())
        log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")

    def on_repeat_apply(*_args) -> None:
        if syncing["flag"]:
            return
        ok, msg = hangul.set_key_repeat_settings(
            repeat_sw.switch.get_active(),
            int(delay_spin.get_value()),
            int(interval_spin.get_value()),
        )
        log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")

    def on_install_fcitx5(*_args) -> None:
        def _after(rc: int) -> None:
            if rc == 0:
                sw = hangul.switch_im_to_fcitx5()
                log.log_line("[완료] im-config → fcitx5 자동 전환" if sw.ok else f"[주의] {sw.stderr.strip()}")
                hangul.ensure_fcitx5_profile()
                ok, msg = hangul.restart_fcitx5()
                log.log_line(f"{'[완료]' if ok else '[안내]'} {msg}")
            refresh_status()

        log.run_command(
            hangul.build_install_fcitx5_cmd(),
            "fcitx5 + fcitx5-hangul 설치",
            on_complete=_after,
            disable_widgets=[inst_fcitx_btn, inst_ibus_btn],
        )

    def on_opt_fcitx5(*_args) -> None:
        ok, lines = hangul.optimize_fcitx5_config()
        for line in lines:
            log.log_line(f"[fcitx5] {line}")
        if ok:
            ok_r, msg_r = hangul.restart_fcitx5()
            log.log_line(f"{'[완료]' if ok_r else '[안내]'} {msg_r}")
        refresh_status()

    ralt_sw.switch.connect("notify::active", on_xkb_toggled)
    rctrl_sw.switch.connect("notify::active", on_xkb_toggled)
    repeat_sw.switch.connect("notify::active", on_repeat_apply)
    apply_rep_btn.connect("clicked", on_repeat_apply)
    inst_fcitx_btn.connect("clicked", on_install_fcitx5)
    opt_fcitx_btn.connect("clicked", on_opt_fcitx5)
    restart_fcitx_btn.connect("clicked", lambda *_: (log.log_line(hangul.restart_fcitx5()[1]), refresh_status()))
    inst_ibus_btn.connect(
        "clicked",
        lambda *_: log.run_command(
            hangul.build_install_ibus_hangul_cmd(),
            "ibus-hangul 설치",
            on_complete=lambda _rc: refresh_status(),
            disable_widgets=[inst_fcitx_btn, inst_ibus_btn],
        ),
    )
    enable_ibus_btn.connect(
        "clicked",
        lambda *_: (
            hangul.switch_im_to_ibus(),
            log.log_line(hangul.enable_gnome_ibus_hangul()[1]),
            refresh_status(),
        ),
    )
    refresh_btn.connect("clicked", refresh_status)

    refresh_status()
    return page
