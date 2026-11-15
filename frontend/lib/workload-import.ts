import type { TeacherPeriod } from "@/types/timetable";

export type WorkloadSheetRow = Record<string, unknown>;

function normalizedKey(value: string) {
  return value.trim().toLowerCase();
}

export function sheetField(row: WorkloadSheetRow, ...names: string[]): string {
  const wanted = new Set(names.map(normalizedKey));
  const entry = Object.entries(row).find(([key, value]) => (
    wanted.has(normalizedKey(key))
    && value !== undefined
    && value !== null
    && String(value).trim() !== ""
  ));
  return entry ? String(entry[1]).trim() : "";
}

export function workloadFromSheetRow(row: WorkloadSheetRow): TeacherPeriod {
  return {
    class_name: sheetField(row, "ClassName", "className"),
    subject: sheetField(row, "SubjectName", "subjectName"),
    group_name: sheetField(row, "GroupName", "groupName") || null,
    noOfPeriods: Number(sheetField(row, "NoOfPeriods", "noOfPeriods")),
  };
}
