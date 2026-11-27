"""Result retrieval, history and secure document access."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import Response
from sqlalchemy import select

from app.api import serializers
from app.api.deps import CurrentUser, DbSession
from app.models import Result, ResultDocument
from app.services.documents import document_response_headers, read_document
from app.services import audit

router = APIRouter(prefix="/api/results", tags=["results"])


@router.get("")
def list_results(user: CurrentUser, db: DbSession, limit: int = 20) -> dict:
    limit = max(1, min(limit, 50))
    results = db.scalars(
        select(Result)
        .where(Result.user_id == user.id)
        .order_by(Result.is_current.desc(), Result.retrieved_at.desc())
        .limit(limit)
    ).all()
    return {
        "results": [serializers.result_public(r, include_subjects=False) for r in results],
        "count": len(results),
    }


@router.get("/current")
def current_result(user: CurrentUser, db: DbSession) -> dict:
    result = db.scalar(
        select(Result)
        .where(Result.user_id == user.id)
        .order_by(Result.is_current.desc(), Result.retrieved_at.desc())
        .limit(1)
    )
    if result is None:
        return {"result": None}
    return {"result": serializers.result_public(result)}


@router.get("/documents/{document_id}")
def download_document(document_id: str, request: Request, user: CurrentUser, db: DbSession) -> Response:
    document = db.get(ResultDocument, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    owner = db.get(Result, document.result_id)
    if owner is None or owner.user_id != user.id:
        # Do not reveal whether the document exists for another user.
        raise HTTPException(status_code=404, detail="Document not found")
    try:
        content = read_document(document.storage_key)
    except FileNotFoundError:
        raise HTTPException(status_code=410, detail="The stored document is no longer available")
    audit.record(db, "document_downloaded", user_id=user.id, actor="owner", detail={"document_id": document.id})
    db.commit()
    return Response(content=content, headers=document_response_headers(document))


@router.get("/{result_id}")
def get_result(result_id: str, user: CurrentUser, db: DbSession) -> dict:
    result = db.get(Result, result_id)
    if result is None or result.user_id != user.id:
        raise HTTPException(status_code=404, detail="Result not found")
    return {"result": serializers.result_public(result)}
