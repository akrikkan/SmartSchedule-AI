
"use client";
import Link from "next/link";
import { SchoolWorkloadDashboard } from "@/components/school-workload-dashboard";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useAuth } from "@clerk/nextjs";
import {
  AlertCircle,
  BookOpen,
  ClipboardList,
  History,
  RefreshCw,
  ShieldCheck,
  Users,
  FileCheck,
  Clock,
} from "lucide-react";


import {
  getQualifications,
  getTeachingAssignments,
  getHistoricalAssignments,
  getEligibilityReview,
  getQualificationAuditHistory,
  reviewTeacherQualification,
  getAbsences,
  recordTeacherAbsence,
  generateRecommendations,
  approveRecommendation,
  rejectRecommendation,
  publishDailyTimetable,
  type AdminRecord,
  type EligibilityReviewResponse,
  type RecommendationGenerationResponse,
  type PublishDailyTimetableResponse,
} from "@/services/phase2";


// ---------------------------------------------------------
// HELPERS
// ---------------------------------------------------------

function displayValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function qualificationKey(record: AdminRecord): string {
  return `${String(record.teacher_id ?? "")}:${String(record.subject_code ?? "")}`;
}

// ---------------------------------------------------------
// RECORD LIST
// ---------------------------------------------------------

function RecordList({
  title,
  records,
  emptyMessage,
}: {
  title: string;
  records: AdminRecord[];
  emptyMessage: string;
}) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="mb-4 text-lg font-semibold text-slate-900">{title}</h2>

      {records.length === 0 ? (
        <p className="text-sm text-slate-500">{emptyMessage}</p>
      ) : (
        <div className="max-h-[420px] space-y-3 overflow-auto">
          {records.map((record, index) => (
            <details
              key={[
                record.approval_id,
                record.teacher_id,
                record.subject_code,
                record.class_id,
                record.group_name,
                record.lesson_id,
                record.log_id,
                index,
              ]
                .map((value) => String(value ?? ""))
                .join("-")}
              className="rounded-xl border border-slate-100 bg-slate-50 p-3"
            >
              <summary className="cursor-pointer text-sm font-medium text-slate-800">
                {displayValue(
                  record.teacher_id ??
                    record.lesson_id ??
                    record.approval_id ??
                    record.log_id ??
                    `Record ${index + 1}`,
                )}

                <span className="ml-2 text-xs font-normal text-slate-500">
                  {displayValue(
                    record.subject_code ?? record.status ?? record.action ?? "",
                  )}
                </span>
              </summary>

              <dl className="mt-3 grid gap-2 text-xs sm:grid-cols-2">
                {Object.entries(record).map(([key, value]) => (
                  <div key={key} className="min-w-0">
                    <dt className="font-semibold text-slate-500">{key}</dt>
                    <dd className="break-words text-slate-800">
                      {displayValue(value)}
                    </dd>
                  </div>
                ))}
              </dl>
            </details>
          ))}
        </div>
      )}
    </section>
  );
}

// ---------------------------------------------------------
// CANDIDATE DISCOVERY
// ---------------------------------------------------------

function CandidateDiscoveryList({
  lessons,
}: {
  lessons: AdminRecord[];
}) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-4">
        <h2 className="text-lg font-semibold text-slate-900">
          Replacement Teacher Discovery
        </h2>
        <p className="mt-1 text-sm text-slate-500">
          Read-only eligibility results for each lesson affected by a recorded absence.
        </p>
      </div>

      {lessons.length === 0 ? (
        <p className="text-sm text-slate-500">
          No affected lessons returned for this date.
        </p>
      ) : (
        <div className="max-h-[650px] space-y-4 overflow-auto">
          {lessons.map((lesson, index) => {
            const candidates: AdminRecord[] = Array.isArray(lesson.candidates)
              ? (lesson.candidates as AdminRecord[])
              : [];

            const eligibleCandidates = candidates.filter(
              (candidate) => candidate.eligible === true,
            );

            const ineligibleCandidates = candidates.filter(
              (candidate) => candidate.eligible !== true,
            );

            const classes = Array.isArray(lesson.classes)
              ? lesson.classes.map((value) => displayValue(value)).join(", ")
              : displayValue(lesson.classes);

            const subjects = Array.isArray(lesson.subjects)
              ? lesson.subjects.map((value) => displayValue(value)).join(", ")
              : displayValue(lesson.subjects);

            const lessonId = String(lesson.lesson_id ?? `lesson-${index}`);

            return (
              <article
                key={lessonId}
                className="rounded-xl border border-slate-200 bg-white p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <h3 className="break-all font-semibold text-slate-900">
                      {displayValue(lesson.lesson_id)}
                    </h3>
                    <p className="mt-1 text-sm text-slate-600">
                      Subject: <strong>{subjects}</strong>
                    </p>
                    <p className="text-sm text-slate-600">
                      Class: <strong>{classes}</strong>
                    </p>
                    <p className="text-sm text-slate-600">
                      Period: <strong>{displayValue(lesson.period_index)}</strong>
                    </p>
                    <p className="text-sm text-slate-600">
                      Original teacher:{" "}
                      <strong>{displayValue(lesson.original_teacher_id)}</strong>
                    </p>
                  </div>

                  <span
                    className={`rounded-full px-3 py-1 text-xs font-semibold ${
                      eligibleCandidates.length > 0
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-red-100 text-red-800"
                    }`}
                  >
                    {eligibleCandidates.length > 0
                      ? `${eligibleCandidates.length} eligible`
                      : "No eligible candidates"}
                  </span>
                </div>

                <div className="mt-3 flex flex-wrap gap-2 text-xs">
                  <span className="rounded-md bg-slate-100 px-2 py-1 text-slate-700">
                    {candidates.length} candidates discovered
                  </span>
                  <span className="rounded-md bg-slate-100 px-2 py-1 text-slate-700">
                    Review: {displayValue(lesson.review_status)}
                  </span>
                  <span className="rounded-md bg-slate-100 px-2 py-1 text-slate-700">
                    Group mapping: {displayValue(lesson.group_mapping_status)}
                  </span>
                  {lesson.verified_group_name ? (
                    <span className="rounded-md bg-blue-50 px-2 py-1 text-blue-700">
                      Verified group: {displayValue(lesson.verified_group_name)}
                    </span>
                  ) : null}
                </div>

                {lesson.message ? (
                  <p className="mt-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
                    {displayValue(lesson.message)}
                  </p>
                ) : null}

                <div className="mt-4 space-y-4">
                  <section>
                    <h4 className="mb-2 text-sm font-semibold text-emerald-800">
                      Eligible candidates ({eligibleCandidates.length})
                    </h4>

                    {eligibleCandidates.length === 0 ? (
                      <p className="text-sm text-slate-500">
                        No eligible replacement teachers found.
                      </p>
                    ) : (
                      <div className="space-y-2">
                        {eligibleCandidates.map((candidate, candidateIndex) => {
                          const teacherId = String(
                            candidate.teacher_id ?? `eligible-${candidateIndex}`,
                          );

                          return (
                            <div
                              key={`${lessonId}-${teacherId}`}
                              className="rounded-lg border border-emerald-200 bg-emerald-50 p-3"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <strong className="break-all text-sm text-slate-900">
                                  {displayValue(candidate.teacher_id)}
                                </strong>
                                <span className="rounded-full bg-emerald-100 px-2 py-1 text-xs font-semibold text-emerald-800">
                                  Eligible
                                </span>
                              </div>

                              <dl className="mt-2 grid gap-2 text-xs sm:grid-cols-2">
                                <div>
                                  <dt className="font-semibold text-slate-500">
                                    Verified qualification
                                  </dt>
                                  <dd className="text-slate-800">
                                    {candidate.has_verified_qualification === true
                                      ? "Yes"
                                      : "No"}
                                  </dd>
                                </div>
                                <div>
                                  <dt className="font-semibold text-slate-500">
                                    Approved teaching assignment
                                  </dt>
                                  <dd className="text-slate-800">
                                    {candidate.has_approved_teaching_assignment === true
                                      ? "Yes"
                                      : "No"}
                                  </dd>
                                </div>
                                <div>
                                  <dt className="font-semibold text-slate-500">
                                    Confirmed availability
                                  </dt>
                                  <dd className="text-slate-800">
                                    {candidate.is_confirmed_available === true
                                      ? "Yes"
                                      : "No"}
                                  </dd>
                                </div>
                                <div>
                                  <dt className="font-semibold text-slate-500">
                                    Current daily periods
                                  </dt>
                                  <dd className="text-slate-800">
                                    {displayValue(candidate.current_day_periods)}
                                  </dd>
                                </div>
                              </dl>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </section>

                  <section>
                    <h4 className="mb-2 text-sm font-semibold text-red-800">
                      Ineligible candidates ({ineligibleCandidates.length})
                    </h4>

                    {ineligibleCandidates.length === 0 ? (
                      <p className="text-sm text-slate-500">
                        No ineligible candidates.
                      </p>
                    ) : (
                      <div className="space-y-2">
                        {ineligibleCandidates.map((candidate, candidateIndex) => {
                          const teacherId = String(
                            candidate.teacher_id ?? `ineligible-${candidateIndex}`,
                          );

                          const reasons = Array.isArray(candidate.reasons)
                            ? candidate.reasons.filter(
                                (reason): reason is string =>
                                  typeof reason === "string",
                              )
                            : [];

                          return (
                            <details
                              key={`${lessonId}-${teacherId}`}
                              className="rounded-lg border border-red-200 bg-red-50 p-3"
                            >
                              <summary className="cursor-pointer text-sm font-semibold text-slate-800">
                                {displayValue(candidate.teacher_id)}
                                <span className="ml-2 text-xs font-semibold text-red-700">
                                  Not eligible
                                </span>
                              </summary>

                              {reasons.length > 0 ? (
                                <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-red-800">
                                  {reasons.map((reason, reasonIndex) => (
                                    <li key={reasonIndex}>{reason}</li>
                                  ))}
                                </ul>
                              ) : (
                                <p className="mt-2 text-xs text-slate-600">
                                  No rejection details were returned.
                                </p>
                              )}
                            </details>
                          );
                        })}
                      </div>
                    )}
                  </section>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}

// ---------------------------------------------------------
// METRIC CARD
// ---------------------------------------------------------

function Metric({
  label,
  value,
  icon: Icon,
}: {
  label: string;
  value: number | string;
  icon: typeof Users;
}) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-500">{label}</p>
        <Icon size={20} className="text-emerald-700" />
      </div>

      <p className="mt-3 text-3xl font-bold text-slate-950">{value}</p>
    </div>
  );
}

// ---------------------------------------------------------
// ADMIN PAGE
// ---------------------------------------------------------

export default function AdminPage() {
  const { getToken, isLoaded, isSignedIn } = useAuth();

  // Data
  const [qualifications, setQualifications] = useState<AdminRecord[]>([]);
  const [assignments, setAssignments] = useState<AdminRecord[]>([]);
  const [historical, setHistorical] = useState<AdminRecord[]>([]);
  const [historicalWarning, setHistoricalWarning] = useState("");
  const [auditHistory, setAuditHistory] = useState<AdminRecord[]>([]);

  // Eligibility review
  const [eligibility, setEligibility] =
    useState<EligibilityReviewResponse | null>(null);


  // Phase 3.1 — Absence management
  const [absences, setAbsences] = useState<AdminRecord[]>([]);
  const [teacherId, setTeacherId] = useState("");
  const [absenceReason, setAbsenceReason] = useState("");
  const [absenceLoading, setAbsenceLoading] = useState(false);
  const [absenceListLoading, setAbsenceListLoading] = useState(false);
  const [absenceError, setAbsenceError] = useState("");
  const [absenceSuccess, setAbsenceSuccess] = useState("");

  // Phase 3.1 — Replacement recommendations
  const [recommendations, setRecommendations] = useState<AdminRecord[]>([]);
  const [unassignedLessons, setUnassignedLessons] = useState<AdminRecord[]>([]);
  const [recommendationLoading, setRecommendationLoading] = useState(false);
  const [recommendationError, setRecommendationError] = useState("");
  const [recommendationSuccess, setRecommendationSuccess] = useState("");
  const [decisionNotes, setDecisionNotes] = useState<Record<string, string>>({});
  const [decisionLoading, setDecisionLoading] = useState("");

  // Phase 3.1 — Daily timetable publishing
  const [publishNote, setPublishNote] = useState("");
  const [publishLoading, setPublishLoading] = useState(false);
  const [publishError, setPublishError] = useState("");
  const [publishResult, setPublishResult] =
    useState<PublishDailyTimetableResponse | null>(null);


 const [date, setDate] = useState(() => {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Colombo",
  }).format(new Date());
});

  // Qualification review
  const [decisions, setDecisions] = useState<Record<string, string>>({});
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [submittingKey, setSubmittingKey] = useState("");
  const [reviewSuccess, setReviewSuccess] = useState("");
  const [reviewError, setReviewError] = useState("");

  // Loading and errors
  const [loading, setLoading] = useState(true);
  const [eligibilityLoading, setEligibilityLoading] = useState(false);
  const [error, setError] = useState("");
  const [eligibilityError, setEligibilityError] = useState("");

  const tokenProvider = useCallback(() => getToken(), [getToken]);

  // -------------------------------------------------------
  // LOAD ADMIN DATA
  // -------------------------------------------------------

  const loadAdminData = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const [
        qualificationResult,
        assignmentResult,
        historyResult,
        auditResult,
      ] = await Promise.all([
        getQualifications(tokenProvider),
        getTeachingAssignments(tokenProvider),
        getHistoricalAssignments(tokenProvider),
        getQualificationAuditHistory(tokenProvider),
      ]);

      setQualifications(qualificationResult.qualifications ?? []);
      setAssignments(assignmentResult.assignments ?? []);
      setHistorical(historyResult.assignments ?? []);
      setHistoricalWarning(historyResult.warning ?? "");
      setAuditHistory(auditResult.audit_history ?? []);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not load admin data.",
      );
    } finally {
      setLoading(false);
    }
  }, [tokenProvider]);

  // Initial loading: update state after asynchronous API requests.
  useEffect(() => {
  if (!isLoaded || !isSignedIn) return;

    let active = true;

    async function loadInitialData() {
      try {
        const [
          qualificationResult,
          assignmentResult,
          historyResult,
          auditResult,
        ] = await Promise.all([
          getQualifications(tokenProvider),
          getTeachingAssignments(tokenProvider),
          getHistoricalAssignments(tokenProvider),
          getQualificationAuditHistory(tokenProvider),
        ]);

        if (!active) return;

        setQualifications(qualificationResult.qualifications ?? []);
        setAssignments(assignmentResult.assignments ?? []);
        setHistorical(historyResult.assignments ?? []);
        setHistoricalWarning(historyResult.warning ?? "");
        setAuditHistory(auditResult.audit_history ?? []);
      } catch (err) {
        if (!active) return;

        setError(
          err instanceof Error ? err.message : "Could not load admin data.",
        );
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    void loadInitialData();

    return () => {
      active = false;
    };
}, [isLoaded, isSignedIn, tokenProvider]);

  // -------------------------------------------------------
  // SUBMIT QUALIFICATION REVIEW
  // -------------------------------------------------------

  async function submitQualificationReview(
    event: FormEvent<HTMLFormElement>,
    record: AdminRecord,
  ) {
    event.preventDefault();

    const key = qualificationKey(record);
    const decision = decisions[key];
    const note = (reviewNotes[key] ?? "").trim();

    const teacherId = String(record.teacher_id ?? "").trim();
    const subjectCode = String(record.subject_code ?? "").trim();

    setReviewError("");
    setReviewSuccess("");

    if (!teacherId || !subjectCode) {
      setReviewError("Teacher ID and subject code are required.");
      return;
    }

    if (decision !== "formal" && decision !== "not_formal") {
      setReviewError("Please select a qualification decision.");
      return;
    }

    if (!note) {
      setReviewError("An administrator review note is required.");
      return;
    }

    setSubmittingKey(key);

    try {
      const result = await reviewTeacherQualification(tokenProvider, {
        teacher_id: teacherId,
        subject_code: subjectCode,
        is_formal: decision === "formal",
        review_note: note,
      });

      setReviewSuccess(
        result.message ||
          `Review completed for ${teacherId} — ${subjectCode}.`,
      );

      setDecisions((current) => {
        const updated = { ...current };
        delete updated[key];
        return updated;
      });

      setReviewNotes((current) => {
        const updated = { ...current };
        delete updated[key];
        return updated;
      });

      await loadAdminData();
    } catch (err) {
      setReviewError(
        err instanceof Error ? err.message : "Qualification review failed.",
      );
    } finally {
      setSubmittingKey("");
    }
  }

  // -------------------------------------------------------
  // DAILY ELIGIBILITY REVIEW
  // -------------------------------------------------------

  async function runEligibilityReview() {
    setEligibilityLoading(true);
    setEligibilityError("");
    setEligibility(null);

    try {
      const result = await getEligibilityReview(tokenProvider, date);
      setEligibility(result);
    } catch (err) {
      setEligibilityError(
        err instanceof Error ? err.message : "Eligibility review failed.",
      );
    } finally {
      setEligibilityLoading(false);
    }
  }


  // -------------------------------------------------------
  // PHASE 3.1 — LOAD ABSENCES
  // -------------------------------------------------------

  async function loadAbsences() {
    setAbsenceListLoading(true);
    setAbsenceError("");

    try {
      const result = await getAbsences(tokenProvider, date);
      setAbsences(result.absences ?? []);
    } catch (err) {
      setAbsenceError(
        err instanceof Error ? err.message : "Could not load absences.",
      );
    } finally {
      setAbsenceListLoading(false);
    }
  }

  // -------------------------------------------------------
  // PHASE 3.1 — RECORD ABSENCE
  // -------------------------------------------------------

  async function submitAbsence(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const id = teacherId.trim();

    if (!id || !date) {
      setAbsenceError("Teacher ID and absence date are required.");
      return;
    }

    setAbsenceLoading(true);
    setAbsenceError("");
    setAbsenceSuccess("");

    try {
      const result = await recordTeacherAbsence(tokenProvider, {
        date,
        teacher_id: id,
        reason: absenceReason.trim() || undefined,
      });

      setAbsenceSuccess(
        result.message || "Teacher absence recorded successfully.",
      );
      setTeacherId("");
      setAbsenceReason("");

      await loadAbsences();
    } catch (err) {
      setAbsenceError(
        err instanceof Error ? err.message : "Could not record absence.",
      );
    } finally {
      setAbsenceLoading(false);
    }
  }

  // -------------------------------------------------------
  // PHASE 3.1 — GENERATE RECOMMENDATIONS
  // -------------------------------------------------------

  async function runRecommendationGeneration() {
    setRecommendationLoading(true);
    setRecommendationError("");
    setRecommendationSuccess("");
    setRecommendations([]);
    setUnassignedLessons([]);
    setPublishResult(null);

    try {
      const result: RecommendationGenerationResponse =
        await generateRecommendations(tokenProvider, date);

      setRecommendations(result.recommendations ?? []);
      setUnassignedLessons(result.unassigned_lessons ?? []);
      setRecommendationSuccess(
        `Generation completed. ${result.recommendations?.length ?? 0} recommendation(s) returned.`,
      );
    } catch (err) {
      setRecommendationError(
        err instanceof Error
          ? err.message
          : "Recommendation generation failed.",
      );
    } finally {
      setRecommendationLoading(false);
    }
  }

  // -------------------------------------------------------
  // PHASE 3.1 — APPROVE RECOMMENDATION
  // -------------------------------------------------------

  async function handleApproveRecommendation(recommendationId: string) {
    setDecisionLoading(recommendationId);
    setRecommendationError("");
    setRecommendationSuccess("");

    try {
      const result = await approveRecommendation(
        tokenProvider,
        recommendationId,
        decisionNotes[recommendationId]?.trim() || undefined,
      );

      setRecommendations((current) =>
        current.map((item) =>
          item.recommendation_id === recommendationId
            ? { ...item, ...result.replacement }
            : item,
        ),
      );

      setRecommendationSuccess(result.message);
      setDecisionNotes((current) => {
        const updated = { ...current };
        delete updated[recommendationId];
        return updated;
      });
    } catch (err) {
      setRecommendationError(
        err instanceof Error ? err.message : "Approval failed.",
      );
    } finally {
      setDecisionLoading("");
    }
  }

  // -------------------------------------------------------
  // PHASE 3.1 — REJECT RECOMMENDATION
  // -------------------------------------------------------

  async function handleRejectRecommendation(recommendationId: string) {
    const note = (decisionNotes[recommendationId] ?? "").trim();

    if (!note) {
      setRecommendationError(
        "Enter a rejection reason before rejecting a recommendation.",
      );
      return;
    }

    setDecisionLoading(recommendationId);
    setRecommendationError("");
    setRecommendationSuccess("");

    try {
      const result = await rejectRecommendation(
        tokenProvider,
        recommendationId,
        note,
      );

      setRecommendations((current) =>
        current.map((item) =>
          item.recommendation_id === recommendationId
            ? { ...item, ...result.replacement }
            : item,
        ),
      );

      setRecommendationSuccess(result.message);
      setDecisionNotes((current) => {
        const updated = { ...current };
        delete updated[recommendationId];
        return updated;
      });
    } catch (err) {
      setRecommendationError(
        err instanceof Error ? err.message : "Rejection failed.",
      );
    } finally {
      setDecisionLoading("");
    }
  }

  // -------------------------------------------------------
  // PHASE 3.1 — PUBLISH DAILY TIMETABLE
  // -------------------------------------------------------

  async function handlePublishDailyTimetable() {
    if (!date) {
      setPublishError("Select a timetable date first.");
      return;
    }

    const confirmed = window.confirm(
      `Publish the daily temporary timetable for ${date}? The backend will validate the approved replacements.`,
    );

    if (!confirmed) return;

    setPublishLoading(true);
    setPublishError("");
    setPublishResult(null);

    try {
      const result = await publishDailyTimetable(
        tokenProvider,
        date,
        publishNote.trim() || undefined,
      );

      setPublishResult(result);
    } catch (err) {
      setPublishError(
        err instanceof Error ? err.message : "Publishing failed.",
      );
    } finally {
      setPublishLoading(false);
    }
  }


  // -------------------------------------------------------
  // SESSION CHECK
  // -------------------------------------------------------

 if (!isLoaded) {
    return (
      <main className="p-8 text-slate-500">
        Checking your session...
      </main>
    );
  }

  if (!isSignedIn) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-50 p-8">
        <div className="max-w-md rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm">
          <ShieldCheck className="mx-auto mb-4 text-slate-500" size={40} />

          <h1 className="text-xl font-bold text-slate-900">
            Authentication Required
          </h1>

          <p className="mt-2 text-sm text-slate-600">
            Please sign in to access the administration dashboard.
          </p>

          <Link
            href="/login"
            className="mt-6 inline-flex rounded-xl bg-emerald-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800"
          >
            Sign In
          </Link>
        </div>
      </main>
    );
  }

  // -------------------------------------------------------
  // QUALIFICATION STATUS
  // -------------------------------------------------------

  const pendingQualifications = qualifications.filter(
    (item) => item.reviewed !== true,
  );

  const reviewedQualifications = qualifications.filter(
    (item) => item.reviewed === true,
  );

  // -------------------------------------------------------
  // UI
  // -------------------------------------------------------

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-8 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-7xl space-y-8">

        {/* HEADER */}
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <div className="mb-2 flex items-center gap-2 text-sm font-medium text-emerald-700">
              <ShieldCheck size={17} />
              Administration
            </div>

            <h1 className="text-3xl font-bold tracking-tight text-slate-950">
              Admin Dashboard
            </h1>

            <p className="mt-2 text-sm text-slate-600">
              Manage qualification reviews, teaching permissions and
              replacement eligibility.
            </p>
          </div>

          <button
            onClick={() => void loadAdminData()}
            disabled={loading}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50"
          >
            <RefreshCw
              size={16}
              className={loading ? "animate-spin" : ""}
            />
            Refresh records
          </button>
        </div>

        {/* GENERAL ERROR */}
        {error && (
          <div
            role="alert"
            className="flex gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800"
          >
            <AlertCircle size={18} className="shrink-0" />

            <div>
              <p className="font-semibold">
                Unable to load administrator data
              </p>
              <p>{error}</p>
            </div>
          </div>
        )}

        {/* METRICS */}
        <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Metric
            label="Qualifications"
            value={qualifications.length}
            icon={BookOpen}
          />

          <Metric
            label="Pending reviews"
            value={pendingQualifications.length}
            icon={Clock}
          />

          <Metric
            label="Reviewed qualifications"
            value={reviewedQualifications.length}
            icon={FileCheck}
          />

          <Metric
            label="Teaching assignments"
            value={assignments.length}
            icon={ClipboardList}
          />
        </section>

        {/* SCHOOL-WIDE WORKLOAD ANALYTICS */}
        <SchoolWorkloadDashboard />

        {/* QUALIFICATION REVIEW */}
        <section className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <div>
              <h2 className="flex items-center gap-2 text-xl font-semibold text-slate-900">
                <FileCheck size={21} className="text-emerald-700" />
                Teacher Qualification Review
              </h2>

              <p className="mt-1 text-sm text-slate-500">
                Each imported qualification requires an explicit administrator
                decision and review note.
              </p>
            </div>

            <span className="w-fit rounded-full bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800">
              {pendingQualifications.length} pending
            </span>
          </div>

          {reviewSuccess && (
            <div
              role="status"
              className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800"
            >
              {reviewSuccess}
            </div>
          )}

          {reviewError && (
            <div
              role="alert"
              className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800"
            >
              {reviewError}
            </div>
          )}

          {loading ? (
            <p className="text-sm text-slate-500">
              Loading qualification records...
            </p>
          ) : pendingQualifications.length === 0 ? (
            <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-500">
              No pending qualification reviews were returned.
            </p>
          ) : (
            <div className="space-y-4">
              {pendingQualifications.map((record) => {
                const key = qualificationKey(record);
                const isSubmitting = submittingKey === key;

                return (
                  <form
                    key={key}
                    onSubmit={(event) =>
                      void submitQualificationReview(event, record)
                    }
                    className="space-y-4 rounded-xl border border-slate-200 bg-slate-50 p-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h3 className="font-semibold text-slate-900">
                          {displayValue(record.teacher_id)}
                        </h3>

                        <p className="mt-1 text-sm text-slate-600">
                          Subject:{" "}
                          <strong>
                            {displayValue(record.subject_code)}
                          </strong>
                        </p>
                      </div>

                      <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-800">
                        Pending administrator review
                      </span>
                    </div>

                    <div className="grid gap-3 sm:grid-cols-2">
                      <div>
                        <label
                          htmlFor={`decision-${key}`}
                          className="mb-1 block text-sm font-medium text-slate-700"
                        >
                          Qualification decision
                        </label>

                        <select
                          id={`decision-${key}`}
                          required
                          value={decisions[key] ?? ""}
                          onChange={(event) =>
                            setDecisions((current) => ({
                              ...current,
                              [key]: event.target.value,
                            }))
                          }
                          disabled={isSubmitting}
                          className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm"
                        >
                          <option value="">Select a decision</option>

                          <option value="formal">
                            Formal qualification verified
                          </option>

                          <option value="not_formal">
                            Not a formal qualification
                          </option>
                        </select>
                      </div>

                      <div>
                        <label
                          htmlFor={`note-${key}`}
                          className="mb-1 block text-sm font-medium text-slate-700"
                        >
                          Administrator review note
                        </label>

                        <textarea
                          id={`note-${key}`}
                          required
                          rows={2}
                          value={reviewNotes[key] ?? ""}
                          onChange={(event) =>
                            setReviewNotes((current) => ({
                              ...current,
                              [key]: event.target.value,
                            }))
                          }
                          disabled={isSubmitting}
                          placeholder="Enter verification details or reason..."
                          className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm"
                        />
                      </div>
                    </div>

                    <div className="flex justify-end">
                      <button
                        type="submit"
                        disabled={isSubmitting}
                        className="rounded-xl bg-emerald-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        {isSubmitting
                          ? "Submitting review..."
                          : "Submit review decision"}
                      </button>
                    </div>
                  </form>
                );
              })}
            </div>
          )}

          <p className="text-xs text-slate-500">
            Imported qualification records are not treated as verified until
            an administrator submits a decision. The backend prevents repeated
            reviews.
          </p>
        </section>

        {/* QUALIFICATION AUDIT HISTORY */}
        <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <h2 className="flex items-center gap-2 text-xl font-semibold text-slate-900">
              <History size={21} className="text-emerald-700" />
              Qualification Audit History
            </h2>

            <p className="mt-1 text-sm text-slate-500">
              Read-only history of administrator qualification review actions.
            </p>
          </div>

          <div className="flex flex-wrap gap-3 text-sm text-slate-600">
            <span>
              Audit records: <strong>{auditHistory.length}</strong>
            </span>

            <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800">
              Read-only
            </span>
          </div>

          <RecordList
            title="Review activity"
            records={auditHistory}
            emptyMessage="No qualification audit records found."
          />
        </section>

        {/* EXISTING RECORDS */}
        <div className="grid gap-5 xl:grid-cols-2">
          <RecordList
            title="Teacher qualifications"
            records={qualifications}
            emptyMessage="No qualification records found."
          />

          <RecordList
            title="Teaching assignments"
            records={assignments}
            emptyMessage="No administrator-created teaching assignments found."
          />
        </div>

        <RecordList
          title="Historical teaching assignments"
          records={historical}
          emptyMessage="No historical assignments found."
        />

        {historicalWarning && (
          <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
            <strong>Important:</strong> {historicalWarning}
          </p>
        )}

        {/* PHASE 3.1 — TEACHER ABSENCE MANAGEMENT */}
        <section className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <div>
              <h2 className="flex items-center gap-2 text-xl font-semibold text-slate-900">
                <Users size={21} className="text-emerald-700" />
                Teacher Absence Management
              </h2>
              <p className="mt-1 text-sm text-slate-500">
                Record a teacher absence for the selected school date and review
                the absence records returned by the backend.
              </p>
            </div>

            <button
              type="button"
              onClick={() => void loadAbsences()}
              disabled={!date || absenceListLoading}
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <RefreshCw
                size={16}
                className={absenceListLoading ? "animate-spin" : ""}
              />
              {absenceListLoading ? "Loading absences..." : "Refresh absences"}
            </button>
          </div>

          <form
            onSubmit={(event) => void submitAbsence(event)}
            className="grid gap-4 rounded-xl bg-slate-50 p-4 md:grid-cols-2"
          >
            <div>
              <label
                htmlFor="absence-date"
                className="mb-1 block text-sm font-medium text-slate-700"
              >
                Absence date
              </label>
              <input
                id="absence-date"
                type="date"
                required
                value={date}
                onChange={(event) => {
                  const newDate = event.target.value;
                  setDate(newDate);

                  setAbsences([]);
                  setRecommendations([]);
                  setUnassignedLessons([]);
                  setEligibility(null);
                  setPublishResult(null);

                  setAbsenceError("");
                  setRecommendationError("");
                  setRecommendationSuccess("");
                  setEligibilityError("");
                  setPublishError("");
                }}
                disabled={
                  absenceLoading ||
                    absenceListLoading ||
                    recommendationLoading ||
                    Boolean(decisionLoading) ||
                    eligibilityLoading ||
                    publishLoading
                  }
                      className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm"
              />
            </div>

            <div>
              <label
                htmlFor="absence-teacher-id"
                className="mb-1 block text-sm font-medium text-slate-700"
              >
                Teacher ID
              </label>
              <input
                id="absence-teacher-id"
                type="text"
                required
                value={teacherId}
                onChange={(event) => setTeacherId(event.target.value)}
                disabled={absenceLoading}
                placeholder="Enter the exact teacher ID"
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm"
              />
            </div>

            <div className="md:col-span-2">
              <label
                htmlFor="absence-reason"
                className="mb-1 block text-sm font-medium text-slate-700"
              >
                Reason (optional)
              </label>
              <textarea
                id="absence-reason"
                rows={2}
                value={absenceReason}
                onChange={(event) => setAbsenceReason(event.target.value)}
                disabled={absenceLoading}
                placeholder="Add a short note about the absence"
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm"
              />
            </div>

            <div className="flex justify-end md:col-span-2">
              <button
                type="submit"
                disabled={absenceLoading || !date || !teacherId.trim()}
                className="rounded-xl bg-emerald-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {absenceLoading ? "Recording absence..." : "Record teacher absence"}
              </button>
            </div>
          </form>

          {absenceError && (
            <p
              role="alert"
              className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800"
            >
              {absenceError}
            </p>
          )}

          {absenceSuccess && (
            <p
              role="status"
              className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800"
            >
              {absenceSuccess}
            </p>
          )}

          <RecordList
            title={`Absence records for ${date || "the selected date"}`}
            records={absences}
            emptyMessage={
              absenceListLoading
                ? "Loading absence records..."
                : "No absence records loaded. Select Refresh absences to retrieve records."
            }
          />
        </section>

        {/* PHASE 3.1 — REPLACEMENT RECOMMENDATIONS */}
        <section className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <div>
              <h2 className="flex items-center gap-2 text-xl font-semibold text-slate-900">
                <ClipboardList size={21} className="text-emerald-700" />
                Replacement Recommendations
              </h2>
              <p className="mt-1 text-sm text-slate-500">
                Generate replacement recommendations for the selected date,
                then approve or reject each returned recommendation.
              </p>
            </div>

            <button
              type="button"
              onClick={() => void runRecommendationGeneration()}
              disabled={!date || recommendationLoading}
              className="rounded-xl bg-emerald-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {recommendationLoading
                ? "Generating recommendations..."
                : "Generate recommendations"}
            </button>
          </div>

          {recommendationError && (
            <p
              role="alert"
              className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800"
            >
              {recommendationError}
            </p>
          )}

          {recommendationSuccess && (
            <p
              role="status"
              className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800"
            >
              {recommendationSuccess}
            </p>
          )}

          {recommendations.length === 0 ? (
            <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-500">
              No recommendation results are currently displayed. Generate
              recommendations for the selected date to load the results.
            </p>
          ) : (
            <div className="space-y-4">
              {recommendations.map((record, index) => {
                const recommendationId = String(
                  record.recommendation_id ?? "",
                );
                const status = String(record.status ?? "PENDING").toUpperCase();
                const isDecisionLoading =
                  decisionLoading === recommendationId;
                const canDecide =
                  recommendationId.length > 0 &&
                  status === "PENDING" &&
                  !decisionLoading;

                const details: Array<[string, unknown]> = [
                  ["Teacher absence ID", record.absence_id],
                  ["Original lesson ID", record.lesson_id],
                  ["Replacement teacher ID", record.replacement_teacher_id],
                  ["Class", record.class_id ?? record.classes],
                  ["Subject", record.subject_code ?? record.subject],
                  ["Day", record.day_of_week],
                  ["Period", record.period_index],
                  ["Score", record.score],
                  ["Solver status", record.solver_status],
                  ["Validation reasons", record.validation_reasons],
                ];

                return (
                  <article
                    key={recommendationId || `recommendation-${index}`}
                    className="space-y-4 rounded-xl border border-slate-200 bg-slate-50 p-4"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0">
                        <h3 className="break-all font-semibold text-slate-900">
                          {recommendationId || `Recommendation ${index + 1}`}
                        </h3>
                        <p className="mt-1 text-xs text-slate-500">
                          {displayValue(record.group_name)}
                        </p>
                      </div>

                      <span
                        className={`rounded-full px-3 py-1 text-xs font-semibold ${
                          status === "APPROVED"
                            ? "bg-emerald-100 text-emerald-800"
                            : status === "REJECTED"
                              ? "bg-red-100 text-red-800"
                              : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {status}
                      </span>
                    </div>

                    <dl className="grid gap-3 sm:grid-cols-2">
                      {details.map(([label, value]) => (
                        <div key={label} className="min-w-0">
                          <dt className="text-xs font-semibold text-slate-500">
                            {label}
                          </dt>
                          <dd className="mt-1 break-words text-sm text-slate-800">
                            {displayValue(value)}
                          </dd>
                        </div>
                      ))}
                    </dl>

                    {status === "PENDING" && (
                      <div className="space-y-3 border-t border-slate-200 pt-4">
                        <div>
                          <label
                            htmlFor={`decision-note-${recommendationId || index}`}
                            className="mb-1 block text-sm font-medium text-slate-700"
                          >
                            Decision note
                          </label>
                          <textarea
                            id={`decision-note-${recommendationId || index}`}
                            rows={2}
                            value={decisionNotes[recommendationId] ?? ""}
                            onChange={(event) =>
                              setDecisionNotes((current) => ({
                                ...current,
                                [recommendationId]: event.target.value,
                              }))
                            }
                            disabled={isDecisionLoading || !recommendationId}
                            placeholder="Optional for approval; required for rejection"
                            className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm"
                          />
                        </div>

                        <div className="flex flex-wrap justify-end gap-2">
                          <button
                            type="button"
                            onClick={() =>
                              void handleRejectRecommendation(recommendationId)
                            }
                            disabled={!canDecide}
                            className="rounded-xl border border-red-300 bg-white px-4 py-2 text-sm font-semibold text-red-700 hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            {isDecisionLoading
                              ? "Processing..."
                              : "Reject"}
                          </button>

                          <button
                            type="button"
                            onClick={() =>
                              void handleApproveRecommendation(recommendationId)
                            }
                            disabled={!canDecide}
                            className="rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            {isDecisionLoading
                              ? "Processing..."
                              : "Approve"}
                          </button>
                        </div>
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          )}

          <RecordList
            title="Unassigned lessons"
            records={unassignedLessons}
            emptyMessage="No unassigned lessons were returned in the latest generation result."
          />

          <p className="text-xs text-slate-500">
            This panel displays the recommendations returned by the latest
            generation request. It does not claim to list pending recommendations
            from earlier sessions.
          </p>
        </section>

        {/* PHASE 3.1 — PUBLISH DAILY TEMPORARY TIMETABLE */}
        <section className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <h2 className="flex items-center gap-2 text-xl font-semibold text-slate-900">
              <ShieldCheck size={21} className="text-emerald-700" />
              Publish Daily Temporary Timetable
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              Publish the selected date only after the backend confirms that
              every affected lesson has an approved replacement.
            </p>
          </div>

          <div>
            <label
              htmlFor="publish-note"
              className="mb-1 block text-sm font-medium text-slate-700"
            >
              Publishing note (optional)
            </label>
            <textarea
              id="publish-note"
              rows={2}
              value={publishNote}
              onChange={(event) => setPublishNote(event.target.value)}
              disabled={publishLoading}
              placeholder="Add an optional publishing note"
              className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm"
            />
          </div>

          {publishError && (
            <p
              role="alert"
              className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800"
            >
              {publishError}
            </p>
          )}

          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => void handlePublishDailyTimetable()}
              disabled={!date || publishLoading}
              className="rounded-xl bg-indigo-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-800 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {publishLoading
                ? "Publishing..."
                : `Publish temporary timetable for ${date || "selected date"}`}
            </button>
          </div>

          {publishResult && (
            <div className="space-y-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4">
              <p className="font-semibold text-emerald-900">
                Daily timetable published successfully.
              </p>
              <dl className="grid gap-3 text-sm sm:grid-cols-2">
                <div>
                  <dt className="text-xs font-semibold text-emerald-800">
                    Published timetable ID
                  </dt>
                  <dd className="mt-1 break-all text-emerald-950">
                    {publishResult.published_timetable_id}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold text-emerald-800">
                    Date
                  </dt>
                  <dd className="mt-1 text-emerald-950">
                    {publishResult.date} ({publishResult.day_of_week})
                  </dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold text-emerald-800">
                    Published lessons
                  </dt>
                  <dd className="mt-1 text-emerald-950">
                    {publishResult.lesson_count}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold text-emerald-800">
                    Approved replacements
                  </dt>
                  <dd className="mt-1 text-emerald-950">
                    {publishResult.replacement_count}
                  </dd>
                </div>
              </dl>
              <RecordList
                title="Published daily lessons"
                records={publishResult.lessons ?? []}
                emptyMessage="The backend returned no lesson details."
              />
            </div>
          )}
        </section>

        {/* DAILY ELIGIBILITY REVIEW */}
        <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              Daily eligibility review
            </h2>

            <p className="mt-1 text-sm text-slate-500">
              Read-only assessment of absences, affected lessons and possible
              replacement teachers.
            </p>
          </div>

          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <label className="block flex-1 text-sm font-medium text-slate-700">
              Review date

              <input
                type="date"
                value={date}
                onChange={(event) => {
                  const newDate = event.target.value;
                  setDate(newDate);

                  setAbsences([]);
                  setRecommendations([]);
                  setUnassignedLessons([]);
                  setEligibility(null);
                  setPublishResult(null);

                  setAbsenceError("");
                  setRecommendationError("");
                  setRecommendationSuccess("");
                  setEligibilityError("");
                  setPublishError("");
                }}
                disabled={
                  absenceLoading ||
                  absenceListLoading ||
                  recommendationLoading ||
                  Boolean(decisionLoading) ||
                  eligibilityLoading ||
                  publishLoading
                }
                className="mt-2 block w-full rounded-xl border border-slate-300 px-3 py-2.5"
              />
            </label>

            <button
              onClick={() => void runEligibilityReview()}
              disabled={!date || eligibilityLoading}
              className="rounded-xl bg-emerald-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
            >
              {eligibilityLoading
                ? "Reviewing..."
                : "Run eligibility review"}
            </button>
          </div>

          {eligibilityError && (
            <p
              role="alert"
              className="rounded-lg bg-red-50 p-3 text-sm text-red-700"
            >
              {eligibilityError}
            </p>
          )}

          {eligibility && (
            <div className="space-y-4 border-t border-slate-100 pt-4">
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <Metric
                  label="Absences"
                  value={eligibility.absence_count}
                  icon={Users}
                />

                <Metric
                  label="Affected lessons"
                  value={eligibility.affected_lesson_count}
                  icon={BookOpen}
                />

                <Metric
                  label="Candidate teachers"
                  value={eligibility.candidate_teacher_count}
                  icon={Users}
                />

                <Metric
                  label="Eligible lessons"
                  value={eligibility.eligible_lesson_count}
                  icon={ShieldCheck}
                />
              </div>

              <p className="text-sm text-slate-600">
                Review date: <strong>{eligibility.review_date}</strong>
                {" · "}
                Day: <strong>{eligibility.day}</strong>
              </p>

              <p className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-900">
                Read-only: {String(eligibility.read_only)}. Original timetable
                modified: {String(eligibility.original_timetable_modified)}.
              </p>

              <CandidateDiscoveryList
                lessons={eligibility.lessons ?? []}
              />
            </div>
          )}
        </section>

        {/* SAFETY NOTICE */}
        <p className="text-xs text-slate-500">
          Qualification decisions require explicit administrator submission.
          Audit history is read-only. The original weekly timetable remains
          unchanged, and MongoDB writes remain disabled.
        </p>
      </div>
    </main>
  );
}
