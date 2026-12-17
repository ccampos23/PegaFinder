from __future__ import annotations

import email
import imaplib
import os
import re
import socket
from email.header import decode_header
from email.message import Message

from pegafinder.models import JobAlert


IMAP_HOST = "imap.gmail.com"
IMAP_TIMEOUT_SECONDS = 25


def _decode_header(value: str) -> str:
    parts = decode_header(value)
    decoded: list[str] = []
    for text, charset in parts:
        if isinstance(text, bytes):
            decoded.append(text.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(text)
    return "".join(decoded).strip()


def _extract_text_from_message(message: Message) -> str:
    if message.is_multipart():
        payload_parts: list[str] = []
        for part in message.walk():
            content_type = part.get_content_type()
            if content_type in {"text/plain", "text/html"}:
                payload = part.get_payload(decode=True)
                if payload is None:
                    continue
                payload_parts.append(payload.decode(part.get_content_charset() or "utf-8", errors="replace"))
        return "\n".join(payload_parts)

    payload = message.get_payload(decode=True)
    if payload is None:
        return ""
    return payload.decode(message.get_content_charset() or "utf-8", errors="replace")


def _extract_first_job_url(text: str) -> str:
    urls = re.findall(r"https?://[^\s\"'>]+", text)
    for url in urls:
        if "linkedin.com/jobs" in url:
            return url
    return urls[0] if urls else ""


def _extract_company(subject: str) -> str:
    if " at " in subject.lower():
        parts = re.split(r"\sat\s", subject, flags=re.IGNORECASE)
        if len(parts) >= 2:
            return parts[1].split("|")[0].strip()
    return ""


def fetch_linkedin_job_alerts(label: str, max_emails: int = 30) -> list[JobAlert]:
    gmail_user = os.getenv("GMAIL_EMAIL", "").strip()
    gmail_password = os.getenv("GMAIL_APP_PASSWORD", "").strip()

    if not gmail_user or not gmail_password:
        raise RuntimeError(
            "Faltan variables de Gmail. Define GMAIL_EMAIL y GMAIL_APP_PASSWORD."
        )

    socket.setdefaulttimeout(IMAP_TIMEOUT_SECONDS)
    client = imaplib.IMAP4_SSL(IMAP_HOST)

    try:
        client.login(gmail_user, gmail_password)

        select_status, _ = client.select(f'"{label}"', readonly=True)
        if select_status != "OK":
            raise RuntimeError(
                f"No pude abrir la etiqueta '{label}'. Revisa el nombre exacto en Gmail."
            )

        search_status, data = client.search(None, "ALL")
        if search_status != "OK":
            raise RuntimeError("No pude buscar correos en Gmail para esa etiqueta.")

        email_ids = data[0].split()
        selected_ids = email_ids[-max_emails:]
        alerts: list[JobAlert] = []

        for mail_id in selected_ids:
            fetch_status, message_data = client.fetch(mail_id, "(RFC822)")
            if fetch_status != "OK" or not message_data:
                continue

            raw = message_data[0][1]
            message = email.message_from_bytes(raw)
            subject = _decode_header(message.get("Subject", ""))
            sender = _decode_header(message.get("From", ""))
            if "linkedin" not in sender.lower() and "linkedin" not in subject.lower():
                continue

            body = _extract_text_from_message(message)
            job_url = _extract_first_job_url(body)
            city = ""
            lowered = f"{subject} {body}".lower()
            if "santiago" in lowered:
                city = "Santiago, Chile"
            elif "concepcion" in lowered or "concepción" in lowered:
                city = "Concepcion, Chile"

            alerts.append(
                JobAlert(
                    source="linkedin",
                    title=subject,
                    company=_extract_company(subject),
                    city=city,
                    summary=body[:800],
                    url=job_url,
                    email_subject=subject,
                    email_date=_decode_header(message.get("Date", "")),
                )
            )

        return alerts
    finally:
        try:
            client.logout()
        except (OSError, TimeoutError):
            # Algunos servidores IMAP se quedan esperando al cerrar.
            # No queremos cortar la ejecucion por eso.
            pass
