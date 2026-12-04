import html

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session as DbSession

from app.db import get_db
from app.models.recipients import STATUS_UNSUBSCRIBED, Recipient
from app.services import unsubscribe as unsub

router = APIRouter(tags=["public"])

PAGE = (
    '<!doctype html><html><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width, initial-scale=1">'
    "<title>{title}</title><style>"
    "body{{font-family:system-ui,sans-serif;max-width:32rem;margin:4rem auto;padding:0 1rem;color:#222}}"
    "button{{padding:.7rem 1.2rem;font-size:1rem;cursor:pointer}}"
    "</style></head><body>{body}</body></html>"
)


def _recipient(db: DbSession, token: str) -> Recipient:
    recipient_id = unsub.read_token(token)
    recipient = db.get(Recipient, recipient_id) if recipient_id else None
    if recipient is None:
        raise HTTPException(404, "Link not found")
    return recipient


@router.get("/u/{token}", response_class=HTMLResponse)
def unsubscribe_page(token: str, db: DbSession = Depends(get_db)):
    recipient = _recipient(db, token)
    if recipient.status == STATUS_UNSUBSCRIBED:
        body = "<h1>Cancelamento já realizado</h1><p>Você não receberá mais nossos e-mails.</p>"
    else:
        body = (
            "<h1>Cancelar recebimento</h1>"
            f"<p>Confirma que deseja deixar de receber e-mails em <b>{html.escape(recipient.email)}</b>?</p>"
            f'<form method="post" action="/u/{html.escape(token)}">'
            '<button type="submit">Confirmar cancelamento</button></form>'
        )
    return HTMLResponse(PAGE.format(title="Cancelar recebimento", body=body))


@router.post("/u/{token}", response_class=HTMLResponse)
def unsubscribe_action(token: str, db: DbSession = Depends(get_db)):
    recipient = _recipient(db, token)
    unsub.unsubscribe(db, recipient)
    return HTMLResponse(
        PAGE.format(
            title="Cancelamento confirmado",
            body="<h1>Cancelamento confirmado</h1><p>Você não receberá mais nossos e-mails.</p>",
        )
    )
