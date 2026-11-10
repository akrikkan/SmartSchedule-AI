# Attendance and absence rules (Phase 2 design)

> **Status: design only.** All times use `school_settings` (school start, grace, absence cutoff, work end, earliest checkout, timezone).
> A missing webcam event never means "absent" on its own.

## 1. Daily record status

| Status | When |
|---|---|
| `present` | check-in at or before start + grace |
| `late` | check-in after grace (still present; periods before arrival are a partial absence) |
| `approved_leave` | approved leave covers the date |
| `pending_verification` | no check-in at the cutoff **and** the evidence below is incomplete |
| `absent` | no check-in at the cutoff **and** every check below is clean |
| `early_departure` | check-out before the earliest allowed checkout |
| `incomplete_attendance` | checked in but no check-out by end of day |

## 2. Absence confirmation at the cutoff

For each active teacher with no check-in:
1. Approved leave covers the date → `approved_leave`, no absence record.
2. The teacher's registered device/camera was unhealthy, offline, or not synced after the teacher's expected arrival → `pending_verification` and an absence record with `status=provisional` (evidence stored). Not confirmed.
3. A manual attendance entry or pending correction exists → `pending_verification`.
4. Otherwise → `absent`, absence record `status=confirmed`, `source=detected`.

Only `confirmed` absences trigger replacement analysis. Provisional ones are shown to administrators, who can confirm or cancel them.
Partial absences (late arrival, early departure) create `kind=partial` records with a period range, derived from `periodTimes`.
Absences never come from the predictive model (Phase 16).

```mermaid
stateDiagram-v2
  [*] --> NoEvent
  NoEvent --> ApprovedLeave: leave covers date
  NoEvent --> Present: check-in within grace
  NoEvent --> Late: check-in after grace
  NoEvent --> PendingVerification: cutoff, evidence incomplete
  NoEvent --> Absent: cutoff, all checks clean
  PendingVerification --> Present: late check-in or manual entry
  PendingVerification --> Absent: admin confirms
  Present --> EarlyDeparture: early check-out
  Present --> Incomplete: no check-out
```

## 3. Duplicate prevention

- `attendance_events.idempotencyKey` is unique; a repeated request returns the original event (409 with body).
- A second `check_in` for the same teacher and date is rejected; a verification id can be consumed once.
- Recognition retries within the TTL do not create events.

## 4. Failure handling

| Case | Behaviour |
|---|---|
| Camera permission denied / camera missing | clear UI message; admin manual entry offered; `devices.cameraOk=false` heartbeat |
| Face not detected / low quality / liveness failed | retry guidance; after N failures, `pending_verification` + manual fallback |
| Wrong person (1:1 mismatch) | rejected, audited, no event |
| Face service down | check-in fails visibly (no fake success); manual fallback remains; device marked unhealthy |
| n8n down | attendance saved normally; outbox retries later |
