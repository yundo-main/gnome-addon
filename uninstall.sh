#!/usr/bin/env bash
# Uninstall gnome-addon.
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
    echo "[오류] sudo 권한이 필요합니다: sudo $0"
    exit 1
fi

rm -f /usr/bin/gnome-addon /usr/share/applications/gnome-addon.desktop \
      /usr/share/icons/hicolor/scalable/apps/gnome-addon.svg /usr/share/pixmaps/gnome-addon.svg
rm -rf /usr/share/gnome-addon
update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor >/dev/null 2>&1 || true
echo "[완료] 우분투 그놈 애드온 제거 완료"
