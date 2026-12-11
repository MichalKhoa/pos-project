"""Help bot log and shop keywords (docs/plans/AI_HELPER_PLAN.md, Part B).

Parents' drawer writes the log without a PIN; reading it needs the technician/admin check.
The log holds typed question text only: never sale, customer or receipt data.
"""
import csv
import io
from datetime import datetime, timedelta
from typing import Optional, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from database import get_db
from models import HelpQuestionModel, HelpKeywordModel
from routers.system import verify_technician_auth

router = APIRouter(prefix="/api/v1/help", tags=["Help bot"])

TEXT_MAX = 200
RETENTION_DAYS = 90
PATCH_WINDOW = timedelta(minutes=10)

# A row only moves forward along these steps; everything else is refused.
TRANSITIONS = {"local_shown": {"local_picked"}, "ai_suggested": {"ai_matched"}}


class QuestionIn(BaseModel):
    text: str
    norm_text: str
    outcome: Literal["local_direct", "local_shown", "local_picked", "no_match"]
    screen: Optional[str] = None
    lesson_id: Optional[str] = None
    local_score: Optional[float] = None
    local_gap: Optional[float] = None
    note: Optional[str] = None

    @field_validator("text", "norm_text")
    @classmethod
    def _cut(cls, v: str) -> str:
        return v.strip()[:TEXT_MAX]

    @field_validator("screen", "lesson_id", "note")
    @classmethod
    def _cut_small(cls, v):
        return v.strip()[:80] if v else v


class QuestionPatch(BaseModel):
    outcome: Literal["local_picked", "ai_matched"]
    lesson_id: str


@router.post("/log")
def log_question(data: QuestionIn, db: Session = Depends(get_db)):
    if not data.norm_text:
        raise HTTPException(status_code=422, detail="Empty question")
    row = HelpQuestionModel(source="typed", ai_called=False, **data.model_dump())
    db.add(row)
    db.commit()
    return {"id": row.id}


@router.put("/log/{question_id}")
def update_question(question_id: int, data: QuestionPatch, db: Session = Depends(get_db)):
    row = db.query(HelpQuestionModel).filter(HelpQuestionModel.id == question_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Question not found")
    if datetime.utcnow() - row.ts > PATCH_WINDOW:
        raise HTTPException(status_code=409, detail="Question is too old to change")
    if data.outcome not in TRANSITIONS.get(row.outcome, set()):
        raise HTTPException(status_code=409, detail=f"Cannot move {row.outcome} to {data.outcome}")
    row.outcome = data.outcome
    row.lesson_id = data.lesson_id.strip()[:80]
    db.commit()
    return {"id": row.id, "outcome": row.outcome}


def _row_dict(r: HelpQuestionModel) -> dict:
    return {
        "id": r.id, "ts": r.ts.isoformat(), "text": r.text, "norm_text": r.norm_text, "source": r.source,
        "screen": r.screen, "outcome": r.outcome, "lesson_id": r.lesson_id, "local_score": r.local_score,
        "local_gap": r.local_gap, "ai_called": bool(r.ai_called), "ai_model": r.ai_model, "note": r.note,
        "review_status": r.review_status,
        "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
    }


@router.get("/log", dependencies=[Depends(verify_technician_auth)])
def list_questions(limit: int = 200, offset: int = 0, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 1000))
    rows = (db.query(HelpQuestionModel).order_by(HelpQuestionModel.ts.desc(), HelpQuestionModel.id.desc())
            .offset(max(0, offset)).limit(limit).all())
    return [_row_dict(r) for r in rows]


def _csv_safe(value) -> str:
    """Stop a spreadsheet from running a typed question that starts with = + - or @ as a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@router.get("/log/export", dependencies=[Depends(verify_technician_auth)])
def export_questions(format: Literal["json", "csv"] = "json", db: Session = Depends(get_db)):
    rows = [_row_dict(r) for r in db.query(HelpQuestionModel).order_by(HelpQuestionModel.id).all()]
    if format == "json":
        return rows
    buf = io.StringIO()
    writer = csv.writer(buf)
    cols = list(_row_dict(HelpQuestionModel(id=0, ts=datetime.utcnow(), text="", norm_text="", outcome="")).keys())
    writer.writerow(cols)
    for row in rows:
        writer.writerow([_csv_safe(row[c]) for c in cols])
    return Response(
        content="﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="help_questions.csv"'},
    )


@router.get("/keywords")
def shop_keywords(db: Session = Depends(get_db)):
    """Active shop-added keywords by lesson id, merged into the matcher by the drawer."""
    out: dict = {}
    for k in db.query(HelpKeywordModel).filter(HelpKeywordModel.active.is_(True)).order_by(HelpKeywordModel.id).all():
        out.setdefault(k.lesson_id, []).append(k.phrase)
    return out


@router.get("/usage", dependencies=[Depends(verify_technician_auth)])
def usage(db: Session = Depends(get_db)):
    now = datetime.utcnow()
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    calls = (db.query(HelpQuestionModel).filter(HelpQuestionModel.ai_called.is_(True), HelpQuestionModel.ts >= start).count())
    return {"month": now.strftime("%Y-%m"), "aiCalls": calls}


def purge_old_questions(db: Session, days: int = RETENTION_DAYS) -> int:
    """Delete log rows older than `days`. Rows the owner marked 'gap' (lessons wanted) stay."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    q = db.query(HelpQuestionModel).filter(
        HelpQuestionModel.ts < cutoff,
        (HelpQuestionModel.review_status.is_(None)) | (HelpQuestionModel.review_status != "gap"),
    )
    count = q.delete(synchronize_session=False)
    db.commit()
    return count
