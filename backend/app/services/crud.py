from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


def flush_or_409(db: Session, *objs) -> None:
    try:
        db.add_all(objs)
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Duplicate value or invalid reference (e.g. code already exists).")
