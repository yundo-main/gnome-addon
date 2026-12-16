#!/usr/bin/env python3
"""Memory status, page cache cleanup, safe swap flush, sysctl tuning, and ZRAM management."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from .runner import build_privileged_cmd, run_sync

SYSCTL_FILE = Path("/etc/sysctl.d/99-gnome-addon-memory.conf")


@dataclass
class TopProcess:
    pid: int
    name: str
    rss_mb: float
    mem_pct: float


@dataclass
class MemoryStatus:
    mem_total_gb: float
    mem_used_gb: float
    mem_avail_gb: float
    mem_cached_gb: float
    mem_used_pct: float
    swap_total_gb: float
    swap_used_gb: float
    swap_used_pct: float
    swappiness: int
    vfs_cache_pressure: int
    zram_installed: bool
    zram_active: bool
    zram_summary: str
    custom_sysctl_exists: bool


def parse_detailed_meminfo(meminfo_text: str) -> dict[str, float]:
    kb: dict[str, int] = {}
    for line in meminfo_text.splitlines():
        if ":" not in line:
            continue
        k, rest = line.split(":", 1)
        toks = rest.strip().split()
        if toks and toks[0].isdigit():
            kb[k.strip()] = int(toks[0])

    gib = 1024.0 * 1024.0
    total = kb.get("MemTotal", 0)
    avail = kb.get("MemAvailable", kb.get("MemFree", 0))
    used = max(0, total - avail)
    cached = kb.get("Buffers", 0) + kb.get("Cached", 0) + kb.get("SReclaimable", 0)
    swap_total = kb.get("SwapTotal", 0)
    swap_free = kb.get("SwapFree", 0)
    swap_used = max(0, swap_total - swap_free)

    return {
        "mem_total_gb": round(total / gib, 2),
        "mem_used_gb": round(used / gib, 2),
        "mem_avail_gb": round(avail / gib, 2),
        "mem_cached_gb": round(cached / gib, 2),
        "mem_used_pct": round((used / total) * 100.0, 1) if total > 0 else 0.0,
        "swap_total_gb": round(swap_total / gib, 2),
        "swap_used_gb": round(swap_used / gib, 2),
        "swap_used_pct": round((swap_used / swap_total) * 100.0, 1) if swap_total > 0 else 0.0,
    }


def parse_top_memory_processes(ps_output: str, limit: int = 8) -> list[TopProcess]:
    items: list[TopProcess] = []
    for raw_line in ps_output.splitlines():
        parts = raw_line.strip().split()
        if len(parts) < 4:
            continue
        try:
            pid = int(parts[0])
            name = parts[1]
            rss_kb = int(parts[2])
            mem_pct = float(parts[3])
        except ValueError:
            continue
        items.append(TopProcess(pid=pid, name=name, rss_mb=round(rss_kb / 1024.0, 1), mem_pct=mem_pct))
        if len(items) >= limit:
            break
    return items


def _read_sysctl_int(path: Path, default: int) -> int:
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return default


def _detect_zram() -> tuple[bool, bool, str]:
    pkg = run_sync(["dpkg-query", "-W", "-f=${Status}", "zram-tools"])
    installed = pkg.ok and "ok installed" in pkg.stdout
    swaps = Path("/proc/swaps")
    if swaps.is_file():
        for line in swaps.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "/dev/zram" in line:
                parts = line.split()
                if len(parts) >= 4 and parts[2].isdigit():
                    size_mb = int(parts[2]) // 1024
                    used_mb = int(parts[3]) // 1024
                    return installed, True, f"활성 ({used_mb} / {size_mb} MB)"
    return installed, False, "미활성"


def get_status() -> MemoryStatus:
    try:
        m = parse_detailed_meminfo(Path("/proc/meminfo").read_text(encoding="utf-8"))
    except OSError:
        m = {
            "mem_total_gb": 0.0, "mem_used_gb": 0.0, "mem_avail_gb": 0.0,
            "mem_cached_gb": 0.0, "mem_used_pct": 0.0, "swap_total_gb": 0.0,
            "swap_used_gb": 0.0, "swap_used_pct": 0.0,
        }
    z_inst, z_act, z_sum = _detect_zram()
    return MemoryStatus(
        mem_total_gb=m["mem_total_gb"],
        mem_used_gb=m["mem_used_gb"],
        mem_avail_gb=m["mem_avail_gb"],
        mem_cached_gb=m["mem_cached_gb"],
        mem_used_pct=m["mem_used_pct"],
        swap_total_gb=m["swap_total_gb"],
        swap_used_gb=m["swap_used_gb"],
        swap_used_pct=m["swap_used_pct"],
        swappiness=_read_sysctl_int(Path("/proc/sys/vm/swappiness"), 60),
        vfs_cache_pressure=_read_sysctl_int(Path("/proc/sys/vm/vfs_cache_pressure"), 100),
        zram_installed=z_inst,
        zram_active=z_act,
        zram_summary=z_sum,
        custom_sysctl_exists=SYSCTL_FILE.is_file(),
    )


def get_top_processes(limit: int = 8) -> list[TopProcess]:
    if not shutil.which("ps"):
        return []
    res = run_sync(["ps", "-eo", "pid=,comm=,rss=,%mem=", "--sort=-rss"], timeout=5)
    return parse_top_memory_processes(res.stdout, limit=limit) if res.ok else []


def can_safely_flush_swap(st: MemoryStatus) -> tuple[bool, str]:
    if st.swap_used_gb <= 0.01:
        return True, "사용 중인 스왑이 거의 없습니다."
    margin = st.mem_avail_gb - st.swap_used_gb
    if margin < 0.5:
        return (
            False,
            f"가용 RAM({st.mem_avail_gb:.2f} GB)이 스왑 사용량({st.swap_used_gb:.2f} GB)보다 충분히 크지 않아 스왑 회수가 위험합니다.",
        )
    return True, f"안전 확인 완료 (가용 RAM 여유 {margin:.2f} GB)"


def build_drop_caches_cmd() -> list[str]:
    return build_privileged_cmd("drop-caches")


def build_flush_swap_cmd() -> list[str]:
    return build_privileged_cmd("flush-swap")


def build_apply_sysctl_cmd(swappiness: int = 10, vfs_cache_pressure: int = 50) -> list[str]:
    if not (0 <= int(swappiness) <= 100):
        raise ValueError("swappiness는 0~100 사이여야 합니다.")
    if not (10 <= int(vfs_cache_pressure) <= 200):
        raise ValueError("vfs_cache_pressure는 10~200 사이여야 합니다.")
    return build_privileged_cmd("apply-memory-sysctl", str(int(swappiness)), str(int(vfs_cache_pressure)))


def build_reset_sysctl_cmd() -> list[str]:
    return build_privileged_cmd("reset-memory-sysctl")


def build_enable_zram_cmd(percent: int = 50) -> list[str]:
    if not (10 <= int(percent) <= 75):
        raise ValueError("ZRAM 비율은 10~75% 사이여야 합니다.")
    return build_privileged_cmd("enable-zram", str(int(percent)))


def build_disable_zram_cmd() -> list[str]:
    return build_privileged_cmd("disable-zram")
