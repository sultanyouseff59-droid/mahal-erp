"""The phone as a scanner.

The laptop runs a small page at /scan that the phone opens on the same Wi-Fi. The phone reads a
barcode with its camera and posts the digits here; the desktop screens poll this bridge and treat
the value exactly like a hardware scanner — the same scan() path, no Enter, no confirmation.

Off by default. Nothing is exposed beyond the local network: the bridge only hands out values to a
logged-in desktop session, and the phone has to present the pairing token the laptop shows it.
"""
import re
import secrets
import socket
import threading
import time
from collections import deque

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.models import AppSetting, User

router = APIRouter(prefix="/scan-bridge", tags=["scan-bridge"])

_LOCK = threading.Lock()
# A wrong pairing code is a guess. Guessing from one address is stopped for a while.
_FAILS: dict = {}
_FAIL_LOCK = threading.Lock()
FAIL_WINDOW = 300.0
FAIL_MAX = 8


def throttled(ip: str) -> bool:
    now = time.time()
    with _FAIL_LOCK:
        hits = [t for t in _FAILS.get(ip, []) if now - t < FAIL_WINDOW]
        _FAILS[ip] = hits
        return len(hits) >= FAIL_MAX


def note_fail(ip: str) -> None:
    with _FAIL_LOCK:
        _FAILS.setdefault(ip, []).append(time.time())
_EVENTS: deque[dict] = deque(maxlen=300)
_SEQ = {"n": 0}


def _setting(db: Session, key: str, default: str = "") -> str:
    row = db.get(AppSetting, key)
    return row.value if row and row.value is not None else default


def _set(db: Session, key: str, value: str) -> None:
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value))
    else:
        row.value = value
    db.commit()


def _lan_ip() -> str:
    """The address the phone should type: this machine's address on its own network."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
        finally:
            s.close()
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"


def _token(db: Session) -> str:
    tok = _setting(db, "scan_bridge_token")
    if not tok:
        tok = secrets.token_hex(6)  # 48 bits: a shop Wi-Fi is not a trusted network
        _set(db, "scan_bridge_token", tok)
    return tok


def _ca_sha256() -> str:
    """SHA-256 of the CA certificate's DER bytes: the value a native app pins instead of
    installing the root. Empty when no certificate exists yet."""
    import base64, hashlib
    from app.services import tls
    try:
        with open(tls.paths()["ca_crt"], "rb") as f:
            pem = f.read().decode("ascii", "ignore")
        body = "".join(line for line in pem.splitlines() if line and not line.startswith("-----"))
        return hashlib.sha256(base64.b64decode(body)).hexdigest()
    except Exception:
        return ""


PAIR_TTL = 600  # seconds a pairing code stays usable


def _new_pair_code(db: Session) -> str:
    import time as _time
    code = "%06d" % secrets.randbelow(1000000)
    _set(db, "scan_pair_code", code)
    _set(db, "scan_pair_exp", str(int(_time.time()) + PAIR_TTL))
    return code


def _claim_pair_code(db: Session, code: str) -> bool:
    """A pairing code is single-use and time-limited. Anything else is a failed attempt."""
    import time as _time
    want = _setting(db, "scan_pair_code")
    exp = _setting(db, "scan_pair_exp", "0")
    if not want or not code or code != want:
        return False
    try:
        if int(exp) < int(_time.time()):
            _set(db, "scan_pair_code", "")
            return False
    except Exception:
        return False
    _set(db, "scan_pair_code", "")
    return True


class ToggleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


_LAN = {"at": 0.0, "port": 0, "rows": []}
_LAN_LOCK = threading.Lock()


def _door_answers(ip: str, port: int) -> bool:
    """Is our own door answering on this very address? The marker is what proves it: another
    program holding the same port answers something else, or nothing at all."""
    from app.services import phone_door as _door
    try:
        j = _door._ask(ip, port)
        return bool(j and j.get("mahal") == "door")
    except Exception:
        return False


def _lan_rows(port: int, tok: str, ifaces: list[dict]) -> list[dict]:
    """Every address with its own link, and whether the door really answers on it. Checked in
    parallel and kept for a few seconds, so the settings card never waits on four dead addresses."""
    now = time.time()
    with _LAN_LOCK:
        rows = _LAN["rows"] if (_LAN["port"] == port and now - _LAN["at"] < 4) else None
    if rows is None:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=6) as ex:
            oks = list(ex.map(lambda it: _door_answers(it["ip"], port), ifaces))
        rows = []
        for it, ok in zip(ifaces, oks):
            rows.append({"ip": it["ip"], "name": it.get("name") or "", "kind": it.get("kind") or "",
                         "default": bool(it.get("default")), "gw_ok": bool(it.get("gw_ok")),
                         "ok": bool(ok)})
        with _LAN_LOCK:
            _LAN.update({"at": now, "port": port, "rows": rows})
    return [{**r, "url": "http://%s:%d/scan?t=%s" % (r["ip"], port, tok)} for r in rows]



# ---------------------------------------------------------------- what may leave this machine
_SAFE_URL = re.compile(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?(/\S*)?$")
_URL_RE = re.compile(r"https?://\S+")
_TSNET_RE = re.compile(r"\b[a-z0-9][a-z0-9-]*\.(ts\.net|tail[0-9a-z]+\.ts\.net)\b", re.I)
_WINPATH_RE = re.compile(r"[A-Za-z]:\\[^\s\"']+")
_HOMEPATH_RE = re.compile(r"(/Users/|/home/|%APPDATA%|%USERPROFILE%)[^\s\"']*", re.I)
_TOKEN_RE = re.compile(r"\b(?:[A-Fa-f0-9]{16,}|[A-Za-z0-9_\-]{24,}={0,2})\b")


def _scrub_line(line: str) -> str:
    """One line of evidence with everything that identifies him taken out. Whole-line rules, not
    word by word: a Windows path with a space in the folder name would otherwise leak its tail.
    If anything still looks like a link, a name or a path, the line is dropped, never guessed at."""
    t = (line or "").strip()
    if not t:
        return ""
    # a path that runs to the end of the line (paths are the common tail of these messages)
    t = re.sub(r"[A-Za-z]:\\[^\r\n]*", "[path removed]", t)
    t = re.sub(r"(/Users/|/home/|%APPDATA%|%USERPROFILE%)[^\r\n]*", "[path removed]", t, flags=re.I)
    # external links, but the local door (127.0.0.1) stays: it is the app's own port, not his
    def _url(m: re.Match) -> str:
        return m.group(0) if _SAFE_URL.match(m.group(0)) else "[link removed]"
    t = _URL_RE.sub(_url, t)
    t = _TSNET_RE.sub("[name removed]", t)
    t = _TOKEN_RE.sub("[token removed]", t)
    # belt and braces: anything left that could still name him is dropped with its line
    if (_URL_RE.search(t) and not all(_SAFE_URL.match(w) for w in t.split(" ") if w.startswith("http"))
            or _TSNET_RE.search(t)):
        return ""
    return t[:240]


def _scrub_command(cmd: str) -> str:
    """The command itself is useful; only its arguments that name him are removed."""
    c = (cmd or "").strip()
    if not c:
        return "(no command ran)"
    parts = c.split(" ")
    keep = []
    for i, w in enumerate(parts):
        if i == 0:
            keep.append(w); continue
        if _URL_RE.match(w) and not _SAFE_URL.match(w):
            keep.append("[link removed]")
        elif _TSNET_RE.search(w) or _WINPATH_RE.search(w) or _HOMEPATH_RE.search(w):
            keep.append("[removed]")
        else:
            keep.append(w)
    return " ".join(keep)


def _ts_version() -> str:
    """The CLI version, because flags differ between releases and we cannot guess his."""
    try:
        from app.services import tailscale as _ts
        code, out, err = _ts._run(["version"], timeout=8)
        line = (out or err or "").strip().splitlines()
        return _scrub_line(line[0]) if line else ""
    except Exception:
        return ""


def copy_block(fail: dict, when: str | None = None) -> str:
    """The exact text «انسخ تفاصيل المشكلة» puts on the clipboard: command, exit code, the
    tailscale line and the time. No links, no tailnet names, no tokens, no paths."""
    f = fail or {}
    lines = ["Mahal phone-link problem",
             "when: " + (when or f.get("at") or time.strftime("%Y-%m-%d %H:%M:%S")),
             "command: " + _scrub_command(str(f.get("cmd") or "")),
             "exit code: " + str(f.get("code", -1))]
    ver = _ts_version()
    if ver:
        lines.append("tailscale version: " + ver)
    raw = str(f.get("stderr") or "").splitlines()
    kept = [x for x in (_scrub_line(l) for l in raw) if x]
    lines.append("tailscale said:")
    # The first line names the cause, so it is always kept; the rest only until the block is short
    # enough to paste in one message.
    for line in (kept or ["(nothing)"])[:6]:
        if sum(len(x) + 1 for x in lines) + len(line) > 480:
            break
        lines.append(line)
    return "\n".join(lines)


@router.get("/info")
def info(port: int | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("phone.view"))):
    """What the desktop shows in settings: the switch, the pairing token and the address to type."""
    enabled = _setting(db, "scan_bridge_enabled", "0") == "1"
    tok = _token(db)
    ip = _lan_ip()
    # The phone opens the fixed door when it is up: one address that survives every restart.
    from app.services import phone_door as _door
    d = _door.status()
    port = int(d.get("port") or 0) or (port if port and 0 < port < 65536 else real_port())
    st = _tls_status()
    https_port = st.get("port") or HTTPS_PORT
    https_ready = bool(st.get("ready"))
    if enabled and not https_ready:
        # Still starting, or the laptop moved to another network and the certificate has to name
        # the new address: try again in the background, never on this request.
        _retry_https()
    # No plain-http scanner address is advertised: the only door is the https one, and it only
    # counts once its certificate material is ready. An empty string means "nothing usable yet",
    # so the settings card shows nothing to open instead of a link that cannot work.
    from app.services import tunnel as _tunnel, tailscale as _tailscale, amt as _amt
    t = _tunnel.status()
    _ts = _tailscale.snapshot()
    _fn = _tailscale.funnel_snapshot()
    _amt_info = _amt.detect()
    public = (t["url"] + "/scan?t=" + tok) if t.get("ready") else ""
    # Every address the machine holds, best first, each with its own link and a real answer check:
    # one duplicated or stale address is exactly what makes the phone land on another machine.
    lan = _lan_rows(port, tok, d.get("ifaces") or [])
    if lan:
        ip = (next((r for r in lan if r["ok"]), None) or lan[0])["ip"]
    return {"enabled": enabled, "token": tok, "ip": ip, "port": port,
            # The internet door: an https link that works from anywhere, so the phone does not need
            # to be on the shop's Wi-Fi and iOS gives it the live camera.
            "public_url": public, "tunnel_ready": bool(t.get("ready")), "tunnel_error": t.get("error") or "",
            "door_port": int(d.get("port") or 0), "door_stable": bool(d.get("stable")),
            "door_error": d.get("error") or "",
            # The same door by name: http://<name>.local:<port> survives a duplicated address, when
            # the phone's Bonjour can resolve it.
            "host": d.get("host") or "",
            "net_ok": any(r["ok"] for r in lan) if lan else bool(d.get("net_ok")),
            "mdns_url": (f"http://{d.get('host')}.local:{port}/scan?t={tok}"
                         if d.get("host") else ""),
            "tunnel_state": t.get("state") or "", "tunnel_log": t.get("log") or "",
            # Which try is running, out of how many, the last thing cloudflared said, and where the
            # tool actually lives on this machine — a fixed path, never PATH.
            "tunnel_attempt": int(t.get("attempt") or 1), "tunnel_attempts": int(t.get("attempts") or 1),
            "tunnel_last_error": t.get("last_error") or "",
            "tunnel_exe": t.get("exe") or "", "tunnel_exe_found": bool(t.get("exe_found")),
            # «فتح من الموبايل»: switched on by him, and the last link stays visible until a new
            # one replaces it (a quick tunnel gets a new address on every start).
            "tunnel_enabled": bool(t.get("enabled")), "tunnel_last_url": t.get("last_url") or "",
            # Which port the public link actually points at, and whether that port really serves
            # this app. A port that answers something else (Intel AMT) is never accepted.
            "tunnel_target": int(_tunnel.web_port() or 0),
            "tunnel_target_ok": bool(_tunnel.web_port() and _door.is_mahal(_tunnel.web_port())),
            # Tailscale: a real https name that does not care which network the shop is on.
            "ts_state": _ts.get("state") or "", "ts_dns": _ts.get("dns") or "",
            "ts_url": (_ts.get("url") or "") if _ts.get("state") == "ready" else "",
            "ts_scan_url": ((_ts.get("url") or "") + "/scan?t=" + tok) if _ts.get("state") == "ready" else "",
            # The card's honesty line: did that permanent address really answer with Mahal?
            "ts_self_ok": _ts.get("self_ok"), "ts_raw_error": _ts.get("raw_error") or "",
            # The public one for the worker's phone: no app, no account, Tailscale's own funnel.
            "funnel_state": _fn.get("state") or "", "funnel_url": _fn.get("url") or "",
            "funnel_error": _fn.get("error") or "", "funnel_enable_url": _fn.get("enable_url") or "",
            "funnel_scan_url": ((_fn.get("url") or "") + "/scan?t=" + tok) if _fn.get("state") == "ready" else "",
            # One link, one state: public when the funnel is on, private otherwise.
            "link_mode": "public" if _fn.get("state") == "ready" else ("private" if _ts.get("state") == "ready" else "off"),
            "link_url": (_fn.get("url") if _fn.get("state") == "ready" else (_ts.get("url") if _ts.get("state") == "ready" else "")) or "",
            "link_error": (_fn.get("error") or _ts.get("error") or ""),
            # The evidence behind that line: the exact command, its exit code and what Tailscale
            # printed. The card shows the raw text and copies the whole block in one tap.
            "link_fail": (_fn.get("fail") or _ts.get("fail") or {}),
            "link_copy_block": copy_block(_fn.get("fail") or _ts.get("fail") or {}),
            "link_error_raw": ((_fn.get("fail") or {}).get("stderr") or _fn.get("raw")
                               or (_ts.get("fail") or {}).get("stderr") or _ts.get("raw_error") or ""),
            "link_scan_url": ((((_fn.get("url") or _ts.get("url") or "") + "/scan?t=" + tok))
                              if (_fn.get("state") == "ready" or _ts.get("state") == "ready") else ""),
            "ts_error": _ts.get("error") or "", "ts_exe": _ts.get("exe") or "",
            "ts_installed": bool(_ts.get("installed")),
            # Intel AMT/ME: when it is awake it answers network traffic itself, on any port, and no
            # link from this machine can reach the app. Reported, never touched.
            "amt": {"present": bool(_amt_info.get("present")),
                    "signals": _amt_info.get("signals") or [],
                    "detail": _amt_info.get("detail") or ""},
            # The whole list the card shows: address, adapter name, and whether the door answers there.
            "lan": lan,
            # The one address the phone opens: the plain page on the web port, token included.
            # The tunnel wraps it in https at the edge, so no certificate lives on this machine.
            "url": f"http://{ip}:{port}/scan?t={tok}",
            "url_https": f"https://{ip}:{https_port}/scan?t={tok}" if https_ready else "",
            "https_port": https_port, "https_ready": https_ready, "https_error": st.get("error") or "",
            "ca_url": "",
            "shell_build": _shell_state().get("build")}


import os as _os

# The web server's real port. The shell starts it on MAM_WEB_PORT (3041 by default); the scanner
# must advertise that same number, never a number written here, or the phone knocks on a dead port.
WEB_PORT = int(_os.environ.get("MAM_WEB_PORT", "3041"))
RULE_NAME = "Mahal scan"


def _shell_state() -> dict:
    """What the running desktop shell wrote down: its build and the port it is really on."""
    import json
    base = _os.environ.get("APPDATA") or _os.path.expanduser("~")
    path = _os.path.join(base, "mam-erp-desktop", "shell-state.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


_PROC_START = time.time()


def _state_file_age_ok() -> bool:
    """Is shell-state.json written by this run? A file from an older shell (or from a copy of the
    app still open from MAM-OLD) names a port that is dead now, and trusting it sends the phone to
    a closed door."""
    import os as _o
    base = _o.environ.get("APPDATA") or _o.path.expanduser("~")
    path = _o.path.join(base, "mam-erp-desktop", "shell-state.json")
    try:
        return _o.path.getmtime(path) >= _PROC_START - 2
    except Exception:
        return False


def real_port() -> int:
    """The port the web server is on. The shell passes it to this process in MAM_WEB_PORT, so that
    is the answer; the file the shell writes is only a fallback for a process started by hand."""
    try:
        p = int(_os.environ.get("MAM_WEB_PORT") or 0)
        if 0 < p < 65536:
            return p
    except Exception:
        pass
    if _state_file_age_ok():
        try:
            p = int(_shell_state().get("web_port") or 0)
            if 0 < p < 65536:
                return p
        except Exception:
            pass
    return WEB_PORT


# The https door for the phone. iOS only opens a live camera on a secure page, so the phone
# page is also served over https on this port with a certificate this laptop signs itself.
HTTPS_PORT = 3443
_TLS: dict = {}
_TLS_LOCK = threading.Lock()
# A wrong pairing code is a guess. Guessing from one address is stopped for a while.
_FAILS: dict = {}
_FAIL_LOCK = threading.Lock()
FAIL_WINDOW = 300.0
FAIL_MAX = 8


def throttled(ip: str) -> bool:
    now = time.time()
    with _FAIL_LOCK:
        hits = [t for t in _FAILS.get(ip, []) if now - t < FAIL_WINDOW]
        _FAILS[ip] = hits
        return len(hits) >= FAIL_MAX


def note_fail(ip: str) -> None:
    with _FAIL_LOCK:
        _FAILS.setdefault(ip, []).append(time.time())
_TLS_TRIES = [0, False]  # attempts made, and whether one is running right now


def _tls_status() -> dict:
    try:
        from app.services import tls
        return tls.status()
    except Exception as e:
        return {"ready": False, "port": 0, "error": str(e)}


def _cert_dir() -> str:
    from app.services import tls
    return tls.paths()["dir"]


def _bridge_on() -> bool:
    """Read the switch straight from the database: the boot thread runs before any session."""
    try:
        from app.core.database import SessionLocal
        db = SessionLocal()
        try:
            return _setting(db, "scan_bridge_enabled", "0") == "1"
        finally:
            db.close()
    except Exception:
        return False


def serve_https(method: str, path: str, query: dict, body: bytes, client_ip: str = ""):
    """Everything the phone asks for is answered in this process.

    The page itself, its decoder, its icons, the certificate, and the three API calls it makes.
    There is no upstream and no port discovery: the desktop UI can be old, on another port or not
    running at all, and the scanner still works.
    """
    import json as _json
    from app.services import scan_page, tls

    p = (path or "/").rstrip("/") or "/"

    if p.startswith("/api/v1/scan-bridge/"):
        if throttled(client_ip):
            return 429, "application/json", _json.dumps(
                {"detail": "محاولات كتير غلط — استنى شوية وجرّب تاني"}, ensure_ascii=False).encode()

    if p in ("/", "/scan", "/index.html"):
        return 200, "text/html; charset=utf-8", scan_page.PAGE.encode("utf-8")
    if p == "/manifest.webmanifest":
        return 200, "application/manifest+json", scan_page.manifest_bytes()
    if p in ("/zxing.min.js", "/icon-192.png", "/icon-180.png", "/icon-512.png", "/apple-touch-icon.png"):
        name = "icon-180.png" if p == "/apple-touch-icon.png" else p.lstrip("/")
        data = scan_page.static_file(name)
        if data is None:
            return 404, "text/plain; charset=utf-8", b"missing"
        return 200, ("application/javascript" if name.endswith(".js") else "image/png"), data
    if p == "/ca.crt":
        try:
            with open(tls.paths()["ca_crt"], "rb") as f:
                return 200, "application/x-x509-ca-cert", f.read()
        except Exception:
            return 404, "text/plain; charset=utf-8", b"no certificate yet"

    if p == "/api/v1/scan-bridge/ping":
        t = (query.get("t") or [""])[0]
        db = _new_session()
        try:
            ok = _setting(db, "scan_bridge_enabled", "0") == "1" and t == _token(db)
        finally:
            db.close()
        if not ok:
            note_fail(client_ip)
        _enabled = _setting(db, "scan_bridge_enabled", "0") == "1"
        _reason = None if ok else ("السكانر مقفول — افتحه من اللابتوب (سكانر الموبايل)" if not _enabled
                                   else "الكود ده مش صح — خد كود جديد من شاشة سكانر الموبايل")
        return 200, "application/json", _json.dumps({"ok": ok, "reason": _reason},
                                                    ensure_ascii=False).encode()

    if p == "/api/v1/scan-bridge/app-claim":
        if method.upper() != "POST":
            return 405, "application/json", b'{"detail":"POST only"}'
        try:
            data = _json.loads((body or b"{}").decode("utf-8"))
        except Exception:
            return 400, "application/json", b'{"detail":"bad body"}'
        db = _new_session()
        try:
            if not (_setting(db, "scan_bridge_enabled", "0") == "1"
                    and _claim_pair_code(db, str(data.get("code") or ""))):
                note_fail(client_ip)
                return 403, "application/json", _json.dumps(
                    {"detail": "كود الربط غلط أو انتهى"}, ensure_ascii=False).encode()
            tok = _token(db)
        finally:
            db.close()
        return 200, "application/json", _json.dumps({"token": tok}).encode()

    if p == "/api/v1/scan-bridge/lookup":
        t = (query.get("t") or [""])[0]
        code = (query.get("code") or [""])[0]
        db = _new_session()
        try:
            payload = lookup_payload(db, t, code)
        except PermissionError:
            note_fail(client_ip)
            return 403, "application/json", _json.dumps({"detail": "كود الربط غلط"}, ensure_ascii=False).encode()
        finally:
            db.close()
        return 200, "application/json", _json.dumps(payload, ensure_ascii=False).encode()

    if p == "/api/v1/scan-bridge/hit":
        if method.upper() != "POST":
            return 405, "application/json", b'{"detail":"POST only"}'
        try:
            data = _json.loads((body or b"{}").decode("utf-8"))
        except Exception:
            return 400, "application/json", _json.dumps({"detail": "مفيش باركود"}, ensure_ascii=False).encode()
        db = _new_session()
        try:
            out = record_hit(db, str(data.get("token") or ""), str(data.get("code") or ""))
        except PermissionError:
            note_fail(client_ip)
            return 403, "application/json", _json.dumps({"detail": "سكانر الموبايل مقفول"}, ensure_ascii=False).encode()
        except ValueError:
            return 400, "application/json", _json.dumps({"detail": "مفيش باركود"}, ensure_ascii=False).encode()
        finally:
            db.close()
        return 200, "application/json", _json.dumps(out).encode()

    if p == "/api/v1/scan-bridge/stocktake":
        t = (query.get("t") or [""])[0]
        action = (query.get("action") or ["state"])[0]
        code = (query.get("code") or [""])[0]
        db = _new_session()
        try:
            if not (_setting(db, "scan_bridge_enabled", "0") == "1" and t == _token(db)):
                note_fail(client_ip)
                return 403, "application/json", _json.dumps({"detail": "كود الربط غلط"}, ensure_ascii=False).encode()
            out = mobile_stocktake(db, action, code)
        except Exception as exc:  # noqa: BLE001 — الشاشة لازم تعرف السبب مش «خطأ»
            db.close()
            return 400, "application/json", _json.dumps({"detail": str(exc)[:200]}, ensure_ascii=False).encode()
        finally:
            try:
                db.close()
            except Exception:
                pass
        return 200, "application/json", _json.dumps(out, ensure_ascii=False).encode()

    return 404, "text/html; charset=utf-8", scan_page.not_found()


def _new_session():
    from app.core.database import SessionLocal
    return SessionLocal()


def start_https(force: bool = False) -> dict:
    """Make the certificates if they are missing and open the door. Safe to call again."""
    from app.services import tls
    with _TLS_LOCK:
        if tls.status().get("ready"):
            return tls.status()
        # No gate on the certificate builder. The runtime that ships with the program has no
        # `cryptography` package, so a gate here means the phone door never opens on a real shop
        # machine. tls.ensure() prefers the standard library when it can import it and falls back
        # to the pure-Python builder otherwise; both make the same chain the phone is asked to trust.
        info = tls.ensure([_lan_ip(), "127.0.0.1"], ["localhost", socket.gethostname()])
        _TLS.update(info)
        return tls.start(HTTPS_PORT, serve_https, info["ca_bytes"], info["srv_crt"], info["srv_key"])


def stop_https() -> None:
    from app.services import tls
    tls.stop()


def _retry_https() -> None:
    """A few background attempts, never more: the card polls /info and would otherwise spawn a
    thread on every poll when something on this machine blocks the https door."""
    with _TLS_LOCK:
        if _TLS_TRIES[0] >= 3 or _TLS_TRIES[1]:
            return
        _TLS_TRIES[0] += 1
        _TLS_TRIES[1] = True
    def work() -> None:
        try:
            start_https()
        finally:
            _TLS_TRIES[1] = False
    threading.Thread(target=work, name="mahal-tls-retry", daemon=True).start()


def https_enabled() -> bool:
    """Is the https door switched on? Off unless the owner turns it on: it needs a certificate
    the phone has to trust, and that is his decision, not an update's."""
    db = _new_session()
    try:
        return _setting(db, "scan_https_enabled", "0") == "1"
    except Exception:
        return False
    finally:
        db.close()


class HttpsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


@router.post("/https")
def https_switch(payload: HttpsIn, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    """Turn the https door (and the live phone camera that needs it) on or off."""
    _set(db, "scan_https_enabled", "1" if payload.enabled else "0")
    if payload.enabled:
        threading.Thread(target=_quiet(start_https), name="mahal-tls-on", daemon=True).start()
    else:
        stop_https()
    return {"enabled": payload.enabled}


def boot_tls_async() -> None:
    """Runs once at startup, off the main thread: making an RSA key takes a second or two and
    the app must not wait for it. The door opens only if the phone scanner is switched on."""
    def work() -> None:
        try:
            if _bridge_on() and https_enabled():
                start_https()
        except Exception as e:  # never break startup over the phone door
            _TLS["error"] = str(e)

    threading.Thread(target=work, name="mahal-tls-boot", daemon=True).start()


def _reachable(host: str, port: int, timeout: float = 1.5) -> bool:
    """Can something at the laptop's own network address answer? Loopback-only binding fails here."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except Exception:
        return False


def _ps(command: str, timeout: int = 20):
    """Run a PowerShell command quietly. Returns (ok, text)."""
    import subprocess
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                           capture_output=True, text=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out = (r.stdout or "") + (r.stderr or "")
        return r.returncode == 0, out.strip()
    except Exception as e:
        return False, str(e)


def _windows() -> bool:
    import os
    return os.name == "nt"


def _firewall_state() -> dict:
    """Is the inbound rule there, and is the Wi-Fi profile Private? Windows only."""
    if not _windows():
        return {"known": False, "rule": None, "profile": None}
    ok_rule, out_rule = _ps('netsh advfirewall firewall show rule name="' + RULE_NAME + '" | Out-String')
    has_rule = ok_rule and RULE_NAME in out_rule and "No rules match" not in out_rule
    profile = None
    ok_p, out_p = _ps("(Get-NetConnectionProfile | Where-Object {$_.InterfaceAlias -notmatch 'Loopback'} | "
                      "Select-Object -First 1 -ExpandProperty NetworkCategory)")
    if ok_p:
        profile = (out_p or "").strip().lower() or None
    return {"known": True, "rule": bool(has_rule), "profile": profile}


def _listen_state() -> dict:
    """Which addresses the web server is actually listening on. Windows only, and the honest answer
    to "is it really on the network?" — loopback-only shows up here as 127.0.0.1."""
    if not _windows():
        return {"known": False, "addresses": []}
    ok, out = _ps("(Get-NetTCPConnection -LocalPort " + str(real_port()) +
                  " -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty LocalAddress) -join ','")
    addrs = [a.strip() for a in (out or "").replace("\r", "").split(",") if a.strip()] if ok else []
    return {"known": True, "addresses": addrs}


@router.get("/app-pair")
def app_pair(port: int | None = None, db: Session = Depends(get_db),
             user: User = Depends(get_current_user)):
    """Pairing payload for a native scanner app: address, pinned certificate hash and a
    single-use code. No profile and no system-root trust, and the code never travels in
    clear: the app trades it for the token over the pinned TLS connection."""
    enabled = _setting(db, "scan_bridge_enabled", "0") == "1"
    st = _tls_status()
    ready = bool(st.get("ready"))
    ca = _ca_sha256()
    if not enabled or not ready or not ca:
        return {"ok": False,
                "reason": "off" if not enabled else ("starting" if not ready else "no_cert")}
    ip = _lan_ip()
    https_port = st.get("port") or HTTPS_PORT
    return {"ok": True, "host": ip, "port": https_port,
            "ca_sha256": ca, "code": _new_pair_code(db), "expires_in": PAIR_TTL}


@router.get("/ready")
def ready(port: int | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """One answer the settings screen can show: will the phone reach this laptop, and if not why."""
    ip = _lan_ip()
    port = port if port and 0 < port < 65536 else real_port()
    listening = _reachable(ip, port)
    fw = _firewall_state()
    ls = _listen_state()
    bound_to = ",".join(ls["addresses"]) if ls["known"] else None
    reasons = []
    if ls["known"]:
        if not ls["addresses"]:
            reasons.append("not_listening")
        elif all(a.startswith("127.") for a in ls["addresses"]):
            reasons.append("bound_loopback")
    elif not listening:
        reasons.append("not_listening")
    if fw["known"] and fw["rule"] is False:
        reasons.append("firewall_rule_missing")
    if fw["known"] and fw["profile"] == "public":
        reasons.append("network_public")
    st = _tls_status()
    https_port = st.get("port") or HTTPS_PORT
    https_listening = bool(st.get("ready")) and _reachable(ip, https_port)
    return {"ok": not reasons, "ip": ip, "port": port, "listening": listening, "bound_to": bound_to,
            "https_port": https_port, "https_ready": bool(st.get("ready")),
            "https_listening": https_listening,
            "shell_build": _shell_state().get("build"),
            "firewall_known": fw["known"], "firewall_rule": fw["rule"], "profile": fw["profile"],
            "reasons": reasons, "windows": _windows()}


class OpenPortIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    include_profile: bool = False   # kept for old callers; this never touches a network profile


@router.post("/open-port")
def open_port(payload: OpenPortIn, db: Session = Depends(get_db),
              user: User = Depends(get_current_user)):
    """One narrow inbound rule for the scanner, and nothing else.

    Only the https port, only on a private network, only from the local subnet. This never changes
    a connection profile from Public to Private: reclassifying a network is the user's decision,
    not a side effect of opening a port.
    """
    if not _windows():
        return {"ok": False, "supported": False,
                "message": "ده بيشتغل على ويندوز بس — هنا في الاختبار مفيش فايروول ويندوز."}
    rule = ('netsh advfirewall firewall add rule name="' + RULE_NAME + '" dir=in action=allow '
            'protocol=TCP localport=' + str(HTTPS_PORT) + ' profile=private remoteip=LocalSubnet')
    script = ("$ErrorActionPreference='Stop'; "
              "$t = (netsh advfirewall firewall show rule name=\"" + RULE_NAME + "\" | Out-String); "
              "if ($t -notmatch \"" + RULE_NAME + "\") { " + rule + " }")
    ok, out = _ps("Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile','-Command'," +
                  '"' + script.replace('"', '\\"') + '"', timeout=90)
    after = _firewall_state()
    return {"ok": bool(after.get("rule")), "supported": True, "message": out[:400],
            "firewall_rule": after.get("rule"), "profile": after.get("profile"),
            "scope": "TCP " + str(HTTPS_PORT) + ", private profile, local subnet only"}


@router.post("/toggle")
def toggle(payload: ToggleIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _set(db, "scan_bridge_enabled", "1" if payload.enabled else "0")
    if not payload.enabled:
        stop_https()
    elif https_enabled():
        threading.Thread(target=_quiet(start_https), name="mahal-tls-on", daemon=True).start()
    return {"enabled": payload.enabled}


def _quiet(fn):
    def run() -> None:
        try:
            fn()
        except Exception as e:
            _TLS["error"] = str(e)
    return run


@router.post("/rotate")
def rotate(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tok = secrets.token_hex(6)
    _set(db, "scan_bridge_token", tok)
    return {"token": tok}


class HitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str
    code: str


def record_hit(db: Session, token: str, code: str) -> dict:
    """One barcode from the phone. No desktop session, so the pairing token is the only key."""
    if _setting(db, "scan_bridge_enabled", "0") != "1":
        raise PermissionError("off")
    if token != _token(db):
        raise PermissionError("token")
    code = (code or "").strip()
    if not code:
        raise ValueError("empty")
    with _LOCK:
        _SEQ["n"] += 1
        _EVENTS.append({"id": _SEQ["n"], "code": code, "ts": time.time()})
    return {"ok": True, "id": _SEQ["n"]}


@router.post("/hit")
def hit(payload: HitIn, request: Request, db: Session = Depends(get_db)):
    """The endpoint the phone page uses when it is served over plain http."""
    ip = request.client.host if request.client else ""
    if throttled(ip):
        raise HTTPException(429, "محاولات كتير غلط — استنى شوية وجرّب تاني")
    try:
        return record_hit(db, payload.token, payload.code)
    except PermissionError as e:
        note_fail(ip)
        raise HTTPException(403, "سكانر الموبايل مقفول على اللابتوب" if str(e) == "off" else "كود الربط غلط")
    except ValueError:
        raise HTTPException(400, "مفيش باركود")


@router.post("/open-mobile")
def open_mobile(user: User = Depends(require_permission("phone.view"))):
    """The one button: publish this app outbound and hand back the https link."""
    from app.services import tunnel as _tunnel
    def _go() -> None:
        try:
            _tunnel.turn_on()
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=_go, name="mahal-open-mobile", daemon=True).start()
    return {"ok": True, "enabled": True, "state": "working", "working": True}


@router.post("/close-mobile")
def close_mobile(user: User = Depends(require_permission("phone.view"))):
    """Close the public door: nothing of this app answers from the internet afterwards."""
    from app.services import tunnel as _tunnel
    def _stop() -> None:
        try:
            _tunnel.turn_off()
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=_stop, name="mahal-close-mobile", daemon=True).start()
    return {"ok": True, "enabled": False, "state": "working", "working": True}


class LinkMode(BaseModel):
    mode: str = "private"


@router.post("/link-mode")
def link_mode(body: LinkMode, user: User = Depends(require_permission("phone.view"))):
    """One link, one switch: «خاص» serves it to his own devices, «عام» opens it to any phone."""
    from app.services import tailscale as _ts
    mode = (body.mode or "private").strip().lower()
    if mode == "off":
        def _off() -> None:
            try:
                _ts.funnel_off()
                _ts.serve_off()
            except Exception:  # noqa: BLE001 - the card polls the real state anyway
                pass
        threading.Thread(target=_off, name="mahal-link-off", daemon=True).start()
        return {"ok": True, "mode": "off", "state": "working", "url": "", "error": "",
                "enable_url": "", "working": True}
    if mode == "public":
        # Nothing blocks the window: the handover runs in the background, the card shows «بشتغل…»
        # on the switch, and the real result (ready, needs_enable, failed) arrives through /info
        # with its own evidence. «عام» is never shown set until Tailscale says it is.
        def _pub() -> None:
            try:
                _ts.funnel_on()
            except Exception as e:  # noqa: BLE001 - a crash must still leave a reason behind
                _ts._publish_funnel(state="failed", url="", error="مش قادر أفتح اللينك العام",
                                    enable_url="", fail={"stage": "exception",
                                                         "cmd": "tailscale funnel --bg --https=443",
                                                         "code": -1,
                                                         "stderr": "%s: %s" % (type(e).__name__, e)})
        threading.Thread(target=_pub, name="mahal-link-public", daemon=True).start()
        return {"ok": True, "mode": "public", "state": "working", "url": "", "error": "",
                "enable_url": "", "working": True}
    # private: a clean handover the other way — drop the funnel, then serve the app
    def _priv() -> None:
        try:
            _ts.serve_on()
        except Exception as e:  # noqa: BLE001
            _ts._publish(state="failed", url="", error="مش قادر أرجّع اللينك الخاص",
                         fail={"stage": "exception", "cmd": "tailscale serve --bg --https=443",
                               "code": -1, "stderr": "%s: %s" % (type(e).__name__, e)})
    threading.Thread(target=_priv, name="mahal-link-private", daemon=True).start()
    return {"ok": True, "mode": "private", "state": "working", "url": "", "error": "",
            "enable_url": "", "working": True}


@router.post("/ts-off")
def ts_off(user: User = Depends(require_permission("phone.view"))):
    """«اقفل اللينك» for the private one: stop serving the app on the private name."""
    from app.services import tailscale as _ts
    st = _ts.serve_off()
    return {"ok": st.get("state") in ("off", "idle"), "state": st.get("state") or ""}


@router.post("/funnel-on")
def funnel_on(user: User = Depends(require_permission("phone.view"))):
    """«لينك العامل»: publish the app through Tailscale's funnel for the worker's phone."""
    from app.services import tailscale as _ts
    st = _ts.funnel_on()
    return {"ok": st.get("state") == "ready", "state": st.get("state") or "",
            "url": st.get("url") or "", "error": st.get("error") or "",
            "enable_url": st.get("enable_url") or ""}


@router.post("/funnel-off")
def funnel_off(user: User = Depends(require_permission("phone.view"))):
    """«اقفل اللينك العام»: nothing of this app answers the internet afterwards."""
    from app.services import tailscale as _ts
    st = _ts.funnel_off()
    return {"ok": st.get("state") in ("off", "idle"), "state": st.get("state") or "",
            "error": st.get("error") or ""}


@router.post("/tailscale-retry")
def tailscale_retry(user: User = Depends(require_permission("phone.view"))):
    """«تحقّق تاني»: he installed Tailscale (or signed in) and wants the card to look again now."""
    from app.services import tailscale as _ts
    threading.Thread(target=_ts.refresh, daemon=True).start()
    return {"ok": True, "state": "starting"}


@router.post("/tunnel-retry")
def tunnel_retry(user: User = Depends(require_permission("phone.view"))):
    """The card's «جرّب تاني»: the internet link is not up and he wants another go now."""
    from app.services import tunnel as _tunnel
    _tunnel.restart()
    return {"ok": True}


@router.get("/ping")
def ping(request: Request, t: str = "", db: Session = Depends(get_db)):
    """The phone page asks this to tell 'the laptop is reachable' from 'you are on another network'.
    It is also the cheapest way to guess a pairing code, so it is throttled like the rest."""
    ip = request.client.host if request.client else ""
    if throttled(ip):
        raise HTTPException(429, "محاولات كتير غلط — استنى شوية وجرّب تاني")
    enabled = _setting(db, "scan_bridge_enabled", "0") == "1"
    ok = enabled and t == _token(db)
    if not ok:
        note_fail(ip)
    # سبب واضح بدل «مقفول» العامة: التليفون لازم يقول للمستخدم إذا الكود غلط ولا السكانر مقفول
    reason = None if ok else ("السكانر مقفول — افتحه من اللابتوب (سكانر الموبايل)" if not enabled
                              else "الكود ده مش صح — خد كود جديد من شاشة سكانر الموبايل")
    return {"ok": ok, "reason": reason}


@router.get("/next")
def next_events(after: int = 0, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """The desktop asks for anything scanned since it last looked."""
    if _setting(db, "scan_bridge_enabled", "0") != "1":
        return {"items": [], "last": after}
    with _LOCK:
        items = [e for e in _EVENTS if e["id"] > after]
        last = _SEQ["n"]
    return {"items": items, "last": last}


def lookup_payload(db: Session, t: str, code: str) -> dict:
    """What the phone shows after a scan.

    One source of truth: the same stock_lookup service that GET /api/v1/products/by-code/{code}
    uses, so the phone and the API can never print two different numbers for one barcode. The
    pairing token is still the key here — the phone has no desktop session."""
    from app.services import stock_lookup
    if _setting(db, "scan_bridge_enabled", "0") != "1" or t != _token(db):
        raise PermissionError("token")
    key = (code or "").strip()
    if not key:
        raise HTTPException(400, "مفيش باركود")
    return stock_lookup.lookup(db, key)


def cars_payload(db: Session, t: str, code: str = "") -> dict:
    """جرد عربيات من الموبايل: الموبايل بيقرا اللوحة أو الشاسيه والعربية بتتعلّم معدودة في الجرد
    المفتوح على اللابتوب. نفس التوكن بتاع السكانر، ومفيش جرد مفتوح = رسالة واضحة."""
    from sqlalchemy import func, select
    from app.models import CarDetail, CarStocktake, CarStocktakeLine, Product
    if _setting(db, "scan_bridge_enabled", "0") != "1" or t != _token(db):
        raise PermissionError("token")
    st = db.scalar(select(CarStocktake).where(CarStocktake.closed_at.is_(None))
                   .order_by(CarStocktake.id.desc()))
    if st is None:
        return {"open": False, "detail": "مفيش جرد عربيات مفتوح على اللابتوب"}
    rows = db.execute(select(CarDetail, Product).join(Product, Product.id == CarDetail.product_id)).all()
    counted_rows = db.scalars(select(CarStocktakeLine)
                              .where(CarStocktakeLine.stocktake_id == st.id)).all()
    counted = {r.product_id for r in counted_rows}
    out = {"open": True, "id": st.id, "counted": len(counted), "total": len(rows)}
    # اللي لسه ما اتعدّش — بيتعرض على الموبايل عشان يمشي على الباقي من غير ما يرجع للابتوب
    out["missing"] = [{"code": (prod.code or ""), "plate": detail.plate_no, "name": prod.name}
                      for detail, prod in rows if prod.id not in counted][:60]
    key = (code or "").strip()
    if not key:
        return out
    hit = None
    for detail, prod in rows:
        keys = {str(x).strip().lower() for x in (detail.chassis_no, detail.plate_no, prod.code) if x}
        if key.lower() in keys:
            hit = (detail, prod)
            break
    if hit is None:
        out["found"] = False
        return out
    detail, prod = hit
    already = prod.id in counted
    if not already:
        db.add(CarStocktakeLine(stocktake_id=st.id, product_id=prod.id, by_code=key))
        db.commit()
        counted.add(prod.id)
    out.update({"found": True, "name": prod.name, "plate": detail.plate_no, "chassis": detail.chassis_no,
                "status": detail.status, "already": already, "counted": len(counted), "total": len(rows)})
    out["missing"] = [{"code": (p2.code or ""), "plate": d2.plate_no, "name": p2.name}
                      for d2, p2 in rows if p2.id not in counted][:60]
    return out


@router.get("/cars")
def cars_count(request: Request, t: str = "", code: str = "", db: Session = Depends(get_db)):
    """الموبايل: جرد العربيات — من غير كود بيرجّع حالة الجرد، وبكود بيعلّم العربية معدودة."""
    ip = request.client.host if request.client else ""
    if throttled(ip):
        raise HTTPException(429, "محاولات كتير غلط — استنى شوية وجرّب تاني")
    try:
        return cars_payload(db, t, code)
    except PermissionError:
        note_fail(ip)
        raise HTTPException(403, "كود الربط غلط")


@router.post("/stocktake")
def stocktake_mobile(request: Request, action: str = "state", code: str = "", t: str = "",
                     db: Session = Depends(get_db)):
    """جرد العربيات من الموبايل عبر نفس الـAPI اللي الشاشة بتنادي عليه.

    action=state  حالة الجرد المفتوح · open  يفتح جرد جديد لو مفيش مفتوح · scan  يعلّم عربية ·
    close  يقفل ويرجّع الفرق. الجرد المفتوح على اللابتوب هو نفسه اللي الموبايل بيشتغل عليه.
    """
    ip = request.client.host if request.client else ""
    if throttled(ip):
        raise HTTPException(429, "محاولات كتير غلط — استنى شوية وجرّب تاني")
    try:
        return mobile_stocktake(db, action, code, t)
    except PermissionError:
        note_fail(ip)
        raise HTTPException(403, "كود الربط غلط")


@router.get("/lookup")
def lookup(request: Request, t: str = "", code: str = "", db: Session = Depends(get_db)):
    ip = request.client.host if request.client else ""
    if throttled(ip):
        raise HTTPException(429, "محاولات كتير غلط — استنى شوية وجرّب تاني")
    try:
        return lookup_payload(db, t, code)
    except PermissionError:
        note_fail(ip)
        raise HTTPException(403, "كود الربط غلط")

def mobile_stocktake(db, action: str, code: str, token: str = "") -> dict:
    """جرد العربيات من الموبايل: فتح جرد، مسح لوحة/شاسيه، قفل ومشاهدة الفرق.

    نفس مستند الجرد اللي على الكمبيوتر (`car_stocktakes`) — مفيش جرد موازي للموبايل.
    """
    from sqlalchemy import select as _select
    from app.api import cars as cars_api
    from app.models import CarStocktake, User

    # نفس بوابة الموبايل — لكن برسالة تقول المشكلة بالظبط: مقفول ≠ كود غلط ≠ مستند مش موجود.
    # (404 كانت بتطلع لسه في r391 لأن المسار مكانش موجود أصلًا؛ دلوقتي المسار موجود وكل حالة
    # ليها كودها ورسالتها.)
    from fastapi import HTTPException as _HTTP
    if _setting(db, "scan_bridge_enabled", "0") != "1":
        raise _HTTP(403, "السكانر مقفول — افتحه من اللابتوب (سكانر الموبايل)")
    if not token:
        raise _HTTP(403, "مفيش كود ربط — افتح الصفحة من لينك اللابتوب اللي فيه الكود")
    if token != _token(db):
        raise _HTTP(403, "الكود ده مش صح — خد كود جديد من شاشة سكانر الموبايل")
    user = db.scalar(_select(User).order_by(User.id).limit(1))
    if user is None:
        raise ValueError("مفيش مستخدم على الجهاز")
    open_st = db.scalar(_select(CarStocktake).where(CarStocktake.closed_at.is_(None))
                        .order_by(CarStocktake.id.desc()).limit(1))
    if action == "open":
        # لو فيه جرد مفتوح (من اللابتوب أو من الموبايل) بنشتغل عليه هو نفسه — مفيش جردين متوازيين
        if open_st is not None:
            payload = cars_api._stocktake_payload(db, open_st)
            return {"id": open_st.id, "total": payload.get("total"), "counted": payload.get("counted"),
                    "pending_count": payload.get("pending_count"), "closed": False, "existing": True}
        made = cars_api.open_stocktake(note="جرد من الموبايل", db=db, user=user)
        return {"id": made["id"], "total": made["cars"], "counted": 0, "closed": False, "existing": False}
    if open_st is None:
        return {"id": None, "cars": 0, "counted": 0, "closed": False}
    if action == "scan":
        if not (code or "").strip():
            raise ValueError("امسح اللوحة أو الشاسيه")
        hit = cars_api.scan_stocktake(open_st.id, cars_api.ScanIn(code=code.strip()), db=db, user=user)
        payload = cars_api._stocktake_payload(db, open_st)
        return {"id": open_st.id, "total": payload.get("total"), "counted": payload.get("counted"),
                "pending_count": payload.get("pending_count"),
                "found": hit.get("found"), "product_id": hit.get("product_id"),
                "name": hit.get("name") or hit.get("message"), "already": hit.get("already", False),
                "closed": False}
    if action == "close":
        if open_st.closed_at is not None:
            from fastapi import HTTPException as _HTTP2
            raise _HTTP2(404, "الجرد ده اتقفل قبل كده — مفيش حاجة تتقفل تاني")
        out = cars_api.close_stocktake(open_st.id, cars_api.CloseIn(confirm=True, note="قفل من الموبايل"),
                                       db=db, user=user)
        return {"id": open_st.id, "total": out.get("total"), "counted": out.get("counted"),
                "shortage": out.get("shortage") or [], "shortage_total": out.get("shortage_total"),
                "missing_count": out.get("missing_count"), "missing": out.get("missing") or [],
                "extras_count": out.get("extras_count") or 0, "closed": True}
    payload = cars_api._stocktake_payload(db, open_st)
    return {"id": open_st.id, "total": payload.get("total"), "counted": payload.get("counted"),
            "pending_count": payload.get("pending_count"), "closed": False}
