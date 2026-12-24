"""Reseller-facing email sending (BE-14) — the prerequisite the ticket flags for
quote-out, PO-in's confirmation step and status-out: there was no email-sending
capability anywhere in this backend before this.

Plain stdlib `smtplib`, not a provider SDK: a reseller who only exchanges PDFs by email
is reached the same way any mail client reaches them — one `EmailMessage` over SMTP, no
cloud mailer API needed. Lives in the shared kernel (not a `src.modules` package) so
every module that needs it (quoting for quote-out, webhooks_outbound for status-out) can
depend on it without depending on each other (ADR: "sales does not import integration").
"""

from __future__ import annotations

import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

log = logging.getLogger("email")


class EmailSender(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...


@dataclass
class SmtpEmailSender:
    """A real SMTP relay. `username` unset skips authentication entirely (a local
    catcher or an internal relay that trusts the network needs no login)."""

    host: str
    port: int
    from_address: str
    username: str | None = None
    password: str | None = None
    use_tls: bool = True

    def send(self, to: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = self.from_address
        message["To"] = to
        message.set_content(body)
        with smtplib.SMTP(self.host, self.port, timeout=10) as client:
            if self.use_tls:
                client.starttls()
            if self.username:
                client.login(self.username, self.password or "")
            client.send_message(message)


class NullEmailSender:
    """No SMTP configured — logs the email instead of sending it. The default wherever
    `SMTP_HOST` isn't set (local/memory-profile dev), same graceful-degradation pattern
    as this codebase's other optional externally-backed capabilities (the LLM clients,
    `user_admin`)."""

    def send(self, to: str, subject: str, body: str) -> None:
        log.info("email suppressed (no SMTP configured): to=%s subject=%r\n%s", to, subject, body)
