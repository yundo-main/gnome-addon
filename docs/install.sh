#!/usr/bin/env bash
# One-line APT repository setup & automatic installer for GNOME Addon (우분투 그놈 애드온).
# Usage:
#   curl -fsSL https://yundo-main.github.io/gnome-addon/install.sh | sudo bash
set -euo pipefail

REPO_BASE="https://yundo-main.github.io/gnome-addon/apt"
KEYRING_PATH="/usr/share/keyrings/gnome-addon-archive-keyring.gpg"
LIST_PATH="/etc/apt/sources.list.d/gnome-addon.list"

if [[ "${EUID}" -ne 0 ]]; then
    echo "[오류] 관리자 권한이 필요합니다. 아래와 같이 실행해 주세요:" >&2
    echo "  curl -fsSL https://yundo-main.github.io/gnome-addon/install.sh | sudo bash" >&2
    exit 1
fi

if ! command -v curl >/dev/null 2>&1; then
    apt-get update
    apt-get install -y curl
fi

echo "[1/3] 우분투 그놈 애드온 APT 공개키 등록 중..."
mkdir -p /usr/share/keyrings
curl -fsSL "${REPO_BASE}/gnome-addon.gpg" -o "${KEYRING_PATH}"
chmod 644 "${KEYRING_PATH}"

echo "[2/3] 우분투 그놈 애드온 APT 저장소 등록 중..."
cat <<EOF > "${LIST_PATH}"
deb [signed-by=${KEYRING_PATH}] ${REPO_BASE} stable main
EOF
chmod 644 "${LIST_PATH}"

echo "[3/3] APT 패키지 목록 갱신 및 우분투 그놈 애드온 설치 중..."
apt-get update
apt-get install -y gnome-addon

echo ""
echo "================================================================"
echo "  우분투 그놈 애드온(gnome-addon) 설치 및 자동 업데이트 등록 완료!"
echo "  실행: 앱 메뉴 -> '우분투 그놈 애드온' 또는 터미널에서 'gnome-addon'"
echo "  앞으로 Ubuntu 소프트웨어 업데이터와 'sudo apt upgrade'로"
echo "  최신 버전이 자동 업데이트됩니다."
echo "================================================================"
