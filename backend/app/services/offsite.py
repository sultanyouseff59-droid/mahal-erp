"""نسخة تانية بره الجهاز: نفس النسخة المتحققة، بتتحفظ كمان في مجلد على السحابة.

ليه: النسخة اللي على نفس اللابتوب مش بتحمي من ضياع اللابتوب أو تلف الهارد. الفكرة هنا إن كل نسخة
بتتكتب محليًا بتتحط كمان في مجلد هو مختاره — مجلد Google Drive (أو OneDrive) اللي على الجهاز، فالبرنامج
بيكتب فيه وGoogle Drive بيطلعها لوحده.

القواعد اللي بنمشي عليها:
* البرنامج ما بيقفش ولا بيبطأ لو النت قطع: النسخة بتتحط في طابور، والنسخ بيحصل في خيط لوحده،
  ولو فشل بيعيد بعد شوية ويسجل الخطأ بالعربي في الشاشة.
* مفيش بيانات بتروح لحد: بنكتب بس في المجلد اللي هو اختاره. مفيش سيرفر بتاعنا، ومفيش رفع لأي مكان تاني.
* مفيش ملف بيتمسح: النسخ القديمة بتفضل، ولو نفس الاسم موجود بيتكتب فوقه بعد التحقق فقط.
* كل نسخة بتتأكد بالبصمة (sha256) بعد النسخ: لو اللي اتكتب مش مطابق للأصل، النسخة ما بتتحسبش ناجحة.

الحالة والطابور بيتحفظوا في ملفين صغيرين جنب قاعدة البيانات، عشان يفضلوا موجودين بعد ما البرنامج يتقفل.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import threading
from datetime import datetime, timedelta, timezone

from app.api import admin_reset as admin_api

log = logging.getLogger("mam.offsite")

_thread: threading.Thread | None = None
_stop = threading.Event()
_queued: threading.Event = threading.Event()
_lock = threading.Lock()

RETRY_MINUTES = (1, 5, 15, 60, 240)   # backoff per try: first retry after a minute, then wider
MAX_TRIES = 24                        # a copy is never dropped: it waits, it does not disappear
WATCH_SECONDS = 300                   # also copy backups written by hand while the app is open


# ---------------------------------------------------------------- settings

def _settings_path() -> str | None:
    return admin_api._settings_file()


def _read_json(path: str | None) -> dict:
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_json(path: str | None, data: dict) -> None:
    if not path:
        return
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".part"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    except Exception:
        log.exception("could not write %s", path)


def _data_dir() -> str | None:
    return admin_api._db_dir()


def _queue_path() -> str | None:
    d = _data_dir()
    return os.path.join(d, "offsite-queue.json") if d else None


def _status_path() -> str | None:
    d = _data_dir()
    return os.path.join(d, "offsite-status.json") if d else None


def settings() -> dict:
    """إعداداته: مفعّل ولا لأ، وفين. الافتراضي مقفول لحد ما هو يختار مجلد بنفسه."""
    s = _read_json(_settings_path()).get("offsite") or {}
    folder = (s.get("folder") or "").strip()
    return {"enabled": bool(s.get("enabled")) and bool(folder), "folder": folder,
            "keep_local_days": s.get("keep_local_days")}


def save_settings(*, enabled: bool | None = None, folder: str | None = None) -> dict:
    path = _settings_path()
    s = _read_json(path)                 # نفس الملف فيه مجلد النسخ المحلي وموعد النسخ التلقائي
    off = dict(s.get("offsite") or {})
    if folder is not None:
        off["folder"] = folder.strip().strip('"')
    if enabled is not None:
        off["enabled"] = bool(enabled)
    s["offsite"] = off
    _write_json(path, s)
    return settings()


# ---------------------------------------------------------------- places to look for

def _windows_drive_roots() -> list[dict]:
    """أماكن Google Drive / OneDrive المعتادة على ويندوز، عشان نقترحها عليه بدل ما يدور."""
    out: list[dict] = []
    home = os.path.expanduser("~")
    if os.name != "nt":
        return out
    cands = [
        (os.path.join(home, "Google Drive"), "Google Drive"),
        (os.path.join(home, "My Drive"), "Google Drive (My Drive)"),
        (os.path.join(home, "OneDrive"), "OneDrive"),
    ]
    for letter in "GHIJKLMNOPQRSTUVWXYZ":
        cands.append((letter + ":\\My Drive", "Google Drive (" + letter + ")"))
    for path, label in cands:
        if os.path.isdir(path):
            out.append({"path": os.path.abspath(path), "label": label})
    return out


def detect_folders() -> list[dict]:
    """مجلدات مقترحة: اللي اتلقى على الجهاز + اللي هو اختاره (لو مش من ضمنهم)."""
    found = _windows_drive_roots()
    cur = settings()["folder"]
    if cur and os.path.isdir(cur) and all(f["path"] != os.path.abspath(cur) for f in found):
        found.insert(0, {"path": os.path.abspath(cur), "label": "المجلد المختار"})
    return found


def probe_folder(path: str) -> dict:
    """بنكتب ملف تجربة ونقراه ونمسحه: لو ده نجح، النسخ هينجح."""
    p = (path or "").strip().strip('"')
    if not p or not os.path.isabs(p):
        return {"ok": False, "error": "اختار مجلد صحيح على الجهاز"}
    try:
        os.makedirs(p, exist_ok=True)
        probe = os.path.join(p, ".mahal-write-test")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        with open(probe, encoding="utf-8") as f:
            if f.read() != "ok":
                raise OSError("read back failed")
        os.remove(probe)
    except Exception as exc:
        return {"ok": False, "error": f"مش قادر أكتب في المجلد ده: {type(exc).__name__}: {exc}"[:300]}
    free = None
    try:
        st = shutil.disk_usage(p)
        free = st.free
    except Exception:
        pass
    return {"ok": True, "path": os.path.abspath(p), "free_bytes": free}


# ---------------------------------------------------------------- the queue

def _read_queue() -> list[dict]:
    data = _read_json(_queue_path())
    items = data.get("items") if isinstance(data, dict) else None
    return [i for i in (items or []) if isinstance(i, dict) and i.get("name")]


def _write_queue(items: list[dict]) -> None:
    _write_json(_queue_path(), {"items": items[-500:]})   # bounded file, oldest dropped from the list only


def enqueue(name: str, *, why: str = "auto") -> None:
    """نسخة محلية جديدة: ضيفها للطابور. ما بترميش أي خطأ لو الملف مش موجود."""
    if not settings()["enabled"]:
        return
    with _lock:
        items = _read_queue()
        if any(i.get("name") == name for i in items):
            return
        items.append({"name": name, "why": why, "added_at": _now(), "tries": 0,
                      "next_try_at": _now(), "last_error": None})
        _write_queue(items)
    _queued.set()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _next_try(tries: int) -> str:
    minutes = RETRY_MINUTES[min(tries, len(RETRY_MINUTES) - 1)]
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()


def copy_one(name: str) -> dict:
    """بنسخ نسخة واحدة لمجلد السحابة ونتأكد بالبصمة. بيرجع {ok, error}."""
    cfg = settings()
    dest_dir = cfg["folder"]
    src = os.path.join(admin_api.backup_dir(), name)
    if not os.path.isfile(src):
        return {"ok": False, "error": "النسخة الأصلية مش موجودة على الجهاز", "gone": True}
    try:
        os.makedirs(dest_dir, exist_ok=True)
    except Exception as exc:
        return {"ok": False, "error": f"مش قادر أوصل للمجلد: {type(exc).__name__}: {exc}"[:300]}
    dst = os.path.join(dest_dir, name)
    part = dst + ".part"
    try:
        want = admin_api.fingerprint(src)
        shutil.copyfile(src, part)
        got = admin_api.fingerprint(part)
        if got["sha256"] != want["sha256"] or got["bytes"] != want["bytes"]:
            try:
                os.remove(part)
            except OSError:
                pass
            return {"ok": False, "error": "الملف اللي اتكتب مش مطابق للأصل (البصمة مختلفة)"}
        os.replace(part, dst)          # يظهر باسمه الكامل بعد ما يتأكد فقط
        side = src + ".sha256"
        if os.path.isfile(side):
            try:
                shutil.copyfile(side, dst + ".sha256")
            except OSError:
                pass
        return {"ok": True, "bytes": got["bytes"], "sha256": got["sha256"], "path": dst}
    except Exception as exc:
        try:
            if os.path.isfile(part):
                os.remove(part)
        except OSError:
            pass
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}


def _record(ok: bool, name: str | None = None, error: str | None = None, fp: dict | None = None) -> None:
    st = _read_json(_status_path())
    now = _now()
    st["last_attempt_at"] = now
    st["runs"] = int(st.get("runs", 0)) + 1
    if ok:
        st["last_ok_at"] = now
        st["last_file"] = name
        st["last_bytes"] = (fp or {}).get("bytes")
        st["last_sha256"] = (fp or {}).get("sha256")
        st["last_error"] = None
        st["last_error_at"] = None
        st["last_error_file"] = None
        st["ok_total"] = int(st.get("ok_total", 0)) + 1
    else:
        st["last_error"] = (error or "unknown")[:500]
        st["last_error_at"] = now
        st["last_error_file"] = name
        st["fail_total"] = int(st.get("fail_total", 0)) + 1
    _write_json(_status_path(), st)


def run_pending(limit: int = 3) -> dict:
    """بنجرب اللي مستحق في الطابور دلوقتي. ما بيرفعش أي خطأ ولا بيوقف حاجة."""
    if not settings()["enabled"]:
        return {"ok": True, "skipped": "off"}
    done = failed = 0
    with _lock:
        items = _read_queue()
    now = datetime.now(timezone.utc)
    for item in items:
        if done + failed >= limit:
            break
        due = item.get("next_try_at")
        try:
            if due and datetime.fromisoformat(due) > now:
                continue
        except Exception:
            pass
        res = copy_one(item["name"])
        with _lock:
            cur = _read_queue()
            rest = [i for i in cur if i.get("name") != item["name"]]
            if res.get("ok"):
                done += 1
                _record(True, item["name"], fp=res)
                _write_queue(rest)
            elif res.get("gone"):
                failed += 1
                _record(False, item["name"], res.get("error"))
                _write_queue(rest)
            else:
                failed += 1
                tries = int(item.get("tries", 0)) + 1
                item["tries"] = tries
                item["last_error"] = res.get("error")
                item["next_try_at"] = _next_try(tries)
                _write_queue(rest + [item])
                _record(False, item["name"], res.get("error"))
    return {"ok": True, "done": done, "failed": failed, "pending": len(_read_queue())}


def enqueue_existing(only_missing: bool = True) -> int:
    """ضيف النسخ الموجودة على الجهاز اللي لسه ما اتنقلتش (أول ما يفعّل الخاصية)."""
    if not settings()["enabled"]:
        return 0
    d = admin_api.backup_dir()
    if not os.path.isdir(d):
        return 0
    added = 0
    for n in sorted(os.listdir(d)):
        if not admin_api.BACKUP_NAME.match(n):
            continue
        if only_missing and os.path.isfile(os.path.join(settings()["folder"], n)):
            continue
        before = len(_read_queue())
        enqueue(n, why="backlog")
        if len(_read_queue()) > before:
            added += 1
    return added


def status() -> dict:
    cfg = settings()
    st = _read_json(_status_path())
    q = _read_queue()
    st.setdefault("last_ok_at", None)
    st.setdefault("last_file", None)
    st.setdefault("last_error", None)
    st.setdefault("last_error_at", None)
    st.setdefault("last_error_file", None)
    st.setdefault("last_bytes", None)
    st.setdefault("ok_total", 0)
    st.setdefault("fail_total", 0)
    st["enabled"] = cfg["enabled"]
    st["folder"] = cfg["folder"] or None
    st["folder_exists"] = bool(cfg["folder"]) and os.path.isdir(cfg["folder"])
    st["pending"] = len(q)
    st["pending_names"] = [i["name"] for i in q[:5]]
    st["next_try_at"] = q[0].get("next_try_at") if q else None
    st["running"] = bool(_thread and _thread.is_alive())
    st["detected"] = detect_folders()
    return st


# ---------------------------------------------------------------- the worker

def _loop() -> None:
    while not _stop.is_set():
        try:
            if settings()["enabled"]:
                run_pending()
        except Exception:                      # a broken copy must never take the app down
            log.exception("offsite copy pass failed")
        _stop.wait(15)                         # quick enough for a fresh backup, cheap when idle
        if _stop.is_set():
            return
        _queued.clear()


def start() -> None:
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="mam-offsite", daemon=True)
    _thread.start()
    log.info("off-site copy worker started (enabled=%s)", settings()["enabled"])


def stop() -> None:
    _stop.set()
    if _thread:
        _thread.join(timeout=5)
