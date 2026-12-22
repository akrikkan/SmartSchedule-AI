
import { requestJson, type TokenProvider } from "@/lib/api-client";

export type WorkloadLimitStatus =
  | "within_limit"
  | "at_limit"
  | "exceeds_limit"
  | "limit_not_valid";

export interface WorkloadSummaryMetrics {
  teacher_records: number;
  teachers_included: number;
  timetable_lesson_records: number;
  total_scheduled_teacher_periods: number;
  teachers_at_daily_limit: number;
  teachers_exceeding_daily_limit: number;
  teachers_reaching_or_exceeding_daily_limit: number;
  teachers_at_weekly_limit: number;
  teachers_exceeding_weekly_limit: number;
  lowest_recorded_workload: number | null;
  highest_recorded_workload: number | null;
}

export interface TeacherWorkload {
  teacher_id: string;
  teacher_name?: string | null;
  daily_scheduled_periods: Record<string, number>;
  weekly_scheduled_periods: number;
  daily_limit: number | null;
  weekly_limit: number | null;
  daily_limit_status: WorkloadLimitStatus | string;
  weekly_limit_status: WorkloadLimitStatus | string;
  days_exceeding_daily_limit: string[];
  days_at_daily_limit: string[];
}

export interface WorkloadDataQuality {
  teacher_records_missing_teacher_id: number;
  lesson_records_without_matching_teacher: number;
  lesson_records_with_unknown_day: number;
  lesson_records_with_invalid_period_index: number;
}

export interface SchoolWorkloadAnalytics {
  tenant_id: string;
  summary: WorkloadSummaryMetrics;
  daily_limit_exceptions: TeacherWorkload[];
  teacher_workloads: TeacherWorkload[];
  data_quality: WorkloadDataQuality;
  interpretation_note: string;
  data_source: string;
  read_only: boolean;
}

export async function getSchoolWorkloadAnalytics(
  tokenProvider: TokenProvider,
): Promise<SchoolWorkloadAnalytics> {
  return requestJson<SchoolWorkloadAnalytics>(
    tokenProvider,
    "/api/ai/workload-analytics",
    {
      method: "GET",
    },
  );
}
