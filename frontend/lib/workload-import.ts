
import type { TeacherPeriod } from "@/types/timetable";

export type WorkloadSheetRow = Record<string, unknown>;

function normalizedKey(value: string): string {
  return value.trim().toLowerCase();
}

/**
 * Returns the original Excel cell value.
 * Supports different header casing and surrounding spaces.
 */
export function sheetValue(
  row: WorkloadSheetRow,
  ...names: string[]
): unknown {
  const wanted = new Set(names.map(normalizedKey));

  const entry = Object.entries(row).find(([key, value]) => (
    wanted.has(normalizedKey(key)) &&
    value !== undefined &&
    value !== null &&
    String(value).trim() !== ""
  ));

  return entry?.[1];
}

/**
 * Returns an Excel cell as trimmed text.
 */
export function sheetField(
  row: WorkloadSheetRow,
  ...names: string[]
): string {
  const value = sheetValue(row, ...names);

  return value === undefined || value === null
    ? ""
    : String(value).trim();
}

/**
 * Validates a positive whole-number workload period count.
 */
export function isValidWorkloadPeriodCount(
  value: unknown,
): boolean {
  if (typeof value !== "number" && typeof value !== "string") {
    return false;
  }

  if (typeof value === "string" && value.trim() === "") {
    return false;
  }

  const parsed = Number(value);

  return Number.isSafeInteger(parsed) && parsed > 0;
}

/**
 * Converts an Excel workload row into the existing backend format.
 */
export function workloadFromSheetRow(
  row: WorkloadSheetRow,
): TeacherPeriod {
  return {
    class_name: sheetField(row, "ClassName", "className"),
    subject: sheetField(row, "SubjectName", "subjectName"),
    group_name: sheetField(row, "GroupName", "groupName") || null,
    noOfPeriods: Number(
      sheetField(row, "NoOfPeriods", "noOfPeriods"),
    ),
  };
}
