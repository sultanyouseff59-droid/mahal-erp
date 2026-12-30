"""The phone's public door: a Cloudflare quick tunnel that comes up with the app.

A quick tunnel needs no account, no token and no certificate on this machine. cloudflared opens an
https address at Cloudflare's edge and forwards it to the web server's port, which is the only
address the phone ever opens. The address is different on every start, so it is written next to the
app's state and handed to the settings card, which adds the pairing token to it.

Nothing here opens a window, touches the database, or talks to anything but Cloudflare and the
local web port. The tunnel dies with the backend: it is a child of this process.
"""
from __future__ import annotations

import atexit
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time

WIN = os.name == "nt"
NO_WINDOW = 0x08000000 if WIN else 0
DOWNLOAD = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
WEB_PORT = int(os.environ.get("MAM_WEB_PORT", "3041"))

_lock = threading.Lock()
_proc: subprocess.Popen | None = None
_url = ""
_error = ""
_started = False
# What the card shows: is the tunnel coming up, up, or did it give up — and why.
# gave_up: the tunnel asked for its time and did not come up. Nothing retries it on its own after
# that — only the card's «جرّب تاني» — so a failure is a state he can see, not a spinner.
_state = {"state": "idle", "since": 0.0, "error": "", "gave_up": False,
          "attempt": 1, "attempts": 2, "last_error": ""}
_lines: list[str] = []
READY_WITHIN = float(os.environ.get("MAM_TUNNEL_READY_SECONDS") or "25")
# A quick tunnel talks QUIC over UDP by default, and a shop network (or a box that hijacks DNS)
# can swallow that without saying so: cloudflared then reports "The read operation timed out".
# The second try pins the transport to http2 over TCP 443 and to IPv4-only edge addresses, which
# gets through most of those networks.
ATTEMPTS = (
    ("http2", ("--protocol", "http2", "--no-autoupdate")),
    ("http2-ipv4", ("--protocol", "http2", "--edge-ip-version", "4", "--no-autoupdate")),
)


# ------------------------------------------------------------------ where things live

def state_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "mam-erp-desktop")


def bundled_path() -> str:
    """The copy that ships inside the app: resources/cloudflared/cloudflared.exe.

    It is in the package so the button works on the first press, with no download and no network
    of its own. The only thing that needs the internet is the tunnel itself.
    """
    name = "cloudflared.exe" if WIN else "cloudflared"
    here = os.path.dirname(os.path.abspath(__file__))
    res = os.path.dirname(os.path.dirname(os.path.dirname(here)))
    for cand in (os.path.join(res, "cloudflared", name),
                 os.path.join(res, "backend", "cloudflared", name),
                 os.path.join(os.path.dirname(here), name)):
        if os.path.isfile(cand):
            return cand
    return ""


def exe_path() -> str:
    name = "cloudflared.exe" if WIN else "cloudflared"
    bundled = bundled_path()
    if bundled:
        return bundled
    beside = os.path.join(state_dir(), name)
    if os.path.isfile(beside):
        return beside
    found = shutil.which("cloudflared")
    return found or beside


def url_file() -> str:
    return os.path.join(state_dir(), "tunnel-url.txt")


def log_file() -> str:
    return os.path.join(state_dir(), "tunnel.log")


def _keep_line(line: str) -> None:
    """cloudflared's own words, kept so a failure can be read instead of guessed."""
    line = line.rstrip()
    if not line:
        return
    _lines.append(line)
    del _lines[:-40]
    try:
        os.makedirs(state_dir(), exist_ok=True)
        with open(log_file(), "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + line + "\n")
        with open(log_file(), encoding="utf-8", errors="ignore") as f:
            rows = f.read().splitlines()
        if len(rows) > 400:
            with open(log_file(), "w", encoding="utf-8") as f:
                f.write("\n".join(rows[-200:]) + "\n")
    except Exception:
        pass


def on_file() -> str:
    return os.path.join(state_dir(), "tunnel-on.txt")


def enabled() -> bool:
    """Was the phone door switched on? Kept on disk so it comes back with the next start."""
    try:
        with open(on_file(), encoding="utf-8") as f:
            return f.read().strip() == "1"
    except Exception:
        return False


def _set_enabled(value: bool) -> None:
    try:
        os.makedirs(state_dir(), exist_ok=True)
        with open(on_file(), "w", encoding="utf-8") as f:
            f.write("1" if value else "0")
    except Exception:
        pass


def _read_url() -> str:
    try:
        with open(url_file(), encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""


# The last address the tunnel gave us. It stays on screen after a restart, so the link he already
# opened on the phone is not lost until a new one replaces it.
_last = {"url": ""}


def _write_url(u: str) -> None:
    if u:
        _last["url"] = u
    try:
        os.makedirs(state_dir(), exist_ok=True)
        with open(url_file(), "w", encoding="utf-8") as f:
            f.write(u or "")
    except Exception:
        pass


# ------------------------------------------------------------------ the port the tunnel points at

def _shell_state() -> dict:
    import json
    try:
        with open(os.path.join(state_dir(), "shell-state.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _serves_scan(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1.5) as s:
            s.sendall(b"GET /scan HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
            head = s.recv(200)
            return b"200" in head.split(b"\r\n", 1)[0]
    except Exception:
        return False


def web_port() -> int:
    """The port the tunnel forwards to: the app's own web server.

    Not the reduced scanner door — the public link has to open the real app, login screen and all,
    and that lives on the web server's port. The door stays for the shop network only.
    """
    try:
        from app.services import phone_door
        real = phone_door.web_port()
        if real:
            return real
    except Exception:
        pass
    for cand in (int(os.environ.get("MAM_WEB_PORT") or 0), int(_shell_state().get("web_port") or 0),
                 WEB_PORT):
        if 0 < cand < 65536 and _serves_scan(cand):
            return cand
    return 0


# ------------------------------------------------------------------ the executable

def _runs(path: str) -> bool:
    try:
        r = subprocess.run([path, "--version"], capture_output=True, timeout=25, creationflags=NO_WINDOW)
        return r.returncode == 0
    except Exception:
        return False


def _download(dest: str) -> bool:
    """Once, from Cloudflare's own release page. A half-downloaded file never counts as the tool."""
    import urllib.request
    part = dest + ".part"
    try:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with urllib.request.urlopen(DOWNLOAD, timeout=120) as r, open(part, "wb") as f:
            shutil.copyfileobj(r, f, 1024 * 512)
        with open(part, "rb") as f:
            if f.read(2) != b"MZ":
                raise RuntimeError("not an executable")
        if os.path.getsize(part) < 5 * 1024 * 1024:
            raise RuntimeError("too small")
        os.replace(part, dest)
        return True
    except Exception as e:
        global _error
        _error = "تعذّر تجهيز cloudflared: " + str(e)[:120]
        try:
            os.remove(part)
        except Exception:
            pass
        return False


def ensure_exe() -> str:
    path = exe_path()
    if os.path.isfile(path) and _runs(path):
        return path
    if not WIN:
        return path if os.path.isfile(path) else ""
    if _download(path) and _runs(path):
        return path
    return ""


# ------------------------------------------------------------------ the tunnel

def _read_output(proc: subprocess.Popen) -> None:
    """cloudflared prints its address on stderr, inside a box of characters. Read it, keep it."""
    global _url
    try:
        for raw in proc.stderr or []:
            line = raw.decode("utf-8", "ignore") if isinstance(raw, bytes) else str(raw)
            _keep_line(line)
            m = URL_RE.search(line)
            if m and m.group(0) != _url:
                _url = m.group(0)
                _state["state"] = "ready"
                _state["error"] = ""
                _write_url(_url)
    except Exception:
        pass


def _spawn(port: int, attempt: int = 0) -> bool:
    global _proc, _error, _url
    attempt = max(0, min(attempt, len(ATTEMPTS) - 1))
    label, extra = ATTEMPTS[attempt]
    _state["attempt"] = attempt + 1
    _state["attempts"] = len(ATTEMPTS)
    exe = ensure_exe()
    if not exe:
        if not _error:
            _error = "cloudflared مش موجود ومش قادر أنزّله"
        return False
    env = dict(os.environ)
    # Forced on both tries: a quick tunnel over QUIC/UDP dies silently on the networks that matter
    # here, and the failure looks exactly like "The read operation timed out".
    env["TUNNEL_TRANSPORT_PROTOCOL"] = "http2"
    try:
        _proc = subprocess.Popen([exe, "tunnel", "--url", "http://127.0.0.1:%d" % port, *extra],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.PIPE, creationflags=NO_WINDOW,
                                 start_new_session=not WIN, env=env)
    except Exception as e:
        _error = "مش قادر أشغّل cloudflared: " + str(e)[:120]
        return False
    _error = ""
    _state["state"] = "starting"
    _state["since"] = time.time()
    _state["error"] = ""
    _state["gave_up"] = False
    threading.Thread(target=_read_output, args=(_proc,), daemon=True).start()
    return True


def stop() -> None:
    global _proc
    with _lock:
        p, _proc = _proc, None
    if p is not None and p.poll() is None:
        try:
            p.terminate()
            try:
                p.wait(timeout=6)
            except Exception:
                p.kill()
        except Exception:
            pass


def _supervise() -> None:
    """Keep one tunnel alive on the port the app is really using, for as long as the app runs."""
    global _url, _error
    port_now = 0
    while True:
        if not enabled():
            # Switched off, or never switched on: hold the door shut and keep the thread alive.
            if _proc is not None:
                stop()
                _url = ""
                _write_url("")
                _state["state"] = "idle"
            time.sleep(5)
            continue
        port = web_port()
        if not port:
            # The app is still starting, or it is shutting down: nothing to forward to.
            time.sleep(5)
            continue
        dead = _proc is None or _proc.poll() is not None
        # A tunnel that has not produced an address in time is a failure the card must show, not a
        # spinner that never ends — but the second transport gets its own go first.
        if (not dead and not _url and _state["state"] == "starting"
                and time.time() - _state["since"] > READY_WITHIN):
            tail = " | ".join(_lines[-3:]) if _lines else "cloudflared didn't answer"
            _state["last_error"] = ("cloudflared مخدش لينك في %d ثانية — %s"
                                    % (int(READY_WITHIN), tail[:160]))
            stop()
            dead = True
            if _state["attempt"] < _state["attempts"]:
                _state["attempt"] += 1
                _state["error"] = _state["last_error"]
                _spawn(port, _state["attempt"] - 1)
                port_now = port
                time.sleep(1)
                continue
            _state["state"] = "failed"
            _state["error"] = _state["last_error"]
            _state["gave_up"] = True
        if dead or port != port_now:
            # Whatever address we had belongs to the tunnel that just died (or to the old port):
            # drop it, so the card never shows a link that no longer answers.
            stop()
            if _url:
                _url = ""
                _write_url("")
            port_now = port
            # After a failure the loop stays quiet: a restart every ten seconds hides the failure
            # and hammers Cloudflare. The card's button is what starts it again.
            if not _state.get("gave_up"):
                _spawn(port)
        time.sleep(5)


def public_url() -> str:
    return _url


def restart() -> None:
    """The card's «جرّب تاني»: drop whatever is there and start again now."""
    stop()
    global _url
    _url = ""
    _write_url("")
    _state["state"] = "idle"
    _state["error"] = ""
    _state["gave_up"] = False
    _state["attempt"] = 1
    _state["attempts"] = len(ATTEMPTS)
    _state["last_error"] = ""
    _lines.clear()


def status() -> dict:
    return {"url": _url, "ready": bool(_url), "error": _error or _state["error"],
            "enabled": enabled(), "last_url": _last["url"] or _read_url(),
            "state": _state["state"], "log": log_file(),
            # The numbers the card shows: which try is running, out of how many, and the last
            # thing cloudflared said before it gave up.
            "attempt": int(_state.get("attempt") or 1), "attempts": int(_state.get("attempts") or 1),
            "last_error": _state.get("last_error") or "",
            "exe": exe_path(), "exe_found": bool(exe_path() and os.path.isfile(exe_path()))}


def turn_on() -> dict:
    """«فتح من الموبايل»: switch it on and let the supervisor bring the tunnel up now."""
    _set_enabled(True)
    _state["gave_up"] = False
    _state["attempt"] = 1
    _state["attempts"] = len(ATTEMPTS)
    _state["last_error"] = ""
    _state["error"] = ""
    start()
    return status()


def turn_off() -> dict:
    """«اقفل اللينك»: nothing of this app is on the internet any more."""
    _set_enabled(False)
    stop()
    global _url
    _url = ""
    _write_url("")
    _state["state"] = "idle"
    _state["gave_up"] = False
    _state["error"] = ""
    return status()


def start() -> None:
    """Called once at app startup: the thread always runs, the tunnel only when switched on."""
    global _started
    if _started or os.environ.get("MAM_TUNNEL", "1") == "0":
        return
    _started = True
    _last["url"] = _read_url()
    atexit.register(stop)
    threading.Thread(target=_supervise, daemon=True).start()
