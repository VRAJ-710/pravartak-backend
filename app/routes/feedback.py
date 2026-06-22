"""
Feedback Router — community trust board CRUD.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Optional

from app.database import get_db
from app.models.feedback import CommunityFeedback

router = APIRouter(prefix="/api/community", tags=["Community Feedback"])


class FeedbackRequest(BaseModel):
    name: str
    rating: int = 5
    feedback: str


@router.get("/feedback")
def list_feedback(db: Session = Depends(get_db)):
    """Returns community feedback list."""
    feedbacks = db.query(CommunityFeedback).order_by(CommunityFeedback.date.desc()).limit(50).all()
    return [
        {
            "id": f"f{fb.id}",
            "name": fb.name,
            "rating": fb.rating,
            "feedback": fb.feedback,
            "date": fb.date.strftime("%B %d, %Y") if fb.date else ""
        }
        for fb in feedbacks
    ]


@router.post("/feedback")
def add_feedback(body: FeedbackRequest, db: Session = Depends(get_db)):
    """Add a new community feedback entry."""
    fb = CommunityFeedback(name=body.name, rating=body.rating, feedback=body.feedback)
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return {
        "id": f"f{fb.id}",
        "name": fb.name,
        "rating": fb.rating,
        "feedback": fb.feedback,
        "date": fb.date.strftime("%B %d, %Y") if fb.date else ""
    }
