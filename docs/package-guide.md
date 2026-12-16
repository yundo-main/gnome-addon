# 우분투 그놈 애드온 (`gnome-addon`) 패키지 설명 및 다운로드 가이드

**Ubuntu 26.04 LTS (GNOME 49/50 · Wayland 전용)** 대상 독립 실행 GTK 3 유틸리티 앱 `.deb` 패키지의 다운로드, 설치, 내부 구성 및 보안 구조 안내입니다 *(Ubuntu 24.04 LTS 하위 호환)*.

- **웹 다운로드 페이지 (GitHub Pages)**: https://yundo-main.github.io/gnome-addon/
- **APT 자동 설치 스크립트**: https://yundo-main.github.io/gnome-addon/install.sh
- **공식 서명 APT 저장소**: https://yundo-main.github.io/gnome-addon/apt
- **GitHub Releases**: https://github.com/yundo-main/gnome-addon/releases
- **최신 `.deb` 직접 다운로드**: https://github.com/yundo-main/gnome-addon/releases/latest/download/gnome-addon_0.1.3_all.deb

---

## 1. 패키지 사양

| 항목 | 내용 |
|---|---|
| 패키지명 | `gnome-addon` |
| 현재 버전 | `0.1.3` |
| 대상 OS | Ubuntu 26.04 LTS (Ubuntu 24.04 호환) |
| 아키텍처 | `all` (순수 Python 3 + GTK 3, CPU 무관 · APT `all / amd64 / arm64` 지원) |
| 패키지 크기 | 약 71 KB |
| 필수 의존성 | `python3 (>= 3.10)`, `python3-gi`, `gir1.2-gtk-3.0`, `python3-cairo`, `pkexec \| polkitd`, `curl` |
| 권장 패키지 | `rclone`, `fuse3`, `flatpak`, `gnome-remote-desktop`, `upower` |
| 라이선스 | MIT License |

---

## 2. 다운로드 및 설치 방법

### 방법 A: 1줄 APT 자동 설치 및 자동 업데이트 등록 (가장 추천)

GPG 공개키 등록, APT 저장소 추가, 패키지 설치를 한 번에 처리합니다. 설치 후에는 **Ubuntu 소프트웨어 업데이터** 및 `sudo apt upgrade`로 자동 업데이트됩니다.

```bash
curl -fsSL https://yundo-main.github.io/gnome-addon/install.sh | sudo bash
```

### 방법 B: 릴리스 `.deb` 다운로드 후 설치

```bash
sudo apt install -y ~/Downloads/gnome-addon_0.1.3_all.deb
```

### 방법 C: GitHub 소스에서 직접 빌드

```bash
git clone https://github.com/yundo-main/gnome-addon.git
cd gnome-addon
./scripts/build-deb.sh
sudo apt install -y ./dist/gnome-addon_0.1.3_all.deb
```

### 제거

```bash
sudo apt remove gnome-addon
# APT 저장소까지 제거하려면:
sudo rm -f /etc/apt/sources.list.d/gnome-addon.list /usr/share/keyrings/gnome-addon-archive-keyring.gpg
```

---

## 3. 설치되는 파일 경로

| 경로 | 역할 |
|---|---|
| `/usr/bin/gnome-addon` | 단독 실행 진입점 심볼릭 링크 |
| `/usr/share/gnome-addon/` | 애드온 Python 패키지, 헬퍼 스크립트, 내장 문서 |
| `/usr/share/applications/gnome-addon.desktop` | 앱 메뉴 바로가기 (**우분투 그놈 애드온**) |
| `/usr/share/icons/hicolor/scalable/apps/gnome-addon.svg` | 전용 SVG 아이콘 |
| `/usr/share/pixmaps/gnome-addon.svg` | 구형 아이콘 조회 폴백 |

### 사용자 설정 경로 (홈 폴더 — 패키지 미포함)

| 경로 | 용도 |
|---|---|
| `~/.config/gnome-addon/monitor.json` | 시스템 모니터 위젯 설정 |
| `~/.config/autostart/gnome-addon-*.desktop` | 시스템 모니터 위젯 · 로그인 직후 자동 화면 잠금 |

---

## 4. Ubuntu 26.04 LTS 특화 설계

- **Wayland 전용 Xorg 안전 가드**: Ubuntu 26.04(GNOME 49+)에는 GNOME Xorg 세션이 없으므로 `/usr/share/xsessions/` 검사 후 Xorg 강제 전환을 자동 차단해 GDM3 로그인 손상을 방지합니다.
- **원격 데스크톱 이중 지원**: Wayland 현재 화면을 바로 공유하는 **GNOME 내장 RDP(`grdctl`, 포트 3389)**와 외부 Google 계정 접속용 **Chrome Remote Desktop**을 함께 지원합니다 (26.04에서는 `libxtst6 >= 2:1.2.5`를 자동 감지해 공식 `.deb` 그대로 설치).
- **기본 터미널 `ptyxis` 우선 지원** 및 **`pkexec | polkitd`** 의존성 적용.

---

## 5. 실행 방법

- **앱 메뉴**: `우분투 그놈 애드온` 검색 후 실행
- **터미널**: `gnome-addon`
