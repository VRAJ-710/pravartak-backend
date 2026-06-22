"""
Services Router — lists popular services and generates questions.
"""

from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional
from app.services.ai_service import generate_service_questions

router = APIRouter(prefix="/api/services", tags=["Services"])


class QuestionsRequest(BaseModel):
    serviceName: Optional[str] = None
    language: Optional[str] = "en"


@router.get("")
def list_services():
    """Returns the popular services list matching ApiStateContext.popularServices."""
    return {
        "popularServices": [
            {"id": "pm_kisan", "nameKey": "services.pmKisan", "code": "PM-KISAN"},
            {"id": "scholarships", "nameKey": "services.scholarships", "code": "SCHOLS"},
            {"id": "aadhaar", "nameKey": "services.aadhaar", "code": "UIDAI"},
            {"id": "gst", "nameKey": "services.gst", "code": "GSTIN"},
            {"id": "pension", "nameKey": "services.pension", "code": "NPS"},
            {"id": "ration", "nameKey": "services.ration", "code": "RCARD"},
        ]
    }


@router.post("/{service_id}/questions")
def get_service_questions(service_id: str, body: QuestionsRequest = QuestionsRequest()):
    """Generate service-specific onboarding questions via AI."""
    questions = generate_service_questions(
        service_id,
        language=body.language or "en",
        service_name=body.serviceName or ""
    )
    return {"flowQuestions": questions}
