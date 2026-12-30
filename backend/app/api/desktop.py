"""مفتاح تسريع كارت الشاشة على الجهاز.

الشِل (Electron) بيقرا hardware.json من مجلد بيانات البرنامج قبل ما يفتح النافذة:
لو المفتاح مش true، التسريع مقفول وكروم بيشتغل من غير GPU. الافتراضي مقفول لأن كروت
الشاشة القديمة/الافتراضية بتطلع «Failed to create GLES3 context» و«Network service crashed»
والشاشات بترعش. المفتاح هنا بس بيقرا ويكتب الملف — التغيير بيسري بعد ما البرنامج يتقفل ويتفتح.

لو البرنامج شغال من غير الشِل (تشغيل ويب)، مفيش ملف ومفيش إعداد: available=false.
"""
import json
import os
import socket
import subprocess
from pathlib import Path

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import require_permission
from app.models import User

router = APIRouter(tags=["desktop"])
SET_VIEW = require_permission("settings.view", unrestricted=True)
SET_UPDATE = require_permission("settings.update", unrestricted=True)

FILE_NAME = "hardware.json"
# مفتاح «افتح البرنامج لأجهزة الشبكة»: الملف ده هو اللي الشِل بيقراه قبل ما يفتح الباك اند والويب.
# مفيش ملف = مقفول = كل حاجة على 127.0.0.1 زي r323 بالحرف.
LAN_FILE = "lan-share.json"
LAN_RULE = "Mahal app"


class HardwareIn(BaseModel):
    hardware_acceleration: bool


def _folder() -> Path | None:
    """مجلد بيانات البرنامج زي ما الشِل بيبعته (MAM_APP_DATA). من غيره مفيش ملف نكتب فيه."""
    raw = (os.environ.get("MAM_APP_DATA") or "").strip()
    if not raw:
        return None
    p = Path(raw)
    try:
        p.mkdir(parents=True, exist_ok=True)
    except Exception:
        return None
    return p


def _read(folder: Path) -> bool:
    try:
        data = json.loads((folder / FILE_NAME).read_text(encoding="utf-8"))
        return bool(data.get("hardware_acceleration") is True)
    except Exception:
        return False


@router.get("/desktop/hardware")
def get_hardware(user: User = Depends(SET_VIEW)):
    folder = _folder()
    if folder is None:
        return {"available": False, "hardware_acceleration": False, "restart_required": False,
                "note": "البرنامج شغال من غير واجهة سطح المكتب — الإعداد ده للنسخة المثبتة."}
    return {"available": True, "hardware_acceleration": _read(folder), "restart_required": False}


@router.put("/desktop/hardware")
def set_hardware(data: HardwareIn, user: User = Depends(SET_UPDATE)):
    folder = _folder()
    if folder is None:
        return {"available": False, "saved": False, "restart_required": False}
    (folder / FILE_NAME).write_text(
        json.dumps({"hardware_acceleration": bool(data.hardware_acceleration)}, ensure_ascii=False),
        encoding="utf-8")
    return {"available": True, "saved": True, "restart_required": True,
            "hardware_acceleration": bool(data.hardware_acceleration)}


# ---------------------------------------------------------------- فتح البرنامج لأجهزة الشبكة


class LanShareIn(BaseModel):
    enabled: bool
    port: int | None = None


def _lan_read(folder: Path) -> dict:
    try:
        data = json.loads((folder / LAN_FILE).read_text(encoding="utf-8"))
        return {"enabled": data.get("enabled") is True, "port": int(data.get("port") or 0)}
    except Exception:
        return {"enabled": False, "port": 0}


def _lan_ip() -> str:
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
            return ""


def _firewall(port: int) -> dict:
    """قاعدة دخول واحدة للبورت، على الشبكة الخاصة بس ومن الشبكة المحلية بس. ويندوز فقط."""
    if os.name != "nt":
        return {"supported": False, "rule": None}
    script = (
        "$ErrorActionPreference='Stop'; "
        "$t = (netsh advfirewall firewall show rule name=\"" + LAN_RULE + "\" | Out-String); "
        "if ($t -notmatch \"" + LAN_RULE + "\") { netsh advfirewall firewall add rule name=\"" +
        LAN_RULE + "\" dir=in action=allow protocol=TCP localport=" + str(port) +
        " profile=any remoteip=LocalSubnet | Out-Null } else { "
        "netsh advfirewall firewall set rule name=\"" + LAN_RULE + "\" new localport=" + str(port) +
        " profile=any remoteip=LocalSubnet | Out-Null }"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                        "Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile','-Command'," +
                        json.dumps(script)],
                       capture_output=True, timeout=90,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", "name=" + LAN_RULE],
                             capture_output=True, text=True, timeout=30).stdout or ""
        return {"supported": True, "rule": LAN_RULE in out and "No rules match" not in out}
    except Exception as e:
        return {"supported": True, "rule": None, "error": str(e)[:200]}


def _listening(ip: str, port: int) -> bool:
    """الباب مفتوح ولا لأ: بنحاول نوصل من عنوان الشبكة نفسه — نفس اللي الموبايل بيعمله."""
    if not ip or not port:
        return False
    try:
        s = socket.create_connection((ip, int(port)), timeout=2.0)
        s.close()
        return True
    except Exception:
        return False


@router.get("/desktop/lan-share")
def get_lan_share(user: User = Depends(SET_VIEW)):
    folder = _folder()
    if folder is None:
        return {"available": False, "enabled": False, "url": "",
                "note": "البرنامج شغال من غير واجهة سطح المكتب — الإعداد ده للنسخة المثبتة."}
    data = _lan_read(folder)
    ip = _lan_ip()
    port = data["port"] or int(os.environ.get("MAM_WEB_PORT") or 0)
    listening = _listening(ip, port) if data["enabled"] else False
    fw = {"supported": os.name == "nt", "rule": None}
    if data["enabled"] and os.name == "nt":
        try:
            out = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", "name=" + LAN_RULE],
                                 capture_output=True, text=True, timeout=20).stdout or ""
            fw = {"supported": True, "rule": LAN_RULE in out and "No rules match" not in out}
        except Exception as e:
            fw = {"supported": True, "rule": None, "error": str(e)[:120]}
    return {"available": True, "enabled": bool(data["enabled"]), "ip": ip, "port": port,
            # اللينك بيتعرض بس لو الباب مفتوح فعلًا — لينك مش شغال أسوأ من مفيش لينك
            "listening": listening, "firewall": fw,
            "url": ("http://%s:%d/login" % (ip, port)) if (data["enabled"] and ip and port and listening) else "",
            "restart_required": bool(data["enabled"]) and not listening}


@router.put("/desktop/lan-share")
def set_lan_share(data: LanShareIn, user: User = Depends(SET_UPDATE)):
    folder = _folder()
    if folder is None:
        return {"available": False, "saved": False}
    old = _lan_read(folder)
    port = int(data.port or old["port"] or os.environ.get("MAM_WEB_PORT") or 3041)
    if not (1024 < port < 65536):
        port = 3041
    (folder / LAN_FILE).write_text(
        json.dumps({"enabled": bool(data.enabled), "port": port}, ensure_ascii=False), encoding="utf-8")
    fw = _firewall(port) if data.enabled else {"supported": os.name == "nt", "rule": None}
    ip = _lan_ip()
    return {"available": True, "saved": True, "enabled": bool(data.enabled), "port": port, "ip": ip,
            "url": ("http://%s:%d/login" % (ip, port)) if (data.enabled and ip) else "",
            "restart_required": True, "firewall": fw}
