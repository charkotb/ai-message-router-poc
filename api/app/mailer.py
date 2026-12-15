from email.message import EmailMessage
from email.utils import formatdate, make_msgid
import aiosmtplib

from app.config import settings


def build_department_email(
    *,
    sender_from: str,
    recipient: str,
    reply_to: str,
    subject: str,
    body: str,
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = sender_from
    msg["To"] = recipient
    msg["Reply-To"] = reply_to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="example.com")
    msg["X-Routed-By"] = "AI-Message-Router-PoC"
    msg.set_content(body, subtype="plain", charset="utf-8")
    return msg


async def send_smtp_email(
    *,
    recipient: str,
    reply_to: str,
    subject: str,
    body: str,
    smtp_host: str | None = None,
    smtp_port: int | None = None,
    sender_from: str | None = None,
) -> None:
    msg = build_department_email(
        sender_from=sender_from or settings.smtp_from,
        recipient=recipient,
        reply_to=reply_to,
        subject=subject,
        body=body,
    )
    await aiosmtplib.send(
        msg,
        hostname=smtp_host or settings.smtp_host,
        port=smtp_port or settings.smtp_port,
    )
