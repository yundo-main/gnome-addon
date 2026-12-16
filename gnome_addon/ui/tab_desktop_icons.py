#!/usr/bin/env python3
"""Tab 12: Desktop shortcut creator, validator, and manager for Ubuntu GNOME."""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango

from .. import desktop_icons
from .widgets import ActionRow, HelpBanner, LogConsole, PageBox, RowBox, SwitchRow


def build_desktop_icons_tab() -> PageBox:
    page = PageBox()
    page.pack_start(
        HelpBanner(
            "각 기능별 바탕화면(.desktop) 바로가기를 원클릭 생성하고, 실제 실행 가능 여부·권한·Ubuntu DING 신뢰 속성을 자동 점검합니다.",
            "• 생성 시 FreeDesktop 표준 이스케이프, +x 권한(0755), metadata::trusted=true, 실행 파일 존재 여부를 함께 검증합니다.\n"
            "• 아래 목록에서 실행이 안 되는 아이콘(없는 명령어, 권한/신뢰 누락, AppArmor --no-sandbox 필요 등)을 즉시 확인하고 복구·테스트할 수 있습니다.",
        ),
        False,
        True,
        0,
    )
    log = LogConsole("바탕화면 아이콘 로그", height=120)

    quick_sec = page.add_section("주요 기능·앱 원클릭 바탕화면 추가")
    flow = Gtk.FlowBox()
    flow.set_selection_mode(Gtk.SelectionMode.NONE)
    flow.set_max_children_per_line(3)
    flow.set_row_spacing(6)
    flow.set_column_spacing(6)
    for key, label in (
        ("addon", "우분투 그놈 애드온"),
        ("chrome", "Google Chrome"),
        ("whale", "Naver Whale"),
        ("antigravity_app", "Antigravity 앱"),
        ("antigravity_ide", "Antigravity IDE"),
        ("gdrive", "Google Drive 폴더"),
        ("remote", "Chrome 원격 데스크톱"),
        ("taskmgr", "작업관리자 (시스템 감시)"),
        ("monitor", "시스템 모니터 위젯"),
    ):
        btn = Gtk.Button(label=f"+ {label}")
        btn.connect(
            "clicked",
            lambda *_a, k=key: (
                (lambda r: log.log_line(f"{'[완료]' if r[0] else '[오류]'} {r[1]}"))(desktop_icons.create_quick_preset(k)),
                refresh(),
            ),
        )
        flow.add(btn)
    quick_sec.add_row(flow)

    app_sec = page.add_section("설치된 앱에서 바탕화면 추가")
    app_row = RowBox(spacing=8)
    app_filter_entry = Gtk.SearchEntry()
    app_filter_entry.set_placeholder_text("설치된 앱 필터...")
    app_combo = Gtk.ComboBoxText()
    app_add_btn = Gtk.Button(label="바탕화면에 추가")
    app_reload_btn = Gtk.Button(label="목록 갱신")
    app_row.pack_start(app_filter_entry, False, False, 0)
    app_row.pack_start(app_combo, True, True, 0)
    app_row.pack_end(app_reload_btn, False, False, 0)
    app_row.pack_end(app_add_btn, False, False, 0)
    app_sec.add_row(app_row)

    custom_sec = page.add_section("사용자 지정 바로가기 만들기")
    kind_row = RowBox()
    kind_combo = Gtk.ComboBoxText()
    kind_combo.append("command", "프로그램 / 명령어")
    kind_combo.append("url", "웹사이트 / 웹앱 (URL)")
    kind_combo.append("folder", "폴더 열기")
    kind_combo.set_active_id("command")
    kind_row.pack_start(Gtk.Label(label="유형"), False, False, 0)
    kind_row.pack_end(kind_combo, False, False, 0)
    custom_sec.add_row(kind_row)

    name_row = RowBox()
    name_entry = Gtk.Entry()
    name_entry.set_placeholder_text("예: 내 프로젝트 폴더")
    name_row.pack_start(Gtk.Label(label="이름"), False, False, 0)
    name_row.pack_end(name_entry, True, True, 0)
    custom_sec.add_row(name_row)

    target_row = RowBox()
    target_entry = Gtk.Entry()
    target_entry.set_placeholder_text("명령어, https://... 또는 폴더 경로")
    target_pick_btn = Gtk.Button(label="찾아보기")
    target_row.pack_start(Gtk.Label(label="대상"), False, False, 0)
    target_row.pack_start(target_entry, True, True, 0)
    target_row.pack_end(target_pick_btn, False, False, 0)
    custom_sec.add_row(target_row)

    icon_row = RowBox()
    icon_entry = Gtk.Entry()
    icon_entry.set_placeholder_text("비워 두면 기본 아이콘 자동 지정 (또는 PNG/SVG 경로)")
    icon_pick_btn = Gtk.Button(label="파일 선택")
    icon_row.pack_start(Gtk.Label(label="아이콘"), False, False, 0)
    icon_row.pack_start(icon_entry, True, True, 0)
    icon_row.pack_end(icon_pick_btn, False, False, 0)
    custom_sec.add_row(icon_row)

    term_sw = SwitchRow("터미널에서 실행 (Terminal=true)", "CLI 도구·셸 스크립트처럼 터미널 창이 필요한 명령어에 사용합니다.")
    custom_sec.add_row(term_sw)

    c_act = ActionRow("바로가기 생성", "대상 실행 가능 여부를 검증한 뒤 바탕화면 폴더에 생성합니다.")
    create_btn = Gtk.Button(label="바탕화면에 만들기")
    create_btn.get_style_context().add_class("suggested-action")
    open_dir_btn = Gtk.Button(label="바탕화면 폴더 열기")
    c_act.add_action(create_btn)
    c_act.add_action(open_dir_btn)
    custom_sec.add_row(c_act)

    list_sec = page.add_section("현재 바탕화면 아이콘 목록 및 실행 점검")
    # Columns: path, name, status_label, exec_cmd, diagnosis_summary
    store = Gtk.ListStore(str, str, str, str, str)
    tree = Gtk.TreeView(model=store)
    for col_idx, (title, expand) in enumerate(
        [("이름", False), ("상태", False), ("실행 대상", True), ("점검 결과", True)],
        start=1,
    ):
        rend = Gtk.CellRendererText()
        if expand:
            rend.set_property("ellipsize", Pango.EllipsizeMode.END)
        col = Gtk.TreeViewColumn(title, rend, text=col_idx)
        col.set_expand(expand)
        col.set_resizable(True)
        tree.append_column(col)
    sc = Gtk.ScrolledWindow()
    sc.set_min_content_height(150)
    sc.set_shadow_type(Gtk.ShadowType.IN)
    sc.add(tree)
    list_sec.add_row(sc)

    l_act = ActionRow("목록 제어 및 실행 점검", "선택한 바탕화면 아이콘을 직접 실행 테스트하거나 권한·신뢰 속성을 복구합니다.")
    test_btn = Gtk.Button(label="실행 테스트")
    test_btn.get_style_context().add_class("suggested-action")
    repair_btn = Gtk.Button(label="권한·신뢰 복구")
    del_btn = Gtk.Button(label="선택 삭제")
    del_btn.get_style_context().add_class("destructive-action")
    ref_btn = Gtk.Button(label="전체 점검")
    for b in (test_btn, repair_btn, del_btn, ref_btn):
        l_act.add_action(b)
    list_sec.add_row(l_act)

    page.pack_start(log, False, True, 0)

    installed_cache: dict[str, list[desktop_icons.InstalledApp]] = {"apps": []}

    def _populate_apps(*_args) -> None:
        q = app_filter_entry.get_text().strip().lower()
        app_combo.remove_all()
        for app in installed_cache["apps"]:
            if q and q not in app.name.lower() and q not in app.desktop_path.name.lower():
                continue
            app_combo.append(str(app.desktop_path), f"{app.name} ({app.desktop_path.name})")
        if app_combo.get_active() < 0:
            app_combo.set_active(0)

    def _reload_installed_apps(*_args) -> None:
        installed_cache["apps"] = desktop_icons.list_installed_apps()
        _populate_apps()

    def _sync_terminal_row(*_args) -> None:
        kind = kind_combo.get_active_id() or "command"
        is_cmd = kind == "command"
        term_sw.switch.set_sensitive(is_cmd)
        if not is_cmd:
            term_sw.switch.set_active(False)
        target_pick_btn.set_sensitive(kind in ("command", "folder"))

    def _pick_file(entry: Gtk.Entry, title: str, action: Gtk.FileChooserAction, image_only: bool = False) -> None:
        top = page.get_toplevel()
        dlg = Gtk.FileChooserDialog(
            title=title,
            transient_for=top if isinstance(top, Gtk.Window) else None,
            action=action,
            buttons=("취소", Gtk.ResponseType.CANCEL, "선택", Gtk.ResponseType.ACCEPT),
        )
        if image_only:
            flt = Gtk.FileFilter()
            flt.set_name("아이콘 이미지 (SVG, PNG, ICO, XPM)")
            for pat in ("*.svg", "*.png", "*.ico", "*.xpm"):
                flt.add_pattern(pat)
            dlg.add_filter(flt)
        if dlg.run() == Gtk.ResponseType.ACCEPT and dlg.get_filename():
            entry.set_text(dlg.get_filename())
        dlg.destroy()

    def on_pick_target(*_args) -> None:
        kind = kind_combo.get_active_id() or "command"
        if kind == "folder":
            _pick_file(target_entry, "대상 폴더 선택", Gtk.FileChooserAction.SELECT_FOLDER)
        elif kind == "command":
            _pick_file(target_entry, "실행 파일 선택", Gtk.FileChooserAction.OPEN)

    def _status_badge(status: str) -> str:
        if status == "ok":
            return "정상"
        if status == "warning":
            return "경고"
        return "실행 불가"

    def refresh(*_args) -> None:
        store.clear()
        broken_cnt = 0
        for item in desktop_icons.list_desktop_shortcuts():
            diag = desktop_icons.diagnose_desktop_shortcut(item.file_path, check_trust=True)
            if not diag.ok:
                broken_cnt += 1
            store.append([str(item.file_path), item.name, _status_badge(diag.status), item.exec_cmd, diag.summary])
        if broken_cnt:
            log.log_line(f"[점검] 실행 불가 또는 복구 필요 아이콘 {broken_cnt}개 감지됨 — 목록에서 점검 결과를 확인하세요.")

    def _selected_path() -> Path | None:
        model, it = tree.get_selection().get_selected()
        if it is None:
            return None
        return Path(model.get_value(it, 0))

    def on_add_installed_app(*_args) -> None:
        app_id = app_combo.get_active_id()
        if not app_id:
            log.log_line("[안내] 추가할 설치된 앱을 선택해 주세요.")
            return
        ok, msg, _p = desktop_icons.copy_app_to_desktop(Path(app_id))
        log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")
        refresh()

    def on_create(*_args) -> None:
        kind = kind_combo.get_active_id() or "command"
        ok, msg, _p = desktop_icons.create_desktop_shortcut(
            name=name_entry.get_text(),
            kind=kind,
            target=target_entry.get_text(),
            icon=icon_entry.get_text(),
            terminal=term_sw.switch.get_active() if kind == "command" else False,
        )
        log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")
        if ok:
            name_entry.set_text("")
            target_entry.set_text("")
            icon_entry.set_text("")
            term_sw.switch.set_active(False)
            refresh()

    def on_test_launch(*_args) -> None:
        p = _selected_path()
        if p is None:
            log.log_line("[안내] 실행 테스트할 아이콘을 먼저 선택해 주세요.")
            return
        ok, msg = desktop_icons.launch_desktop_shortcut(p)
        log.log_line(f"{'[실행]' if ok else '[오류]'} {msg}")

    def on_repair(*_args) -> None:
        p = _selected_path()
        if p is not None:
            ok, msg = desktop_icons.repair_desktop_shortcut(p)
            log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")
            refresh()
            return
        items = desktop_icons.list_desktop_shortcuts()
        if not items:
            log.log_line("[안내] 복구할 바탕화면 아이콘이 없습니다.")
            return
        for item in items:
            ok, msg = desktop_icons.repair_desktop_shortcut(item.file_path)
            log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")
        refresh()

    def on_delete(*_args) -> None:
        p = _selected_path()
        if p is None:
            return
        ok, msg = desktop_icons.remove_desktop_shortcut(p)
        log.log_line(f"{'[완료]' if ok else '[오류]'} {msg}")
        refresh()

    app_filter_entry.connect("search-changed", _populate_apps)
    app_add_btn.connect("clicked", on_add_installed_app)
    app_reload_btn.connect("clicked", _reload_installed_apps)
    kind_combo.connect("changed", _sync_terminal_row)
    target_pick_btn.connect("clicked", on_pick_target)
    icon_pick_btn.connect("clicked", lambda *_: _pick_file(icon_entry, "아이콘 이미지 선택", Gtk.FileChooserAction.OPEN, image_only=True))
    create_btn.connect("clicked", on_create)
    open_dir_btn.connect("clicked", lambda *_: desktop_icons.open_desktop_folder())
    test_btn.connect("clicked", on_test_launch)
    repair_btn.connect("clicked", on_repair)
    del_btn.connect("clicked", on_delete)
    ref_btn.connect("clicked", refresh)

    _sync_terminal_row()
    _reload_installed_apps()
    refresh()
    return page
