"""One fixed door on the shop network for the phone page.

The desktop shell picks a fresh port for the web server on every launch, which would change the
phone's link every day and force a new scan. This door is the answer: the backend itself listens on
one saved port (56100 unless that is busy) and forwards only the handful of addresses the phone page
needs to the web server's current port. The phone's link then stays the same for as long as the
laptop keeps its address from the router.

Nothing else is forwarded: the ERP's own screens and API are not reachable through this door.
"""
from __future__ import annotations

import http.client
import json
import os
import socket
import subprocess
import threading
import time
import socketserver
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT_PORT = int(os.environ.get("MAM_PHONE_PORT") or "56100")
WEB_PORT_ENV = int(os.environ.get("MAM_WEB_PORT", "3041"))

# The only addresses the phone page asks for: the page, its scripts and styles, its icons, its
# manifest, and the three scanner calls. Everything else answers 404 here.
ALLOWED = ("/scan", "/api/scan/", "/_next/", "/scan-icon-", "/manifest.webmanifest",
           "/scan/manifest.webmanifest", "/favicon.ico")
DROP_HEADERS = {"connection", "keep-alive", "transfer-encoding", "content-length", "host",
                "proxy-connection", "upgrade"}

_state: dict = {"port": 0, "stable": True, "web_port": 0, "error": ""}
_server: ThreadingHTTPServer | None = None


def state_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "mam-erp-desktop")


def _shell_state() -> dict:
    try:
        with open(os.path.join(state_dir(), "shell-state.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _answers(port: int) -> bool:
    """Is a web server listening there? Any HTTP answer counts: a 404 or a redirect still means
    Next is up, and only a refused or silent port means it is not."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=4) as s:
            s.sendall(b"GET /scan HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
            head = s.recv(64)
            return b"HTTP/" in head
    except Exception:
        return False


def is_mahal(port: int) -> bool:
    """Does this port serve OUR app? Anything else answering HTTP there (Intel AMT's 404 page is
    the one that bit us) is not the web server and must never be handed to a tunnel or a link."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=3) as s:
            s.sendall(b"GET /login HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
            data = b""
            while len(data) < 8000:
                chunk = s.recv(4096)
                if not chunk:
                    break
                data += chunk
    except Exception:
        return False
    head, _, body = data.partition(b"\r\n\r\n")
    if b" 200 " not in head.split(b"\r\n", 1)[0]:
        return False
    return b"mahal" in body.lower()


def _port_from_webport_file() -> int:
    """The file the desktop shell writes first, before anything else: web-port.txt."""
    try:
        with open(os.path.join(state_dir(), "web-port.txt"), encoding="utf-8") as f:
            n = int(f.read().strip())
        return n if 0 < n < 65536 else 0
    except Exception:
        return 0


def _port_from_log() -> int:
    import re
    try:
        with open(os.path.join(state_dir(), "logs", "app.log"), encoding="utf-8", errors="ignore") as f:
            hits = re.findall(r"web port \(real\):\s*(\d+)", f.read())
        return int(hits[-1]) if hits else 0
    except Exception:
        return 0


def _listening_ports() -> list[int]:
    """Every port something is listening on locally, as a last resort when no file names the web
    server's port. Windows answers through netstat, Linux through /proc."""
    ports: list[int] = []
    try:
        if os.name == "nt":
            out = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True,
                                 timeout=20, creationflags=0x08000000).stdout
            for line in out.splitlines():
                f = line.split()
                if len(f) >= 4 and f[3].upper() == "LISTENING" and (f[1].startswith("127.0.0.1")
                                                                   or f[1].startswith("0.0.0.0")):
                    try:
                        ports.append(int(f[1].rsplit(":", 1)[1]))
                    except Exception:
                        pass
        else:
            for name in ("/proc/net/tcp", "/proc/net/tcp6"):
                try:
                    with open(name, encoding="utf-8") as f:
                        for line in f.read().splitlines()[1:]:
                            parts = line.split()
                            if len(parts) > 3 and parts[3] == "0A":
                                ports.append(int(parts[1].rsplit(":", 1)[1], 16))
                except Exception:
                    pass
    except Exception:
        pass
    return sorted(set(ports))


_last_good = {"port": 0}


def web_port() -> int:
    """The web server's live port. The shell may pick a new one on every launch, so this is read
    again on every request — never cached as a constant — and only a port that answers counts."""
    cands = [int(os.environ.get("MAM_WEB_PORT") or 0), _port_from_webport_file(),
             int(_shell_state().get("web_port") or 0), _port_from_log(), _last_good["port"],
             WEB_PORT_ENV]
    seen = set()
    for cand in cands:
        if not cand or cand in seen or not (0 < cand < 65536):
            continue
        seen.add(cand)
        if is_mahal(cand):
            _last_good["port"] = cand
            return cand
    # Nothing on file told the truth: ask the machine itself which ports are open and knock on each.
    for cand in _listening_ports():
        if cand in seen or not (0 < cand < 65536) or cand in (port(), 8031):
            continue
        seen.add(cand)
        if is_mahal(cand):
            _last_good["port"] = cand
            return cand
    return 0


def _port_is_free(port: int) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", port))
        return True
    except Exception:
        return False


MARKER_PATH = "/__mahal"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "MahalDoor"

    def log_message(self, *a):  # no noisy console in a desktop app
        pass

    def _identity(self) -> None:
        """Proof that this port is our door and not some other program on the laptop."""
        body = json.dumps({"mahal": "door", "port": self.server.server_address[1]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _allowed(self) -> bool:
        p = self.path.split("?", 1)[0]
        return any(p == a or p.startswith(a) for a in ALLOWED)

    def _forward(self, method: str) -> None:
        if self.path.split("?", 1)[0] == MARKER_PATH:
            self._identity()
            return
        if not self._allowed():
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        # The app may still be starting, or it may have just moved to a new port: wait a moment
        # before telling the phone anything, and never answer with a bare JSON error.
        target = 0
        for _ in range(12):
            target = web_port()
            if target:
                break
            time.sleep(0.5)
        if not target:
            self._waiting_page()
            return
        length = int(self.headers.get("content-length") or 0)
        payload = self.rfile.read(length) if length else None
        headers = {k: v for k, v in self.headers.items() if k.lower() not in DROP_HEADERS}
        conn = http.client.HTTPConnection("127.0.0.1", target, timeout=30)
        try:
            conn.request(method, self.path, body=payload, headers=headers)
            res = conn.getresponse()
            data = res.read()
            self.send_response(res.status)
            for k, v in res.getheaders():
                if k.lower() not in DROP_HEADERS:
                    self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if method != "HEAD":
                self.wfile.write(data)
        except Exception:
            body = b'{"detail":"the app did not answer"}'
            try:
                self.send_response(502)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except Exception:
                pass
        finally:
            conn.close()

    def _waiting_page(self) -> None:
        body = ("<!doctype html><html dir=\"rtl\" lang=\"ar\"><head><meta charset=\"utf-8\">"
                "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
                "<title>Mahal</title><style>body{background:#111112;color:#fff;font-family:"
                "Tahoma,Segoe UI,sans-serif;display:flex;align-items:center;justify-content:center;"
                "height:100vh;margin:0;text-align:center;padding:24px}div{max-width:420px}"
                "h1{font-size:19px;margin:0 0 10px}p{font-size:14px;line-height:2;color:#c9c9d1}"
                "</style></head><body><div><h1>البرنامج لسه بيفتح على اللابتوب</h1>"
                "<p>استنى ثانيتين وجرّب تاني. لو فضلت الصفحة دي، اتأكد إن البرنامج مفتوح على اللابتوب "
                "وإن السكانر مفتوح من الإعدادات.</p></div></body></html>").encode("utf-8")
        self.send_response(503)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._forward("GET")

    def do_HEAD(self):
        self._forward("HEAD")

    def do_POST(self):
        self._forward("POST")


class Door(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows SO_REUSEADDR lets a second program bind a port that is already taken (Intel AMT
    # does exactly that on 56100), so it is left off there and only used where it is needed.
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        # Windows: claim the port exclusively. If another program already holds it the bind fails
        # here, which is exactly what we want — no silent sharing with Intel AMT or anything else.
        if os.name == "nt":
            try:
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            except Exception:
                pass
        # Same as HTTPServer.server_bind without the reverse-DNS lookup, which can stall the start.
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = host
        self.server_port = port


def _saved_port() -> int:
    try:
        with open(os.path.join(state_dir(), "phone-door-port.txt"), encoding="utf-8") as f:
            n = int(f.read().strip())
        return n if 0 < n < 65536 else 0
    except Exception:
        return 0


def _save_port(port: int) -> None:
    try:
        with open(os.path.join(state_dir(), "phone-door-port.txt"), "w", encoding="utf-8") as f:
            f.write(str(port))
    except Exception:
        pass


def local_ipv4s() -> list[str]:
    """Every IPv4 address this machine answers on. The phone may use any of them, so the door has
    to be proven on all of them — a port held by another program on one address is not ours."""
    ips: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127."):
                ips.add(ip)
    except Exception:
        pass
    for probe in ("192.168.255.255", "10.255.255.255", "8.8.8.8"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.connect((probe, 9))
                ip = s.getsockname()[0]
            finally:
                s.close()
            if ip and not ip.startswith("127."):
                ips.add(ip)
        except Exception:
            pass
    return sorted(ips)


VIRTUAL_WORDS = ("vethernet", "docker", "wsl", "vmware", "virtualbox", "hyper-v", "hyperv",
                 "loopback", "tap", "tun", "vpn", "zerotier", "tailscale", "bluetooth", "npcap")


def _kind(name: str, desc: str = "") -> str:
    """What kind of connection this address sits on, so the card can say Wi-Fi or Ethernet and can
    keep the virtual adapters out of the way."""
    low = (name + " " + desc).lower()
    if any(w in low for w in VIRTUAL_WORDS):
        return "virtual"
    if any(w in low for w in ("wi-fi", "wifi", "wireless", "wlan")):
        return "wifi"
    if "ethernet" in low or low.startswith("eth") or " lan" in low:
        return "ethernet"
    return "other"


def _ps_json(script: str):
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                             capture_output=True, text=True, timeout=25, creationflags=0x08000000)
        txt = (out.stdout or "").strip()
        if not txt:
            return None
        data = json.loads(txt)
        return data if isinstance(data, list) else [data]
    except Exception:
        return None


def _win_ifaces() -> list[dict]:
    """Windows answers with the adapter's own name, its gateway and which one carries the default
    route — the three things that tell a stale address from the real Wi-Fi one."""
    script = (
        "$ErrorActionPreference='SilentlyContinue';"
        "$def=(Get-NetRoute -DestinationPrefix '0.0.0.0/0' | Sort-Object RouteMetric | "
        "Select-Object -First 1).InterfaceAlias;"
        "$rows=@();"
        "foreach($c in Get-NetIPConfiguration){"
        " foreach($a in $c.IPv4Address){"
        "  $rows += [pscustomobject]@{name=$c.InterfaceAlias;desc=$c.InterfaceDescription;"
        "ip=$a.IPAddress;prefix=$a.PrefixLength;"
        "gw=($c.IPv4DefaultGateway.NextHop -join ',');"
        "up=[bool]($c.NetAdapter.Status -eq 'Up');default=[bool]($c.InterfaceAlias -eq $def)}}}"
        "$rows | ConvertTo-Json -Compress")
    rows = _ps_json(script) or []
    out = []
    for r in rows:
        ip = str(r.get("ip") or "")
        if not ip or ip.startswith("127."):
            continue
        out.append({"ip": ip, "name": str(r.get("name") or ""), "desc": str(r.get("desc") or ""),
                    "gw": str(r.get("gw") or ""), "prefix": int(r.get("prefix") or 0),
                    "up": bool(r.get("up")), "default": bool(r.get("default")),
                    "kind": _kind(str(r.get("name") or ""), str(r.get("desc") or ""))})
    return out


def _nix_ifaces() -> list[dict]:
    rows: list[dict] = []
    gw_by_dev: dict[str, str] = {}
    try:
        rt = subprocess.run(["ip", "route", "show", "default"], capture_output=True, text=True,
                            timeout=10).stdout
        for line in rt.splitlines():
            f = line.split()
            if "dev" in f:
                dev = f[f.index("dev") + 1]
                gw = f[f.index("via") + 1] if "via" in f else ""
                gw_by_dev.setdefault(dev, gw)
    except Exception:
        pass
    try:
        out = subprocess.run(["ip", "-4", "-o", "addr", "show"], capture_output=True, text=True,
                             timeout=10).stdout
    except Exception:
        return rows
    for line in out.splitlines():
        f = line.split()
        if len(f) < 4 or "inet" not in f:
            continue
        dev = f[1]
        addr = f[f.index("inet") + 1]
        ip, _, plen = addr.partition("/")
        if not ip or ip.startswith("127."):
            continue
        rows.append({"ip": ip, "name": dev, "desc": dev, "gw": gw_by_dev.get(dev, ""),
                     "prefix": int(plen or 0), "up": True, "default": dev in gw_by_dev,
                     "kind": _kind(dev)})
    return rows


def _same_subnet(ip: str, gw: str, prefix: int = 0) -> bool:
    if not gw:
        return False
    try:
        a = [int(x) for x in ip.split(".")]
        b = [int(x) for x in gw.split(".")]
    except Exception:
        return False
    bits = prefix if 0 < prefix < 32 else 24
    mask = (0xFFFFFFFF << (32 - bits)) & 0xFFFFFFFF

    def n(o):
        return (o[0] << 24) | (o[1] << 16) | (o[2] << 8) | o[3]
    return (n(a) & mask) == (n(b) & mask)


def interfaces() -> list[dict]:
    """Every IPv4 address this machine holds, best first: the adapter with the default route and
    the address on the router's own subnet lead, and virtual or disconnected adapters are left out
    unless that would leave nothing at all."""
    rows = _win_ifaces() if os.name == "nt" else _nix_ifaces()
    if not rows:
        rows = [{"ip": ip, "name": "", "desc": "", "gw": "", "prefix": 0, "up": True,
                 "default": False, "kind": _kind("")} for ip in local_ipv4s()]
    keep = [r for r in rows
            if r["up"] and r["kind"] != "virtual" and not r["ip"].startswith("169.254.")]
    if not keep:
        keep = [r for r in rows if r["up"] and not r["ip"].startswith("169.254.")] or rows
    seen = set()
    uniq = []
    for r in keep:
        if r["ip"] in seen:
            continue
        seen.add(r["ip"])
        uniq.append(r)

    def rank(r):
        return (0 if r["default"] else 1,
                0 if _same_subnet(r["ip"], r["gw"], r["prefix"]) else 1,
                0 if r["kind"] == "wifi" else 1,
                r["ip"])
    uniq.sort(key=rank)
    for r in uniq:
        r["gw_ok"] = _same_subnet(r["ip"], r["gw"], r["prefix"])
    return uniq


def _ask(host: str, port: int) -> dict | None:
    """One question to one address, from a socket of its own bound to that same address — never
    from inside the listening socket, so a shared port cannot answer for itself."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as c:
            try:
                c.bind((host, 0))
            except Exception:
                pass
            c.settimeout(4)
            c.connect((host, port))
            c.sendall(("GET %s HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n"
                       % (MARKER_PATH, host)).encode())
            data = b""
            while len(data) < 400:
                chunk = c.recv(400)
                if not chunk:
                    break
                data += chunk
    except Exception:
        return None
    head, _, body = data.partition(b"\r\n\r\n")
    if b" 200 " not in head.split(b"\r\n", 1)[0]:
        return None
    try:
        return json.loads(body.decode("utf-8", "ignore"))
    except Exception:
        return None


def _is_ours(port: int) -> bool:
    """Only our own answer counts, and on every address this machine has: loopback plus each local
    IPv4. A page from another program, a 404, silence, or a wrong port number on any of them means
    the port is not ours — Windows lets a specific-address bind beat a wildcard one, which is how a
    port can look ours from inside and be someone else's from the network."""
    for host in ["127.0.0.1"] + local_ipv4s():
        got = _ask(host, port)
        if not got or got.get("mahal") != "door" or int(got.get("port") or 0) != port:
            return False
    return True


def _open_on(port: int) -> ThreadingHTTPServer | None:
    """Bind and prove it is really ours before anyone is told this is the door."""
    srv = None
    for attempt in range(6):  # a just-closed instance may still hold the port for a moment
        try:
            srv = Door(("0.0.0.0", port), Handler)
            break
        except Exception:
            srv = None
            if port == 0:
                break
            time.sleep(0.5)
    if srv is None:
        return None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    real = srv.server_address[1]
    if not _is_ours(real):
        try:
            srv.shutdown()
            srv.server_close()
        except Exception:
            pass
        return None
    return srv


def _serve() -> None:
    global _server, _state
    # 56100 is out for good: on this kind of laptop Intel AMT holds it on the network address, and a
    # wildcard bind can look successful from inside while the phone still reaches Intel.
    banned = {56100}
    # The port that worked last time first, then the usual suspects, then anything the OS gives.
    tries = [p for p in ([_saved_port(), DEFAULT_PORT] + [8791, 9123, 7345, 62100])
             if p and p not in banned]
    for p in tries:
        srv = _open_on(p)
        if srv is not None:
            _server = srv
            _state = {"port": p, "stable": True, "web_port": 0, "error": "", "net_ok": True}
            _save_port(p)
            return
    srv = _open_on(0)
    if srv is None:
        _state = {"port": 0, "stable": False, "web_port": 0, "error": "no free port"}
        return
    _server = srv
    _state = {"port": srv.server_address[1], "stable": False, "web_port": 0,
              "error": "every fixed port was taken"}


def start() -> None:
    if os.environ.get("MAM_DOOR", "1") == "0" or _state.get("port"):
        return
    threading.Thread(target=_serve, daemon=True).start()
    for _ in range(20):
        if _state.get("port"):
            break
        time.sleep(0.1)


def port() -> int:
    return int(_state.get("port") or 0)


def host_name() -> str:
    """The laptop's own name, as the phone could reach it through Bonjour: http://name.local:port."""
    try:
        n = socket.gethostname().split(".")[0].strip().lower()
        return "".join(ch for ch in n if ch.isalnum() or ch == "-")
    except Exception:
        return ""


def status() -> dict:
    return {"port": port(), "stable": bool(_state.get("stable")), "error": _state.get("error") or "",
            "web_port": web_port(), "host": host_name(), "lan_ips": local_ipv4s(),
            "ifaces": interfaces(), "net_ok": bool(_state.get("net_ok"))}
