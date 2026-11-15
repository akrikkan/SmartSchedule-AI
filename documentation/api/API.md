# API design (Phase 2)

> **Status: design only.** Roles: **SA** Super Admin · **SCH** School Admin · **ACD** Academic Admin · **T** Teacher.
> All `/api` routes require a verified Clerk token unless marked **HMAC**. Ownership and identity always come from the token, never from the request body.
> Standard errors: 400 validation · 401 unauthenticated · 403 forbidden · 404 not found (also used to hide others' records) · 409 conflict/duplicate · 422 business-rule failure · 429 throttled.

## 1. NestJS public API

| Area | Endpoint | Roles | Notes |
|---|---|---|---|
| Auth | `GET /api/auth/me` | all | `{userId, role, teacherId, permissions}`; creates the `users` row on first call |
| Users | `GET/POST /api/users`, `PATCH /api/users/:id` (role, link teacher, active) | SA | |
| Teachers | `POST /api/teachers` | SA, SCH | |
| | `GET /api/teachers`, `GET /api/teachers/:id` | SA, SCH, ACD; T (self) | never returns biometric data |
| | `PUT /api/teachers/:id` | SA, SCH | |
| | `DELETE /api/teachers/:id` | SA, SCH | soft delete (deactivate) and triggers biometric deletion |
| Academic | CRUD `/api/departments /subjects /classes /classrooms` | SA, ACD write; admins read | |
| | `GET/PUT /api/teachers/:id/qualifications` | SA, ACD | explicit teacher–subject qualification with level |
| | `GET/PUT /api/settings` | SA write; admins read | thresholds, cutoffs, weights, retention |
| Timetable | `POST /api/timetables/generate` | SA, ACD | proxies to optimizer (legacy `/generate`) |
| | `POST /api/timetables/validate` | SA, ACD | proxies to optimizer (legacy `/validate-edit`) |
| | `POST /api/timetables`, `GET /api/timetables`, `GET /api/timetables/:id` | SA, ACD; others read | list is owner-scoped; admins see all |
| | `PUT /api/timetables/:id` | SA, ACD | **creates a new version** (legacy overwrote) |
| | `DELETE /api/timetables/:id` | SA, ACD | soft delete + audit |
| | `GET /api/timetables/:id/versions`, `POST /api/timetables/:id/versions/:vid/restore` | SA, ACD | restore = new version |
| | `GET /api/timetables/effective?date=&classId=&teacherId=` | admins; T (own) | base + published replacements |
| Face | `POST /api/face/consent` | SA, SCH | records consent first |
| | `POST /api/face/register` (multipart frames) | SA, SCH | frames not stored |
| | `POST /api/face/recognize` (multipart frame) | T (own 1:1), SCH | returns `verificationId`, confidence, liveness |
| | `GET /api/face/status/:teacherId` | SA, SCH, T(self) | registered?, sample count, consent; no embeddings |
| | `DELETE /api/face/:teacherId` | SA, SCH | |
| Attendance | `POST /api/attendance/check-in`, `/check-out` | T (own) | body: `verificationId` + idempotency key; duplicates return 409 with the original event |
| | `POST /api/attendance/manual` | SA, SCH | reason required; `source=manual`; audited |
| | `GET /api/attendance/daily?date=` | SA, SCH, ACD | |
| | `GET /api/attendance/history?teacherId=&from=&to=` | admins; T (own) | |
| | `POST /api/attendance/corrections`, `POST /api/attendance/corrections/:id/approve|reject` | T request; SA, SCH decide | |
| Leave | `POST/GET /api/leaves`, `POST /api/leaves/:id/approve|reject` | T request; SA, SCH decide | |
| Absence | `POST /api/absence/detect` | SA, SCH, **HMAC** (n8n) | applies the cutoff, leave, device and sync checks |
| | `POST /api/absence/simulate` | SA, SCH | demo; stored with `source=simulated` and shown with a badge |
| | `GET /api/absence/confirmed`, `GET /api/absence/:id` | SA, SCH, ACD | |
| Availability | `GET /api/availability/teachers?date=&period=&subjectId=&classId=` | SA, SCH, ACD | present ≠ available; returns reasons |
| Replacements | `POST /api/replacements/generate` | SA, SCH, ACD | builds optimizer input, stores proposal as `pending` |
| | `POST /api/replacements/validate` | SA, SCH, ACD | independent validator |
| | `GET /api/replacements/proposals`, `GET /api/replacements/proposals/:id` | admins | |
| | `POST /api/replacements/:id/items/:itemId/select-alternative` | SA, SCH | re-validates |
| | `POST /api/replacements/:id/approve`, `/reject`, `/revoke` | SA, SCH | approve re-validates, publishes, notifies |
| | `GET /api/replacements/history` | admins; T (own) | |
| Notifications | `GET /api/notifications` (own), `PATCH /api/notifications/:id/read`, `GET /api/notifications/all` | all / SA, SCH | |
| Analytics | `GET /api/analytics/dashboard`, `/attendance`, `/replacements`, `/workload`, `/scheduling` | admins | dashboard KPIs read real data; simulated data is labelled |
| Reports | `GET /api/reports/attendance?period=daily|weekly|monthly&format=json|xlsx|pdf` | SA, SCH, ACD | export approach decided in Phase 15 |
| Automation | `POST /api/automation/attendance-event`, `/absence-event`, `/approval-event`, `/publication-event` | **HMAC** | idempotent by `eventId` |
| | `GET /api/automation/logs` | SA, SCH | |
| Audit | `GET /api/audit` | SA (SCH read) | |
| Realtime | Socket.IO `/live` | all (token at handshake) | ids-only events |

## 2. Internal Python APIs (private network, service JWT required)

| Service | Endpoint | Purpose |
|---|---|---|
| Face (8001) | `POST /face/register`, `POST /face/recognize`, `DELETE /face/{teacherId}`, `GET /health` | embeddings and matching; recognize takes `threshold`, returns `{matched, teacherId, confidence, livenessPassed, reason}` |
| Optimizer (8002) | `POST /optimizer/timetable/generate` | legacy generator, unchanged logic |
| | `POST /optimizer/timetable/validate` | legacy 7 edit rules |
| | `POST /optimizer/replacements/generate` | new replacement model |
| | `POST /optimizer/replacements/validate` | independent validator |
| | `POST /optimizer/replacements/simulate` | what-if, nothing persisted |
| | `GET /health` | |

The suggested flat paths `/optimizer/generate|validate|simulate` are namespaced (D13) because the service now has two distinct jobs.

## 3. Legacy → new mapping

| Legacy (FastAPI) | New |
|---|---|
| `POST /generate` | `POST /api/timetables/generate` |
| `POST /validate-edit` | `POST /api/timetables/validate` |
| `POST /add` | `POST /api/timetables` |
| `GET /get-timetables/{user_id}` | `GET /api/timetables` |
| `GET /get-timetable/{id}` | `GET /api/timetables/:id` |
| `PUT /update-timetable/{id}` | `PUT /api/timetables/:id` (new version) |
| `DELETE /delete-timetable/{id}` | `DELETE /api/timetables/:id` (soft) |

Behaviour changes to note: updates stop overwriting; deletes become soft; the owner is always the token subject.

## 4. Webhook security (n8n ↔ NestJS)

Headers: `X-Signature` (HMAC-SHA256 of `timestamp.body` with `AUTOMATION_HMAC_SECRET`), `X-Timestamp` (rejected if older than 5 minutes), `X-Event-Id` (idempotency).
A repeated `eventId` returns the stored result and does not repeat the action.
