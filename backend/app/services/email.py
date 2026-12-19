"""Transactional email with *truthful* delivery results.

Providers (chosen by configuration, see ``Settings.email_provider``):

* ``resend``  - Resend REST API (https://resend.com/docs/api-reference/emails/send-email). Used when RESEND_API_KEY is set.
* ``smtp``    - classic SMTP, used when SMTP_HOST is set and there is no Resend key.
* ``console`` - development / test only. Nothing is delivered: the message (with its link) is kept in ``OUTBOX`` and
                printed to the backend log so flows can be completed locally. Reported as ``console``, never as ``sent``.
* ``none``    - production without any provider. Reported as ``not_configured``.

Every send returns an :class:`EmailResult`. ``status == "sent"`` means the provider *accepted* the message (for Resend:
HTTP 2xx with a message id). That is the strongest claim an API can make; inbox placement is outside our control.
API keys, SMTP passwords, recipient addresses and verification/reset links are never written to production logs.
"""
from __future__ import annotations

import hashlib
import html
import logging
import smtplib
import time
from dataclasses import dataclass
from email.message import EmailMessage

import httpx

from app.core.config import get_settings

log = logging.getLogger("email")
OUTBOX: list[dict] = []  # inspected by tests and the dev console only

RESEND_ENDPOINT = "https://api.resend.com/emails"
_sleep = time.sleep                      # patched in tests
_TRANSPORT: httpx.BaseTransport | None = None  # tests inject an httpx.MockTransport; None = real network


@dataclass(frozen=True)
class EmailResult:
    status: str                      # sent | failed | not_configured | console
    provider: str
    message_id: str | None = None
    reason: str | None = None        # operator-facing diagnosis (logged); never shown verbatim to end users
    retryable: bool = False

    @property
    def ok(self) -> bool:
        """True only when a real provider accepted the message."""
        return self.status == "sent"


def _domain(addr: str) -> str:
    return addr.rsplit("@", 1)[-1].lower() if "@" in addr else "unknown"


# ------------------------------------------------------------------ providers
def _send_resend(to: str, subject: str, text: str, html_body: str | None, idem_key: str | None) -> EmailResult:
    s = get_settings()
    payload = {"from": s.email_sender, "to": [to], "subject": subject, "text": text}
    if html_body:
        payload["html"] = html_body
    headers = {"Authorization": f"Bearer {s.resend_api_key}", "Content-Type": "application/json",
               "User-Agent": "cardioinsight-ai/1.0"}
    if idem_key:
        headers["Idempotency-Key"] = idem_key  # a retry after a timeout can never produce a duplicate email

    last: EmailResult | None = None
    for attempt in (1, 2):
        try:
            with httpx.Client(timeout=s.email_timeout_seconds, transport=_TRANSPORT) as client:
                r = client.post(RESEND_ENDPOINT, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            last = EmailResult("failed", "resend", reason=f"network error: {type(exc).__name__}", retryable=True)
        else:
            body = {}
            try:
                body = r.json() if r.content else {}
            except ValueError:
                pass
            if 200 <= r.status_code < 300:
                mid = body.get("id") if isinstance(body, dict) else None
                if mid:
                    return EmailResult("sent", "resend", message_id=str(mid))
                last = EmailResult("failed", "resend", reason=f"HTTP {r.status_code} without a message id")
                break
            detail = (body.get("message") or body.get("name") or "") if isinstance(body, dict) else ""
            retryable = r.status_code == 429 or r.status_code >= 500
            last = EmailResult("failed", "resend", reason=f"HTTP {r.status_code}: {str(detail)[:200]}", retryable=retryable)
            if not retryable:
                break
        if attempt == 1 and last.retryable:
            _sleep(0.5)
            continue
        break
    assert last is not None
    log.error("resend delivery failed (to_domain=%s): %s", _domain(to), last.reason)  # no key, no address, no link
    return last


def _send_smtp(to: str, subject: str, text: str, html_body: str | None) -> EmailResult:
    s = get_settings()
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.email_sender, to, subject
    msg.set_content(text)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    try:
        smtp_cm = (smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=s.email_timeout_seconds) if s.smtp_port == 465
                   else smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.email_timeout_seconds))
        with smtp_cm as smtp:
            if s.smtp_port != 465:
                smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password or "")
            smtp.send_message(msg)
        return EmailResult("sent", "smtp")
    except Exception as exc:  # noqa: BLE001
        log.error("smtp delivery failed (to_domain=%s): %s", _domain(to), type(exc).__name__)
        return EmailResult("failed", "smtp", reason=f"{type(exc).__name__}", retryable=True)


def send_email(to: str, subject: str, text: str, html_body: str | None = None, idempotency_key: str | None = None) -> EmailResult:
    s = get_settings()
    provider = s.email_provider
    if provider == "resend":
        return _send_resend(to, subject, text, html_body, idempotency_key)
    if provider == "smtp":
        return _send_smtp(to, subject, text, html_body)
    if provider == "none":
        log.error("No email provider configured (set RESEND_API_KEY and EMAIL_FROM): email was NOT sent")
        return EmailResult("not_configured", "none", reason="no email provider configured")
    # console provider: development / test only. Nothing leaves this machine.
    OUTBOX.append({"to": to, "subject": subject, "text": text})
    del OUTBOX[:-50]
    log.warning("EMAIL NOT SENT (no provider configured; development console mode) to %s | %s\n%s", to, subject, text)
    return EmailResult("console", "console")


# ------------------------------------------------------------------ templates
def _layout(heading: str, name: str, intro: str, button: str, link: str, footer: str) -> str:
    n, h, i, b, l, f = (html.escape(x, quote=True) for x in (name, heading, intro, button, link, footer))
    return f"""<!doctype html><html><body style="margin:0;background:#F1F5FA;font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#0B1F3A">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="padding:24px 12px"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#ffffff;border-radius:14px;padding:32px">
<tr><td style="font-size:18px;font-weight:700;color:#0B1F3A">CardioInsight AI</td></tr>
<tr><td style="padding-top:20px;font-size:20px;font-weight:700">{h}</td></tr>
<tr><td style="padding-top:12px;font-size:15px;line-height:1.55">Hello {n},<br><br>{i}</td></tr>
<tr><td style="padding:24px 0"><a href="{l}" style="background:#0B7F8A;color:#ffffff;text-decoration:none;font-weight:600;padding:12px 22px;border-radius:10px;display:inline-block">{b}</a></td></tr>
<tr><td style="font-size:13px;line-height:1.5;color:#475569">If the button does not work, copy this address into your browser:<br><span style="word-break:break-all">{l}</span></td></tr>
<tr><td style="padding-top:20px;font-size:12px;line-height:1.5;color:#64748B">{f}</td></tr>
</table></td></tr></table></body></html>"""


def verification_email(to: str, name: str, token: str) -> EmailResult:
    s = get_settings()
    link = f"{s.frontend_url}/verify-email?token={token}"
    hours = s.email_token_hours
    text = (f"Hello {name},\n\nConfirm your email address:\n{link}\n\nThis link expires in {hours} hours and can be used once. "
            "If you did not create an account, ignore this message.")
    body = _layout("Confirm your email address", name,
                   f"Thanks for creating a CardioInsight AI account. Please confirm your email address. This link expires in {hours} hours and can be used once.",
                   "Verify email address", link, "If you did not create an account, you can safely ignore this message.")
    return send_email(to, "Verify your CardioInsight AI email", text, body,
                      idempotency_key="verify-" + hashlib.sha256(token.encode()).hexdigest()[:40])


def reset_email(to: str, name: str, token: str) -> EmailResult:
    s = get_settings()
    link = f"{s.frontend_url}/reset-password?token={token}"
    text = (f"Hello {name},\n\nReset your password:\n{link}\n\nThis link expires in {s.reset_token_minutes} minutes and works once. "
            "If you did not request this, you can ignore this message.")
    body = _layout("Reset your password", name,
                   f"We received a request to reset your password. This link expires in {s.reset_token_minutes} minutes and works once.",
                   "Choose a new password", link, "If you did not request this, you can safely ignore this message. Your password will not change.")
    return send_email(to, "Reset your CardioInsight AI password", text, body,
                      idempotency_key="reset-" + hashlib.sha256(token.encode()).hexdigest()[:40])
