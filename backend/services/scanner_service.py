"""
Scanner Integration Module:
  1. Preferred: NAPS2 (NAPS2.Console.exe / NAPS2.exe) supporting WIA and TWAIN scanners
  2. Fallback: Native Windows WIA COM (WIA.DeviceManager & WIA.CommonDialog) via PowerShell/pywin32
Detects connected scanners (HP LaserJet, Canon MF244DW, Brother ADS, etc.) and
returns scanned PDF or PNG path directly into the OCR pipeline.
"""
from __future__ import annotations

import json
import logging
import subprocess
import time
from pathlib import Path
from typing import Any

from backend.config import SCAN_DIR, find_naps2

log = logging.getLogger("ldocr.scanner")


def _detect_via_naps2(naps2_cmd: str) -> list[dict[str, str]]:
    devices: list[dict[str, str]] = []
    if not naps2_cmd.lower().endswith("console.exe"):
        return devices
    for driver in ("wia", "twain"):
        try:
            proc = subprocess.run(
                [naps2_cmd, "--listdevices", "--driver", driver],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            for line in (proc.stdout or "").splitlines():
                name = line.strip()
                if name and not name.lower().startswith(("no devices", "error")):
                    devices.append({"name": name, "driver": driver, "backend": "naps2"})
        except Exception as exc:
            log.debug("NAPS2 listdevices (%s) failed: %s", driver, exc)
    return devices


def _detect_via_wia_powershell() -> list[dict[str, str]]:
    """Query Windows Image Acquisition (WIA) devices using PowerShell COM."""
    ps_script = r"""
    try {
      $dm = New-Object -ComObject WIA.DeviceManager
      $out = @()
      foreach ($dev in $dm.DeviceInfos) {
        if ($dev.Type -eq 1) {
          $name = $dev.Properties.Item("Name").Value
          $out += [PSCustomObject]@{ name = [string]$name; driver = "wia"; backend = "windows-wia"; id = [string]$dev.DeviceID }
        }
      }
      $out | ConvertTo-Json -Compress
    } catch { "[]" }
    """
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        raw = (proc.stdout or "").strip()
        if not raw:
            return []
        data = json.loads(raw)
        if isinstance(data, dict):
            return [data]
        return data if isinstance(data, list) else []
    except Exception as exc:
        log.debug("WIA PowerShell detection failed: %s", exc)
        return []


def list_scanners() -> dict[str, Any]:
    naps2 = find_naps2()
    devices: list[dict[str, str]] = []
    if naps2:
        devices.extend(_detect_via_naps2(naps2))
    if not devices:
        devices.extend(_detect_via_wia_powershell())

    # Deduplicate by name
    seen: set[str] = set()
    unique: list[dict[str, str]] = []
    for d in devices:
        key = d.get("name", "")
        if key and key not in seen:
            seen.add(key)
            unique.append(d)

    return {
        "naps2_installed": bool(naps2),
        "naps2_path": naps2 or "",
        "scanners": unique,
    }


def scan_document(
    *,
    scanner_name: str = "",
    driver: str = "wia",
    dpi: int = 300,
    use_ui: bool = True,
) -> Path:
    """Trigger scanner acquisition and return the resulting PDF or PNG file path."""
    ts = time.strftime("%Y%m%d_%H%M%S")
    naps2 = find_naps2()

    if naps2 and naps2.lower().endswith("console.exe"):
        out_pdf = SCAN_DIR / f"scan_{ts}.pdf"
        cmd = [naps2, "-o", str(out_pdf), "--dpi", str(dpi), "--driver", driver]
        if scanner_name:
            cmd.extend(["--device", scanner_name])
        log.info("Running NAPS2 scan: %s", cmd)
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
        if out_pdf.exists() and out_pdf.stat().st_size > 0:
            return out_pdf
        raise RuntimeError(
            f"NAPS2 scan did not produce an output file. {proc.stderr or proc.stdout}".strip()
        )

    # Native Windows WIA interactive scan dialog fallback
    out_png = SCAN_DIR / f"scan_{ts}.png"
    ps_scan = rf"""
    $dlg = New-Object -ComObject WIA.CommonDialog
    $img = $dlg.ShowAcquireImage(1, 1, 65536, "{{B96B3CAF-0728-11D3-9D7B-0000F81EF32E}}", $false, $true, $false)
    if ($img -eq $null) {{ throw "Scan cancelled or no scanner selected." }}
    $img.SaveFile("{str(out_png)}")
    """
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_scan],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    if out_png.exists() and out_png.stat().st_size > 0:
        return out_png
    msg = (proc.stderr or proc.stdout or "No WIA scanner connected or scan cancelled.").strip()
    raise RuntimeError(msg)
