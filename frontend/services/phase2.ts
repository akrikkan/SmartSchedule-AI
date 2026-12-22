
export interface AbsenceListResponse {
  count: number;
  absences: AdminRecord[];
  read_only: boolean;
}

export interface RecordAbsenceRequest {
  date: string;
  teacher_id: string;
  reason?: string;
}

export interface RecordAbsenceResponse {
  absence: AdminRecord;
  affected_lessons: AdminRecord[];
  affected_lesson_count: number;
  message: string;
}

export interface RecommendationGenerationResponse {
  date: string;
  status: string;
  solver_status: string;
  absence_ids: string[];
  processed_absence_count: number;
  affected_lesson_ids: string[];
  recommendations: AdminRecord[];
  unassigned_lessons: AdminRecord[];
}

export interface RecommendationDecisionResponse {
  message: string;
  replacement: AdminRecord;
}

export interface PublishDailyTimetableResponse {
  status: string;
  published_timetable_id: string;
  date: string;
  day_of_week: string;
  original_version_id: string;
  published_by: string;
  lesson_count: number;
  replacement_count: number;
  replacement_ids: string[];
  lessons: AdminRecord[];
}

// Read recorded absences for the selected date.
// Omitting the date returns the available absence records.
export function getAbsences(token: TokenProvider, date?: string) {
  const query = date ? `?date=${encodeURIComponent(date)}` : "";

  return requestJson<AbsenceListResponse>(
    token,
    `${BASE}/absences${query}`,
  );
}

// Record a teacher absence.
export function recordTeacherAbsence(
  token: TokenProvider,
  body: RecordAbsenceRequest,
) {
  return requestJson<RecordAbsenceResponse>(
    token,
    "/api/phase2/absences",
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

// Generate replacement recommendations for a date.
export function generateRecommendations(
  token: TokenProvider,
  date: string,
) {
  return requestJson<RecommendationGenerationResponse>(
    token,
    "/api/phase2/recommendations",
    {
      method: "POST",
      body: JSON.stringify({ date }),
    },
  );
}

// Approve a server-stored pending recommendation.
export function approveRecommendation(
  token: TokenProvider,
  recommendationId: string,
  decisionNote?: string,
) {
  return requestJson<RecommendationDecisionResponse>(
    token,
    `/api/phase2/recommendations/${encodeURIComponent(recommendationId)}/approve`,
    {
      method: "POST",
      body: JSON.stringify({ decision_note: decisionNote || null }),
    },
  );
}

// Reject a server-stored pending recommendation.
// The backend requires a non-empty rejection reason.
export function rejectRecommendation(
  token: TokenProvider,
  recommendationId: string,
  decisionNote: string,
) {
  return requestJson<RecommendationDecisionResponse>(
    token,
    `/api/phase2/recommendations/${encodeURIComponent(recommendationId)}/reject`,
    {
      method: "POST",
      body: JSON.stringify({ decision_note: decisionNote }),
    },
  );
}

// Publish the daily temporary timetable.
export function publishDailyTimetable(
  token: TokenProvider,
  date: string,
  note?: string,
) {
  return requestJson<PublishDailyTimetableResponse>(
    token,
    `/api/phase2/timetables/${encodeURIComponent(date)}/publish`,
    {
      method: "POST",
      body: JSON.stringify({ note: note || null }),
    },
  );
}

import { requestJson, type TokenProvider } from "@/lib/api-client";

export type AdminRecord = Record<string, unknown>;

export interface AdminListResponse {
  count: number;
  qualifications?: AdminRecord[];
  assignments?: AdminRecord[];
}

export interface HistoricalAssignmentsResponse {
  count: number;
  assignments: AdminRecord[];
  warning: string;
}

export interface EligibilityReviewResponse {
  message: string;
  review_date: string;
  day: string;
  timetable_id: string;
  base_version_id: string;
  absence_count: number;
  affected_lesson_count: number;
  candidate_teacher_count: number;
  eligible_lesson_count: number;
  lessons: AdminRecord[];
  read_only: boolean;
  original_timetable_modified: boolean;
}

export interface QualificationReviewRequest {
  teacher_id: string;
  subject_code: string;
  is_formal: boolean;
  review_note: string;
}

export interface QualificationReviewResponse {
  message: string;
  qualification: AdminRecord;
}

export interface QualificationAuditHistoryResponse {
  count: number;
  audit_history: AdminRecord[];
  read_only: boolean;
}

const BASE = "/api/phase2/admin";

export function getQualifications(token: TokenProvider) {
  return requestJson<AdminListResponse>(
    token,
    `${BASE}/qualifications`,
  );
}

export function getTeachingAssignments(token: TokenProvider) {
  return requestJson<AdminListResponse>(
    token,
    `${BASE}/teaching-assignments`,
  );
}

export function getHistoricalAssignments(token: TokenProvider) {
  return requestJson<HistoricalAssignmentsResponse>(
    token,
    `${BASE}/historical-teaching-assignments`,
  );
}

export function getEligibilityReview(
  token: TokenProvider,
  date: string,
) {
  return requestJson<EligibilityReviewResponse>(
    token,
    `${BASE}/eligibility-review?date=${encodeURIComponent(date)}`,
  );
}

// Submit an explicit administrator qualification decision.
export function reviewTeacherQualification(
  token: TokenProvider,
  body: QualificationReviewRequest,
) {
  return requestJson<QualificationReviewResponse>(
    token,
    `${BASE}/qualifications/review`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

// Read-only qualification audit history.
export function getQualificationAuditHistory(token: TokenProvider) {
  return requestJson<QualificationAuditHistoryResponse>(
    token,
    `${BASE}/qualifications/audit`,
  );
}
