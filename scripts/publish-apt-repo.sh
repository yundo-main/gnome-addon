#!/usr/bin/env bash
# Build and sign the GitHub Pages APT repository under docs/apt/.
# Usage:
#   ./scripts/publish-apt-repo.sh [path/to/gnome-addon_<ver>_all.deb]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
APT_ROOT="${PROJECT_ROOT}/docs/apt"
POOL_DIR="${APT_ROOT}/pool/main"
DIST_DIR="${APT_ROOT}/dists/stable"
BIN_ALL_DIR="${DIST_DIR}/main/binary-all"
BIN_AMD64_DIR="${DIST_DIR}/main/binary-amd64"
BIN_ARM64_DIR="${DIST_DIR}/main/binary-arm64"
GPG_UID="${GNOME_APT_GPG_UID:-gnome-addon-apt@yundo-main.github.io}"

VERSION="$(python3 -c "import sys; sys.path.insert(0, '${PROJECT_ROOT}'); import gnome_addon; print(gnome_addon.__version__)")"
DEB_FILE="${1:-${PROJECT_ROOT}/dist/gnome-addon_${VERSION}_all.deb}"

if [[ ! -f "${DEB_FILE}" ]]; then
    echo "[진행] .deb 파일이 없어 먼저 빌드합니다..."
    "${SCRIPT_DIR}/build-deb.sh"
fi

if [[ ! -f "${DEB_FILE}" ]]; then
    echo "[오류] .deb 패키지를 찾을 수 없습니다: ${DEB_FILE}" >&2
    exit 1
fi

mkdir -p "${POOL_DIR}" "${BIN_ALL_DIR}" "${BIN_AMD64_DIR}" "${BIN_ARM64_DIR}"

# Keep only the latest .deb in the GitHub Pages APT pool so repo stays lightweight
rm -f "${POOL_DIR}"/gnome-addon_*.deb
cp -a "${DEB_FILE}" "${POOL_DIR}/"
chmod 644 "${POOL_DIR}"/*.deb

# Generate Packages & Packages.gz (provide binary-all, binary-amd64, and binary-arm64)
(
    cd "${APT_ROOT}"
    dpkg-scanpackages --multiversion pool/main > "${BIN_ALL_DIR}/Packages"
    gzip -k -f -9 "${BIN_ALL_DIR}/Packages"
    cp "${BIN_ALL_DIR}/Packages" "${BIN_AMD64_DIR}/Packages"
    cp "${BIN_ALL_DIR}/Packages.gz" "${BIN_AMD64_DIR}/Packages.gz"
    cp "${BIN_ALL_DIR}/Packages" "${BIN_ARM64_DIR}/Packages"
    cp "${BIN_ALL_DIR}/Packages.gz" "${BIN_ARM64_DIR}/Packages.gz"
)

# Generate Release metadata
apt-ftparchive \
    -o APT::FTPArchive::Release::Origin="yundo-main" \
    -o APT::FTPArchive::Release::Label="GNOME Addon APT Repository" \
    -o APT::FTPArchive::Release::Suite="stable" \
    -o APT::FTPArchive::Release::Codename="stable" \
    -o APT::FTPArchive::Release::Architectures="all amd64 arm64" \
    -o APT::FTPArchive::Release::Components="main" \
    -o APT::FTPArchive::Release::Description="Signed APT repository for GNOME Addon (Ubuntu 26.04 LTS / GNOME)" \
    release "${DIST_DIR}" > "${DIST_DIR}/Release"

# Sign Release using local GPG key (private key stays in ~/.gnupg, never in Git)
if ! gpg --list-secret-keys "${GPG_UID}" >/dev/null 2>&1; then
    echo "[오류] 로컬 GPG 서명 키(${GPG_UID})를 찾을 수 없습니다." >&2
    echo "먼저 ~/.gnupg에 서명 키를 생성하거나 GNOME_APT_GPG_UID를 지정해 주세요." >&2
    exit 1
fi

rm -f "${DIST_DIR}/InRelease" "${DIST_DIR}/Release.gpg"
gpg --batch --yes --digest-algo SHA256 -u "${GPG_UID}" --clearsign -o "${DIST_DIR}/InRelease" "${DIST_DIR}/Release"
gpg --batch --yes --digest-algo SHA256 -u "${GPG_UID}" -abs -o "${DIST_DIR}/Release.gpg" "${DIST_DIR}/Release"

# Export PUBLIC key only (binary keyring for signed-by + ASCII armored copy)
gpg --batch --yes --export "${GPG_UID}" > "${APT_ROOT}/gnome-addon.gpg"
gpg --batch --yes --armor --export "${GPG_UID}" > "${APT_ROOT}/gnome-addon.asc"
chmod 644 "${APT_ROOT}/gnome-addon.gpg" "${APT_ROOT}/gnome-addon.asc"

echo ""
echo "[완료] 서명된 APT 저장소 생성 완료: ${APT_ROOT}"
echo "  패키지: $(basename "${DEB_FILE}")"
echo "  공개키: ${APT_ROOT}/gnome-addon.gpg"
echo "  서명파일: ${DIST_DIR}/InRelease"
