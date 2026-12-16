#!/usr/bin/env python3
"""Tab 8: Memory cache cleanup, swap flush, sysctl tuning, and ZRAM."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from .. import memory_opt
from .widgets import ActionRow, HelpBanner, LogConsole, PageBox, RowBox, StatusRow


def build_memory_tab() -> PageBox:
    page = PageBox()
    page.pack_start(
        HelpBanner(
            "실시간 RAM·캐시·스왑·ZRAM 현황을 확인하고 페이지 캐시 정리, 커널 튜닝(swappiness), ZRAM 압축 스왑을 설정합니다.",
            "• 페이지 캐시 정리(drop_caches): 실행 중인 앱 데이터는 건드리지 않고 디스크 파일 캐시만 안전하게 비웁니다.\n"
            "• ZRAM(zstd): RAM 일부를 압축 스왑으로 활용해 8~16 GB 시스템의 버벅임을 줄입니다.",
        ),
        False,
        True,
        0,
    )
    log = LogConsole("메모리 최적화 로그", height=110)

    st_sec = page.add_section("실시간 메모리 · 스왑 · ZRAM 현황")
    ram_row = StatusRow("RAM 사용량")
    cache_row = StatusRow("페이지 캐시 / 가용 RAM")
    swap_row = StatusRow("스왑(Swap) 사용량")
    zram_row = StatusRow("ZRAM 압축 스왑")
    sys_row = StatusRow("커널 파라미터 (swappiness / vfs_cache_pressure)")
    for r in (ram_row, cache_row, swap_row, zram_row, sys_row):
        st_sec.add_row(r)

    top_sec = page.add_section("메모리 사용량 TOP 8 프로세스")
    store = Gtk.ListStore(str, str, str, str)
    tree = Gtk.TreeView(model=store)
    for idx, title in enumerate(["PID", "프로세스", "메모리 (MB)", "점유율 (%)"]):
        col = Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=idx)
        col.set_expand(idx == 1)
        tree.append_column(col)
    sc = Gtk.ScrolledWindow()
    sc.set_min_content_height(145)
    sc.set_shadow_type(Gtk.ShadowType.IN)
    sc.add(tree)
    top_sec.add_row(sc)

    act_sec = page.add_section("즉시 정리 · 영구 튜닝 · ZRAM")
    clean_act = ActionRow("즉시 메모리 정리", "페이지 캐시를 비우거나 가용 RAM 여유를 확인한 뒤 스왑을 회수합니다.")
    drop_btn = Gtk.Button(label="캐시 정리")
    drop_btn.get_style_context().add_class("suggested-action")
    swap_btn = Gtk.Button(label="스왑 → RAM 회수")
    ref_btn = Gtk.Button(label="새로고침")
    for b in (drop_btn, swap_btn, ref_btn):
        clean_act.add_action(b)
    act_sec.add_row(clean_act)

    tune_row = RowBox(spacing=8)
    swap_spin = Gtk.SpinButton.new_with_range(0, 100, 5)
    swap_spin.set_value(10)
    vfs_spin = Gtk.SpinButton.new_with_range(10, 200, 10)
    vfs_spin.set_value(50)
    apply_sys_btn = Gtk.Button(label="튜닝 적용")
    reset_sys_btn = Gtk.Button(label="기본값")
    tune_row.pack_start(Gtk.Label(label="swappiness / vfs_cache_pressure"), True, True, 0)
    tune_row.pack_end(reset_sys_btn, False, False, 0)
    tune_row.pack_end(apply_sys_btn, False, False, 0)
    tune_row.pack_end(vfs_spin, False, False, 0)
    tune_row.pack_end(swap_spin, False, False, 0)
    act_sec.add_row(tune_row)

    zram_act = ActionRow("ZRAM 압축 스왑 (zstd, RAM 50%)", "zram-tools를 설치하고 고효율 압축 스왑을 활성화합니다.")
    zram_on_btn = Gtk.Button(label="ZRAM 활성화")
    zram_on_btn.get_style_context().add_class("suggested-action")
    zram_off_btn = Gtk.Button(label="ZRAM 비활성화")
    zram_act.add_action(zram_on_btn)
    zram_act.add_action(zram_off_btn)
    act_sec.add_row(zram_act)

    page.pack_start(log, False, True, 0)

    busy = [drop_btn, swap_btn, apply_sys_btn, reset_sys_btn, zram_on_btn, zram_off_btn]

    def refresh(*_args) -> None:
        st = memory_opt.get_status()
        ram_row.set_value(f"{st.mem_used_gb:.2f} / {st.mem_total_gb:.2f} GB ({st.mem_used_pct:.1f}%)")
        cache_row.set_value(f"캐시 {st.mem_cached_gb:.2f} GB · 가용 {st.mem_avail_gb:.2f} GB")
        swap_row.set_value(f"{st.swap_used_gb:.2f} / {st.swap_total_gb:.2f} GB ({st.swap_used_pct:.1f}%)")
        zram_row.set_value(st.zram_summary)
        sys_row.set_value(f"swappiness={st.swappiness}, vfs_cache_pressure={st.vfs_cache_pressure}")

        store.clear()
        for p in memory_opt.get_top_processes(8):
            store.append([str(p.pid), p.name, f"{p.rss_mb:.1f}", f"{p.mem_pct:.1f}%"])

    def on_flush_swap(*_args) -> None:
        st = memory_opt.get_status()
        safe, msg = memory_opt.can_safely_flush_swap(st)
        if not safe:
            log.log_line(f"[차단] {msg}")
            return
        log.run_command(memory_opt.build_flush_swap_cmd(), "스왑 → RAM 회수", on_complete=lambda _rc: refresh(), disable_widgets=busy)

    drop_btn.connect("clicked", lambda *_: log.run_command(memory_opt.build_drop_caches_cmd(), "페이지 캐시 정리", on_complete=lambda _rc: refresh(), disable_widgets=busy))
    swap_btn.connect("clicked", on_flush_swap)
    apply_sys_btn.connect("clicked", lambda *_: log.run_command(memory_opt.build_apply_sysctl_cmd(int(swap_spin.get_value()), int(vfs_spin.get_value())), "커널 메모리 튜닝 적용", on_complete=lambda _rc: refresh(), disable_widgets=busy))
    reset_sys_btn.connect("clicked", lambda *_: log.run_command(memory_opt.build_reset_sysctl_cmd(), "커널 튜닝 기본값 복원", on_complete=lambda _rc: refresh(), disable_widgets=busy))
    zram_on_btn.connect("clicked", lambda *_: log.run_command(memory_opt.build_enable_zram_cmd(50), "ZRAM 활성화", on_complete=lambda _rc: refresh(), disable_widgets=busy))
    zram_off_btn.connect("clicked", lambda *_: log.run_command(memory_opt.build_disable_zram_cmd(), "ZRAM 비활성화", on_complete=lambda _rc: refresh(), disable_widgets=busy))
    ref_btn.connect("clicked", refresh)

    refresh()
    return page
