# Job Sources and Search Strategy

## Target Geography

- Santiago, Chile
- Concepcion, Chile

## Source Priority

### P0 (recommended first)

1. Email alerts from job boards
   - LinkedIn Jobs
   - Get on Board
   - Laborum
   - Computrabajo
   - Trabajando

Why first:
- Low implementation cost
- Stable ingestion
- Lower legal risk than aggressive crawling

### P1

2. Public feeds / APIs (when available)
   - RSS/Atom feeds
   - Official/public endpoints

### P2

3. Public web pages with explicit permission
   - Company career pages
   - Public listing pages that allow crawling

## How the system searches

1. Build query profiles per role (keywords + exclusions).
2. Run scheduled collection twice per day (fixed local times).
3. Apply city filter (`Santiago`, `Concepcion`) and modality filter.
4. Normalize to a common schema.
5. Deduplicate by canonical URL and content hash.
6. Score job fit against `master_profile`.
7. Send a Telegram digest with up to 20 jobs above threshold (or fewer if available).
8. Never fill the digest with below-threshold jobs just to hit the cap.

## Example query profile (Full Stack Jr)

- Include:
  - `full stack`, `backend`, `frontend`, `python`, `typescript`, `react`, `node`
- Exclude:
  - `senior`, `principal`, `staff`

## AI usage boundaries

- AI does:
  - requirement extraction
  - relevance scoring support
  - CV/correo tailoring with verified evidence
- AI does not:
  - bypass authentication
  - solve captchas
  - perform forbidden automation against platform rules

## Direct email policy

- Send direct emails only when the job post explicitly includes a valid contact email.
- Keep human approval before sending.
- Do not use generic no-reply addresses.
- Do not mass-send cold emails.

## Compliance notes

- Respect each platform Terms of Service.
- Apply rate limits and retry policies.
- Keep a source registry with status: `enabled`, `paused`, `blocked`, `deprecated`.
