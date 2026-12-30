"""Tailscale as the phone's door: one https name that does not depend on the shop network.

The local link dies on a network that hands out duplicated addresses, and a Cloudflare quick tunnel
needs a working outbound connection. Tailscale sits between the two: the laptop and the phone join
the same private network, `tailscale serve` puts a real certificate on the machine's own name, and
the phone opens https://<name>.ts.net/scan from anywhere the Tailscale app is running.

Nothing here opens a port to the shop network: `tailscale serve` proxies from inside the machine to
127.0.0.1, so the door only has to listen on loopback for it.
"""
from __future__ import annotations

import json
import re
import os
import shutil
import subprocess
import threading
import time

WIN = os.name == "nt"
NO_WINDOW = 0x08000000 if WIN else 0
WIN_PATHS = (r"C:\Program Files\Tailscale\tailscale.exe",
             r"C:\Program Files (x86)\Tailscale\tailscale.exe")
NIX_PATHS = ("/usr/bin/tailscale", "/usr/local/bin/tailscale", "/opt/homebrew/bin/tailscale",
             "/Applications/Tailscale.app/Contents/MacOS/Tailscale")

_lock = threading.Lock()      # guards the published state only
_busy = threading.Lock()      # one refresh at a time, never while a request is waiting on state
_state = {"state": "idle", "url": "", "dns": "", "error": "", "installed": False,
          "exe": "", "port": 0, "at": 0.0, "self_ok": None, "raw_error": "", "fail": {}}

# Funnel is the public one: same machine name, but open to any phone with no app and no account.
_funnel = {"state": "idle", "url": "", "error": "", "enable_url": "", "raw": "", "at": 0.0, "fail": {}}
_started = False
_started_lock = threading.Lock()


def exe() -> str:
    """The real path of the Tailscale command: the Windows install location first, then PATH."""
    for p in WIN_PATHS + NIX_PATHS:
        if os.path.isfile(p):
            return p
    return shutil.which("tailscale") or ""


def _run(args: list[str], timeout: int = 25) -> tuple[int, str, str]:
    path = exe()
    if not path:
        return 127, "", "tailscale مش متثبت"
    try:
        r = subprocess.run([path, *args], capture_output=True, text=True, timeout=timeout,
                           creationflags=NO_WINDOW)
        return r.returncode, r.stdout or "", r.stderr or ""
    except Exception as e:
        return 1, "", str(e)


def _door_port() -> int:
    """The port the app is really serving the web UI from — proven, never guessed.

    A funnel or serve call must name the port that answers with Mahal itself. An ephemeral port
    that happens to be listening (a reduced door, a leftover process, Intel AMT) is refused, so the
    public link can never point at something that is not the app.
    """
    from app.services import phone_door, tunnel
    cands: list[int] = []
    for get in (lambda: int(tunnel.web_port() or 0), lambda: int(phone_door.web_port() or 0),
                lambda: int(os.environ.get("MAM_WEB_PORT") or 0)):
        try:
            cands.append(get())
        except Exception:
            pass
    seen: set[int] = set()
    for cand in cands:
        if not cand or cand in seen or not (0 < cand < 65536):
            continue
        seen.add(cand)
        if phone_door.is_mahal(cand):
            return cand
    return 0


def whoami() -> dict:
    """The name this machine has on the tailnet, and whether the app is actually connected."""
    code, out, err = _run(["status", "--json"], timeout=20)
    if code != 0:
        msg = (err or out).strip().splitlines()
        return {"ok": False, "dns": "", "backend": "", "error": (msg[0] if msg else "tailscale مش رادّ")[:200]}
    try:
        j = json.loads(out)
    except Exception:
        return {"ok": False, "dns": "", "backend": "", "error": "رد tailscale مش مفهوم"}
    me = j.get("Self") or {}
    dns = str(me.get("DNSName") or "").rstrip(".")
    backend = str(j.get("BackendState") or "")
    return {"ok": bool(dns) and backend == "Running", "dns": dns, "backend": backend,
            "error": "" if backend == "Running" else plain_error("Tailscale مش شغال (" + (backend or "Stopped") + ")")}


def plain_error(text: str) -> str:
    """Tailscale's own words, turned into one Arabic line he can act on."""
    low = (text or "").lower()
    if "access is denied" in low or "access denied" in low or "permission" in low or "elevat" in low:
        return "Tailscale محتاج صلاحية مسؤول (Administrator) — اقفل البرنامج وافتحه بـRun as administrator مرة واحدة."
    if "https" in low and ("enable" in low or "cert" in low):
        return "HTTPS مش مفعّل في حساب Tailscale — من لوحة Tailscale: DNS ← HTTPS Certificates، وبعدين «تحقّق تاني»."
    if "not logged in" in low or "logged out" in low or "needslogin" in low:
        return "Tailscale مش مسجّل دخول — افتح تطبيق Tailscale وسجّل بنفس الحساب."
    if "already" in low or "exists" in low:
        return "اللينك ده متظبط قبل كده — اقفل اللينك الأول (اقفل اللينك) وبعدين جرّب تاني."
    if "serve" in low and "not" in low:
        return "tailscale serve مش راضي يشتغل: " + (text or "")[:160]
    return (text or "Tailscale مش رادرّ").strip().splitlines()[0][:200]


def _serve(port: int) -> tuple[bool, str]:
    """Point the machine's own https name at the door. --bg keeps it after this app exits."""
    code, out, err = _run(["serve", "--bg", "--https=443", "http://127.0.0.1:%d" % port], timeout=45)
    text = (err or out).strip()
    if code == 0:
        return True, ""
    return False, (text.splitlines()[-1] if text else "tailscale serve فشل (كود %d)" % code)[:300]


def _publish(**kw) -> dict:
    with _lock:
        _state.update(kw)
        _state["at"] = time.time()
        return dict(_state)


ENABLE_RE = None


def _enable_url(text: str) -> str:
    """Tailscale answers a disabled funnel with a one-time link to switch it on. We hand that link
    to him as a button, never as a command to type."""
    global ENABLE_RE
    if ENABLE_RE is None:
        ENABLE_RE = re.compile(r"https://login\.tailscale\.com/\S+")
    m = ENABLE_RE.search(text or "")
    return m.group(0).rstrip(".,)") if m else ""


def funnel_snapshot() -> dict:
    with _lock:
        return dict(_funnel)



def _failinfo(stage: str, cmd: str, code: int, stderr: str) -> dict:
    """Everything he would have to type by hand to tell us why: the exact command, its exit code
    and the words Tailscale printed. The card copies this block in one tap."""
    return {"stage": stage, "cmd": cmd, "code": int(code),
            "stderr": (stderr or "").strip()[:1200], "at": time.strftime("%Y-%m-%d %H:%M:%S")}


def failinfo(state: dict | None = None) -> dict:
    with _lock:
        f = (_funnel if state is None else state).get("fail") or {}
        return dict(f) if f else {}


def _publish_funnel(**kw) -> dict:
    with _lock:
        _funnel.update(kw)
        _funnel["at"] = time.time()
        return dict(_funnel)


def serve_off() -> dict:
    """«اقفل اللينك» for the private name: stop serving the app on the tailnet."""
    if not exe():
        return _publish(state="absent", url="", error="Tailscale مش متثبت", enable_url="")
    _run(["serve", "--https=443", "off"], timeout=30)
    return _publish(state="off", url="", error="", self_ok=None)


def serve_state() -> dict:
    """What Tailscale says is actually serving right now — the truth, not what we asked for."""
    code, out, err = _run(["serve", "status", "--json"], timeout=20)
    if code != 0:
        return {"on": False, "funnel": False, "raw": ((err or out) or "").strip()[:200]}
    try:
        j = json.loads(out or "{}")
    except Exception:
        return {"on": False, "funnel": False, "raw": (out or "").strip()[:200]}
    web = j.get("Web") or {}
    allow = j.get("AllowFunnel") or {}
    funnel = False
    if isinstance(allow, dict):
        funnel = any(bool(v) for v in allow.values())
    elif isinstance(allow, list):
        funnel = bool(allow)
    return {"on": bool(web), "funnel": funnel, "raw": ""}


def _serve_off_quiet() -> None:
    _run(["serve", "--https=443", "off"], timeout=30)



def funnel_status() -> tuple[bool, str, str]:
    """Ask Tailscale, fast, whether the funnel is enabled for this tailnet.

    Returns (enabled, text, enable_url). The command itself is the one that hangs on a tailnet
    where the funnel was never switched on, so it is never called before this check.
    """
    code, out, err = _run(["funnel", "status"], timeout=10)
    text = ((out or "") + "\n" + (err or "")).strip()
    low = text.lower()
    link = _enable_url(text)
    if link:
        return False, text, link
    if "not enabled" in low or "disabled" in low:
        return False, text, ""
    return code == 0, text, ""


def funnel_on(port: int | None = None) -> dict:
    """«عام»: a clean handover — free 443 from serve, start the funnel, then read it back."""
    port = port or _door_port()
    if not exe():
        return _publish_funnel(state="absent", url="", error="Tailscale مش متثبت", enable_url="",
                               fail=_failinfo("install", "tailscale", 127, "tailscale not installed"))
    me = whoami()
    if not me["ok"]:
        return _publish_funnel(state="failed", url="", error=me.get("error") or "", enable_url="",
                               fail=_failinfo("status", "tailscale status --json", 0, me.get("error") or ""))
    if not port:
        return _publish_funnel(state="failed", url="", error="بورت البرنامج لسه مش قايم", enable_url="",
                               fail=_failinfo("port", "", 0, "web port unknown"))
    target = "http://127.0.0.1:%d" % port
    cmd = "tailscale funnel --bg --https=443 " + target
    # 0) ask first: on a tailnet where the funnel was never enabled the command hangs until it is
    #    killed, so it is not called at all — the enable link goes straight to him instead.
    enabled, ftext, link = funnel_status()
    if not enabled:
        _publish(state="ready" if serve_state()["on"] else "failed",
                 url=("https://%s" % me["dns"]) if serve_state()["on"] and me.get("dns") else "",
                 error="", self_ok=None)
        if link:
            return _publish_funnel(state="needs_enable", url="", enable_url=link, raw=ftext[:400],
                                   error="فعّل الـFunnel من الصفحة اللي هتفتح، وبعدين دوس «عام» تاني",
                                   fail=_failinfo("needs_enable", "tailscale funnel status", 0, ftext))
        return _publish_funnel(state="failed", url="", enable_url="", raw=ftext[:400],
                               error="الـFunnel مش مفعّل لحساب Tailscale ده",
                               fail=_failinfo("funnel_status", "tailscale funnel status", 0, ftext))
    # 1) free the port: serve cannot keep 443 while the funnel binds it
    _serve_off_quiet()
    # 2) start the funnel, with a hard timeout so a hang is a failure, not a frozen button
    code, out, err = _run(["funnel", "--bg", "--https=443", target], timeout=25)
    if code != 0 and "timed out" in ((err or "") + (out or "")).lower():
        code, out, err = _run(["funnel", "--yes", "--bg", "--https=443", target], timeout=25)
        cmd = "tailscale funnel --yes --bg --https=443 " + target
    text = ((err or "") + "\n" + (out or "")).strip()
    # 3) read back what Tailscale really did
    st = serve_state()
    if st["funnel"]:
        url = ("https://%s" % me["dns"]) if me.get("dns") else ""
        _publish(state="off", url="", error="", self_ok=None)  # serve itself is off now
        return _publish_funnel(state="ready", url=url, error="", enable_url="", raw=text[:200], port=port)
    link = _enable_url(text)
    if link:
        # Tailscale wants the one-time switch flipped; put the private link back so he keeps one.
        _run(["serve", "--bg", "--https=443", target], timeout=45)
        return _publish_funnel(state="needs_enable", url="", enable_url=link, raw=text[:400],
                               error="فعّل الـFunnel من الصفحة اللي هتفتح، وبعدين دوس «عام» تاني",
                               fail=_failinfo("needs_enable", cmd, code, text))
    # Failed: restore the private link so he is never left without a working one.
    _run(["serve", "--bg", "--https=443", target], timeout=45)
    _publish(state="ready" if serve_state()["on"] else "failed",
             url=("https://%s" % me["dns"]) if serve_state()["on"] and me.get("dns") else "",
             error="", self_ok=None)
    return _publish_funnel(state="failed", url="", enable_url="", raw=text[:400],
                           error=plain_error(text) or "الـfunnel مش راضي يقوم",
                           fail=_failinfo("funnel", cmd, code, text))


def _funnel_on_unused(port: int | None = None) -> dict:
    """«لينك العامل»: publish the app port to the internet through Tailscale's own funnel."""
    port = port or _door_port()
    if not exe():
        return _publish_funnel(state="absent", url="", error="Tailscale مش متثبت", enable_url="")
    me = whoami()
    if not me["ok"]:
        return _publish_funnel(state="failed", url="", error=me.get("error") or "", enable_url="")
    if not port:
        return _publish_funnel(state="failed", url="", error="بورت البرنامج لسه مش قايم", enable_url="")
    code, out, err = _run(["funnel", "--bg", "--https=443", "http://127.0.0.1:%d" % port], timeout=45)
    text = ((err or "") + "\n" + (out or "")).strip()
    if code != 0:
        link = _enable_url(text)
        if link:
            return _publish_funnel(state="needs_enable", url="", enable_url=link, raw=text[:400],
                                   error="اللينك العام محتاج تفعيل مرة واحدة من حساب Tailscale")
        return _publish_funnel(state="failed", url="", enable_url="", raw=text[:400],
                               error=plain_error(text))
    url = ("https://%s" % me["dns"]) if me.get("dns") else ""
    return _publish_funnel(state="ready", url=url, error="", enable_url="", raw=text[:200])


def serve_on(port: int | None = None) -> dict:
    """«خاص»: a clean handover the other way — drop the funnel, then serve the app."""
    port = port or _door_port()
    if not exe():
        return _publish(state="absent", url="", error="Tailscale مش متثبت", self_ok=None,
                        fail=_failinfo("install", "tailscale", 127, "tailscale not installed"))
    me = whoami()
    if not me["ok"]:
        return _publish(state="failed", url="", error=me.get("error") or "", self_ok=None,
                        fail=_failinfo("status", "tailscale status --json", 0, me.get("error") or ""))
    if not port:
        return _publish(state="failed", url="", error="بورت البرنامج لسه مش قايم", self_ok=None,
                        fail=_failinfo("port", "", 0, "web port unknown"))
    _run(["funnel", "--https=443", "off"], timeout=30)
    _publish_funnel(state="off", url="", error="", enable_url="")
    ok, err = _serve(port)
    st = serve_state()
    if not ok or not st["on"]:
        return _publish(state="failed", url="", error=plain_error(err or st.get("raw") or ""),
                        self_ok=None,
                        fail=_failinfo("serve", "tailscale serve --bg --https=443 " + target,
                                      0 if ok else 1, err or st.get("raw") or ""))
    url = "https://%s" % me["dns"]
    return _publish(state="ready", url=url, error="", self_ok=self_test(url + "/login"))


def funnel_off() -> dict:
    """«اقفل اللينك العام»: nothing of this app answers the internet afterwards."""
    if not exe():
        return _publish_funnel(state="absent", url="", error="Tailscale مش متثبت", enable_url="")
    code, out, err = _run(["funnel", "--https=443", "off"], timeout=30)
    if code != 0:
        code2, out2, err2 = _run(["funnel", "reset"], timeout=30)
        if code2 != 0:
            return _publish_funnel(state="failed", url="",
                                   error=plain_error(err2 or err or "")[:200], enable_url="")
    return _publish_funnel(state="off", url="", error="", enable_url="")


def self_test(url: str, timeout: float = 12.0) -> bool | None:
    """Open our own permanent address and see if Mahal comes back. None = could not ask."""
    if not url:
        return None
    import ssl
    import urllib.request
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mahal self test"})
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            body = r.read(20000).decode("utf-8", "ignore").lower()
            return "mahal" in body
    except Exception:
        return False


def refresh(port: int | None = None) -> dict:
    """Ask Tailscale again: is it installed, is it connected, and is the door served on it?"""
    port = port or _door_port()
    if not _busy.acquire(blocking=False):
        # A refresh is already running; it will publish. Never make a request wait on a process.
        return snapshot()
    try:
        return _refresh_locked(port)
    finally:
        _busy.release()


def _refresh_locked(port: int) -> dict:
    if True:
        if not exe():
            return _publish(state="absent", installed=False, url="", dns="", error="", exe="",
                            port=port)
        me = whoami()
        if not me["ok"]:
            return _publish(state="failed", installed=True, url="", dns=me.get("dns") or "",
                            error=me.get("error") or "", exe=exe(), port=port)
        if not port:
            return _publish(state="failed", installed=True, dns=me["dns"], url="",
                            error="الباب المحلي لسه مش قايم", exe=exe(), port=0)
        ok, err = _serve(port)
        if not ok:
            return _publish(state="failed", installed=True, dns=me["dns"], url="", error=plain_error(err),
                            raw_error=err[:300], self_ok=None, exe=exe(), port=port)
        url = "https://%s" % me["dns"]
        # The truth on his screen: does that address really serve this app right now?
        good = self_test(url + "/login")
        return _publish(state="ready", installed=True, dns=me["dns"], url=url, error="",
                        self_ok=good, exe=exe(), port=port)


def snapshot() -> dict:
    """What the card shows. Cheap: the work happens on the background thread, not on a request."""
    with _lock:
        return dict(_state)


def _loop() -> None:
    while True:
        try:
            port = _door_port()
            cur = snapshot()
            _fn = funnel_snapshot()
            if _fn.get("state") == "ready":
                # The public link is the one serving. If the app came up on another port (the
                # desktop shell may pick one), the link would point at nothing: re-point it.
                if port and int(_fn.get("port") or 0) not in (0, port):
                    funnel_on(port)
                time.sleep(45)
                continue
            if cur.get("state") == "off":
                # He closed the private link on purpose: leave it closed until he asks again.
                time.sleep(45)
                continue
            # Re-check when nothing is up yet, when the door moved, or every ten minutes to keep
            # the certificate and the name honest.
            if port and (cur.get("state") != "ready" or cur.get("port") != port
                         or time.time() - float(cur.get("at") or 0) > 600):
                refresh(port)
        except Exception:
            pass
        time.sleep(45)


def start() -> None:
    global _started
    with _started_lock:
        if _started or os.environ.get("MAM_TAILSCALE", "1") == "0":
            return
        _started = True
    threading.Thread(target=_loop, daemon=True).start()


def stop() -> None:
    """Nothing to kill: serve runs inside the Tailscale service, not as our child."""
    return
