from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class JobAlert:
    source: str
    title: str
    company: str
    city: str
    summary: str
    url: str
    email_subject: str
    email_date: str


@dataclass(slots=True)
class ScoredJob:
    job: JobAlert
    score: int
    passed_threshold: bool
    reasons: list[str]
