"""Is Intel AMT (vPro/ME) awake on this machine?

On some laptops the Management Engine answers network traffic itself, on any port, before Windows
or the app ever sees it — the phone then lands on an AMT page while the app is running fine. This
module only reports what it finds; it never changes anything. Turning AMT off is a BIOS setting the
owner makes, not something a program should touch.
"""
from __future__ import annotations

import os
import socket
import subprocess
import threading
import time

WIN = os.name == "nt"
NO_WINDOW = 0x08000000 if WIN else 0
REG_KEYS = (r"SOFTWARE\Intel\AMT", r"SOFTWARE\WOW6432Node\Intel\AMT")
# AMT's own HTTP/S endpoints. If one of them answers locally, something on this machine is running
# the management engine's web service.
AMT_PORTS = (16992, 16993)

_lock = threading.Lock()
_cache = {"at": 0.0, "value": None}
TTL = 600.0


def _port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.6) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except Exception:
        return False


def _registry() -> list[str]:
    """The key Intel's ME installer writes. Its presence means the engine is on the machine."""
    if not WIN:
        return []
    found: list[str] = []
    try:
        import winreg  # Windows only
        for path in REG_KEYS:
            for flag in (winreg.KEY_READ | winreg.KEY_WOW64_64KEY, winreg.KEY_READ | winreg.KEY_WOW64_32KEY):
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path, 0, flag):
                        found.append("registry: HKLM\\" + path)
                        break
                except Exception:
                    continue
    except Exception:
        # No winreg (not Windows) or the key is missing: nothing to report from here.
        pass
    return found


def _wmi() -> list[str]:
    """The ME namespace only exists when the management engine's driver stack is installed."""
    if not WIN:
        return []
    script = ("$ErrorActionPreference='Stop';"
              "if (Get-CimInstance -Namespace root/Intel_ME -ClassName CIM_ME_SystemInfo) { 'AMT' }")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                           capture_output=True, text=True, timeout=25, creationflags=NO_WINDOW)
        if r.returncode == 0 and "AMT" in (r.stdout or ""):
            return ["WMI: root\\Intel_ME"]
    except Exception:
        pass
    return []


def _service() -> list[str]:
    """The ME driver device, a weaker signal: installed is not the same as answering."""
    if not WIN:
        return []
    script = ("$ErrorActionPreference='SilentlyContinue';"
              "$d = Get-CimInstance Win32_PnPEntity | Where-Object { $_.Name -like '*Management Engine*' } "
              "| Select-Object -First 1; if ($d) { $d.Name }")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                           capture_output=True, text=True, timeout=25, creationflags=NO_WINDOW)
        name = (r.stdout or "").strip().splitlines()
        if name:
            return ["driver: " + name[0][:80]]
    except Exception:
        pass
    return []


def _detect() -> dict:
    signals = _registry() + _wmi()
    for port in AMT_PORTS:
        if _port_open(port):
            signals.append("port %d open" % port)
    soft = _service()
    # A driver alone does not mean the engine answers; the key, the WMI namespace or an open AMT
    # port do.
    present = bool(signals)
    return {"present": present, "signals": signals + (soft if present else []),
            "detail": " · ".join(signals) if signals else ""}


def detect(force: bool = False) -> dict:
    """Cached: this asks PowerShell, which is slow, and the answer does not change while the app runs."""
    now = time.time()
    with _lock:
        if not force and _cache["value"] is not None and now - _cache["at"] < TTL:
            return dict(_cache["value"])
    value = _detect()
    with _lock:
        _cache["at"] = now
        _cache["value"] = value
    return dict(value)
