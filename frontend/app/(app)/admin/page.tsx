
"use client";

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
  type AdminRecord,
  type EligibilityReviewResponse,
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
  const { getToken, isLoaded } = useAuth();

  // Data
  const [qualifications, setQualifications] = useState<AdminRecord[]>([]);
  const [assignments, setAssignments] = useState<AdminRecord[]>([]);
  const [historical, setHistorical] = useState<AdminRecord[]>([]);
  const [historicalWarning, setHistoricalWarning] = useState("");
  const [auditHistory, setAuditHistory] = useState<AdminRecord[]>([]);

  // Eligibility review
  const [eligibility, setEligibility] =
    useState<EligibilityReviewResponse | null>(null);

  const [date, setDate] = useState(
    () => new Date().toISOString().slice(0, 10),
  );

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
    if (!isLoaded) return;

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
  }, [isLoaded, tokenProvider]);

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
  // SESSION CHECK
  // -------------------------------------------------------

  if (!isLoaded) {
    return (
      <main className="p-8 text-slate-500">
        Checking your session...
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
                onChange={(event) => setDate(event.target.value)}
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

              <RecordList
                title="Affected lesson assessments"
                records={eligibility.lessons ?? []}
                emptyMessage="No affected lessons returned for this date."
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
