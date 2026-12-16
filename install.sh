#!/usr/bin/env bash
# Install gnome-addon onto Ubuntu / GNOME (or --dev symlink mode).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="/usr/share/gnome-addon"
BIN_LINK="/usr/bin/gnome-addon"

if [[ "${EUID}" -ne 0 ]]; then
    echo "[오류] sudo 권한이 필요합니다: sudo $0 ${1:-}"
    exit 1
fi

chmod +x "${SCRIPT_DIR}/gnome_addon_app.py" "${SCRIPT_DIR}/scripts/privileged-helper.sh" "${SCRIPT_DIR}/scripts/system-monitor-widget.py"

if [[ "${1:-}" == "--dev" ]]; then
    ln -sfn "${SCRIPT_DIR}/gnome_addon_app.py" "${BIN_LINK}"
    echo "[완료] 개발용 심볼릭 링크 등록: ${BIN_LINK} -> ${SCRIPT_DIR}/gnome_addon_app.py"
else
    rm -rf "${INSTALL_DIR}"
    mkdir -p "${INSTALL_DIR}"
    cp -a "${SCRIPT_DIR}/gnome_addon_app.py" "${SCRIPT_DIR}/gnome_addon" "${SCRIPT_DIR}/scripts" "${SCRIPT_DIR}/assets" "${INSTALL_DIR}/"
    chmod +x "${INSTALL_DIR}/gnome_addon_app.py" "${INSTALL_DIR}/scripts/privileged-helper.sh" "${INSTALL_DIR}/scripts/system-monitor-widget.py"
    ln -sfn "${INSTALL_DIR}/gnome_addon_app.py" "${BIN_LINK}"
    echo "[완료] 시스템 설치 완료: ${INSTALL_DIR}"
fi

install -Dm644 "${SCRIPT_DIR}/assets/gnome-addon.svg" /usr/share/icons/hicolor/scalable/apps/gnome-addon.svg
install -Dm644 "${SCRIPT_DIR}/assets/gnome-addon.svg" /usr/share/pixmaps/gnome-addon.svg
cat <<'EOF' > /usr/share/applications/gnome-addon.desktop
[Desktop Entry]
Version=1.0
Type=Application
Name=우분투 그놈 애드온
Name[en]=GNOME Addon
Comment=Ubuntu GNOME 통합 유틸리티
Exec=gnome-addon
Icon=gnome-addon
Terminal=false
Categories=Settings;System;Utility;
StartupNotify=true
EOF
chmod 644 /usr/share/applications/gnome-addon.desktop
update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor >/dev/null 2>&1 || true
echo "실행: gnome-addon"
