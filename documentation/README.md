# SmartSchedule AI documentation

These documents define the approved target architecture and phased implementation plan. The Phase 2 architecture design is not a claim that later-phase features have already been built.

- `architecture/ARCHITECTURE.md` — MVC + service layer, AI microservices, roles, security, and approved decisions D1–D13.
- `architecture/REPLACEMENT_ENGINE.md` — OR-Tools replacement model, inputs, constraints, validation, and planned tests.
- `architecture/ATTENDANCE_RULES.md` — attendance statuses, absence confirmation, duplicate handling, and fallback rules.
- `database/DATABASE.md` — databases, collections, importer, dry-run, and rollback design.
- `api/API.md` — NestJS, internal Python APIs, legacy mapping, and webhook security.
- `ROADMAP.md` — phases, quality gates, tests, and known risks.

Decisions D10–D13 were approved on 2026-11-10. The existing Phase 3 FastAPI service remains on `timetableDB`; the new `smartschedule` database is introduced only in the database migration phase. No database migration is performed in Phase 3.
