from __future__ import annotations

from pathlib import Path
from typing import Any

from pegafinder.config_loader import load_yaml
from pegafinder.models import JobAlert
from pegafinder.scoring import score_job


def run_scoring_test_cases(
    cases_file: Path,
    include_keywords: list[str],
    exclude_keywords: list[str],
    minimum_score: int,
) -> int:
    data = load_yaml(cases_file)
    cases = data.get("cases", [])
    if not isinstance(cases, list) or not cases:
        raise ValueError("El archivo de casos no tiene una lista valida en 'cases'.")

    passed_assertions = 0
    total_assertions = 0

    print(f"Archivo de casos: {cases_file}")
    print(f"Score minimo: {minimum_score}")
    print("-" * 70)

    for index, raw_case in enumerate(cases, start=1):
        if not isinstance(raw_case, dict):
            continue

        case_name = str(raw_case.get("name", f"case-{index}"))
        title = str(raw_case.get("title", ""))
        company = str(raw_case.get("company", ""))
        city = str(raw_case.get("city", ""))
        summary = str(raw_case.get("summary", ""))
        expected_pass = raw_case.get("expectedPass")

        job = JobAlert(
            source="test",
            title=title,
            company=company,
            city=city,
            summary=summary,
            url="",
            email_subject=title,
            email_date="",
        )

        scored = score_job(
            job=job,
            include_keywords=include_keywords,
            exclude_keywords=exclude_keywords,
            minimum_score=minimum_score,
        )

        status_text = "PASA" if scored.passed_threshold else "NO PASA"
        print(f"[{index}] {case_name}")
        print(f"    Score: {scored.score} -> {status_text}")
        print(f"    Titulo: {title}")
        print(f"    Ciudad: {city or 'No detectada'}")
        print(f"    Razones: {', '.join(scored.reasons) if scored.reasons else 'Sin matches'}")

        if isinstance(expected_pass, bool):
            total_assertions += 1
            assertion_ok = scored.passed_threshold == expected_pass
            if assertion_ok:
                passed_assertions += 1
            print(
                "    Esperado: "
                f"{'PASA' if expected_pass else 'NO PASA'} | "
                f"Resultado test: {'OK' if assertion_ok else 'FALLO'}"
            )

        print("-" * 70)

    if total_assertions > 0:
        print(f"Tests de expectativa: {passed_assertions}/{total_assertions}")
        return 0 if passed_assertions == total_assertions else 2

    print("No habia expectativas definidas (expectedPass). Solo se mostraron resultados.")
    return 0
