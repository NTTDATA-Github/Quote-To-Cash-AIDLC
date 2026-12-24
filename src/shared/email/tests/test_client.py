"""EmailSender (BE-14). `SmtpEmailSender` is proven against a real local SMTP server (a
stdlib `smtpd.SMTPServer` subclass on `localhost`, a real socket/handshake/DATA command —
not a mocked `smtplib.SMTP` object), the strongest check available without a real relay."""

from __future__ import annotations

import asyncore
import smtpd
import threading
import time

from src.shared.email.client import NullEmailSender, SmtpEmailSender


class _CapturingSmtpServer(smtpd.SMTPServer):
    def __init__(self, addr: tuple[str, int]) -> None:
        super().__init__(addr, None, decode_data=False)
        self.received: list[tuple[str, list[str], bytes]] = []

    def process_message(self, peer, mailfrom, rcpttos, data, **kwargs):  # type: ignore[no-untyped-def]
        self.received.append((mailfrom, list(rcpttos), data))


def _run_local_smtp_server() -> tuple[_CapturingSmtpServer, int, threading.Thread]:
    server = _CapturingSmtpServer(("127.0.0.1", 0))
    port = server.socket.getsockname()[1]
    thread = threading.Thread(target=asyncore.loop, kwargs={"timeout": 0.1}, daemon=True)
    thread.start()
    return server, port, thread


def test_smtp_email_sender_delivers_a_real_message_over_a_real_socket() -> None:
    server, port, _thread = _run_local_smtp_server()
    try:
        sender = SmtpEmailSender(
            host="127.0.0.1", port=port, from_address="orders@o2c-portal.local", use_tls=False
        )

        sender.send("reseller@example.com", "Quote qot_123 from Acme Distribution", "See attached.")

        for _ in range(50):  # the server loop runs in its own thread; give it a moment
            if server.received:
                break
            time.sleep(0.05)
    finally:
        server.close()

    assert len(server.received) == 1
    mailfrom, rcpttos, data = server.received[0]
    assert mailfrom == "orders@o2c-portal.local"
    assert rcpttos == ["reseller@example.com"]
    assert b"Subject: Quote qot_123 from Acme Distribution" in data
    assert b"See attached." in data


def test_null_email_sender_does_not_raise(caplog) -> None:  # type: ignore[no-untyped-def]
    NullEmailSender().send("reseller@example.com", "subject", "body")  # must not raise
