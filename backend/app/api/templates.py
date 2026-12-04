import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.api.deps import require_capability
from app.db import get_db
from app.models.campaigns import Campaign, Template
from app.models.recipients import Segment
from app.models.users import User
from app.schemas.templates import TemplateIn, TemplateOut, ValidateRequest, ValidateResponse
from app.services import rendering
from app.services.audit import audit
from app.services.segments import segment_recipients

router = APIRouter(prefix="/templates", tags=["templates"])
manage = Depends(require_capability("templates.manage"))


def _check(frame: str) -> None:
    try:
        rendering.check_frame(frame)
    except rendering.TemplateProblem as exc:
        raise HTTPException(422, str(exc)) from None


def _get(db: DbSession, template_id: uuid.UUID) -> Template:
    template = db.get(Template, template_id)
    if template is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Template not found")
    return template


@router.get("", response_model=list[TemplateOut])
def list_templates(_: User = manage, db: DbSession = Depends(get_db)):
    return db.scalars(select(Template).order_by(Template.name)).all()


@router.post("", response_model=TemplateOut, status_code=status.HTTP_201_CREATED)
def create_template(body: TemplateIn, actor: User = manage, db: DbSession = Depends(get_db)):
    _check(body.html_frame)
    template = Template(name=body.name, subject_prefix=body.subject_prefix, html_frame=body.html_frame)
    db.add(template)
    db.flush()
    audit(db, actor, "template.create", "template", template.id, {"name": template.name})
    return template


@router.post("/validate", response_model=ValidateResponse)
def validate_template(body: ValidateRequest, _: User = manage, db: DbSession = Depends(get_db)):
    try:
        rendering.check_frame(body.html_frame)
    except rendering.TemplateProblem as exc:
        return ValidateResponse(valid=False, errors=[str(exc)], missing=[])
    recipients = []
    if body.segment_id is not None:
        segment = db.get(Segment, body.segment_id)
        if segment is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Segment not found")
        recipients = segment_recipients(db, segment.filter)
    missing = rendering.validate_for_recipients(body.html_frame, recipients, body.content)
    errors = [
        f"{m['variable']} has no value in {m['source']}"
        + (f" for {m['count']} recipient(s), e.g. {', '.join(m['recipients'])}" if m["recipients"] else "")
        for m in missing
    ]
    return ValidateResponse(valid=not missing, errors=errors, missing=missing)


@router.get("/{template_id}", response_model=TemplateOut)
def get_template(template_id: uuid.UUID, _: User = manage, db: DbSession = Depends(get_db)):
    return _get(db, template_id)


@router.patch("/{template_id}", response_model=TemplateOut)
def update_template(
    template_id: uuid.UUID, body: TemplateIn, actor: User = manage, db: DbSession = Depends(get_db)
):
    template = _get(db, template_id)
    _check(body.html_frame)
    if body.html_frame != template.html_frame:
        template.version += 1
    template.name = body.name
    template.subject_prefix = body.subject_prefix
    template.html_frame = body.html_frame
    audit(db, actor, "template.update", "template", template.id, {"name": template.name})
    return template


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(
    template_id: uuid.UUID,
    actor: User = Depends(require_capability("templates.delete")),
    db: DbSession = Depends(get_db),
):
    template = _get(db, template_id)
    if db.scalar(select(Campaign.id).where(Campaign.template_id == template.id).limit(1)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Template is used by a campaign")
    audit(db, actor, "template.delete", "template", template.id, {"name": template.name})
    db.delete(template)
