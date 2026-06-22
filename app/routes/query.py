"""
Query Router — handles action plan generation via RAG + AI.
"""

from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional
from app.services.ai_service import generate_action_plan

router = APIRouter(prefix="/api", tags=["Query"])


class QueryRequest(BaseModel):
    serviceId: str
    serviceName: Optional[str] = None
    answers: dict = {}
    language: str = "en"


@router.post("/query")
def process_query(body: QueryRequest):
    """Generate a personalized action plan based on user answers."""
    result = generate_action_plan(
        service_id=body.serviceId,
        service_name=body.serviceName or body.serviceId,
        answers=body.answers,
        language=body.language
    )
    return result
