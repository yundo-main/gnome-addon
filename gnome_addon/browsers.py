#!/usr/bin/env python3
"""Google Chrome & Naver Whale status detection and package control."""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from typing import Optional

from .runner import build_privileged_cmd, launch_detached, run_sync


@dataclass
class BrowserStatus:
    key: str
    display_name: str
    package_name: str
    binary_name: str
    installed: bool
    installed_version: Optional[str]
    candidate_version: Optional[str]

    @property
    def update_available(self) -> bool:
        return bool(
            self.installed
            and self.installed_version
            and self.candidate_version
            and self.installed_version != self.candidate_version
        )


BROWSERS = (
    ("chrome", "Google Chrome", "google-chrome-stable", "google-chrome-stable"),
    ("whale", "Naver Whale (웨일)", "naver-whale-stable", "naver-whale-stable"),
)


def parse_apt_policy(output: str) -> tuple[Optional[str], Optional[str]]:
    installed: Optional[str] = None
    candidate: Optional[str] = None
    for raw_line in output.splitlines():
        line = raw_line.strip()
        m_inst = re.match(r"^(?:Installed|설치)\s*:\s*(.+)$", line)
        if m_inst:
            val = m_inst.group(1).strip()
            installed = None if val in ("(none)", "(없음)", "") else val
            continue
        m_cand = re.match(r"^(?:Candidate|후보)\s*:\s*(.+)$", line)
        if m_cand:
            val = m_cand.group(1).strip()
            candidate = None if val in ("(none)", "(없음)", "") else val
    return installed, candidate


def get_browser_status(key: str) -> BrowserStatus:
    for b_key, display_name, pkg_name, bin_name in BROWSERS:
        if b_key != key:
            continue
        dpkg_res = run_sync(["dpkg-query", "-W", "-f=${Status}\t${Version}\n", pkg_name])
        installed = False
        inst_ver: Optional[str] = None
        if dpkg_res.ok and "\t" in dpkg_res.stdout:
            st, ver = dpkg_res.stdout.strip().split("\t", 1)
            if "ok installed" in st:
                installed = True
                inst_ver = ver.strip() or None
        pol_res = run_sync(["apt-cache", "policy", pkg_name])
        pol_inst, cand_ver = parse_apt_policy(pol_res.stdout) if pol_res.ok else (None, None)
        if not inst_ver and pol_inst:
            inst_ver = pol_inst
        return BrowserStatus(
            key=b_key,
            display_name=display_name,
            package_name=pkg_name,
            binary_name=bin_name,
            installed=installed,
            installed_version=inst_ver,
            candidate_version=cand_ver,
        )
    raise ValueError(f"Unknown browser key: {key}")


def get_all_browser_statuses() -> list[BrowserStatus]:
    return [get_browser_status(b[0]) for b in BROWSERS]


def build_install_cmd(key: str) -> list[str]:
    if key == "chrome":
        return build_privileged_cmd("install-chrome")
    if key == "whale":
        return build_privileged_cmd("install-whale")
    raise ValueError(f"Unsupported browser key: {key}")


def build_update_cmd(key: str) -> list[str]:
    if key == "chrome":
        return build_privileged_cmd("update-chrome")
    if key == "whale":
        return build_privileged_cmd("update-whale")
    raise ValueError(f"Unsupported browser key: {key}")


def build_remove_cmd(key: str) -> list[str]:
    if key == "chrome":
        return build_privileged_cmd("remove-chrome")
    if key == "whale":
        return build_privileged_cmd("remove-whale")
    raise ValueError(f"Unsupported browser key: {key}")


def launch_browser(key: str) -> bool:
    for b_key, _name, _pkg, bin_name in BROWSERS:
        if b_key == key and shutil.which(bin_name):
            return launch_detached([bin_name])
    return False
