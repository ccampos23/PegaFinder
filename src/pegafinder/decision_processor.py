from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


def _read_json_lines(file_path: Path) -> list[dict[str, Any]]:
    if not file_path.exists():
        return []

    rows: list[dict[str, Any]] = []
    for raw_line in file_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parsed = json.loads(line)
        if isinstance(parsed, dict):
            rows.append(parsed)
    return rows


def _load_last_digest(project_root: Path) -> dict[int, dict[str, Any]]:
    digest_file = project_root / "data" / "last_digest.json"
    if not digest_file.exists():
        return {}

    parsed = json.loads(digest_file.read_text(encoding="utf-8"))
    offers = parsed.get("offers", [])
    mapping: dict[int, dict[str, Any]] = {}
    if isinstance(offers, list):
        for raw_offer in offers:
            if not isinstance(raw_offer, dict):
                continue
            raw_index = raw_offer.get("index")
            if isinstance(raw_index, int):
                mapping[raw_index] = raw_offer
    return mapping


def _decision_key(decision: dict[str, Any]) -> str:
    timestamp = decision.get("timestamp", "")
    action = decision.get("action", "")
    callback_data = decision.get("callbackData", "")
    message_id = decision.get("message", {}).get("messageId", "")
    return f"{timestamp}|{action}|{callback_data}|{message_id}"


def _load_processed_keys(file_path: Path) -> set[str]:
    if not file_path.exists():
        return set()
    return {line.strip() for line in file_path.read_text(encoding="utf-8").splitlines() if line.strip()}


def _save_processed_keys(file_path: Path, keys: set[str]) -> None:
    file_path.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(keys)
    file_path.write_text("\n".join(ordered) + ("\n" if ordered else ""), encoding="utf-8")


def _build_email_draft(offer: dict[str, Any]) -> str:
    title = str(offer.get("title", "Oferta"))
    company = str(offer.get("company", "Empresa"))
    city = str(offer.get("city", ""))
    url = str(offer.get("url", ""))

    lines = [
        f"Subject: Postulacion - {title}",
        "",
        f"Hola equipo de {company},",
        "",
        f"Me interesa la vacante '{title}'{f' en {city}' if city else ''}.",
        "Adjunto mi CV adaptado para esta oportunidad.",
        "",
        "Quedo atento para coordinar una entrevista.",
        "",
        "Saludos,",
        "[TU NOMBRE]",
        "[TU TELEFONO]",
        "[TU LINKEDIN]",
    ]

    if url:
        lines.extend(["", f"Referencia de la oferta: {url}"])

    return "\n".join(lines)


def _write_draft(project_root: Path, offer: dict[str, Any], decision: dict[str, Any]) -> Path:
    drafts_dir = project_root / "data" / "email_drafts"
    drafts_dir.mkdir(parents=True, exist_ok=True)

    timestamp = int(time.time())
    index = offer.get("index", "x")
    draft_name = f"draft_{timestamp}_{index}.txt"
    draft_path = drafts_dir / draft_name

    content = _build_email_draft(offer)
    decision_note = json.dumps(decision, ensure_ascii=True)
    draft_path.write_text(content + "\n\n---\nDecision context:\n" + decision_note + "\n", encoding="utf-8")
    return draft_path


def process_telegram_decisions(project_root: Path) -> dict[str, int]:
    decisions_file = project_root / "data" / "telegram_decisions.jsonl"
    processed_file = project_root / "data" / "processed_decisions.txt"

    decisions = _read_json_lines(decisions_file)
    if not decisions:
        return {"total": 0, "new": 0, "applies": 0, "ignored": 0, "drafts": 0, "skipped": 0}

    offers_by_index = _load_last_digest(project_root)
    processed_keys = _load_processed_keys(processed_file)

    total = len(decisions)
    new_count = 0
    applies = 0
    ignored = 0
    drafts = 0
    skipped = 0

    for decision in decisions:
        key = _decision_key(decision)
        if key in processed_keys:
            continue

        new_count += 1
        processed_keys.add(key)

        action = str(decision.get("action", "")).strip().lower()
        job_index = decision.get("jobIndex")

        if action == "ignore":
            ignored += 1
            continue

        if action == "apply":
            applies += 1
            if not isinstance(job_index, int):
                skipped += 1
                continue

            offer = offers_by_index.get(job_index)
            if offer is None:
                skipped += 1
                continue

            _write_draft(project_root=project_root, offer=offer, decision=decision)
            drafts += 1
            continue

        skipped += 1

    _save_processed_keys(processed_file, processed_keys)

    return {
        "total": total,
        "new": new_count,
        "applies": applies,
        "ignored": ignored,
        "drafts": drafts,
        "skipped": skipped,
    }
