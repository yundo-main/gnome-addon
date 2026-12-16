#!/usr/bin/env python3
"""CPU/Memory/Temp/Disk/Battery desktop monitor widget backend (Wayland & X11 safe)."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import signal
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

from .runner import PROJECT_ROOT, format_desktop_exec_cmd, launch_detached, run_sync

CONFIG_DIR = Path.home() / ".config" / "gnome-addon"
MONITOR_CONFIG_FILE = CONFIG_DIR / "monitor.json"
MONITOR_PID_FILE = CONFIG_DIR / "monitor.pid"
MONITOR_SCRIPT = PROJECT_ROOT / "scripts" / "system-monitor-widget.py"
AUTOSTART_DIR = Path.home() / ".config" / "autostart"
AUTOSTART_FILE_NAME = "gnome-addon-monitor.desktop"

POSITION_CHOICES: tuple[tuple[str, str], ...] = (
    ("top-right", "우측 상단 (X11 추천)"),
    ("bottom-right", "우측 하단"),
    ("top-left", "좌측 상단"),
    ("bottom-left", "좌측 하단"),
    ("custom", "직접 드래그한 위치 유지"),
)

LAYER_CHOICES: tuple[tuple[str, str], ...] = (
    ("above", "항상 위에 표시 (Wayland 권장)"),
    ("normal", "일반 창처럼 표시"),
    ("desktop", "바탕화면 위 고정 (X11 전용)"),
)


@dataclass
class MonitorConfig:
    position: str = "top-right"
    layer: str = "above"
    custom_x: int = 40
    custom_y: int = 40
    interval_sec: float = 1.0
    opacity_pct: int = 82
    show_cpu: bool = True
    show_memory: bool = True
    show_temp: bool = True
    show_disk: bool = False
    show_battery: bool = True
    locked: bool = False


@dataclass
class BatteryInfo:
    percent: float
    status: str
    ac_online: Optional[bool] = None
    remaining_min: Optional[int] = None


@dataclass
class SystemMetrics:
    cpu_pct: float
    mem_pct: float
    mem_used_gb: float
    mem_total_gb: float
    temp_c: Optional[float]
    disk_pct: float
    disk_used_gb: float
    disk_total_gb: float
    battery: Optional[BatteryInfo] = None


@dataclass
class MonitorStatus:
    running: bool
    pid: Optional[int]
    autostart_enabled: bool
    config: MonitorConfig


def load_config(config_file: Path = MONITOR_CONFIG_FILE) -> MonitorConfig:
    cfg = MonitorConfig()
    if not config_file.exists():
        return cfg
    try:
        data = json.loads(config_file.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return cfg
    except (OSError, json.JSONDecodeError):
        return cfg

    pos = str(data.get("position", cfg.position))
    if pos in dict(POSITION_CHOICES):
        cfg.position = pos
    layer = str(data.get("layer", cfg.layer))
    if layer in dict(LAYER_CHOICES):
        cfg.layer = layer

    for int_field, low, high in (
        ("custom_x", 0, 10000),
        ("custom_y", 0, 10000),
        ("opacity_pct", 20, 95),
    ):
        try:
            setattr(cfg, int_field, max(low, min(high, int(data.get(int_field, getattr(cfg, int_field))))))
        except (TypeError, ValueError):
            pass

    try:
        cfg.interval_sec = max(0.5, min(5.0, round(float(data.get("interval_sec", cfg.interval_sec)), 1)))
    except (TypeError, ValueError):
        pass

    for bool_field in ("show_cpu", "show_memory", "show_temp", "show_disk", "show_battery", "locked"):
        if bool_field in data:
            setattr(cfg, bool_field, bool(data[bool_field]))
    return cfg


def save_config(cfg: MonitorConfig, config_file: Path = MONITOR_CONFIG_FILE) -> None:
    config_file.parent.mkdir(parents=True, exist_ok=True)
    config_file.write_text(json.dumps(asdict(cfg), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_proc_stat_cpu(stat_text: str) -> tuple[int, int]:
    for line in stat_text.splitlines():
        if line.startswith("cpu "):
            parts = [int(tok) for tok in line.split()[1:]]
            if len(parts) < 4:
                return 0, 0
            return parts[3] + (parts[4] if len(parts) > 4 else 0), sum(parts)
    return 0, 0


def compute_cpu_percent(prev: tuple[int, int], curr: tuple[int, int]) -> float:
    idle_delta = curr[0] - prev[0]
    total_delta = curr[1] - prev[1]
    if total_delta <= 0:
        return 0.0
    return round(min(100.0, max(0.0, (max(0, total_delta - idle_delta) / total_delta) * 100.0)), 1)


def parse_proc_meminfo(meminfo_text: str) -> tuple[float, float, float]:
    values_kb: dict[str, int] = {}
    for line in meminfo_text.splitlines():
        if ":" not in line:
            continue
        key, rest = line.split(":", 1)
        tokens = rest.strip().split()
        if tokens and tokens[0].isdigit():
            values_kb[key.strip()] = int(tokens[0])
    total_kb = values_kb.get("MemTotal", 0)
    avail_kb = values_kb.get("MemAvailable", values_kb.get("MemFree", 0))
    if total_kb <= 0:
        return 0.0, 0.0, 0.0
    used_kb = max(0, total_kb - avail_kb)
    gib = 1024.0 * 1024.0
    return round((used_kb / total_kb) * 100.0, 1), round(used_kb / gib, 2), round(total_kb / gib, 2)


def read_cpu_temperature(thermal_root: Path = Path("/sys/class/thermal")) -> Optional[float]:
    if not thermal_root.is_dir():
        return None
    preferred_types = ("x86_pkg_temp", "k10temp", "coretemp", "cpu-thermal", "acpitz")
    found: dict[str, float] = {}
    for zone in sorted(thermal_root.glob("thermal_zone*")):
        t_file = zone / "temp"
        type_file = zone / "type"
        if not t_file.is_file():
            continue
        try:
            raw = int(t_file.read_text(encoding="utf-8").strip())
            temp_c = raw / 1000.0 if raw > 200 else float(raw)
            if not (0.0 < temp_c < 130.0):
                continue
            ztype = type_file.read_text(encoding="utf-8").strip().lower() if type_file.is_file() else zone.name
            found.setdefault(ztype, round(temp_c, 1))
        except (OSError, ValueError):
            continue
    for pref in preferred_types:
        if pref in found:
            return found[pref]
    return next(iter(found.values()), None)


def _read_sysfs_text(path: Path) -> Optional[str]:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def _read_sysfs_int(path: Path) -> Optional[int]:
    raw = _read_sysfs_text(path)
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


_UPOWER_CACHE: dict[str, object] = {
    "device": None,
    "checked_device": False,
    "last_ts": 0.0,
    "last_status": "",
    "last_min": None,
}


def parse_upower_remaining_minutes(upower_text: str, status: str) -> Optional[int]:
    if status == "Discharging":
        key = r"time to empty"
    elif status == "Charging":
        key = r"time to full"
    else:
        return None
    m = re.search(rf"{key}\s*:\s*([\d.]+)\s*(hours?|minutes?|seconds?)", upower_text, re.IGNORECASE)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2).lower()
    mins = int(round(val * 60.0)) if unit.startswith("hour") else (int(round(val)) if unit.startswith("min") else (1 if val >= 30.0 else 0))
    return mins if 1 <= mins <= 48 * 60 else None


def _read_upower_remaining_minutes(status: str) -> Optional[int]:
    if status not in ("Charging", "Discharging") or not shutil.which("upower"):
        return None
    now = time.monotonic()
    if _UPOWER_CACHE["last_status"] == status and (now - float(_UPOWER_CACHE["last_ts"])) < 10.0:
        cached = _UPOWER_CACHE["last_min"]
        return cached if isinstance(cached, int) else None
    if not _UPOWER_CACHE["checked_device"]:
        _UPOWER_CACHE["checked_device"] = True
        res = run_sync(["upower", "-e"], timeout=3)
        if res.ok:
            for line in res.stdout.splitlines():
                dev = line.strip()
                low = dev.lower()
                if "battery_" in low and "hid" not in low and "headset" not in low and "mouse" not in low:
                    _UPOWER_CACHE["device"] = dev
                    break
    dev = _UPOWER_CACHE["device"]
    if not isinstance(dev, str) or not dev:
        return None
    info_res = run_sync(["upower", "-i", dev], timeout=3)
    est = parse_upower_remaining_minutes(info_res.stdout, status) if info_res.ok else None
    _UPOWER_CACHE["last_ts"] = now
    _UPOWER_CACHE["last_status"] = status
    _UPOWER_CACHE["last_min"] = est
    return est


def read_battery_info(
    power_supply_root: Path = Path("/sys/class/power_supply"),
    allow_upower_fallback: Optional[bool] = None,
) -> Optional[BatteryInfo]:
    if not power_supply_root.is_dir():
        return None
    ac_online: Optional[bool] = None
    total_now = total_full = total_rate = 0
    capacities: list[float] = []
    statuses: list[str] = []

    for entry in sorted(power_supply_root.iterdir()):
        if not entry.is_dir():
            continue
        ps_type = (_read_sysfs_text(entry / "type") or "").lower()
        if ps_type == "mains":
            online = _read_sysfs_int(entry / "online")
            if online is not None:
                ac_online = bool(online) if ac_online is None else (ac_online or bool(online))
            continue
        if ps_type != "battery":
            continue
        if (_read_sysfs_text(entry / "scope") or "").lower() == "device":
            continue
        if _read_sysfs_int(entry / "present") == 0:
            continue

        cap = _read_sysfs_int(entry / "capacity")
        status = _read_sysfs_text(entry / "status") or "Unknown"
        e_now, e_full, p_now = _read_sysfs_int(entry / "energy_now"), _read_sysfs_int(entry / "energy_full"), _read_sysfs_int(entry / "power_now")
        if e_now is not None and e_full is not None and e_full > 0:
            total_now += max(0, e_now)
            total_full += e_full
            if p_now is not None and p_now > 0:
                total_rate += p_now
            if cap is None:
                cap = int(round((e_now / e_full) * 100.0))
        else:
            c_now, c_full, i_now = _read_sysfs_int(entry / "charge_now"), _read_sysfs_int(entry / "charge_full"), _read_sysfs_int(entry / "current_now")
            if c_now is not None and c_full is not None and c_full > 0:
                total_now += max(0, c_now)
                total_full += c_full
                if i_now is not None and i_now > 0:
                    total_rate += i_now
                if cap is None:
                    cap = int(round((c_now / c_full) * 100.0))

        if cap is not None:
            capacities.append(max(0.0, min(100.0, float(cap))))
            statuses.append(status)

    if not capacities:
        return None
    pct = round(max(0.0, min(100.0, (total_now / total_full) * 100.0)), 1) if total_full > 0 else round(sum(capacities) / len(capacities), 1)
    if any(s == "Charging" for s in statuses):
        agg_status = "Charging"
    elif any(s == "Discharging" for s in statuses):
        agg_status = "Discharging"
    elif all(s == "Full" for s in statuses):
        agg_status = "Full"
    elif any(s == "Not charging" for s in statuses):
        agg_status = "Not charging"
    else:
        agg_status = statuses[0]

    remaining_min: Optional[int] = None
    if total_full > 0 and total_rate >= 500_000:
        if agg_status == "Discharging":
            est = int(round((total_now / total_rate) * 60.0))
            if 1 <= est <= 48 * 60:
                remaining_min = est
        elif agg_status == "Charging" and total_full > total_now:
            est = int(round(((total_full - total_now) / total_rate) * 60.0))
            if 1 <= est <= 48 * 60:
                remaining_min = est

    use_upower = (power_supply_root == Path("/sys/class/power_supply")) if allow_upower_fallback is None else allow_upower_fallback
    if remaining_min is None and use_upower and agg_status in ("Charging", "Discharging"):
        remaining_min = _read_upower_remaining_minutes(agg_status)

    return BatteryInfo(percent=pct, status=agg_status, ac_online=ac_online, remaining_min=remaining_min)


class MetricsSampler:
    def __init__(self) -> None:
        self._prev_cpu: Optional[tuple[int, int]] = None

    def sample(self) -> SystemMetrics:
        try:
            curr_cpu = parse_proc_stat_cpu(Path("/proc/stat").read_text(encoding="utf-8"))
        except OSError:
            curr_cpu = (0, 0)
        cpu_pct = 0.0 if self._prev_cpu is None else compute_cpu_percent(self._prev_cpu, curr_cpu)
        self._prev_cpu = curr_cpu
        try:
            mem_pct, mem_used, mem_total = parse_proc_meminfo(Path("/proc/meminfo").read_text(encoding="utf-8"))
        except OSError:
            mem_pct, mem_used, mem_total = 0.0, 0.0, 0.0
        try:
            du = shutil.disk_usage("/")
            gib = 1024.0 ** 3
            disk_total = round(du.total / gib, 1)
            disk_used = round(du.used / gib, 1)
            disk_pct = round((du.used / du.total) * 100.0, 1) if du.total > 0 else 0.0
        except OSError:
            disk_pct, disk_used, disk_total = 0.0, 0.0, 0.0
        return SystemMetrics(
            cpu_pct=cpu_pct,
            mem_pct=mem_pct,
            mem_used_gb=mem_used,
            mem_total_gb=mem_total,
            temp_c=read_cpu_temperature(),
            disk_pct=disk_pct,
            disk_used_gb=disk_used,
            disk_total_gb=disk_total,
            battery=read_battery_info(),
        )


def _is_pid_running_monitor(pid: int) -> bool:
    if pid <= 0:
        return False
    cmdline_path = Path(f"/proc/{pid}/cmdline")
    if not cmdline_path.is_file():
        return False
    try:
        return "system-monitor-widget.py" in cmdline_path.read_bytes().decode("utf-8", errors="ignore")
    except OSError:
        return False


def get_running_pid(pid_file: Path = MONITOR_PID_FILE) -> Optional[int]:
    if not pid_file.is_file():
        return None
    try:
        pid = int(pid_file.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    return pid if _is_pid_running_monitor(pid) else None


def render_autostart_desktop(script_path: Path = MONITOR_SCRIPT) -> str:
    py = shutil.which("python3") or sys.executable or "/usr/bin/python3"
    exec_cmd = format_desktop_exec_cmd([py, str(script_path.resolve())])
    return (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        "Name=시스템 모니터 위젯 (GNOME Addon)\n"
        "Comment=CPU·메모리·배터리 실시간 상태 위젯\n"
        f"Exec={exec_cmd}\n"
        "Icon=utilities-system-monitor\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )


def set_autostart(
    enabled: bool,
    autostart_dir: Path = AUTOSTART_DIR,
    script_path: Path = MONITOR_SCRIPT,
) -> tuple[bool, str]:
    target = autostart_dir / AUTOSTART_FILE_NAME
    try:
        if enabled:
            autostart_dir.mkdir(parents=True, exist_ok=True)
            target.write_text(render_autostart_desktop(script_path=script_path), encoding="utf-8")
            target.chmod(0o644)
            return True, f"로그인 시 시스템 모니터 위젯 자동 실행 활성화: {target}"
        if target.exists():
            target.unlink()
        return True, "로그인 시 자동 실행을 해제했습니다."
    except OSError as exc:
        return False, f"자동 실행 설정 실패: {exc}"


def get_status(
    config_file: Path = MONITOR_CONFIG_FILE,
    pid_file: Path = MONITOR_PID_FILE,
    autostart_dir: Path = AUTOSTART_DIR,
) -> MonitorStatus:
    pid = get_running_pid(pid_file=pid_file)
    return MonitorStatus(
        running=pid is not None,
        pid=pid,
        autostart_enabled=(autostart_dir / AUTOSTART_FILE_NAME).exists(),
        config=load_config(config_file=config_file),
    )


def stop_monitor(pid_file: Path = MONITOR_PID_FILE) -> tuple[bool, str]:
    pid = get_running_pid(pid_file=pid_file)
    if pid is None:
        pid_file.unlink(missing_ok=True)
        return True, "실행 중인 모니터 위젯이 없습니다."
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError as exc:
        return False, f"위젯 종료 실패 (PID {pid}): {exc}"
    pid_file.unlink(missing_ok=True)
    return True, f"시스템 모니터 위젯(PID {pid})을 종료했습니다."


def start_monitor(
    script_path: Path = MONITOR_SCRIPT,
    pid_file: Path = MONITOR_PID_FILE,
) -> tuple[bool, str]:
    if not script_path.is_file():
        return False, f"실행 스크립트를 찾을 수 없습니다: {script_path}"
    if get_running_pid(pid_file=pid_file) is not None:
        stop_monitor(pid_file=pid_file)
    py = shutil.which("python3") or sys.executable or "/usr/bin/python3"
    ok = launch_detached([py, str(script_path.resolve())])
    return (True, "시스템 모니터 위젯을 실행했습니다.") if ok else (False, "시스템 모니터 위젯 실행 실패")
