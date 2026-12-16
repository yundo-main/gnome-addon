<p align="center">
  <img src="assets/gnome-addon.svg" alt="우분투 그놈 애드온 아이콘" width="84" height="84">
</p>

<h1 align="center">우분투 그놈 애드온 (<code>gnome-addon</code>)</h1>

<p align="center">
  Ubuntu 26.04 LTS / GNOME (Wayland 네이티브, 24.04 호환)용 독립 실행 GTK3 유틸리티 앱 (<code>v0.1.3</code>)
</p>

<p align="center">
  <a href="https://yundo-main.github.io/gnome-addon/"><b>🌐 다운로드 및 소개 페이지</b></a> ·
  <a href="docs/package-guide.md">📦 패키지 가이드</a> ·
  <a href="https://github.com/yundo-main/gnome-addon/releases">⬇ 최신 릴리스 (.deb)</a> ·
  <a href="https://yundo-main.github.io/cinammon-addon/">🌿 시나몬 애드온 (Mint용)</a>
</p>

---

Linux Mint용 [시나몬 애드온(`cinammon-addon`)](https://github.com/yundo-main/cinammon-addon)과 분리하여 **Ubuntu 26.04 LTS (GNOME · Wayland 전용)** 환경에 네이티브하게 설계된 독립 프로젝트입니다 (`ptyxis` 터미널, `pkexec | polkitd`, `libxtst6` 자동 분기, Xorg 세션 존재 여부 안전 가드 지원).  
`cinnamon`/`xapp` 의존성이 전혀 없는 순수 **Python 3 + GTK 3** 앱으로, 13가지 핵심 유틸리티를 한 창에서 관리합니다.

## 주요 기능 (13개 메뉴)

| # | 메뉴 | 핵심 기능 |
|---:|---|---|
| 1 | **한영키 최적화** | GNOME `org.gnome.desktop.input-sources` 오른쪽 `Alt`(한영)·`Ctrl`(한자) 매핑, `IBus Hangul` / `fcitx5` 원클릭 설치·`im-config` 자동 전환·지연 최적화, GNOME 키 길게 누르기 반복 속도 조절 |
| 2 | **단축키 관리** | Windows 호환 프리셋(`Win+Shift+S` GNOME 스크린샷 UI, `Win+E` 파일 탐색기, `Win+L` 잠금, `Win+R` 실행, `Ctrl+Shift+Esc` 작업관리자), GNOME 시스템 및 사용자 전역 단축키 편집 |
| 3 | **브라우저** | **Google Chrome** · **Naver Whale** 설치·업데이트·제거, APT 후보 버전 조회 및 바탕화면 아이콘 생성 |
| 4 | **Antigravity 앱** | **Antigravity 앱** 로컬 `.deb` · `.tar.*` · `.zip` · `.AppImage` · 폴더 독립 설치(`~/.local/opt/antigravity-app`), 앱 메뉴·바탕화면 아이콘 등록, AppArmor `--no-sandbox` 자동 대응 |
| 5 | **Antigravity IDE** | **Antigravity IDE** 로컬 `.deb` · `.tar.*` · `.zip` · `.AppImage` · 폴더 독립 설치(`~/.local/opt/antigravity-ide`), 앱 메뉴·바탕화면 아이콘 등록, AppArmor `--no-sandbox` 자동 대응 |
| 6 | **Google Drive** | `rclone` + `systemd --user` 기반 `~/GoogleDrive` 자동 마운트, **Nautilus(파일 탐색기)** 사이드바 북마크 연동 및 바탕화면 폴더 아이콘 생성 |
| 7 | **원격 데스크톱** | **GNOME 내장 RDP(3389 · Ubuntu 26.04 Wayland 실시간 공유 추천)** + **Chrome Remote Desktop** (26.04 공식 `.deb` 직접 설치 · 24.04 자동 호환 리패키징 · 방식 1 가상 세션 `:20` / 방식 2 `:0` Xorg 실시간 공유 자동 분기) + **GDM3 부팅 자동 로그인/자동 잠금** |
| 8 | **작업관리자** | `Ctrl+Shift+Esc` GNOME 단축키 연동, 대상 선택(`리소스(resources)` · `시스템 감시` · `Mission Center` · `btop` · `htop`) 및 바탕화면 아이콘 생성 |
| 9 | **메모리 최적화** | RAM·캐시·스왑·ZRAM 현황 및 TOP 8 프로세스, 원클릭 캐시 정리(`drop_caches`), 안전 스왑 회수, `sysctl` 영구 튜닝, ZRAM(`zstd`) 활성화 |
| 10 | **시스템 모니터** | 반투명 GTK3+Cairo 위젯으로 CPU·메모리 미니 그래프·온도·디스크(`/`)·**배터리 잔량 및 남은 시간(`upower` 폴백 포함)** 실시간 표시 (Wayland/X11 드래그 이동 및 바탕화면 아이콘 생성 지원) |
| 11 | **폰트 관리** | Pretendard · D2Coding(GitHub 최신) · 나눔 · 본고딕 · JetBrains Mono 설치, **GNOME `org.gnome.desktop.interface`** 폰트 프리셋 적용·복원, 로컬 폰트 설치 |
| 12 | **바탕화면 아이콘** | 각 기능·앱 원클릭 바탕화면 생성, 설치된 앱 목록 추가, Ubuntu DING(`metadata::trusted` + `0755`) 자동 설정 및 **실행 불가 아이콘 자동 점검·복구·실행 테스트** |
| 13 | **프로그램 삭제** | **APT(`.deb`)** · **Snap** · **Flatpak** · **로컬 앱** 통합 검색 및 핵심 시스템/GNOME/Snap 런타임 보호 삭제 |

---

## 설치 및 실행 방법

### 1) 1줄 APT 자동 설치 및 자동 업데이트 등록 (가장 추천)

GPG 서명된 공식 APT 저장소를 등록해 설치합니다. 이후 **Ubuntu 소프트웨어 업데이터**와 `sudo apt upgrade`로 자동 업데이트됩니다.

```bash
curl -fsSL https://yundo-main.github.io/gnome-addon/install.sh | sudo bash
```

### 2) `.deb` 패키지 빌드 및 설치

```bash
./scripts/build-deb.sh
sudo apt install -y ./dist/gnome-addon_0.1.3_all.deb
```

### 3) 스크립트로 직접 설치

```bash
# 개발용 심볼릭 링크 설치
sudo ./install.sh --dev

# 시스템 복사 설치
sudo ./install.sh

# 제거
sudo ./uninstall.sh
```

### 실행
- 앱 메뉴에서 **우분투 그놈 애드온** 실행
- 터미널: `gnome-addon` (또는 `python3 gnome_addon_app.py`)

## 테스트 실행

```bash
python3 -m unittest discover -s tests -v
```

## 라이선스

MIT License
