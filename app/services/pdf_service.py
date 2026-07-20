"""Weekly plan PDF export using ReportLab.

Renders the user's plans for a 7-day window into a clean, printable PDF.
"""
from __future__ import annotations

import io
import uuid
from datetime import date, timedelta

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.enums import TaskStatus
from app.models.plan import Plan

_STATUS_LABEL = {
    TaskStatus.done: "Done",
    TaskStatus.partial: "Partial",
    TaskStatus.skipped: "Skipped",
    TaskStatus.pending: "Pending",
}


def week_bounds(anchor: date) -> tuple[date, date]:
    """Return (Monday, Sunday) of the week containing `anchor`."""
    monday = anchor - timedelta(days=anchor.weekday())
    return monday, monday + timedelta(days=6)


def build_week_pdf(db: Session, user_id: uuid.UUID, *, anchor: date) -> bytes:
    """Render the week's plans (Mon–Sun containing `anchor`) to PDF bytes."""
    start, end = week_bounds(anchor)
    plans = list(
        db.execute(
            select(Plan)
            .where(Plan.user_id == user_id, Plan.date >= start, Plan.date <= end)
            .options(selectinload(Plan.tasks))
            .order_by(Plan.date.asc())
        ).scalars().all()
    )
    plans_by_date = {p.date: p for p in plans}

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title="PlanPilot — Weekly Plan",
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.6 * cm,
        bottomMargin=1.6 * cm,
    )
    styles = getSampleStyleSheet()
    title_style = styles["Title"]
    title_style.textColor = colors.HexColor("#4f46e5")
    h2 = styles["Heading2"]
    normal = styles["Normal"]

    story: list = [
        Paragraph("PlanPilot — Weekly Plan", title_style),
        Paragraph(
            f"{start.strftime('%b %d, %Y')} – {end.strftime('%b %d, %Y')}", normal
        ),
        Spacer(1, 0.6 * cm),
    ]

    for offset in range(7):
        day = start + timedelta(days=offset)
        plan = plans_by_date.get(day)
        heading = day.strftime("%A, %b %d")
        if plan:
            heading += f"  —  {round(plan.completion_score * 100)}% complete"
        story.append(Paragraph(heading, h2))

        if not plan or not plan.tasks:
            story.append(Paragraph("<i>No plan for this day.</i>", normal))
            story.append(Spacer(1, 0.4 * cm))
            continue

        rows = [["Time", "Task", "Category", "Priority", "Status"]]
        for task in sorted(plan.tasks, key=lambda t: t.start_time):
            rows.append(
                [
                    f"{task.start_time.strftime('%H:%M')}–{task.end_time.strftime('%H:%M')}",
                    task.title,
                    task.category.value,
                    task.priority.value,
                    _STATUS_LABEL[task.status],
                ]
            )

        table = Table(rows, colWidths=[2.6 * cm, 6.8 * cm, 2.4 * cm, 2.0 * cm, 2.2 * cm])
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4f46e5")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        story.append(table)
        story.append(Spacer(1, 0.5 * cm))

    doc.build(story)
    return buffer.getvalue()
