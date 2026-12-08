"""
ONLYOFFICE DesktopEditors Integration Service:
  - Auto-detects ONLYOFFICE DesktopEditors.exe (word processor focus, no heavy DocSpace/Excel)
  - Opens any generated High Court .docx directly in ONLYOFFICE DesktopEditors
  - Installs/checks our custom 'Legal Drafter CHC' ONLYOFFICE Word Plugin so lawyers
    can insert Cause Titles from scanned IDs, trigger Phone QR / Scanner OCR, and draft
    Bail/Writ applications directly inside ONLYOFFICE!
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from backend.config import PLUGIN_SRC_DIR, find_onlyoffice

log = logging.getLogger("ldocr.onlyoffice")

PLUGIN_GUID_DIR = "{D4A7E291-8C1F-4B5A-9E3D-7F12B8A6C001}"


def get_onlyoffice_plugin_target() -> Path:
    local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local_app) / "ONLYOFFICE" / "DesktopEditors" / "data" / "sdkjs-plugins" / PLUGIN_GUID_DIR


def status() -> dict[str, Any]:
    exe = find_onlyoffice()
    target = get_onlyoffice_plugin_target()
    return {
        "installed": bool(exe),
        "executable": exe or "",
        "plugin_source_exists": PLUGIN_SRC_DIR.exists(),
        "plugin_installed": (target / "config.json").exists(),
        "plugin_target_dir": str(target),
    }


def open_docx_in_onlyoffice(docx_path: str | Path) -> dict[str, Any]:
    path = Path(docx_path)
    if not path.exists():
        raise FileNotFoundError(f"DOCX file not found: {path}")
    exe = find_onlyoffice()
    if not exe:
        # Fall back to Windows default .docx association if ONLYOFFICE executable wasn't found
        os.startfile(str(path))  # type: ignore[attr-defined]
        return {"opened": True, "via": "os-default", "path": str(path)}

    subprocess.Popen([exe, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"opened": True, "via": exe, "path": str(path)}


def install_lawyer_plugin() -> dict[str, Any]:
    if not PLUGIN_SRC_DIR.exists():
        raise FileNotFoundError(f"Plugin source directory missing: {PLUGIN_SRC_DIR}")
    target = get_onlyoffice_plugin_target()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(PLUGIN_SRC_DIR, target)
    log.info("Installed ONLYOFFICE Legal Drafter plugin to %s", target)
    return {"installed": True, "target": str(target)}
