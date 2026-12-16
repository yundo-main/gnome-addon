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

    set-gdm-wayland)
        MODE="${1:-}"
        if [[ "$MODE" != "enable" && "$MODE" != "disable" ]]; then
            echo "[오류] 지원하지 않는 모드입니다 (enable|disable): ${MODE}" >&2
            exit 1
        fi
        if [[ "$MODE" == "disable" ]]; then
            # Ubuntu 26.04 (GNOME 49+) dropped GNOME Xorg session; block disabling Wayland if no GNOME/Ubuntu Xorg xsession exists.
            if [[ ! -f /usr/share/xsessions/ubuntu.desktop && ! -f /usr/share/xsessions/gnome-xorg.desktop && ! -f /usr/share/xsessions/ubuntu-xorg.desktop ]]; then
                echo "[차단] 이 시스템(Ubuntu 26.04+ Wayland 전용)에는 GNOME Xorg 세션이 없어 Wayland를 끌 수 없습니다." >&2
                echo "[안내] Ubuntu 26.04에서는 GNOME 내장 RDP(포트 3389) 또는 CRD 가상 세션 모드를 사용해 주세요." >&2
                exit 1
            fi
        fi
        GDM_CONF="/etc/gdm3/custom.conf"
        if [[ ! -d /etc/gdm3 ]]; then
            echo "[오류] /etc/gdm3 디렉터리를 찾을 수 없습니다." >&2
            exit 1
        fi
        if [[ -f "$GDM_CONF" && ! -f "${GDM_CONF}.gnome-addon.bak" ]]; then
            cp "$GDM_CONF" "${GDM_CONF}.gnome-addon.bak"
        fi
        python3 - "$GDM_CONF" "$MODE" <<'PYEOF'
import sys
from pathlib import Path

conf = Path(sys.argv[1])
mode = sys.argv[2]  # "disable" -> WaylandEnable=false (use Xorg), "enable" -> remove override (default Wayland)
lines = conf.read_text(encoding="utf-8", errors="ignore").splitlines() if conf.is_file() else ["[daemon]"]

out = []
in_daemon = False
saw_daemon = False
wrote = False

def emit_wayland():
    if mode == "disable":
        out.append("WaylandEnable=false")

for line in lines:
    stripped = line.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        if in_daemon and not wrote:
            emit_wayland()
            wrote = True
        in_daemon = stripped.lower() == "[daemon]"
        if in_daemon:
            saw_daemon = True
        out.append(line)
        continue
    if in_daemon and (stripped.startswith("WaylandEnable=") or stripped.startswith("WaylandEnable ")):
        continue
    out.append(line)

if in_daemon and not wrote:
    emit_wayland()
elif not saw_daemon and mode == "disable":
    out.extend(["", "[daemon]", "WaylandEnable=false"])

conf.write_text("\n".join(out) + "\n", encoding="utf-8")
PYEOF
        if [[ "$MODE" == "disable" ]]; then
            echo "[완료] GDM3 기본 세션을 Xorg(WaylandEnable=false)로 전환했습니다. 재부팅/재로그인 후 적용됩니다."
        else
            echo "[완료] GDM3 기본 세션을 Wayland로 복원했습니다. 재부팅/재로그인 후 적용됩니다."
        fi
        ;;

    install-crd)
        TARGET_USER="${1:-}"
        if [[ ! "$TARGET_USER" =~ ^[a-z_][a-z0-9_-]*$ ]] || ! id -u "$TARGET_USER" >/dev/null 2>&1; then
            echo "[오류] 올바르지 않은 사용자 이름입니다: ${TARGET_USER}" >&2
            exit 1
        fi
        WORK_DIR="$(mktemp -d /tmp/gnome-crd-XXXXXX)"
        trap 'rm -rf "$WORK_DIR"' EXIT
        ORIG_DEB="${WORK_DIR}/crd_orig.deb"
        echo "[진행] Chrome Remote Desktop 공식 .deb 다운로드 중..."
        curl -fL --retry 2 -o "$ORIG_DEB" "https://dl.google.com/linux/direct/chrome-remote-desktop_current_amd64.deb"

        LIBXTST_VER="$(dpkg-query -W -f='${Version}' libxtst6 2>/dev/null || echo '0')"
        apt-get update
        if dpkg --compare-versions "$LIBXTST_VER" ge "2:1.2.5"; then
            echo "[정보] libxtst6 (${LIBXTST_VER}) 네이티브 호환 확인(Ubuntu 26.04+) — 공식 .deb 그대로 설치합니다."
            apt-get install -y "$ORIG_DEB"
        else
            echo "[정보] libxtst6 (${LIBXTST_VER}) 구버전 감지 — 호환 리패키징 후 설치합니다."
            REPACK_DIR="${WORK_DIR}/repack"
            OUT_DEB="${WORK_DIR}/crd_compat.deb"
            dpkg-deb -R "$ORIG_DEB" "$REPACK_DIR"
            sed -i 's/libxtst6 (>= 2:1\.2\.5)/libxtst6 (>= 2:1.2.3)/g' "${REPACK_DIR}/DEBIAN/control"
            dpkg-deb -b "$REPACK_DIR" "$OUT_DEB"
            apt-get install -y "$OUT_DEB"
            apt-mark hold chrome-remote-desktop
        fi
        usermod -aG chrome-remote-desktop "$TARGET_USER" || true
        if [[ -f /etc/X11/Xwrapper.config ]]; then
            sed -i 's/^allowed_users=.*/allowed_users=anybody/' /etc/X11/Xwrapper.config
        fi
        echo "[완료] Chrome Remote Desktop 설치 완료"
        ;;

    remove-crd)
        TARGET_USER="${1:-}"
        if [[ -n "$TARGET_USER" && "$TARGET_USER" =~ ^[a-z_][a-z0-9_-]*$ ]]; then
            systemctl disable --now "chrome-remote-desktop@${TARGET_USER}.service" 2>/dev/null || true
        fi
        rm -f /etc/systemd/system/chrome-remote-desktop@.service.d/display0-restart.conf
        systemctl daemon-reload || true
        apt-mark unhold chrome-remote-desktop 2>/dev/null || true
        apt-get purge -y chrome-remote-desktop
        apt-get autoremove -y
        echo "[완료] Chrome Remote Desktop 제거 완료"
        ;;

    patch-crd-display0)
        TARGET_USER="${1:-}"
        if [[ ! "$TARGET_USER" =~ ^[a-z_][a-z0-9_-]*$ ]] || ! id -u "$TARGET_USER" >/dev/null 2>&1; then
            echo "[오류] 올바르지 않은 사용자 이름입니다: ${TARGET_USER}" >&2
            exit 1
        fi
        SHARED_LIB="/opt/google/chrome-remote-desktop/shared_lib.py"
        if [[ ! -f "$SHARED_LIB" ]]; then
            echo "[오류] shared_lib.py를 찾을 수 없습니다. 먼저 Chrome Remote Desktop을 설치해 주세요." >&2
            exit 1
        fi
        if [[ ! -f "${SHARED_LIB}.orig" ]]; then
            cp "$SHARED_LIB" "${SHARED_LIB}.orig"
        fi
        python3 - "$SHARED_LIB" <<'PYEOF'
import sys
from pathlib import Path

p = Path(sys.argv[1])
text = p.read_text(encoding="utf-8")
marker = 'Attaching Chrome Remote Desktop directly to existing display :0.'
if marker in text:
    print("[안내] 이미 현재 화면(:0) 실시간 공유 패치가 적용되어 있습니다.")
    sys.exit(0)

old = (
    '  def launch_session(self, *args, **kwargs):\n'
    '    logging.info("Launching X server and X session.")\n'
    '    super(XDesktop, self).launch_session(*args, **kwargs)'
)
new = (
    '  def launch_session(self, server_args, backoff_time):\n'
    '    if os.path.exists(X_SOCKET_FILE_TEMPLATE % 0):\n'
    '      logging.info("Attaching Chrome Remote Desktop directly to existing display :0.")\n'
    '      self._setup_gnubby()\n'
    '      self.child_env["DISPLAY"] = ":0"\n'
    '      self.child_env["XAUTHORITY"] = os.path.expanduser("~/.Xauthority")\n'
    '      self._wait_for_x()\n'
    '      self.server_proc = subprocess.Popen(["sleep", "infinity"], env=self.child_env)\n'
    '      self.session_proc = None\n'
    '      self.server_inhibitor.record_started(MINIMUM_PROCESS_LIFETIME, backoff_time)\n'
    '      return\n'
    '    logging.info("Launching X server and X session.")\n'
    '    super(XDesktop, self).launch_session(server_args, backoff_time)'
)
if old not in text:
    print("[오류] shared_lib.py에서 패치 대상 함수를 찾지 못했습니다.", file=sys.stderr)
    sys.exit(1)
p.write_text(text.replace(old, new, 1), encoding="utf-8")
print("[완료] 현재 화면(:0) 실시간 공유 패치를 적용했습니다.")
PYEOF
        if [[ -f /etc/X11/Xwrapper.config ]]; then
            sed -i 's/^allowed_users=.*/allowed_users=anybody/' /etc/X11/Xwrapper.config
        fi
        mkdir -p /etc/systemd/system/chrome-remote-desktop@.service.d
        cat <<'EOF' > /etc/systemd/system/chrome-remote-desktop@.service.d/display0-restart.conf
[Unit]
StartLimitIntervalSec=0

[Service]
Restart=on-failure
RestartSec=10
ExecStartPost=-/bin/sh -c 'sleep 4 && DISPLAY=:0 XAUTHORITY=/home/%i/.Xauthority xset r on'
EOF
        systemctl daemon-reload
        if systemctl is-active --quiet "chrome-remote-desktop@${TARGET_USER}.service" \
            || systemctl is-enabled --quiet "chrome-remote-desktop@${TARGET_USER}.service"; then
            systemctl restart "chrome-remote-desktop@${TARGET_USER}.service"
        fi
        echo "[완료] 현재 화면(:0) 공유 및 부팅 후 자동 재시도 설정 완료"
        ;;

    restore-crd-virtual)
        TARGET_USER="${1:-}"
        if [[ ! "$TARGET_USER" =~ ^[a-z_][a-z0-9_-]*$ ]] || ! id -u "$TARGET_USER" >/dev/null 2>&1; then
            echo "[오류] 올바르지 않은 사용자 이름입니다: ${TARGET_USER}" >&2
            exit 1
        fi
        SHARED_LIB="/opt/google/chrome-remote-desktop/shared_lib.py"
        if [[ -f "${SHARED_LIB}.orig" ]]; then
            cp "${SHARED_LIB}.orig" "$SHARED_LIB"
        fi
        rm -f /etc/systemd/system/chrome-remote-desktop@.service.d/display0-restart.conf
        systemctl daemon-reload
        if systemctl is-active --quiet "chrome-remote-desktop@${TARGET_USER}.service" \
            || systemctl is-enabled --quiet "chrome-remote-desktop@${TARGET_USER}.service"; then
            systemctl restart "chrome-remote-desktop@${TARGET_USER}.service"
        fi
        echo "[완료] 가상 세션(:20) 모드로 복원했습니다."
        ;;

    crd-service)
        SUB_ACT="${1:-}"
        TARGET_USER="${2:-}"
        if [[ ! "$TARGET_USER" =~ ^[a-z_][a-z0-9_-]*$ ]] || ! id -u "$TARGET_USER" >/dev/null 2>&1; then
            echo "[오류] 올바르지 않은 사용자 이름입니다: ${TARGET_USER}" >&2
            exit 1
        fi
        SVC="chrome-remote-desktop@${TARGET_USER}.service"
        case "$SUB_ACT" in
            start|restart|stop|enable|disable)
                systemctl "$SUB_ACT" "$SVC"
                ;;
            enable-now)
                systemctl enable --now "$SVC"
                ;;
            *)
                echo "[오류] 지원하지 않는 서비스 동작입니다: ${SUB_ACT}" >&2
                exit 1
                ;;
        esac
        echo "[완료] ${SVC} -> ${SUB_ACT} 완료"
        ;;

    *)
        echo "[오류] 지원하지 않는 작업입니다: ${ACTION}" >&2
        exit 2
        ;;
esac
