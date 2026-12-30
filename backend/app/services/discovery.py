"""Discovery: a showroom PC finds the laptop that holds the data without anyone typing an address.

The laptop listens on one UDP port. Any PC on the same Wi-Fi sends a short probe; the laptop
answers with the address its web server is really serving on, so the join script can write it
down and build the «محل» icon. Nothing leaves the local network and the answer carries no
secret: it is the same address the phone scanner QR already shows.
"""
from __future__ import annotations

import json
import socket
import threading
import time

PORT = 47823
PROBE = b"MAHAL?"
_LOCK = threading.Lock()
_STATE: dict = {"running": False, "port": PORT, "error": ""}


def _answer() -> dict:
    """What we tell a joining PC: the address of the desktop app itself (the web server).

    الباب اللي الموبايل بيستخدمه (8791) بيخدم /scan بس، فمش هو العنوان اللي جهاز تاني يفتح عليه
    البرنامج. العنوان هنا هو سيرفر الواجهة نفسه، واللي بيسمع على الشبكة كلها.
    """
    url = ""
    port = 0
    ip = ""
    try:
        from app.services.phone_door import local_ipv4s
        ips = local_ipv4s()
        ip = ips[0] if ips else ""
    except Exception:
        ip = ""
    try:
        from app.api.scan_bridge import real_port
        port = int(real_port() or 0)
    except Exception:
        port = 0
    if port and ip:
        url = f"http://{ip}:{port}"
    if not url:
        try:
            from app.api.scan_bridge import real_port
            port = int(real_port() or 0)
        except Exception:
            port = 0
        if not port:
            port = 8791
        try:
            from app.services.phone_door import local_ipv4s
            ips = local_ipv4s()
            if ips:
                url = f"http://{ips[0]}:{port}"
        except Exception:
            pass
    try:
        host = socket.gethostname()
    except Exception:
        host = ""
    return {"app": "mahal", "version": 1, "url": url, "port": port, "host": host,
            # الدور: كل جهاز بيرد على الاستكشاف بيقول إنه رئيسي — عشان لو اتنين اشتغلوا
            # كرئيسي في نفس الشبكة، كل واحد يشوف التاني ويحذّر المستخدم.
            "role": "server"}


def _serve(sock: socket.socket) -> None:
    while _STATE.get("running"):
        try:
            data, addr = sock.recvfrom(512)
        except socket.timeout:
            continue          # مفيش حد بيسأل دلوقتي — بنفضل سامعين
        except OSError:
            break
        except Exception:
            continue
        if not data.startswith(PROBE):
            continue
        try:
            sock.sendto(json.dumps(_answer(), ensure_ascii=False).encode("utf-8"), addr)
        except Exception:
            continue


def start() -> dict:
    """Start answering probes. Safe to call more than once; a busy port just means it is running."""
    with _LOCK:
        if _STATE.get("running"):
            return dict(_STATE)
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            except Exception:
                pass
            sock.bind(("0.0.0.0", PORT))
            sock.settimeout(1.0)
        except Exception as e:
            _STATE.update({"running": False, "error": str(e)})
            return dict(_STATE)
        _STATE.update({"running": True, "error": ""})
        threading.Thread(target=_serve, args=(sock,), name="mahal-discovery", daemon=True).start()
        watch_peers()
        return dict(_STATE)


def status() -> dict:
    return dict(_STATE)


def scan_peers(timeout: float = 1.5) -> list[dict]:
    """كل الأجهزة اللي ردت على الاستكشاف — من غيرنا. الرئيسي التاني = خطر بيانات مزدوجة."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(0.5)
    found: dict[str, dict] = {}
    try:
        for t in _targets():
            try:
                s.sendto(PROBE, (t, PORT))
            except Exception:
                continue
        end = time.time() + timeout
        while time.time() < end:
            try:
                data, addr = s.recvfrom(2048)
            except socket.timeout:
                continue
            try:
                j = json.loads(data.decode("utf-8"))
            except Exception:
                continue
            if j.get("app") != "mahal":
                continue
            ip = (addr[0] or "").strip()
            mine = _answer()
            if j.get("port") == mine.get("port") and ip in ("127.0.0.1",) or (j.get("url") == mine.get("url")):
                continue          # ده احنا
            found[ip or j.get("url") or ""] = {"ip": ip, "host": j.get("host") or "",
                                               "url": j.get("url") or "", "port": j.get("port") or 0}
    finally:
        s.close()
    return list(found.values())


def watch_peers(every: float = 25.0) -> None:
    """مراقبة مستمرة: أي جهاز رئيسي تاني على نفس الشبكة بيظهر في الحالة."""
    def run():
        while _STATE.get("running"):
            try:
                _STATE["peers"] = scan_peers()
            except Exception:
                pass
            time.sleep(max(5.0, every))
    threading.Thread(target=run, name="mahal-discovery-peers", daemon=True).start()


def _targets() -> list[str]:
    """Everywhere a probe could land: the broadcast address, loopback, and each own address."""
    out = ["255.255.255.255", "127.0.0.1"]
    try:
        from app.services.phone_door import local_ipv4s
        for ip in local_ipv4s():
            out.append(ip)
            parts = ip.split(".")
            if len(parts) == 4:
                out.append(".".join(parts[:3] + ["255"]))
    except Exception:
        pass
    return list(dict.fromkeys(out))


def probe(timeout: float = 2.0) -> dict | None:
    """Client side, used by tests and by anything that wants to find the laptop from Python."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(0.6)
    try:
        for t in _targets():
            try:
                s.sendto(PROBE, (t, PORT))
            except Exception:
                continue
        end = time.time() + timeout
        while time.time() < end:
            try:
                data, _ = s.recvfrom(2048)
            except socket.timeout:
                break
            try:
                j = json.loads(data.decode("utf-8"))
            except Exception:
                continue
            if j.get("app") == "mahal":
                return j
    finally:
        s.close()
    return None
