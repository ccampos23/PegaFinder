from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

from pegafinder.config_loader import load_project_configs, load_yaml
from pegafinder.dashboard_app import launch_dashboard
from pegafinder.decision_processor import process_telegram_decisions
from pegafinder.env_loader import load_env_file
from pegafinder.linkedin_gmail_fetcher import fetch_linkedin_job_alerts
from pegafinder.models import JobAlert, ScoredJob
from pegafinder.scoring import score_job
from pegafinder.scoring_test_runner import run_scoring_test_cases
from pegafinder.telegram_listener import listen_for_button_actions
from pegafinder.telegram_notifier import send_message


def _collect_scored_jobs(
    project_root: Path,
    max_emails: int,
    minimum_score_override: int | None,
) -> tuple[list[ScoredJob], list[ScoredJob], list[ScoredJob], int, list[str], list[str]]:
    sources_config, role_config, _profile_config = load_project_configs(project_root)

    labels = sources_config["sources"][0]["config"]["labels"]
    linkedin_label = labels[0]
    include_keywords = role_config["searchProfile"]["includeKeywords"]
    exclude_keywords = role_config["searchProfile"]["excludeKeywords"]
    minimum_score = (
        minimum_score_override
        if minimum_score_override is not None
        else int(role_config["scoring"]["minimumScore"])
    )
    max_items = int(sources_config["digest"]["maxItems"])

    jobs = fetch_linkedin_job_alerts(label=linkedin_label, max_emails=max_emails)
    scored_jobs = [
        score_job(
            job=job,
            include_keywords=include_keywords,
            exclude_keywords=exclude_keywords,
            minimum_score=minimum_score,
        )
        for job in jobs
    ]

    passed_jobs = [job for job in scored_jobs if job.passed_threshold]
    passed_jobs.sort(key=lambda item: item.score, reverse=True)
    selected_jobs = passed_jobs[:max_items]

    return scored_jobs, passed_jobs, selected_jobs, minimum_score, include_keywords, exclude_keywords


def _build_digest_summary_text(selected_jobs: list[ScoredJob], minimum_score: int, max_items: int) -> str:
    if not selected_jobs:
        return (
            "PegaFinder - Resumen de hoy\n"
            f"No encontre ofertas que superen el puntaje minimo ({minimum_score})."
        )

    return "\n".join(
        [
            "PegaFinder - Resumen de ofertas",
            f"Puntaje minimo: {minimum_score}",
            f"Ofertas encontradas: {len(selected_jobs)} de {max_items}",
        ]
    )


def _build_offer_message_text(index: int, scored: ScoredJob) -> str:
    reasons = ", ".join(scored.reasons) if scored.reasons else "Sin detalles"
    return "\n".join(
        [
            f"Oferta {index}",
            f"Score: {scored.score}",
            f"Cargo: {scored.job.title}",
            f"Empresa: {scored.job.company or 'No detectada'}",
            f"Ciudad: {scored.job.city or 'No detectada'}",
            f"Link: {scored.job.url or 'No detectado'}",
            f"Por que se eligio: {reasons}",
        ]
    )


def _build_offer_buttons(index: int) -> list[list[dict[str, str]]]:
    return [
        [
            {"text": "🔴 Ignorar", "callback_data": f"ignore:{index}"},
            {"text": "🟢 Enviar correo", "callback_data": f"apply:{index}"},
        ]
    ]


def _save_last_digest_context(project_root: Path, selected_jobs: list[ScoredJob]) -> None:
    data_dir = project_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    payload = {
        "createdAt": int(time.time()),
        "offers": [
            {
                "index": index,
                "score": scored.score,
                "title": scored.job.title,
                "company": scored.job.company,
                "city": scored.job.city,
                "url": scored.job.url,
            }
            for index, scored in enumerate(selected_jobs, start=1)
        ],
    }
    (data_dir / "last_digest.json").write_text(
        json.dumps(payload, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )


def _send_digest_messages(
    selected_jobs: list[ScoredJob],
    minimum_score: int,
    max_items: int,
    dry_run: bool,
    bot_token: str,
    chat_id: str,
) -> None:
    summary = _build_digest_summary_text(
        selected_jobs=selected_jobs,
        minimum_score=minimum_score,
        max_items=max_items,
    )

    if dry_run:
        print("Mensaje 1 (resumen):")
        print("-" * 70)
        print(summary)
        for index, scored in enumerate(selected_jobs, start=1):
            print("-" * 70)
            print(f"Mensaje {index + 1} (oferta):")
            print(_build_offer_message_text(index=index, scored=scored))
            print("Botones: [Ignorar] [Enviar correo]")
        return

    send_message(bot_token=bot_token, chat_id=chat_id, text=summary)
    for index, scored in enumerate(selected_jobs, start=1):
        send_message(
            bot_token=bot_token,
            chat_id=chat_id,
            text=_build_offer_message_text(index=index, scored=scored),
            inline_buttons=_build_offer_buttons(index=index),
        )


def _limit_selected_jobs_for_test(
    selected_jobs: list[ScoredJob],
    total_messages: int,
) -> list[ScoredJob]:
    if total_messages < 1:
        raise ValueError("total_messages debe ser mayor o igual a 1.")
    if total_messages == 1:
        return []
    offers_to_send = total_messages - 1
    return selected_jobs[:offers_to_send]


def _collect_scored_jobs_from_cases(
    project_root: Path,
    cases_file: Path,
    minimum_score_override: int | None,
) -> tuple[list[ScoredJob], list[ScoredJob], list[ScoredJob], int]:
    sources_config, role_config, _profile_config = load_project_configs(project_root)
    include_keywords = role_config["searchProfile"]["includeKeywords"]
    exclude_keywords = role_config["searchProfile"]["excludeKeywords"]
    minimum_score = (
        minimum_score_override
        if minimum_score_override is not None
        else int(role_config["scoring"]["minimumScore"])
    )
    max_items = int(sources_config["digest"]["maxItems"])

    data = load_yaml(cases_file)
    raw_cases = data.get("cases", [])
    if not isinstance(raw_cases, list):
        raise ValueError("El archivo de casos no tiene una lista valida en 'cases'.")

    scored_jobs: list[ScoredJob] = []
    for raw_case in raw_cases:
        if not isinstance(raw_case, dict):
            continue

        title = str(raw_case.get("title", "")).strip()
        if not title:
            continue

        summary = str(raw_case.get("summary", "")).strip()
        company = str(raw_case.get("company", "")).strip()
        city = str(raw_case.get("city", "")).strip()
        url = str(raw_case.get("url", "")).strip()

        job = JobAlert(
            source="test-case",
            title=title,
            company=company,
            city=city,
            summary=summary,
            url=url,
            email_subject=title,
            email_date="",
        )

        scored_jobs.append(
            score_job(
                job=job,
                include_keywords=include_keywords,
                exclude_keywords=exclude_keywords,
                minimum_score=minimum_score,
            )
        )

    passed_jobs = [job for job in scored_jobs if job.passed_threshold]
    passed_jobs.sort(key=lambda item: item.score, reverse=True)
    selected_jobs = passed_jobs[:max_items]
    return scored_jobs, passed_jobs, selected_jobs, minimum_score


def _run_linkedin_fetch(
    project_root: Path,
    max_emails: int,
    minimum_score_override: int | None,
    show_reviewed_limit: int,
    export_json: Path | None,
) -> int:
    scored_jobs, passed_jobs, selected_jobs, minimum_score, include_keywords, exclude_keywords = _collect_scored_jobs(
        project_root=project_root,
        max_emails=max_emails,
        minimum_score_override=minimum_score_override,
    )

    sources_config, _role_config, _profile_config = load_project_configs(project_root)
    max_items = int(sources_config["digest"]["maxItems"])

    print(f"Total correos procesados: {len(scored_jobs)} (limite actual: {max_emails})")
    print(f"Criterio de corte (score minimo): {minimum_score}")
    print(f"Ofertas que pasaron score minimo ({minimum_score}): {len(passed_jobs)}")
    print(f"Ofertas seleccionadas para digest: {len(selected_jobs)}")
    print(f"Palabras que suman puntaje: {', '.join(include_keywords)}")
    print(f"Palabras que restan puntaje: {', '.join(exclude_keywords)}")
    print("-" * 70)

    if selected_jobs:
        print("Ofertas elegidas por el programa:")
    else:
        print("No hubo ofertas elegidas por el programa.")

    for index, scored in enumerate(selected_jobs, start=1):
        print(f"[{index}] Score {scored.score} | {scored.job.title}")
        print(f"    Empresa: {scored.job.company or 'No detectada'}")
        print(f"    Ciudad: {scored.job.city or 'No detectada'}")
        print(f"    URL: {scored.job.url or 'No detectada'}")
        print(f"    Razones: {', '.join(scored.reasons) if scored.reasons else 'Sin matches claros'}")

    if scored_jobs:
        print("-" * 70)
        print(f"Top {min(show_reviewed_limit, len(scored_jobs))} revisadas (pasan y no pasan):")
        print("-" * 70)
        top_scored = sorted(scored_jobs, key=lambda item: item.score, reverse=True)[:show_reviewed_limit]
        for index, scored in enumerate(top_scored, start=1):
            status = "PASA" if scored.passed_threshold else "NO PASA"
            print(f"[{index}] Score {scored.score} ({status}) | {scored.job.title}")
            print(f"    Empresa: {scored.job.company or 'No detectada'}")
            print(f"    Ciudad: {scored.job.city or 'No detectada'}")
            print(f"    URL: {scored.job.url or 'No detectada'}")
            print(f"    Razones: {', '.join(scored.reasons) if scored.reasons else 'Sin matches claros'}")

    if export_json is not None:
        payload = {
            "minimumScore": minimum_score,
            "maxEmails": max_emails,
            "totalProcessed": len(scored_jobs),
            "totalPassed": len(passed_jobs),
            "totalSelected": len(selected_jobs),
            "selected": [
                {
                    "score": item.score,
                    "passed": item.passed_threshold,
                    "title": item.job.title,
                    "company": item.job.company,
                    "city": item.job.city,
                    "url": item.job.url,
                    "reasons": item.reasons,
                }
                for item in selected_jobs
            ],
            "reviewed": [
                {
                    "score": item.score,
                    "passed": item.passed_threshold,
                    "title": item.job.title,
                    "company": item.job.company,
                    "city": item.job.city,
                    "url": item.job.url,
                    "reasons": item.reasons,
                }
                for item in sorted(scored_jobs, key=lambda value: value.score, reverse=True)
            ],
        }
        export_json.parent.mkdir(parents=True, exist_ok=True)
        export_json.write_text(json.dumps(payload, ensure_ascii=True, indent=2), encoding="utf-8")
        print("-" * 70)
        print(f"Reporte guardado en: {export_json}")

    return 0


def _run_send_digest(
    project_root: Path,
    max_emails: int,
    minimum_score_override: int | None,
    dry_run: bool,
) -> int:
    scored_jobs, _passed_jobs, selected_jobs, minimum_score, _include_keywords, _exclude_keywords = (
        _collect_scored_jobs(
            project_root=project_root,
            max_emails=max_emails,
            minimum_score_override=minimum_score_override,
        )
    )

    sources_config, _role_config, _profile_config = load_project_configs(project_root)
    max_items = int(sources_config["digest"]["maxItems"])
    _save_last_digest_context(project_root=project_root, selected_jobs=selected_jobs)
    if dry_run:
        print("Modo simulacion activo. NO se enviaron mensajes a Telegram.")
        _send_digest_messages(
            selected_jobs=selected_jobs,
            minimum_score=minimum_score,
            max_items=max_items,
            dry_run=True,
            bot_token="",
            chat_id="",
        )
        return 0

    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        raise RuntimeError(
            "Faltan variables de Telegram. Define TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID."
        )

    _send_digest_messages(
        selected_jobs=selected_jobs,
        minimum_score=minimum_score,
        max_items=max_items,
        dry_run=False,
        bot_token=bot_token,
        chat_id=chat_id,
    )
    print("Mensajes enviados a Telegram correctamente.")
    print(
        f"Mensajes enviados: {len(selected_jobs) + 1} "
        f"(1 resumen + {len(selected_jobs)} ofertas)"
    )
    print(f"Ofertas procesadas: {len(scored_jobs)} | Ofertas enviadas: {len(selected_jobs)}")
    return 0


def _run_send_digest_from_cases(
    project_root: Path,
    cases_file: Path,
    minimum_score_override: int | None,
    dry_run: bool,
    total_messages: int,
) -> int:
    scored_jobs, _passed_jobs, selected_jobs, minimum_score = _collect_scored_jobs_from_cases(
        project_root=project_root,
        cases_file=cases_file,
        minimum_score_override=minimum_score_override,
    )

    sources_config, _role_config, _profile_config = load_project_configs(project_root)
    max_items = int(sources_config["digest"]["maxItems"])
    selected_jobs_for_test = _limit_selected_jobs_for_test(
        selected_jobs=selected_jobs,
        total_messages=total_messages,
    )
    _save_last_digest_context(project_root=project_root, selected_jobs=selected_jobs_for_test)

    if dry_run:
        print("Modo simulacion activo con casos fake. NO se enviaron mensajes a Telegram.")
        _send_digest_messages(
            selected_jobs=selected_jobs_for_test,
            minimum_score=minimum_score,
            max_items=max_items,
            dry_run=True,
            bot_token="",
            chat_id="",
        )
        return 0

    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        raise RuntimeError(
            "Faltan variables de Telegram. Define TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID."
        )

    _send_digest_messages(
        selected_jobs=selected_jobs_for_test,
        minimum_score=minimum_score,
        max_items=max_items,
        dry_run=False,
        bot_token=bot_token,
        chat_id=chat_id,
    )
    print("Mensajes enviados a Telegram correctamente usando casos fake.")
    print(
        f"Mensajes enviados: {len(selected_jobs_for_test) + 1} "
        f"(1 resumen + {len(selected_jobs_for_test)} ofertas)"
    )
    print(f"Casos procesados: {len(scored_jobs)} | Ofertas enviadas: {len(selected_jobs_for_test)}")
    return 0


def _run_listen_buttons(
    project_root: Path,
    duration_seconds: int,
    poll_timeout_seconds: int,
) -> int:
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not bot_token:
        raise RuntimeError("Falta TELEGRAM_BOT_TOKEN. Definelo antes de escuchar botones.")

    decisions_file = project_root / "data" / "telegram_decisions.jsonl"
    offset_file = project_root / "data" / "telegram_offset.txt"

    print("Escuchando acciones de botones de Telegram...")
    print(f"Duracion: {duration_seconds}s | Timeout por consulta: {poll_timeout_seconds}s")
    print(f"Archivo de decisiones: {decisions_file}")

    processed = listen_for_button_actions(
        bot_token=bot_token,
        decisions_file=decisions_file,
        offset_file=offset_file,
        duration_seconds=duration_seconds,
        poll_timeout_seconds=poll_timeout_seconds,
    )

    print(f"Acciones procesadas: {processed}")
    return 0


def _run_process_decisions(project_root: Path) -> int:
    stats = process_telegram_decisions(project_root=project_root)
    print("Procesamiento de acciones Telegram completado:")
    print(f"- Total acciones en archivo: {stats['total']}")
    print(f"- Acciones nuevas: {stats['new']}")
    print(f"- Clicks en 'Enviar correo': {stats['applies']}")
    print(f"- Clicks en 'Ignorar': {stats['ignored']}")
    print(f"- Borradores generados: {stats['drafts']}")
    print(f"- Acciones omitidas: {stats['skipped']}")
    print(f"- Carpeta de borradores: {project_root / 'data' / 'email_drafts'}")
    return 0


def main() -> int:
    load_env_file(Path.cwd())

    parser = argparse.ArgumentParser(description="PegaFinder CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    fetch_linkedin = subparsers.add_parser("fetch-linkedin", help="Fetch de alertas de LinkedIn desde Gmail")
    fetch_linkedin.add_argument("--project-root", default=".", help="Ruta del proyecto")
    fetch_linkedin.add_argument("--max-emails", type=int, default=30, help="Maximo de correos a leer")
    fetch_linkedin.add_argument(
        "--minimum-score",
        type=int,
        default=None,
        help="Sobrescribe el score minimo de config para esta ejecucion",
    )
    fetch_linkedin.add_argument(
        "--show-reviewed-limit",
        type=int,
        default=10,
        help="Cuantas ofertas revisadas mostrar en pantalla",
    )
    fetch_linkedin.add_argument(
        "--export-json",
        default=None,
        help="Ruta para guardar reporte JSON con ofertas elegidas y revisadas",
    )

    send_digest = subparsers.add_parser(
        "send-digest",
        help="Envia a Telegram el resumen de ofertas seleccionadas",
    )
    send_digest.add_argument("--project-root", default=".", help="Ruta del proyecto")
    send_digest.add_argument("--max-emails", type=int, default=30, help="Maximo de correos a leer")
    send_digest.add_argument(
        "--minimum-score",
        type=int,
        default=None,
        help="Sobrescribe el score minimo de config para esta ejecucion",
    )
    send_digest.add_argument(
        "--dry-run",
        action="store_true",
        help="Muestra el mensaje que se enviaria sin enviarlo",
    )

    send_digest_test = subparsers.add_parser(
        "send-digest-test",
        help="Envia a Telegram un resumen usando casos fake (sin leer Gmail)",
    )
    send_digest_test.add_argument("--project-root", default=".", help="Ruta del proyecto")
    send_digest_test.add_argument(
        "--cases-file",
        default="config/scoring-test-cases.yaml",
        help="Archivo YAML con casos fake",
    )
    send_digest_test.add_argument(
        "--minimum-score",
        type=int,
        default=None,
        help="Sobrescribe el score minimo de config para esta ejecucion",
    )
    send_digest_test.add_argument(
        "--dry-run",
        action="store_true",
        help="Muestra el mensaje que se enviaria sin enviarlo",
    )
    send_digest_test.add_argument(
        "--total-messages",
        type=int,
        default=3,
        help="Cantidad total de mensajes a enviar (incluye el resumen)",
    )

    test_scoring = subparsers.add_parser(
        "test-scoring",
        help="Prueba criterios de score usando casos simulados (sin leer Gmail)",
    )
    test_scoring.add_argument("--project-root", default=".", help="Ruta del proyecto")
    test_scoring.add_argument(
        "--cases-file",
        default="config/scoring-test-cases.yaml",
        help="Archivo YAML con casos de prueba",
    )
    test_scoring.add_argument(
        "--minimum-score",
        type=int,
        default=None,
        help="Sobrescribe el score minimo de config para esta ejecucion",
    )

    listen_buttons = subparsers.add_parser(
        "listen-buttons",
        help="Escucha clicks de botones de Telegram y guarda acciones",
    )
    listen_buttons.add_argument("--project-root", default=".", help="Ruta del proyecto")
    listen_buttons.add_argument(
        "--duration-seconds",
        type=int,
        default=60,
        help="Tiempo total para escuchar botones",
    )
    listen_buttons.add_argument(
        "--poll-timeout-seconds",
        type=int,
        default=20,
        help="Tiempo de espera por cada consulta a Telegram",
    )

    process_decisions = subparsers.add_parser(
        "process-decisions",
        help="Procesa clicks guardados y genera borradores de correo para 'Enviar correo'",
    )
    process_decisions.add_argument("--project-root", default=".", help="Ruta del proyecto")

    dashboard = subparsers.add_parser(
        "dashboard",
        help="Abre dashboard grafico local para pruebas y monitoreo",
    )
    dashboard.add_argument("--project-root", default=".", help="Ruta del proyecto")

    args = parser.parse_args()

    if args.command == "fetch-linkedin":
        return _run_linkedin_fetch(
            project_root=Path(args.project_root).resolve(),
            max_emails=args.max_emails,
            minimum_score_override=args.minimum_score,
            show_reviewed_limit=args.show_reviewed_limit,
            export_json=Path(args.export_json).resolve() if args.export_json else None,
        )

    if args.command == "test-scoring":
        project_root = Path(args.project_root).resolve()
        _sources_config, role_config, _profile_config = load_project_configs(project_root)
        include_keywords = role_config["searchProfile"]["includeKeywords"]
        exclude_keywords = role_config["searchProfile"]["excludeKeywords"]
        minimum_score = (
            args.minimum_score
            if args.minimum_score is not None
            else int(role_config["scoring"]["minimumScore"])
        )
        return run_scoring_test_cases(
            cases_file=(project_root / args.cases_file).resolve(),
            include_keywords=include_keywords,
            exclude_keywords=exclude_keywords,
            minimum_score=minimum_score,
        )

    if args.command == "send-digest":
        return _run_send_digest(
            project_root=Path(args.project_root).resolve(),
            max_emails=args.max_emails,
            minimum_score_override=args.minimum_score,
            dry_run=args.dry_run,
        )

    if args.command == "send-digest-test":
        project_root = Path(args.project_root).resolve()
        return _run_send_digest_from_cases(
            project_root=project_root,
            cases_file=(project_root / args.cases_file).resolve(),
            minimum_score_override=args.minimum_score,
            dry_run=args.dry_run,
            total_messages=args.total_messages,
        )

    if args.command == "listen-buttons":
        return _run_listen_buttons(
            project_root=Path(args.project_root).resolve(),
            duration_seconds=args.duration_seconds,
            poll_timeout_seconds=args.poll_timeout_seconds,
        )

    if args.command == "process-decisions":
        return _run_process_decisions(project_root=Path(args.project_root).resolve())

    if args.command == "dashboard":
        return launch_dashboard(project_root=Path(args.project_root).resolve())

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
