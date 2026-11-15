export interface TimetableAssignment {
  subject: string;
  groupName?: string;
  teacher: string;
}

export function parseTimetableCell(value?: string | null): TimetableAssignment[] {
  if (!value || value === "Free") return [];
  return value.split("||").flatMap((raw) => {
    const text = raw.trim();
    const match = /^(.*?)\s*(?:\[([^\]]+)\])?\(([^()]*)\)$/.exec(text);
    if (!match) return [];
    const subject = match[1].trim();
    const groupName = match[2]?.trim();
    const teacher = match[3].trim();
    return subject && teacher ? [{ subject, groupName: groupName || undefined, teacher }] : [];
  });
}

export function formatTimetableAssignment(assignment: TimetableAssignment): string {
  const group = assignment.groupName ? ` [${assignment.groupName}]` : "";
  return `${assignment.subject}${group}(${assignment.teacher})`;
}

export function formatTimetableCell(assignments: TimetableAssignment[]): string {
  return assignments.map(formatTimetableAssignment).join(" || ") || "Free";
}

export function parseTeacherCell(value?: string | null): { subject: string; groupName?: string; className: string } | null {
  if (!value || value === "Free") return null;
  const match = /^(.*?)\s*(?:\[([^\]]+)\])?\s+-\s+(.+)$/.exec(value.trim());
  if (!match) return null;
  return { subject: match[1].trim(), groupName: match[2]?.trim() || undefined, className: match[3].trim() };
}
