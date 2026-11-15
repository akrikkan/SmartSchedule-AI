import type { TimetableGrid } from "@/types/timetable";
import { parseTimetableCell } from "./timetable-assignments";

export type TimetableViewMode = "class" | "teacher";

export function periodRange(startTime: string, periodMinutes: number, index: number) {
  const [hours = 8, minutes = 0] = startTime.split(":").map(Number);
  const start = hours * 60 + minutes + index * periodMinutes;
  const end = start + periodMinutes;
  const fmt = (value: number) => `${String(Math.floor(value / 60) % 24).padStart(2, "0")}:${String(value % 60).padStart(2, "0")}`;
  return `${fmt(start)}–${fmt(end)}`;
}

export function buildWorkbookRows(grid: TimetableGrid, viewMode: TimetableViewMode, startTime: string, periodMinutes: number): (string | number)[][] {
  const periodCount = Math.max(0, ...Object.values(grid).flat().map((slots) => slots.length));
  const rows: (string | number)[][] = [[viewMode === "class" ? "Class" : "Teacher", "Day", ...Array.from({ length: periodCount }, (_, index) => `Period ${index + 1} (${periodRange(startTime, periodMinutes, index)})`)]];
  const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  for (const [entity, days] of Object.entries(grid)) days.forEach((slots, day) => rows.push([entity, weekdays[day] || `Day ${day + 1}`, ...slots]));
  return rows;
}

function escapeCalendarText(value: string) {
  return value.replaceAll("\\", "\\\\").replaceAll(",", "\\,").replaceAll(";", "\\;").replaceAll("\n", "\\n");
}

function calendarStamp(date: Date) {
  return date.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}Z$/, "Z");
}

export function buildCalendarContent(
  grid: TimetableGrid,
  viewMode: TimetableViewMode,
  startTime: string,
  periodMinutes: number,
  anchorDate = new Date(),
) {
  const monday = new Date(anchorDate);
  monday.setDate(monday.getDate() + ((8 - monday.getDay()) % 7 || 7));
  monday.setHours(0, 0, 0, 0);
  const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SmartSchedule AI//Timetable//EN", "CALSCALE:GREGORIAN"];
  for (const [entity, days] of Object.entries(grid)) days.forEach((slots, day) => slots.forEach((slot, period) => {
    if (!slot || slot === "Free" || !parseTimetableCell(slot).length) return;
    const start = new Date(monday);
    const [hours = 8, minutes = 0] = startTime.split(":").map(Number);
    start.setDate(monday.getDate() + day);
    start.setHours(hours, minutes + period * periodMinutes, 0, 0);
    const end = new Date(start.getTime() + periodMinutes * 60 * 1000);
    lines.push(
      "BEGIN:VEVENT",
      `UID:${crypto.randomUUID()}@smartschedule`,
      `DTSTAMP:${calendarStamp(new Date())}`,
      `DTSTART:${calendarStamp(start)}`,
      `DTEND:${calendarStamp(end)}`,
      "RRULE:FREQ=WEEKLY;COUNT=40",
      `SUMMARY:${escapeCalendarText(slot)}`,
      `DESCRIPTION:${escapeCalendarText(`${viewMode}: ${entity} · Period ${period + 1}`)}`,
      "END:VEVENT",
    );
  }));
  lines.push("END:VCALENDAR");
  return lines.join("\r\n");
}
