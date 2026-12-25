"""BE-19's unauthenticated sign-in invite route — the one place this backend serves a
plain HTML page instead of GraphQL. Deliberately outside `/graphql/operator` (which
`app.py`'s own context getter rejects outright without a valid operator bearer token):
the whole point of a sign-in invite is letting someone finish signing in to a connection
*without* an operator account.

No SPA/React involved — a single server-rendered form (one field: the connection's
password or API key) is all this needs, so it stays entirely backend-owned rather than
pulling the Connections UI (still fixture-only, see BE-20) into this ticket's scope.
"""

from __future__ import annotations

from html import escape

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from src.modules.reference.erp_instances.application.service import ErpInstanceService
from src.modules.reference.signin_invites.application.service import SignInInviteService
from src.modules.reference.signin_invites.domain.errors import (
    SignInInviteAlreadyUsed,
    SignInInviteExpired,
    SignInInviteNotFound,
)

router = APIRouter()

_PAGE = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>{title}</title>
<meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body style="font-family: sans-serif; max-width: 28rem; margin: 3rem auto; padding: 0 1rem;">
{body}
</body>
</html>"""

_ERROR_MESSAGE = {
    SignInInviteNotFound: "This link doesn't work. Ask for a new invite.",
    SignInInviteExpired: "This link has expired. Ask for a new invite.",
    SignInInviteAlreadyUsed: (
        "This link was already used. Ask for a new invite if you still need to sign in."
    ),
}


def _page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(_PAGE.format(title=escape(title), body=body))


def _error_page(exc: Exception) -> HTMLResponse:
    message = _ERROR_MESSAGE.get(type(exc), "Something went wrong. Ask for a new invite.")
    return _page("Sign-in invite", f"<p>{escape(message)}</p>")


def _service(request: Request) -> SignInInviteService:
    container = request.app.state.container
    return SignInInviteService(
        container.signin_invites,
        ErpInstanceService(
            container.erp_instances, container.facts, container.secrets, container.erp_probe
        ),
        container.email_sender,
        container.settings.public_base_url,
    )


@router.get("/sign-in-invites/{invite_id}/{token}")
async def show_sign_in_invite(invite_id: str, token: str, request: Request) -> HTMLResponse:
    service = _service(request)
    try:
        service.peek(invite_id, token)
    except (SignInInviteNotFound, SignInInviteExpired, SignInInviteAlreadyUsed) as exc:
        return _error_page(exc)
    body = f"""
<h1>Finish signing in</h1>
<p>Enter this connection's password or API key to finish signing in.</p>
<form method="post" action="/sign-in-invites/{escape(invite_id)}/{escape(token)}">
  <label for="secret">Password or API key</label><br>
  <input id="secret" name="secret" type="password" required autofocus
         style="width: 100%; padding: 0.5rem; margin: 0.5rem 0 1rem;">
  <button type="submit" style="padding: 0.5rem 1rem;">Finish sign-in</button>
</form>
"""
    return _page("Finish signing in", body)


@router.post("/sign-in-invites/{invite_id}/{token}")
async def complete_sign_in_invite(
    invite_id: str, token: str, request: Request, secret: str = Form(...)
) -> HTMLResponse:
    service = _service(request)
    try:
        erp_instance = service.redeem(invite_id, token, secret)
    except (SignInInviteNotFound, SignInInviteExpired, SignInInviteAlreadyUsed) as exc:
        return _error_page(exc)
    request.app.state.container.drain()
    label = escape(erp_instance.label)
    body = f'<h1>Signed in</h1><p>"{label}" can now send and receive orders.</p>'
    return _page("Signed in", body)
