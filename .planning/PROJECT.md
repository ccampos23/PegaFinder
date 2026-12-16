# PegaFinder Project

## Vision

PegaFinder is a local-first job hunting assistant that runs on the user's PC, finds new job offers in Chile, ranks them by fit, and helps apply quickly with honest, evidence-based CV tailoring.

## Core Outcome

Increase high-quality applications per week while keeping quality, legality, and honesty.

## Product Direction

- Run as a background local app on Windows.
- Collect new offers twice per day.
- Send a compact Telegram digest with up to 20 opportunities.
- Never fill the digest with low-quality jobs just to reach a quota.
- If only 1 job passes the minimum score, send only that one.
- Allow one-tap decision from Telegram:
  - Apply
  - Discard
- On Apply, execute the application workflow automatically with safe limits.
- Include a subtle local UI dashboard to monitor health and activity.

## Non-Goals (MVP)

- Full autonomous mass-application without human approval.
- Aggressive scraping that violates platform Terms of Service.
- Multi-user/team support.
- Complex UI product before proving pipeline value.

## User Profile

- Primary user: solo user.
- Context: personal Windows PC, may close app while gaming, wants robust resume behavior.

## MVP Scope

1. Daily collection from approved sources.
2. Normalization and deduplication.
3. Ranking by role/city/fit.
4. Telegram digest + apply/discard actions.
5. Honest CV/email tailoring with evidence-only claims.
6. Application tracking in local database.
7. Minimal health dashboard (status, last run, last errors, jobs processed).

## Constraints

- Low cost first (local execution, free tiers where possible).
- Respect platform Terms of Service and rate limits.
- Gmail personal account for initial sending mode.
- AI provider abstraction with fallback support.

## Resilience Requirements

- Safe shutdown and restart with persistent state.
- No data loss if app closes unexpectedly.
- Idempotent jobs (no duplicate applications on restart).
- Retry with backoff for transient failures.
- Startup recovery: continue from last known state.

## Principles

- Human-in-the-loop for final apply decision.
- Never lie in CV or outreach text.
- Prefer simple, auditable components.
- Keep docs and implementation in sync.

## Success Metrics (MVP)

- Two daily digests delivered on schedule.
- Up to 20 relevant jobs per digest (or fewer if availability is low).
- 0 duplicated applications.
- Median review-to-action time under 10 minutes.
- Measurable increase in weekly quality applications.

## Roadmap

- Phase 0: Scope and profile definition.
- Phase 1: Local runtime foundation (DB, scheduler, bot, health UI).
- Phase 2: Source ingestion + ranking.
- Phase 3: CV tailoring + apply/discard flow.
- Phase 4: Reliability hardening + metrics loop.

## Immediate Next Decisions

1. Pick one target role for v1 ranking.
2. Define `master_profile` with verified evidence.
3. Approve v1 source list and daily schedule.
4. Define apply safety limits (daily caps, confidence threshold).
