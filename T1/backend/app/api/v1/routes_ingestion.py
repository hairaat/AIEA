from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Select, select
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import get_current_user
from app.db.session import SessionLocal
from app.models.ingestion_run import IngestionRun
from app.models.user import User

router = APIRouter(prefix="/me", tags=["ingestion"])


class IngestionRunSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    started_at: datetime
    finished_at: Optional[datetime]
    status: str
    ingested_count: int
    important_count: int
    draft_count_created: int
    duration_ms: Optional[int]
    correlation_id: Optional[str]
    run_source: str
    schedule_id: Optional[int]


class IngestionRunDetail(IngestionRunSummary):
    error_message: Optional[str]


@router.get("/ingestion-runs", response_model=list[IngestionRunSummary])
def list_ingestion_runs(
    limit: int = 20,
    offset: int = 0,
    current_user: User = Depends(get_current_user),
) -> list[IngestionRunSummary]:
    if limit < 1 or limit > 100:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 100")
    if offset < 0:
        raise HTTPException(status_code=400, detail="offset must be non-negative")

    try:
        with SessionLocal() as session:
            stmt: Select[IngestionRun] = (
                select(IngestionRun)
                .where(IngestionRun.user_id == current_user.id)
                .order_by(IngestionRun.started_at.desc())
                .limit(limit)
                .offset(offset)
            )
            runs = session.execute(stmt).scalars().all()
            return [IngestionRunSummary.model_validate(run) for run in runs]
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail="Database unavailable") from exc


@router.get("/ingestion-runs/{run_id}", response_model=IngestionRunDetail)
def get_ingestion_run(
    run_id: int,
    current_user: User = Depends(get_current_user),
) -> IngestionRunDetail:
    try:
        with SessionLocal() as session:
            run = session.get(IngestionRun, run_id)
            if not run or run.user_id != current_user.id:
                raise HTTPException(status_code=404, detail="Ingestion run not found")
            return IngestionRunDetail.model_validate(run)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail="Database unavailable") from exc
