# SmartSchedule AI

**IoT-Based Intelligent Teacher Attendance Monitoring and AI-Powered Automatic Timetable Rescheduling System**

This is a university prototype for school timetable planning. Phase 3 migrates the existing timetable application to Next.js while keeping the Vite frontend and FastAPI backend available in `legacy/`.

## Phase 3 architecture

- `frontend/` - Next.js App Router, React, TypeScript, Tailwind CSS, shadcn/ui primitives, Clerk, and a centralized FastAPI service client.
- `legacy/frontend-vite/` - original React + Vite application retained for reference and rollback.
- `legacy/backend-fastapi/` - original FastAPI service and OR-Tools timetable generation. Phase 3 adds only a read-only, owner-scoped timetable lookup by ID.
- `documentation/` - approved architecture, database, API, attendance, replacement-engine, and roadmap documents.

The Next.js app calls the legacy FastAPI API on port 8000. NestJS, attendance, face recognition, replacement scheduling, and n8n remain later phases. During Phase 3, saved timetables continue to use the existing `timetableDB`; the approved `smartschedule` database and importer are planned for the database-migration phase. Do not point the current backend at the new database.

## Prerequisites

- Node.js and npm versions supported by the installed Next.js release.
- Python 3.11.9 (see `legacy/backend-fastapi/.python-version`).
- MongoDB for saving timetables.
- A Clerk application with its publishable and secret keys.

## Start the FastAPI backend

In PowerShell:

```powershell
cd legacy/backend-fastapi
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Set `MONGO_URI`, `MONGO_DB_NAME=timetableDB`, `CLERK_ISSUER`, `CLERK_JWKS_URL`, and the frontend origin in `legacy/backend-fastapi/.env`. Configure Clerk and MongoDB locally; do not commit credentials.

```powershell
uvicorn server:app --reload --port 8000
```

The API docs are available at `http://localhost:8000/docs`.

## Start the Next.js frontend

```powershell
cd frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

Set `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`, and `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000` in `frontend/.env.local`.

## Preserved timetable features

- Excel setup template download and five-sheet workbook import.
- Teacher profiles, weekly subject workloads, and unavailable periods.
- OR-Tools timetable generation and solver diagnostics.
- Class and teacher views, adjustable period times, and workload summaries.
- Manual cell-swap editing, undo, server-side validation, overwrite, and save-as-new version flows.
- Dashboard, timetable lookup, PDF/Excel/iCalendar exports, and print layout.

The legacy timetable solver is unchanged. It is a feasibility model for timetable generation; the separate replacement optimizer is planned for a later phase.

## Tests and checks

```powershell
cd frontend
npm run typecheck
npm run lint
npm run build
```

```powershell
cd legacy/backend-fastapi
python -m unittest test_solver test_validation test_auth -v
```

## Approved decisions

D10-D13 are approved: use a separate `smartschedule` database and leave `timetableDB` untouched; default to 1:1 face verification; limit Version 1 replacements to teacher substitution without moving lessons; and keep timetable-optimizer and replacement-optimizer API namespaces separate.


## Phase 2 timetable source data

Phase 2 bootstrap requires this private local file: `phase1/reports/original-teacher-timetable-data.json`. It is intentionally excluded from Git because it contains confidential school timetable information. Obtain it from an authorized source-data owner. Before initialization, verify it with `Test-Path .\phase1\reports\original-teacher-timetable-data.json`. The expected result is `True`.

Phase 2 currently runs in `IN_MEMORY_DRY_RUN` mode. MongoDB writes are disabled, and the original timetable is treated as immutable.


