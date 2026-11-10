# Database design and migration plan (Phase 2)

> **Status: design only.** No database has been touched. The legacy data is read-only input to the importer.

## 1. Databases

| Database | Used by | Contents |
|---|---|---|
| `timetableDB` (legacy) | Legacy FastAPI, importer (read-only) | `timetables` – one collection, teachers embedded as `teacherData` |
| `smartschedule` (new) | NestJS | all application collections below |
| `smartschedule_biometric` (new) | Face service only | `teacher_face_embeddings` (encrypted) |

The legacy database is never modified, so rollback is "drop the new databases". Separate MongoDB users: the NestJS user has no access to `smartschedule_biometric`.

## 2. What the legacy data looks like (verified from the source)

`timetableDB.timetables` documents: `userId` (Clerk id), `title`, `versionName`, `parentGroupId`, `class_timetable`
(`{class: [day][period] -> "Subject(Teacher)" | "Free"}`), `teacher_timetable` (`{teacher: [day][period] -> "Subject - Class" | "Free"}`),
`teacherData[]` (name, subjects, mainSubject, labPeriod, assigned_class, periods[{class_name, subject, noOfPeriods}], unavailable_slots),
`classes[]`, `subjects[]`, `workingDays`, `periods`, `createdAt` (ISO string). Day index 0 = Monday. Period index is 0-based.
There are no teacher ids, departments, rooms or leave data.

## 3. New collections (all have `createdAt`, `updatedAt`; ids are ObjectIds)

| Collection | Key fields | Indexes |
|---|---|---|
| users | clerkUserId, email, role (`super_admin|school_admin|academic_admin|teacher`), teacherId?, active | unique clerkUserId |
| teachers | name, employeeCode, departmentId?, active, maxPeriodsPerDay, maxPeriodsPerWeek, maxCoverPerDay, maxCoverPerWeek, eligibleClassIds[], blockedSlots[[day,period]], assignedClassId?, mainSubjectId?, legacy{ownerId,name,importRunId}? | unique employeeCode (sparse); (legacy.ownerId, normalizedName) |
| departments | name, code | unique code |
| subjects | name, code, departmentId?, isLab | unique code |
| teacher_qualifications | teacherId, subjectId, level 1–5, isPrimary, source (`manual|imported`), reviewed | unique (teacherId, subjectId) |
| classes | name, section?, homeRoomId?, level | unique name+section |
| classrooms | name, type (`standard|lab`), labSubjectId?, capacity? | unique name |
| school_settings | single doc: workingDays, periodTimes[{start,end}], schoolStart, graceMinutes, absenceCutoff, workEnd, checkoutEarliest, faceThreshold, livenessRequired, holidays[], optimizerWeights, retentionDays, timezone | – |
| timetables | ownerId, title, classIds[], activeVersionId, legacy{docIds[],parentGroupId}? | ownerId |
| timetable_versions | timetableId, versionNo, kind (`base|restore`), versionName, lessons[], parentVersionId?, createdBy, note | unique (timetableId, versionNo) |
| attendance_events | teacherId, type (`check_in|check_out`), source (`face|manual|simulated`), occurredAt, verificationId?, deviceId?, confidence?, idempotencyKey, recordedBy | unique idempotencyKey; (teacherId, occurredAt) |
| attendance_records | teacherId, date, checkInAt?, checkOutAt?, status, lateMinutes, flags{}, sourceEventIds[] | unique (teacherId, date) |
| attendance_corrections | recordId, requestedBy, proposed{}, reason, status, decidedBy | (status) |
| teacher_leaves | teacherId, from, to, type, status (`pending|approved|rejected`), decidedBy | (teacherId, from, to) |
| devices | name, kind (`laptop_webcam|iot_camera`), lastHeartbeatAt, lastSyncAt, cameraOk, status | – |
| face_verifications | teacherId, userId, confidence, livenessPassed, consumed, expiresAt | **TTL on expiresAt** |
| biometric_consents | teacherId, version, grantedAt, recordedBy, purpose, retentionUntil, withdrawnAt? | (teacherId) |
| absence_records | teacherId, date, kind (`full_day|partial`), periodRange?, status (`provisional|confirmed|cancelled`), source (`detected|simulated`), evidence{leave,device,sync,cutoff} | unique (teacherId, date, kind) |
| replacement_proposals | date, absenceIds[], status (`pending|approved|rejected|partially_approved|superseded|revoked`), items[], solver{}, validation{}, decidedBy?, decidedAt? | (status, date) |
| replacement_assignments | proposalId, date, day, period, classId, subjectId, absentTeacherId, replacementTeacherId, status (`published|revoked`), publishedVersionRef | unique (date, period, classId) where published |
| notifications | recipientUserId?, recipientTeacherId?, audience{classId?}, type, payload, channel (`in_app`), readAt? | (recipientUserId, readAt) |
| audit_logs | actorUserId, action, entity, entityId, before?, after?, ip?, at | (entity, entityId); (at) |
| automation_logs | eventId (idempotency), type, payloadRef (never biometric), status (`pending|sent|delivered|failed|dead`), attempts, nextAttemptAt, lastError, executionId? | unique eventId; (status, nextAttemptAt) |
| `smartschedule_biometric.teacher_face_embeddings` | teacherId, templateId, ciphertext, nonce, tag, keyId, model, modelVersion, quality, consentId | (teacherId) |

`timetable_versions.lessons[]` normalizes the legacy cell strings:
`{day, period, classId, subjectId, teacherId, roomId?, isLab, blockId?}`. The optimizer consumes this form, so no string parsing at runtime.

## 4. Effective timetable

`effective(date) = lessons of timetables.activeVersionId (for weekday → day index) + published replacement_assignments for that date`.
Holidays/non-working days come from `school_settings`. The base version is never edited; publishing a replacement writes assignments,
and "restore" either revokes a publication or creates a new `restore` version copying an older base version.

## 5. Legacy importer design

A CLI in the NestJS project, **dry-run by default**.

1. **Read** every `timetableDB.timetables` document (read-only).
2. **Group versions:** documents sharing `parentGroupId` become one `timetables` record with ordered `timetable_versions` (by `createdAt`); documents without it become a single-version timetable. `ownerId` = legacy `userId`.
3. **Teachers:** unique by (ownerId, lower-cased trimmed name). Same name under different owners is **not merged**; it is listed in the report for a manual decision.
4. **Subjects/classes:** created from the `subjects[]` and `classes[]` arrays and from teacher periods; lab subjects from `labPeriod`.
5. **Qualifications:** one per subject the teacher lists, `isPrimary` for `mainSubject`, level defaults to 3, flagged `source: imported, reviewed: false`.
6. **Lessons:** each cell parsed with the *last* parenthesis and checked against the known teacher names of that document (names containing brackets are resolved by longest known-name match); an unparseable cell goes to the report and is not guessed.
7. **Not invented:** departments, rooms, employee codes and workload limits are left empty or set to documented defaults and flagged for review.
8. **Idempotent:** every created record carries `legacy{...}` and `importRunId`; re-running updates rather than duplicates.
9. **Report:** JSON + Markdown with counts per collection, duplicates, merges refused, unparsed cells, defaults applied, validation failures.

**Commands (planned):** `import:legacy --dry-run` (default) · `--commit` · `--rollback <importRunId>` (deletes only records carrying that run id in the new database).

**Backup before commit:** `mongodump --uri=<legacy> --db timetableDB --out ./backup/<date>`. The commit step refuses to run without the dry-run report from the same input hash.

## 6. Rollback strategy

Legacy DB untouched → rollback is `--rollback <runId>` or dropping `smartschedule`. Schema changes after import are additive.
Restore from `mongodump` is documented for the new databases as well.
