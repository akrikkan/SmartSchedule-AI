import assert from "node:assert/strict";
import test from "node:test";
import { buildCalendarContent, buildWorkbookRows } from "../lib/timetable-export.js";
import { formatTimetableCell, parseTimetableCell } from "../lib/timetable-assignments.js";

const sample = {
  "10A": [
    ["Mathematics(Ms Green)", "Free"],
    ["Science, Lab(Mr Lee)", "English(Dr Brown)"],
  ],
};

test("Excel rows include class, day, lessons, and configured period times", () => {
  const rows = buildWorkbookRows(sample, "class", "08:15", 50);
  assert.deepEqual(rows[0], ["Class", "Day", "Period 1 (08:15–09:05)", "Period 2 (09:05–09:55)"]);
  assert.deepEqual(rows[1], ["10A", "Monday", "Mathematics(Ms Green)", "Free"]);
  assert.deepEqual(rows[2], ["10A", "Tuesday", "Science, Lab(Mr Lee)", "English(Dr Brown)"]);
});

test("iCalendar output creates recurring events for lessons and skips Free cells", () => {
  const content = buildCalendarContent(sample, "class", "08:15", 50, new Date(2026, 10, 10, 12));
  assert.equal((content.match(/BEGIN:VEVENT/g) || []).length, 3);
  assert.equal((content.match(/END:VEVENT/g) || []).length, 3);
  assert.match(content, /RRULE:FREQ=WEEKLY;COUNT=40/);
  assert.match(content, /SUMMARY:Science\\, Lab\(Mr Lee\)/);
  assert.match(content, /DESCRIPTION:class: 10A · Period 1/);
  assert.match(content, /END:VCALENDAR/);
});

test("grouped cells round-trip without losing separate assignments", () => {
  const value = formatTimetableCell([
    { subject: "Mathematics", groupName: "Group A", teacher: "Teacher One" },
    { subject: "Mathematics", groupName: "Group B", teacher: "Teacher Two" },
  ]);
  assert.deepEqual(parseTimetableCell(value), [
    { subject: "Mathematics", groupName: "Group A", teacher: "Teacher One" },
    { subject: "Mathematics", groupName: "Group B", teacher: "Teacher Two" },
  ]);
});
