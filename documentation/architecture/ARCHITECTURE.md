# SmartSchedule AI – Architecture (Phase 2 design)

> **Status: design only.** Nothing in this document is implemented yet. It describes the target system
> that Phases 3–17 will build. Items marked **(proposed)** were not in the original brief and can be changed.

## 1. Architectural style

**Modular Model–View–Controller Architecture with Service Layer and AI Microservices.**

| Layer | Technology | Responsibility | Must NOT |
|---|---|---|---|
| View | Next.js (App Router), TypeScript, Tailwind, shadcn/ui | Presentation, user interaction, route protection | Talk to MongoDB; hold business rules |
| Controller | NestJS controllers + DTOs | HTTP in/out, validation, authN/authZ checks, call services | Contain business logic or queries |
| Service | NestJS providers | All business rules, orchestration, calls to AI services | Be called by the View directly |
| Model | Mongoose schemas | Structure, validation, references, indexes, persistence | Contain workflow logic |
| AI microservices | Python FastAPI | Face recognition; OR-Tools optimization | Own academic/attendance business rules |
| Automation | n8n | Scheduling, notification routing, orchestration | Contain business rules or the solver |

## 2. System diagram

```mermaid
flowchart LR
  B["Browser: Next.js + Clerk"] -->|"HTTPS + Bearer JWT"| N["NestJS API"]
  B <-->|"Socket.IO"| N
  N --> M[("MongoDB: smartschedule")]
  N -->|"service token"| F["Face service: FastAPI"]
  N -->|"service token"| O["Optimizer service: FastAPI + OR-Tools"]
  F --> E[("MongoDB: smartschedule_biometric")]
  N -->|"outbox, HMAC-signed"| W["n8n"]
  W -->|"HMAC-signed webhooks"| N
```

Dev ports: Next.js 3000 · NestJS 4000 · face service 8001 · optimizer 8002 · n8n 5678 · MongoDB 27017.
The legacy FastAPI app keeps port 8000 until Phase 4 (see ROADMAP).

## 3. Target repository layout

```
SmartSchedule-AI/
  legacy/                      # current Vite frontend + FastAPI backend, kept until you approve removal
    frontend-vite/
    backend-fastapi/
  frontend/                    # Next.js
    app/
      (auth)/sign-in, sign-up
      (admin)/                 # sidebar layout; admin roles only
        dashboard, teachers, academic, timetable, face-recognition, attendance,
        analytics, absence, availability, replacements, approvals,
        notifications, automation-logs, reports, users, settings
      (teacher)/my/            # teacher self-service: attendance, timetable, notifications,
                               #   replacements, leave, corrections
    components/ (ui/ = shadcn, features/…)   hooks/   lib/ (api client, auth, formatting)
    services/ (typed API functions)          types/   public/
  backend/                     # NestJS
    src/ main.ts  app.module.ts  config/  common/ (filters, interceptors, decorators, guards)
    modules/{auth,users,teachers,academic,timetable,attendance,absence,availability,
             replacements,notifications,analytics,reports,automation,face,audit,realtime}/
      controllers/ services/ models/ dto/
  ai-services/
    face-recognition/   app/ routers/ services/ models/ tests/
    timetable-optimizer/ app/ routers/ services/ optimizer/ models/ tests/   # generator.py moves here
  automation/n8n-workflows/    # exported workflow JSON
  documentation/ (architecture, api, database, ROADMAP.md)
```

Nothing is deleted. `legacy/` exists so every original file stays available for comparison and rollback.

## 4. NestJS module map

| Module | Controller routes (prefix `/api`) | Key services | Models |
|---|---|---|---|
| auth | `auth/me` | AuthService, ClerkJwtGuard, RolesGuard | users |
| users | `users` | UsersService | users |
| teachers | `teachers` | TeachersService | teachers |
| academic | `departments subjects classes classrooms qualifications settings` | AcademicService, SettingsService | departments, subjects, classes, classrooms, teacher_qualifications, school_settings |
| timetable | `timetables` | TimetableService, VersioningService, EffectiveTimetableService, OptimizerClient | timetables, timetable_versions |
| face | `face` | FaceService, ConsentService, FaceClient | biometric_consents, face_verifications |
| attendance | `attendance leaves` | AttendanceService, LeaveService, CorrectionService | attendance_events, attendance_records, attendance_corrections, teacher_leaves, devices |
| absence | `absence` | AbsenceDetectionService | absence_records |
| availability | `availability` | AvailabilityService | (reads) |
| replacements | `replacements` | ReplacementService, ProposalWorkflowService | replacement_proposals, replacement_assignments |
| notifications | `notifications` | NotificationService | notifications |
| analytics / reports | `analytics reports` | AnalyticsService, ReportService | (aggregations) |
| automation | `automation` | OutboxService, WebhookAuthGuard | automation_logs |
| realtime | Socket.IO gateway `/live` | RealtimeService | – |
| audit | `audit` (read) | AuditService (interceptor-driven) | audit_logs |

## 5. Frontend design

- **Auth:** `ClerkProvider`; `clerkMiddleware` only requires sign-in. Role gating happens in the route-group layouts by calling `GET /api/auth/me`, so roles come from the backend and never from the client.
- **API access:** one typed client in `lib/api` that attaches the Clerk token; per-feature functions in `services/`. Components never call `fetch` directly.
- **Wizard state:** the legacy `location.state` hand-off is replaced by `/timetable/[id]` routes that load by id.
- **Design system:** emerald primary, dark-navy collapsible sidebar, white/very light grey background, Poppins, Lucide icons, Recharts. Every page has loading, empty and error states.
- **Demo data:** anything simulated carries a visible "Simulated" badge; KPIs read real database values.

## 6. Roles and permissions (proposed defaults)

| Capability | Super Admin | School Admin | Academic Admin | Teacher |
|---|---|---|---|---|
| Users, roles, settings (write) | ✔ | read | read | – |
| Teachers CRUD | ✔ | ✔ | read | own profile |
| Academic data, qualifications | ✔ | read | ✔ | read own |
| Generate/edit timetables, versions, restore | ✔ | read | ✔ | own timetable |
| Face consent / register / delete | ✔ | ✔ | – | verify own face only |
| Attendance (all), manual entry, approve corrections/leave | ✔ | ✔ | read | own; can request corrections/leave |
| Absence detect / simulate | ✔ | ✔ | – | – |
| Replacement generate / validate | ✔ | ✔ | ✔ | – |
| Replacement approve / reject / revoke | ✔ | ✔ | – | – |
| Analytics and reports | ✔ | ✔ | academic reports | own attendance |
| Audit and automation logs | ✔ | read | – | – |

**Role source of truth:** the `users` collection, keyed by Clerk user ID and changed only by a Super Admin.
A bootstrap Super Admin is set through env (`SUPER_ADMIN_CLERK_IDS`). Users are created on first authenticated request.
Token claims are never used for permissions, and `unsafe_metadata` is never read. A user is linked to a teacher through `users.teacherId`.

## 7. Biometric design

**Registration (admin):** record consent → open camera preview → capture N frames in browser → send to NestJS (multipart, memory only) →
NestJS forwards to the face service → service checks quality/liveness, computes embeddings, encrypts (AES-256-GCM, key from env) and
stores them in `smartschedule_biometric.teacher_face_embeddings`. Frames are discarded. NestJS keeps only registration status and count.

**Verification (attendance), default = 1:1 (proposed):** the logged-in teacher opens the attendance page; the face must match *their own*
`teacherId`. A mismatch is rejected and audited. NestJS sends the frame plus the configured threshold to the face service, which returns
`{matched, confidence, livenessPassed, reason}`. NestJS stores a short-lived `face_verifications` record (TTL 2 minutes) and returns its id.
`POST /attendance/check-in` must present that id, so a client can never claim "recognized" by itself. 1:N kiosk mode with a device
credential is designed for later (Raspberry Pi / IoT camera) but not built in v1.

**Liveness:** challenge-response over several frames (e.g. blink or head turn) using MediaPipe landmarks. This reduces photo/video spoofing.
It does not stop a determined attacker, and the limitation will be stated in the final documentation.

**Consent and retention:** `biometric_consents` records version, grant time, purpose and retention date. Withdrawal, teacher deactivation, or
retention expiry triggers `DELETE /face/:teacherId` on the face service. Raw images and videos are never stored and never sent to n8n.

## 8. Cross-cutting design

- **Realtime:** Socket.IO namespace `/live`, authenticated with the Clerk token at handshake. Events carry ids only; clients refetch.
  Events: `attendance.recorded`, `absence.detected`, `proposal.created`, `proposal.decided`, `timetable.published`,
  `notification.created`, `device.status`.
- **Automation reliability:** NestJS writes domain data first, then an outbox entry in `automation_logs`
  (`eventId` = idempotency key). A dispatcher posts to n8n with an HMAC signature and timestamp, retrying with exponential backoff, then dead-lettering.
  n8n calls back to `/api/automation/*` with HMAC + timestamp + idempotency key (5-minute replay window).
  If n8n is down, attendance and approvals still succeed and the outbox catches up later.
- **Internal service auth:** NestJS mints a short-lived HS256 service JWT (`iss=backend`, `aud=<service>`, 60 s) from `INTERNAL_JWT_SECRET`.
  The Python services bind to localhost/private network and reject anything else.
- **Notifications:** in-app first (`notifications` collection). Class-group notices are stored with an audience of `classId` for
  admins and class teachers; no student accounts exist. Email/WhatsApp are future n8n channels.
- **Config:** every secret in env; `.env.example` per service; no secrets in git.

## 9. n8n responsibilities

| Workflow | Trigger | n8n does | NestJS does |
|---|---|---|---|
| Attendance event processing | Webhook from outbox | route/format | persists, decides |
| Daily attendance summary | Schedule | calls summary endpoint, formats message | computes summary |
| Absence detection trigger | Schedule at cutoff | calls `POST /absence/detect` | all detection rules |
| Replacement scheduling trigger | Webhook (`absence.confirmed`) | calls `POST /replacements/generate` | calls optimizer |
| Approval notification | Webhook | notifies admins | owns proposal state |
| Timetable publication | Webhook | fan-out | publishes versions |
| Teacher notifications | Webhook | channel routing | creates in-app records |
| Weekly reports | Schedule | calls report endpoint | builds report |

All use Webhook, HTTP Request, IF, Schedule Trigger, Code (JavaScript for data shaping only) and an Error Trigger workflow.

## 10. Security plan

Verified Clerk JWT (JWKS, RS256, exp, iss, azp) · role guards from `users` · ownership checks · DTO whitelisting and size limits ·
throttling on face/solver/auth endpoints · audit log for every sensitive action · CORS allow-list · separate MongoDB credentials so the
main app cannot read the embeddings database · encrypted embeddings · secure error responses (no stack traces) · backup and restore notes in DATABASE.md.
Real Clerk and real MongoDB testing is required before any "production ready" claim.

## 11. Decision log

| # | Decision | Status |
|---|---|---|
| D1 | Roles live in `users`, not token claims | approved |
| D2 | Face service owns encrypted embeddings; NestJS never reads them | approved |
| D3 | `devices` collection for camera health/sync status | approved |
| D4 | Immutable base versions + dated replacement assignments; restore creates a new version | approved |
| D5 | Outbox + HMAC webhooks + idempotency for n8n | approved |
| D6 | Internal service JWT between NestJS and Python | approved |
| D7 | Face frames go browser → NestJS → Python, never stored or sent to n8n | approved |
| D8 | Phase 3 frontend calls legacy FastAPI via one API layer; Phase 4 switches to NestJS | approved |
| D9 | Single-school deployment; legacy `ownerId` retained | approved |
| D10 | New database `smartschedule`; legacy `timetableDB` left untouched as import source and rollback | **proposed** |
| D11 | Attendance verification is 1:1 for the logged-in teacher by default; kiosk 1:N later | **proposed** |
| D12 | v1 replacement = teacher substitution only; lessons are not moved between periods or rooms | **proposed** |
| D13 | Optimizer paths are namespaced (`/optimizer/timetable/*`, `/optimizer/replacements/*`) | **proposed** |

## 12. Known limitations (stated up front)

- The laptop webcam is a prototype input, not an IoT device.
- Absence risk prediction (Phase 16) is advisory and never confirms an absence.
- Classroom conflicts cannot arise from substitution-only replacements (D12); they are still re-validated.
