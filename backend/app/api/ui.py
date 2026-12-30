"""The per-user screen arrangement («تخصيص» / F1).

One row per user holding one JSON blob: which element sits where, on which screen and window size,
and what the user chose to hide. The app writes the whole arrangement back on every save, and
«رجّع الافتراضي» deletes it. Nothing here reads or changes any business data, and a user can only
ever read or write their own row.
"""
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.timeutil import utcnow
from app.models import User, UserUiLayout

router = APIRouter(tags=["ui"])

MAX_BYTES = 400_000


class LayoutIn(BaseModel):
    data: str = "{}"


class LayoutOut(BaseModel):
    data: str = "{}"
    updated_at: str | None = None


def _out(row: UserUiLayout | None) -> LayoutOut:
    if row is None:
        return LayoutOut(data="{}", updated_at=None)
    return LayoutOut(data=row.data or "{}", updated_at=row.updated_at.isoformat() if row.updated_at else None)


class ModeIn(BaseModel):
    mode: str = "dark"


@router.get("/ui/start")
def start_screen(user: User = Depends(get_current_user)):
    """One-shot: the installer leaves a note, and the first screen after it opens lands on the
    phone-link card. Read once, then forgotten, so normal use is untouched."""
    import os
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    flag = os.path.join(base, "mam-erp-desktop", "open-phone.txt")
    try:
        if os.path.isfile(flag):
            os.remove(flag)
            return {"open": "settings"}
    except Exception:
        pass
    return {"open": ""}


@router.get("/ui/mode")
def get_mode(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(User, user.id)
    return {"mode": (row.ui_mode or "dark") if row else "dark"}


@router.put("/ui/mode")
def put_mode(payload: ModeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.mode not in ("dark", "light"):
        raise HTTPException(400, "mode must be dark or light")
    row = db.get(User, user.id)
    if row is None:
        raise HTTPException(404, "user not found")
    row.ui_mode = payload.mode
    db.commit()
    return {"mode": row.ui_mode}


@router.get("/ui/layout", response_model=LayoutOut)
def get_layout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The signed-in user's own arrangement. An empty object means "everything as it came"."""
    return _out(db.get(UserUiLayout, user.id))


@router.put("/ui/layout", response_model=LayoutOut)
def put_layout(payload: LayoutIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    text = payload.data or "{}"
    try:
        parsed = json.loads(text)
    except ValueError:
        raise HTTPException(400, "layout data must be JSON")
    if not isinstance(parsed, dict):
        raise HTTPException(400, "layout data must be a JSON object")
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise HTTPException(413, "layout is too large")
    row = db.get(UserUiLayout, user.id)
    if row is None:
        row = UserUiLayout(user_id=user.id, data=text)
        db.add(row)
    else:
        row.data = text
    row.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return _out(row)


@router.delete("/ui/layout")
def delete_layout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Back to the default arrangement: the row is removed, so a later update cannot bring it back."""
    row = db.get(UserUiLayout, user.id)
    if row is not None:
        db.delete(row)
        db.commit()
    return {"deleted": True}

@router.get("/system/lan")
def system_lan():
    """دور الجهاز على الشبكة: اسمه وعنوانه، وأي جهاز رئيسي تاني بيرد على الاستكشاف.

    الشاشة بتعرض «متصل بالجهاز الرئيسي: …» في وضع العميل، وبتحذّر لو فيه أكتر من رئيسي
    على نفس الشبكة — ده أخطر حاجة في التركيب (قاعدتين بيانات مختلفتين في نفس المحل).
    """
    from app.services import discovery
    st = discovery.status()
    me = discovery._answer()
    peers = st.get("peers") or []
    return {"running": bool(st.get("running")), "name": me.get("host") or "",
            "ip": (me.get("url") or "").replace("http://", "").split(":")[0], "url": me.get("url") or "",
            "port": me.get("port") or 0,
            "peers": peers, "peer_count": len(peers),
            "warning": ("فيه جهاز رئيسي تاني على نفس الشبكة — لازم واحد بس يكون رئيسي"
                        if peers else None)}
