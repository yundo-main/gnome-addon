#!/usr/bin/env python3
"""Tab 3: Google Chrome & Naver Whale installer/updater."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from .. import browsers, desktop_icons
from .widgets import ActionRow, HelpBanner, LogConsole, PageBox, StatusRow


def build_browsers_tab() -> PageBox:
    page = PageBox()
    page.pack_start(
        HelpBanner(
            "Google Chrome과 Naver Whale 공식 .deb 패키지를 설치·업데이트·제거합니다.",
            "• 공식 APT 저장소가 자동 등록되므로 이후 Ubuntu 소프트웨어 업데이터에서도 최신 버전이 유지됩니다.",
        ),
        False,
        True,
        0,
    )
    log = LogConsole("브라우저 설치·업데이트 로그", height=130)

    controls: dict[str, dict[str, Gtk.Widget]] = {}
    all_buttons: list[Gtk.Widget] = []

    for b_key, display_name, pkg_name, _bin in browsers.BROWSERS:
        sec = page.add_section(display_name)
        st_row = StatusRow("설치 상태")
        ver_row = StatusRow("현재 버전 / 최신 후보")
        sec.add_row(st_row)
        sec.add_row(ver_row)

        act = ActionRow(f"{display_name} 제어", f"패키지: {pkg_name}")
        inst_btn = Gtk.Button(label="설치")
        inst_btn.get_style_context().add_class("suggested-action")
        upd_btn = Gtk.Button(label="업데이트")
        run_btn = Gtk.Button(label="실행")
        desk_btn = Gtk.Button(label="바탕화면 아이콘")
        rem_btn = Gtk.Button(label="제거")
        rem_btn.get_style_context().add_class("destructive-action")
        for b in (inst_btn, upd_btn, run_btn, desk_btn, rem_btn):
            act.add_action(b)
            all_buttons.append(b)
        sec.add_row(act)
        controls[b_key] = {
            "st_row": st_row, "ver_row": ver_row,
            "inst_btn": inst_btn, "upd_btn": upd_btn, "run_btn": run_btn, "desk_btn": desk_btn, "rem_btn": rem_btn,
        }

    ref_sec = page.add_section("상태 갱신")
    ref_act = ActionRow("APT 버전 정보 새로고침", "설치 여부와 APT 후보 버전을 다시 확인합니다.")
    ref_btn = Gtk.Button(label="새로고침")
    ref_act.add_action(ref_btn)
    ref_sec.add_row(ref_act)

    page.pack_start(log, False, True, 0)

    def refresh(*_args) -> None:
        for st in browsers.get_all_browser_statuses():
            c = controls[st.key]
            st_row: StatusRow = c["st_row"]  # type: ignore[assignment]
            ver_row: StatusRow = c["ver_row"]  # type: ignore[assignment]
            if st.installed:
                badge = "업데이트 가능" if st.update_available else "설치됨"
                color = "#e5a50a" if st.update_available else "#2ec27e"
                st_row.set_value(f"<span foreground='{color}'><b>{badge}</b></span>", markup=True)
            else:
                st_row.set_value("<span foreground='#888888'>미설치</span>", markup=True)
            ver_row.set_value(f"{st.installed_version or '-'} / {st.candidate_version or '-'}")
            c["inst_btn"].set_sensitive(not st.installed)
            c["upd_btn"].set_sensitive(st.installed)
            c["run_btn"].set_sensitive(st.installed)
            c["desk_btn"].set_sensitive(st.installed)
            c["rem_btn"].set_sensitive(st.installed)

    for b_key, display_name, _pkg, _bin in browsers.BROWSERS:
        c = controls[b_key]
        c["inst_btn"].connect("clicked", lambda *_a, k=b_key, n=display_name: log.run_command(browsers.build_install_cmd(k), f"{n} 설치", on_complete=lambda _rc: refresh(), disable_widgets=all_buttons))
        c["upd_btn"].connect("clicked", lambda *_a, k=b_key, n=display_name: log.run_command(browsers.build_update_cmd(k), f"{n} 업데이트", on_complete=lambda _rc: refresh(), disable_widgets=all_buttons))
        c["rem_btn"].connect("clicked", lambda *_a, k=b_key, n=display_name: log.run_command(browsers.build_remove_cmd(k), f"{n} 제거", on_complete=lambda _rc: refresh(), disable_widgets=all_buttons))
        c["run_btn"].connect("clicked", lambda *_a, k=b_key, n=display_name: log.log_line(f"[실행] {n}" if browsers.launch_browser(k) else f"[오류] {n} 실행 실패"))
        c["desk_btn"].connect("clicked", lambda *_a, k=b_key: (lambda r: log.log_line(f"{'[완료]' if r[0] else '[오류]'} {r[1]}"))(desktop_icons.create_quick_preset(k)))

    ref_btn.connect("clicked", refresh)
    GLib.idle_add(lambda: (refresh(), False)[1])
    return page
