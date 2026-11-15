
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
