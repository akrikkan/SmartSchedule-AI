import type { TeacherWorkload } from "../services/workload-analytics.js";

export function matchesTeacherSearch(
  teacher: Pick<TeacherWorkload, "teacher_id" | "teacher_name">,
  normalizedSearch: string,
): boolean {
  return (
    !normalizedSearch ||
    (teacher.teacher_name ?? "")
      .toLowerCase()
      .includes(normalizedSearch) ||
    teacher.teacher_id.toLowerCase().includes(normalizedSearch)
  );
}
