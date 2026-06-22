"""
CommunityFeedback model — stores citizen feedback/reviews.
Matches the frontend feedbackList shape: { id, name, rating, feedback, date }
"""

from sqlalchemy import Column, String, DateTime, Integer, Text
from sqlalchemy.sql import func

from app.database import Base


class CommunityFeedback(Base):
    __tablename__ = "community_feedback"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    rating = Column(Integer, nullable=False, default=5)
    feedback = Column(Text, nullable=False)
    date = Column(DateTime(timezone=True), server_default=func.now())
