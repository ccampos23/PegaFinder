from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


TELEGRAM_API_BASE = "https://api.telegram.org"


def _telegram_get(bot_token: str, method: str, params: dict[str, Any]) -> dict[str, Any]:
    query = urllib.parse.urlencode(params)
    url = f"{TELEGRAM_API_BASE}/bot{bot_token}/{method}?{query}"
    request = urllib.request.Request(url=url, method="GET")

    try:
        with urllib.request.urlopen(request, timeout=35) as response:
            raw_body = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Telegram devolvio error HTTP {error.code}: {details}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"No pude conectar con Telegram: {error.reason}") from error

    parsed = json.loads(raw_body)
    if not parsed.get("ok"):
        raise RuntimeError(f"Telegram devolvio respuesta invalida: {raw_body}")
    return parsed


def fetch_updates(bot_token: str, offset: int | None, timeout_seconds: int) -> list[dict[str, Any]]:
    params: dict[str, Any] = {"timeout": timeout_seconds, "allowed_updates": json.dumps(["callback_query"])}
    if offset is not None:
        params["offset"] = offset
    parsed = _telegram_get(bot_token=bot_token, method="getUpdates", params=params)
    results = parsed.get("result", [])
    return results if isinstance(results, list) else []


def answer_callback_query(bot_token: str, callback_query_id: str, text: str) -> None:
    _telegram_get(
        bot_token=bot_token,
        method="answerCallbackQuery",
        params={"callback_query_id": callback_query_id, "text": text, "show_alert": "false"},
    )


def load_offset(offset_file: Path) -> int | None:
    if not offset_file.exists():
        return None
    raw_value = offset_file.read_text(encoding="utf-8").strip()
    if not raw_value:
        return None
    return int(raw_value)


def save_offset(offset_file: Path, offset: int) -> None:
    offset_file.parent.mkdir(parents=True, exist_ok=True)
    offset_file.write_text(str(offset), encoding="utf-8")


def append_decision(decisions_file: Path, payload: dict[str, Any]) -> None:
    decisions_file.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(payload, ensure_ascii=True)
    with decisions_file.open("a", encoding="utf-8") as file:
        file.write(line + "\n")


def parse_callback_action(callback_data: str) -> tuple[str, int | None]:
    if ":" not in callback_data:
        return callback_data.strip().lower(), None
    action, raw_index = callback_data.split(":", 1)
    try:
        parsed_index = int(raw_index)
    except ValueError:
        parsed_index = None
    return action.strip().lower(), parsed_index


def listen_for_button_actions(
    bot_token: str,
    decisions_file: Path,
    offset_file: Path,
    duration_seconds: int,
    poll_timeout_seconds: int,
) -> int:
    start_time = time.time()
    current_offset = load_offset(offset_file)
    processed = 0

    while (time.time() - start_time) < duration_seconds:
        updates = fetch_updates(
            bot_token=bot_token,
            offset=current_offset,
            timeout_seconds=poll_timeout_seconds,
        )

        if not updates:
            continue

        for update in updates:
            update_id = int(update.get("update_id", 0))
            current_offset = update_id + 1

            callback_query = update.get("callback_query")
            if not isinstance(callback_query, dict):
                continue

            callback_id = str(callback_query.get("id", ""))
            callback_data = str(callback_query.get("data", "")).strip()
            action, job_index = parse_callback_action(callback_data)

            user = callback_query.get("from", {})
            message = callback_query.get("message", {})
            decision_payload = {
                "timestamp": int(time.time()),
                "action": action,
                "jobIndex": job_index,
                "callbackData": callback_data,
                "telegramUser": {
                    "id": user.get("id"),
                    "username": user.get("username"),
                    "firstName": user.get("first_name"),
                },
                "message": {
                    "messageId": message.get("message_id"),
                    "text": message.get("text", ""),
                },
            }
            append_decision(decisions_file, decision_payload)

            if callback_id:
                if action == "ignore":
                    answer_callback_query(bot_token=bot_token, callback_query_id=callback_id, text="Oferta marcada como ignorada")
                elif action == "apply":
                    answer_callback_query(bot_token=bot_token, callback_query_id=callback_id, text="Solicitud recibida: envio de correo (pendiente de implementar)")
                else:
                    answer_callback_query(bot_token=bot_token, callback_query_id=callback_id, text="Accion recibida")

            processed += 1

        if current_offset is not None:
            save_offset(offset_file, current_offset)

    return processed
