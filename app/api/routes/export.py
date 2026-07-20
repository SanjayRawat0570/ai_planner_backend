"""PDF export routes."""
from __future__ import annotations

from datetime import date as date_type

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db
from app.models.user import User
from app.services import pdf_service

router = APIRouter(prefix="/api/export", tags=["export"])


@router.get("/week")
def export_week(
    anchor: date_type | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Return a PDF of the week (Mon–Sun) containing `anchor` (defaults today)."""
    day = anchor or date_type.today()
    pdf_bytes = pdf_service.build_week_pdf(db, current_user.id, anchor=day)
    start, end = pdf_service.week_bounds(day)
    filename = f"planpilot-week-{start.isoformat()}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
