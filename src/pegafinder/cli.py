from __future__ import annotations

import argparse
import json
from pathlib import Path

from pegafinder.config_loader import load_project_configs
from pegafinder.linkedin_gmail_fetcher import fetch_linkedin_job_alerts
from pegafinder.scoring import score_job
from pegafinder.scoring_test_runner import run_scoring_test_cases


def _run_linkedin_fetch(
    project_root: Path,
    max_emails: int,
    minimum_score_override: int | None,
    show_reviewed_limit: int,
    export_json: Path | None,
) -> int:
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

    print(f"Total correos procesados: {len(jobs)} (limite actual: {max_emails})")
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
            "totalProcessed": len(jobs),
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


def main() -> int:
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

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
