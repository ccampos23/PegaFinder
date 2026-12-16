from __future__ import annotations

from pegafinder.models import JobAlert, ScoredJob


def score_job(job: JobAlert, include_keywords: list[str], exclude_keywords: list[str], minimum_score: int) -> ScoredJob:
    haystack = f"{job.title} {job.summary} {job.company} {job.city}".lower()
    reasons: list[str] = []
    score = 0

    for keyword in include_keywords:
        if keyword.lower() in haystack:
            score += 8
            reasons.append(f"Matched include keyword: {keyword}")

    for keyword in exclude_keywords:
        if keyword.lower() in haystack:
            score -= 25
            reasons.append(f"Matched exclude keyword: {keyword}")

    if "santiago" in haystack or "concepcion" in haystack or "concepción" in haystack:
        score += 10
        reasons.append("Matched target location")

    score = max(0, min(score, 100))
    return ScoredJob(job=job, score=score, passed_threshold=score >= minimum_score, reasons=reasons)
