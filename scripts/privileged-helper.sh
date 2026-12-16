#!/usr/bin/env bash
# Allowlisted privileged helper for gnome-addon (executed via pkexec).
set -euo pipefail

export DEBIAN_FRONTEND=noninteractive

ACTION="${1:-}"
shift || true

is_protected_apt() {
    local pkg="${1,,}"
    local prefixes=(
        "ubuntu-desktop" "ubuntu-minimal" "ubuntu-standard" "ubuntu-session"
        "gnome-shell" "gnome-session" "gnome-control-center" "gnome-settings-daemon"
        "gdm3" "nautilus" "mutter" "xorg" "xserver-" "wayland"
        "linux-image" "linux-headers" "linux-generic" "systemd"
        "network-manager" "dbus" "polkit" "policykit" "pkexec" "sudo"
        "apt" "dpkg" "libc6" "bash" "coreutils" "python3" "snapd" "init" "grub"
    )
    for p in "${prefixes[@]}"; do
        if [[ "$pkg" == "$p" || "$pkg" == "${p}"* ]]; then
            return 0
        fi
    done
    return 1
}

validate_apt_pkg() {
    local pkg="${1:-}"
    if [[ ! "$pkg" =~ ^[a-z0-9][a-z0-9+.-]{1,120}$ ]]; then
        echo "[오류] 유효하지 않은 APT 패키지 이름입니다: ${pkg}" >&2
        exit 1
    fi
}

install_deb_url() {
    local url="$1"
    local label="$2"
    local tmp_deb
    tmp_deb="$(mktemp /tmp/gnome-addon-XXXXXX.deb)"
    trap 'rm -f "$tmp_deb"' RETURN
    echo "[진행] ${label} 공식 .deb 다운로드 중..."
    curl -fL --retry 2 -o "$tmp_deb" "$url"
    apt-get update
    apt-get install -y "$tmp_deb"
    echo "[완료] ${label} 설치 완료"
}

case "$ACTION" in
    install-fcitx5)
        apt-get update
        apt-get install -y fcitx5 fcitx5-hangul fcitx5-frontend-gtk3 fcitx5-frontend-gtk4 fcitx5-frontend-qt5 fcitx5-frontend-qt6 im-config
        ;;

    install-ibus-hangul)
        apt-get update
        apt-get install -y ibus-hangul im-config
        ;;

    install-chrome)
        install_deb_url "https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb" "Google Chrome"
        ;;

    update-chrome)
        apt-get update
        apt-get install -y --only-upgrade google-chrome-stable || install_deb_url "https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb" "Google Chrome"
        ;;

    remove-chrome)
        apt-get remove -y google-chrome-stable
        ;;

    install-whale)
        install_deb_url "https://installer-whale.pstatic.net/downloads/installers/naver-whale-stable_amd64.deb" "Naver Whale"
        ;;

    update-whale)
        apt-get update
        apt-get install -y --only-upgrade naver-whale-stable || install_deb_url "https://installer-whale.pstatic.net/downloads/installers/naver-whale-stable_amd64.deb" "Naver Whale"
        ;;

    remove-whale)
        apt-get remove -y naver-whale-stable
        ;;

    install-local-deb)
        DEB_PATH="${1:-}"
        if [[ -z "$DEB_PATH" || ! -f "$DEB_PATH" || "${DEB_PATH,,}" != *.deb ]]; then
            echo "[오류] 유효한 .deb 파일 경로가 아닙니다: ${DEB_PATH}" >&2
            exit 1
        fi
        apt-get update
        apt-get install -y "$DEB_PATH"
        ;;

    install-gdrive-tools)
        apt-get update
        apt-get install -y rclone fuse3
        ;;

    install-taskmgr-tools)
        apt-get update
        apt-get install -y htop btop
        ;;

    install-mission-center)
        apt-get update
        apt-get install -y flatpak
        flatpak remote-add --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo
        flatpak install -y flathub io.missioncenter.MissionCenter
        ;;

    remove-mission-center)
        if command -v flatpak >/dev/null 2>&1; then
            flatpak uninstall -y --delete-data io.missioncenter.MissionCenter
        fi
        ;;

    install-apt-pkg)
        PKG="${1:-}"
        case "$PKG" in
            gnome-remote-desktop|fonts-nanum|fonts-nanum-coding|fonts-noto-cjk|fonts-jetbrains-mono|fonts-firacode)
                apt-get update
                apt-get install -y "$PKG"
                ;;
            *)
                echo "[오류] 허용되지 않은 설치 패키지입니다: ${PKG}" >&2
                exit 1
                ;;
        esac
        ;;

    remove-apt-package)
        PKG="${1:-}"
        validate_apt_pkg "$PKG"
        if is_protected_apt "$PKG"; then
            echo "[차단] 핵심 보호 패키지는 제거할 수 없습니다: ${PKG}" >&2
            exit 1
        fi
        apt-get remove -y "$PKG"
        ;;

    purge-apt-package)
        PKG="${1:-}"
        validate_apt_pkg "$PKG"
        if is_protected_apt "$PKG"; then
            echo "[차단] 핵심 보호 패키지는 제거할 수 없습니다: ${PKG}" >&2
            exit 1
        fi
        apt-get purge -y "$PKG"
        ;;

    remove-snap-package)
        SNAP_PKG="${1:-}"
        if [[ ! "$SNAP_PKG" =~ ^[a-z0-9][a-z0-9-]{1,60}$ ]]; then
            echo "[오류] 유효하지 않은 Snap 패키지 이름입니다: ${SNAP_PKG}" >&2
            exit 1
        fi
        case "$SNAP_PKG" in
            bare|core|core18|core20|core22|core24|snapd|gtk-common-themes|icon-themes|sound-themes|snapd-desktop-integration|gnome-*)
                echo "[차단] 보호된 Snap 런타임은 제거할 수 없습니다: ${SNAP_PKG}" >&2
                exit 1
                ;;
        esac
        snap remove "$SNAP_PKG"
        ;;

    apt-autoremove)
        apt-get autoremove -y
        ;;

    drop-caches)
        sync
        echo 3 > /proc/sys/vm/drop_caches
        echo "[완료] 페이지 캐시(drop_caches=3) 정리를 완료했습니다."
        ;;

    flush-swap)
        swapoff -a && swapon -a
        echo "[완료] 스왑 메모리를 RAM으로 회수했습니다."
        ;;

    apply-memory-sysctl)
        SWAP="${1:-10}"
        VFS="${2:-50}"
        if [[ ! "$SWAP" =~ ^[0-9]+$ ]] || (( SWAP < 0 || SWAP > 100 )); then
            echo "[오류] swappiness는 0~100이어야 합니다." >&2
            exit 1
        fi
        if [[ ! "$VFS" =~ ^[0-9]+$ ]] || (( VFS < 10 || VFS > 200 )); then
            echo "[오류] vfs_cache_pressure는 10~200이어야 합니다." >&2
            exit 1
        fi
        cat <<EOF > /etc/sysctl.d/99-gnome-addon-memory.conf
vm.swappiness = ${SWAP}
vm.vfs_cache_pressure = ${VFS}
EOF
        sysctl -w "vm.swappiness=${SWAP}" "vm.vfs_cache_pressure=${VFS}"
        echo "[완료] 영구 메모리 커널 튜닝 저장 완료"
        ;;

    reset-memory-sysctl)
        rm -f /etc/sysctl.d/99-gnome-addon-memory.conf
        sysctl -w vm.swappiness=60 vm.vfs_cache_pressure=100
        echo "[완료] 커널 메모리 설정을 기본값으로 복원했습니다."
        ;;

    enable-zram)
        PCT="${1:-50}"
        if [[ ! "$PCT" =~ ^[0-9]+$ ]] || (( PCT < 10 || PCT > 75 )); then
            echo "[오류] ZRAM 비율은 10~75%여야 합니다." >&2
            exit 1
        fi
        apt-get update
        apt-get install -y zram-tools
        cat <<EOF > /etc/default/zramswap
ALGO=zstd
PERCENT=${PCT}
PRIORITY=100
EOF
        systemctl enable --now zramswap.service
        systemctl restart zramswap.service
        echo "[완료] ZRAM 압축 스왑(zstd, ${PCT}%) 활성화 완료"
        ;;

    disable-zram)
        if systemctl list-unit-files | grep -q '^zramswap\.service'; then
            systemctl disable --now zramswap.service || true
        fi
        echo "[완료] ZRAM 압축 스왑 비활성화 완료"
        ;;

    set-gdm-autologin)
        MODE="${1:-}"
        TARGET_USER="${2:-}"
        if [[ "$MODE" != "enable" && "$MODE" != "disable" ]]; then
            echo "[오류] 지원하지 않는 모드입니다 (enable|disable): ${MODE}" >&2
            exit 1
        fi
        if [[ ! "$TARGET_USER" =~ ^[a-z_][a-z0-9_-]*$ ]] || ! id -u "$TARGET_USER" >/dev/null 2>&1; then
            echo "[오류] 올바르지 않은 사용자 이름입니다: ${TARGET_USER}" >&2
            exit 1
        fi
        GDM_CONF="/etc/gdm3/custom.conf"
        if [[ ! -d /etc/gdm3 ]]; then
            echo "[오류] /etc/gdm3 디렉터리를 찾을 수 없습니다. (GDM3 기반 Ubuntu GNOME 환경인지 확인해 주세요)" >&2
            exit 1
        fi
        if [[ -f "$GDM_CONF" && ! -f "${GDM_CONF}.gnome-addon.bak" ]]; then
            cp "$GDM_CONF" "${GDM_CONF}.gnome-addon.bak"
        fi
        python3 - "$GDM_CONF" "$MODE" "$TARGET_USER" <<'PYEOF'
import sys
from pathlib import Path

conf = Path(sys.argv[1])
mode = sys.argv[2]
user = sys.argv[3]
lines = conf.read_text(encoding="utf-8", errors="ignore").splitlines() if conf.is_file() else ["[daemon]"]

out = []
in_daemon = False
saw_daemon = False
wrote_keys = False

def emit_autologin():
    if mode == "enable":
        out.append("AutomaticLoginEnable = true")
        out.append(f"AutomaticLogin = {user}")

for line in lines:
    stripped = line.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        if in_daemon and not wrote_keys:
            emit_autologin()
            wrote_keys = True
        in_daemon = stripped.lower() == "[daemon]"
        if in_daemon:
            saw_daemon = True
        out.append(line)
        continue
    if in_daemon and (
        stripped.startswith("AutomaticLoginEnable")
        or stripped.startswith("AutomaticLogin=")
        or stripped.startswith("AutomaticLogin ")
    ):
        continue
    out.append(line)

if in_daemon and not wrote_keys:
    emit_autologin()
    wrote_keys = True
elif not saw_daemon and mode == "enable":
    out.extend(["", "[daemon]", "AutomaticLoginEnable = true", f"AutomaticLogin = {user}"])

conf.write_text("\n".join(out) + "\n", encoding="utf-8")
PYEOF
        echo "[완료] GDM3 자동 로그인 ${MODE} (${TARGET_USER}) 완료: ${GDM_CONF}"
        ;;

    *)
        echo "[오류] 지원하지 않는 작업입니다: ${ACTION}" >&2
        exit 2
        ;;
esac
