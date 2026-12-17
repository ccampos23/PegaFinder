from __future__ import annotations

import json
import urllib.error
import urllib.request


TELEGRAM_API_BASE = "https://api.telegram.org"
TELEGRAM_MESSAGE_LIMIT = 4000


def _post_send_message(bot_token: str, payload: dict[str, object]) -> None:
    body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
    request = urllib.request.Request(
        url=f"{TELEGRAM_API_BASE}/bot{bot_token}/sendMessage",
        data=body,
        method="POST",
        headers={"Content-Type": "application/json"},
    )

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw_body = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Telegram devolvio error HTTP {error.code}: {details}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"No pude conectar con Telegram: {error.reason}") from error

    parsed = json.loads(raw_body)
    if not parsed.get("ok"):
        raise RuntimeError(f"Telegram devolvio respuesta invalida: {raw_body}")


def _chunk_text(text: str, max_length: int = TELEGRAM_MESSAGE_LIMIT) -> list[str]:
    if len(text) <= max_length:
        return [text]

    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= max_length:
            chunks.append(remaining)
            break

        split_at = remaining.rfind("\n", 0, max_length)
        if split_at <= 0:
            split_at = max_length

        chunks.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()

    return chunks


def send_message(
    bot_token: str,
    chat_id: str,
    text: str,
    inline_buttons: list[list[dict[str, str]]] | None = None,
) -> None:
    if inline_buttons:
        if len(text) > TELEGRAM_MESSAGE_LIMIT:
            raise RuntimeError("El mensaje con botones supera el limite de Telegram.")
        payload: dict[str, object] = {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": True,
            "reply_markup": {"inline_keyboard": inline_buttons},
        }
        _post_send_message(bot_token, payload)
        return

    message_parts = _chunk_text(text)
    for part in message_parts:
        payload = {
            "chat_id": chat_id,
            "text": part,
            "disable_web_page_preview": True,
        }
        _post_send_message(bot_token, payload)
