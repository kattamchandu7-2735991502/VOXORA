from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..ai_engine import analyze_multimodal, assistant_reply
from ..auth import get_current_user, get_optional_user
from ..config import settings
from ..database import get_db
from ..models import AIAnalysis, User
from ..schemas import (
    ChatRequest,
    ChatResponse,
    MultimodalAnalyzeRequest,
    MultimodalAnalyzeResponse,
)
from ..services import save_uploaded_file

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.post("/upload-stage")
async def stage_multimodal_upload(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    att = await save_uploaded_file(db, file, current_user, grievance_id=None, is_proof=False)
    return {
        "id": att.id,
        "file_type": att.file_type,
        "original_filename": att.original_filename,
        "mime_type": att.mime_type,
        "size_bytes": att.size_bytes,
        "extracted_text": att.extracted_text,
    }


@router.post("/analyze-multimodal", response_model=MultimodalAnalyzeResponse)
def analyze_endpoint(
    payload: MultimodalAnalyzeRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    result = analyze_multimodal(
        db=db,
        text=payload.text,
        voice_transcript=payload.voice_transcript,
        language=payload.language,
        state=payload.state,
        district=payload.district,
        mandal=payload.mandal,
        ward=payload.ward,
        latitude=payload.latitude,
        longitude=payload.longitude,
        attachment_ids=payload.attachment_ids,
        image_labels=payload.image_labels,
    )

    row = AIAnalysis(
        analyzed_by_id=current_user.id if current_user else None,
        input_text=payload.text[:2000],
        voice_transcript=payload.voice_transcript[:2000],
        image_count=len(payload.attachment_ids) + len(payload.image_labels),
        detected_issue=result["detected_issue"][:290],
        primary_sector=result["primary_sector"],
        additional_sectors_json=json.dumps(result["additional_sectors"]),
        confidence_score=result["confidence_score"],
        evidence_signals_json=json.dumps(result["evidence_signals"]),
        conflict_alert=result["conflict_alert"],
        priority=result["priority"],
        urgency_factors_json=json.dumps(result["urgency_factors"]),
        sentiment=result["sentiment"],
        duplicates_json=json.dumps(result["duplicates"]),
        completeness_json=json.dumps(result["completeness"]),
        translated_text=result["translated_text"][:2000],
        summary=result["summary"][:2000],
        spam_risk=result["spam_risk"],
        analysis_mode=result["analysis_mode"],
        vision_mode=result["vision_mode"],
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    result["analysis_id"] = row.id
    return result


@router.post("/chat", response_model=ChatResponse)
def chat_endpoint(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role not in {"citizen", "officer", "dept_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Unauthorized.")
    return assistant_reply(db, current_user, payload.message, payload.language)


@router.get("/modes")
def get_ai_modes():
    from ..ai_engine import HAS_TESSERACT

    return {
        "analysis_mode": "live_llm" if settings.has_live_llm else "local_ml",
        "vision_mode": "live_vision" if settings.has_live_llm else ("ocr_only" if HAS_TESSERACT else "fallback"),
        "tesseract_available": HAS_TESSERACT,
        "live_llm_configured": settings.has_live_llm,
        "provider": settings.LLM_PROVIDER if settings.has_live_llm else "scikit-learn TF-IDF + LogisticRegression",
    }
