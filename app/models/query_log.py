"""
QueryLog model — stores query logs for analytics.
"""

import json
from sqlalchemy import Column, String, DateTime, Integer, Float, Text
from sqlalchemy.sql import func

from app.database import Base


class QueryLog(Base):
    __tablename__ = "query_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    service_id = Column(String(100), nullable=True)
    service_name = Column(String(255), nullable=True)
    answers_json = Column(Text, nullable=True)
    language = Column(String(10), default="en")
    trust_score = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
