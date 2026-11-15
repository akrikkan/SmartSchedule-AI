# Roadmap, testing plan and phase gates

> Each phase ends with: files created, files modified, architecture changes, what works, how to run it, tests run, remaining issues,
> confirmation that existing functionality still works, and the next phase. Real Clerk, a physical webcam, a live n8n instance and
> Windows library installs are **not testable in my sandbox**; every phase report lists what was and was not verified.

| Phase | Scope | Done when | Key tests |
|---|---|---|---|
| 1 | ZIP audit | done | – |
| 2 | These design documents | you approve them | – |
| 3 | Next.js frontend (TypeScript, Tailwind, shadcn). Move current code to `legacy/`. Port auth pages, timetable wizard, edit/display, dashboard against the **existing FastAPI API** through one API layer; add the owner-scoped read-only legacy GET-by-id route needed by App Router detail pages | every legacy feature works in Next.js against FastAPI | `next build`, lint, manual wizard run-through, owner-scope API tests |
| 4 | NestJS skeleton with module layout; timetable CRUD + proxy to Python; optimizer service created from `generator.py` | frontend base URL switched to NestJS; legacy 9 solver/validation tests pass in `ai-services/timetable-optimizer` | Jest, pytest, contract tests |
| 5 | Clerk guard, `users`/roles, throttling, audit interceptor, DTO whitelist | port of the 16 Step 1 auth tests passes | Jest e2e with signed test tokens |
| 6 | Academic model, importer (dry-run first), `smartschedule` DB | dry-run report reviewed and approved by you before `--commit` | importer unit tests on fixtures |
| 7 | Teacher/academic management UI + API, qualifications, settings | CRUD with role checks | Jest, UI build |
| 8 | Face service, consent, registration, recognition, liveness; **library spike on your laptop first** | register + recognize on webcam | pytest with fixture images; manual webcam test |
| 9 | Attendance, leave, corrections, manual fallback, devices | rules in ATTENDANCE_RULES.md hold | cutoff, duplicate, leave tests |
| 10 | Absence detection and simulation | provisional vs confirmed behaves per rules | Jest |
| 11 | Availability analysis | reasons returned for every excluded teacher | Jest |
| 12 | Replacement engine | REPLACEMENT_ENGINE.md tests pass | pytest |
| 13 | Proposals, approval, publish, versions, restore | nothing overwritten; restore works | Jest |
| 14 | n8n workflows, outbox, HMAC, retries | an n8n outage does not block attendance | integration tests + exported workflows |
| 15 | Notifications, Socket.IO, reports (PDF/Excel) | in-app notices and exports work | Jest, UI |
| 16 | Analytics dashboard; optional ML | KPIs from real data; ML only if core is stable, with precision/recall/F1/ROC-AUC reported | – |
| 17 | Full test pass, docs, demo script | the 20-step demo runs end to end | all suites |

## Quality gates (every phase)

- Existing functionality verified (legacy tests, or their ported equivalents).
- No fake success responses, no dead buttons, no hard-coded production data.
- Frontend build and lint run; backend and AI tests run; failures reported as they are.
- No file deleted and no data migrated without your explicit approval.

## If time gets tight

Must-have for the demo: phases 3–5 (foundation), 6–7 (data), 8–14 (face → attendance → absence → replacement → approval → n8n).
First to cut: ML (16), report export polish, teacher dashboard extras. Tell me the submission date and I'll mark each phase firm or stretch.

## Risks tracked

Face library install on Windows · two-framework migration size · weekly template vs dated overlays · liveness limits · n8n hosting for the demo.
