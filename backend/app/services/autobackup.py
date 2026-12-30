"""Automatic backup: a copy of the whole database on a schedule, without anyone pressing a button.

A shop that sells for a living cannot depend on remembering to back up. The app now writes one copy
itself: daily by default, every hour if the owner wants that, into the same folder the manual
backups go to. Nothing is ever deleted - not by this module, not by anything else - so a copy he
made last month is still there. Every attempt, successful or not, is written to a small status file
next to the database, and the screen shows the last success and the last failure in plain Arabic.

The schedule lives in the same backup-settings.json the folder choice uses, and MAM_BACKUP_EVERY_SECONDS
overrides the interval for tests only.
"""
from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timedelta, timezone

from app.api import admin_reset as admin_api
from app.core.database import SessionLocal
from app.services import offsite

log = logging.getLogger("mam.backup")

DEFAULT_MINUTES = 1440          # once a day
MIN_MINUTES = 5
MAX_MINUTES = 10080             # a week
_thread: threading.Thread | None = None
_stop = threading.Event()


def _status_path() -> str | None:
    d = admin_api._db_dir()
    return os.path.join(d, "backup-status.json") if d else None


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


def settings() -> dict:
    """The schedule he chose. Defaults are on, once a day."""
    s = _read_json(_settings_path())
    every = s.get("auto_every_minutes", DEFAULT_MINUTES)
    try:
        every = max(MIN_MINUTES, min(MAX_MINUTES, int(every)))
    except Exception:
        every = DEFAULT_MINUTES
    return {"enabled": bool(s.get("auto_enabled", True)), "every_minutes": every}


def save_settings(*, enabled: bool | None = None, every_minutes: int | None = None) -> dict:
    path = _settings_path()
    s = _read_json(path)          # keep the folder he picked: this file holds both
    if enabled is not None:
        s["auto_enabled"] = bool(enabled)
    if every_minutes is not None:
        s["auto_every_minutes"] = max(MIN_MINUTES, min(MAX_MINUTES, int(every_minutes)))
    _write_json(path, s)
    return settings()


def _interval_seconds() -> float:
    override = os.environ.get("MAM_BACKUP_EVERY_SECONDS")
    if override:
        try:
            return max(1.0, float(override))
        except ValueError:
            pass
    return float(settings()["every_minutes"]) * 60.0


def _read_status() -> dict:
    return _read_json(_status_path())


def _record(ok: bool, file: str | None = None, error: str | None = None,
            fp: dict | None = None) -> dict:
    st = _read_status()
    now = datetime.now(timezone.utc)
    st["last_attempt_at"] = now.isoformat()
    st["runs"] = int(st.get("runs", 0)) + 1
    if ok:
        st["last_ok_at"] = now.isoformat()
        st["last_file"] = file
        st["last_sha256"] = (fp or {}).get("sha256")
        st["last_bytes"] = (fp or {}).get("bytes")
        st["last_error"] = None
        st["last_error_at"] = None
    else:
        st["last_error"] = (error or "unknown")[:500]
        st["last_error_at"] = now.isoformat()
    _write_json(_status_path(), st)
    return st


def run_once(reason: str = "auto") -> dict:
    """Write one verified copy now and record the outcome. Never raises."""
    db = SessionLocal()
    try:
        path = admin_api.write_backup(db, "auto")
        name = os.path.basename(path)
        try:
            fp = admin_api.fingerprint(path)
        except Exception:
            fp = None
        _record(True, name, fp=fp)
        log.info("automatic backup written (%s): %s", reason, name)
        return {"ok": True, "file": name}
    except Exception as exc:
        log.exception("automatic backup failed (%s)", reason)
        _record(False, error=f"{type(exc).__name__}: {exc}")
        return {"ok": False, "error": str(exc)}
    finally:
        db.close()


def record_manual(ok: bool, file: str | None = None, error: str | None = None,
                  fp: dict | None = None) -> None:
    """A manual backup counts as the last successful backup too: one status for the whole app."""
    _record(ok, file, error, fp)


def status() -> dict:
    s = settings()
    st = _read_status()
    st.setdefault("last_ok_at", None)
    st.setdefault("last_file", None)
    st.setdefault("last_sha256", None)
    st.setdefault("last_bytes", None)
    st.setdefault("last_error", None)
    st.setdefault("last_error_at", None)
    st.setdefault("last_attempt_at", None)
    st.setdefault("runs", 0)
    st["enabled"] = s["enabled"]
    st["every_minutes"] = s["every_minutes"]
    st["folder"] = admin_api.backup_dir()
    # the data file itself, so the screen can tell him exactly what to copy if he ever needs to
    st["db_file"] = None
    try:
        from app.core.database import engine
        if engine.dialect.name == "sqlite" and engine.url.database:
            st["db_file"] = os.path.abspath(engine.url.database)
    except Exception:
        pass
    st["running"] = bool(_thread and _thread.is_alive())
    every = _interval_seconds()
    st["next_at"] = None
    if st["running"] and s["enabled"]:
        st["next_at"] = (datetime.now(timezone.utc) + timedelta(seconds=every)).isoformat()
    return st


def _due() -> bool:
    last = _read_status().get("last_ok_at")
    if not last:
        return True
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(last)).total_seconds() >= _interval_seconds()
    except Exception:
        return True


def _loop() -> None:
    every = _interval_seconds()
    # one copy straight away if nothing recent is on disk: a machine that was off overnight
    # gets its copy when it opens, not a day later
    if _due():
        run_once("startup")
    while not _stop.wait(every):
        if not settings()["enabled"]:
            continue
        run_once("schedule")
        every = _interval_seconds()


def start() -> None:
    global _thread
    # النسخة التانية بره الجهاز بتشتغل مع النسخ المحلي: نفس الخيط بيدفع الطابور، ومفيش أي انتظار
    # للشبكة على مسار النسخة المحلية.
    offsite.start()
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="mam-autobackup", daemon=True)
    _thread.start()
    log.info("automatic backup started (every %s minutes, enabled=%s)",
             settings()["every_minutes"], settings()["enabled"])


def stop() -> None:
    _stop.set()
    offsite.stop()
    if _thread:
        _thread.join(timeout=5)
