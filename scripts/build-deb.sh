#!/usr/bin/env bash
# Build an installable Debian (.deb) package for Ubuntu GNOME (gnome-addon).
# Output: dist/gnome-addon_<version>_all.deb
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

PKG_NAME="gnome-addon"
VERSION="$(python3 -c "import sys; sys.path.insert(0, '${PROJECT_ROOT}'); import gnome_addon; print(gnome_addon.__version__)")"
ARCH="all"
DIST_DIR="${PROJECT_ROOT}/dist"
OUT_DEB="${DIST_DIR}/${PKG_NAME}_${VERSION}_${ARCH}.deb"

STAGE_DIR="$(mktemp -d /tmp/gnome-addon-deb-XXXXXX)"
cleanup() {
    rm -rf "${STAGE_DIR}"
}
trap cleanup EXIT

APP_DIR="${STAGE_DIR}/usr/share/${PKG_NAME}"
BIN_DIR="${STAGE_DIR}/usr/bin"
DESKTOP_DIR="${STAGE_DIR}/usr/share/applications"
ICON_HICOLOR_DIR="${STAGE_DIR}/usr/share/icons/hicolor/scalable/apps"
PIXMAPS_DIR="${STAGE_DIR}/usr/share/pixmaps"

mkdir -p \
    "${STAGE_DIR}/DEBIAN" \
    "${APP_DIR}" \
    "${BIN_DIR}" \
    "${DESKTOP_DIR}" \
    "${ICON_HICOLOR_DIR}" \
    "${PIXMAPS_DIR}" \
    "${DIST_DIR}"

chmod 755 "${STAGE_DIR}" "${STAGE_DIR}/DEBIAN"

cp -a "${PROJECT_ROOT}/gnome_addon_app.py" "${APP_DIR}/"
cp -a "${PROJECT_ROOT}/README.md" "${APP_DIR}/"
cp -a "${PROJECT_ROOT}/gnome_addon" "${APP_DIR}/"
cp -a "${PROJECT_ROOT}/scripts" "${APP_DIR}/"
cp -a "${PROJECT_ROOT}/assets" "${APP_DIR}/"
cp -a "${PROJECT_ROOT}/docs" "${APP_DIR}/"

find "${APP_DIR}" -type d -name "__pycache__" -exec rm -rf {} +
find "${APP_DIR}" -type f -name "*.py[co]" -delete
rm -f "${APP_DIR}/scripts/build-deb.sh"

chmod 755 \
    "${APP_DIR}/gnome_addon_app.py" \
    "${APP_DIR}/scripts/privileged-helper.sh" \
    "${APP_DIR}/scripts/system-monitor-widget.py"

ln -s "/usr/share/${PKG_NAME}/gnome_addon_app.py" "${BIN_DIR}/gnome-addon"

cp -a "${PROJECT_ROOT}/assets/gnome-addon.svg" "${ICON_HICOLOR_DIR}/gnome-addon.svg"
cp -a "${PROJECT_ROOT}/assets/gnome-addon.svg" "${PIXMAPS_DIR}/gnome-addon.svg"
chmod 644 "${ICON_HICOLOR_DIR}/gnome-addon.svg" "${PIXMAPS_DIR}/gnome-addon.svg"

cat <<'EOF' > "${DESKTOP_DIR}/gnome-addon.desktop"
[Desktop Entry]
Version=1.0
Type=Application
Name=우분투 그놈 애드온
Name[en]=GNOME Addon
Comment=Ubuntu GNOME 통합 유틸리티 (한영키, 단축키, 브라우저, Antigravity, Google Drive, RDP 원격, 메모리, 모니터 위젯, 폰트, 프로그램 삭제)
Exec=gnome-addon
Icon=gnome-addon
Terminal=false
Categories=Settings;System;Utility;
StartupNotify=true
EOF
chmod 644 "${DESKTOP_DIR}/gnome-addon.desktop"

INSTALLED_SIZE_KB="$(du -sk "${STAGE_DIR}/usr" | awk '{print $1}')"

cat <<EOF > "${STAGE_DIR}/DEBIAN/control"
Package: ${PKG_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Installed-Size: ${INSTALLED_SIZE_KB}
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-3.0, python3-cairo, pkexec | polkitd, curl
Recommends: rclone, fuse3, flatpak, gnome-remote-desktop, upower
Maintainer: yundo-main <yundo-main@users.noreply.github.com>
Description: Ubuntu 26.04 GNOME Utility Suite (Standalone GTK3 App)
 A unified standalone GTK3 utility suite targeting Ubuntu 26.04 LTS GNOME
 (Wayland, backward-compatible with 24.04) providing 13 tools: Hangul input
 & key repeat optimization, Windows-style GNOME shortcuts, Chrome/Whale
 installer, separated Antigravity App & Antigravity IDE installers, Google Drive rclone mount,
 GNOME RDP & Chrome Remote Desktop + GDM3 auto-login/lock, task manager,
 memory optimizer & ZRAM, CPU/RAM/Battery monitor widget, Korean/dev font
 manager, desktop icon creator & launcher diagnostics, and safe APT/Snap/Flatpak uninstaller.
EOF

cat <<'EOF' > "${STAGE_DIR}/DEBIAN/postinst"
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor >/dev/null 2>&1 || true
fi
exit 0
EOF
chmod 755 "${STAGE_DIR}/DEBIAN/postinst"

cat <<'EOF' > "${STAGE_DIR}/DEBIAN/postrm"
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor >/dev/null 2>&1 || true
fi
exit 0
EOF
chmod 755 "${STAGE_DIR}/DEBIAN/postrm"

find "${STAGE_DIR}" -type d -exec chmod 755 {} +

dpkg-deb --root-owner-group --build "${STAGE_DIR}" "${OUT_DEB}"
echo ""
echo "[완료] Ubuntu GNOME Debian 패키지 생성 완료:"
echo "  ${OUT_DEB}"
echo ""
echo "설치 방법:"
echo "  sudo apt install -y ${OUT_DEB}"
