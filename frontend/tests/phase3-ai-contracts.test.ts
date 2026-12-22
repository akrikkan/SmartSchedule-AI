import assert from "node:assert/strict";
import test from "node:test";

import {
  getGeminiStatusColor,
  getGeminiStatusLabel,
} from "../lib/gemini-status.js";
import { matchesTeacherSearch } from "../lib/workload-search.js";

test("rate-limited Gemini status has a clear label and warning color", () => {
  assert.equal(getGeminiStatusLabel("rate_limited"), "Rate limited");
  assert.equal(getGeminiStatusColor("rate_limited"), "bg-amber-500");
});

test("teacher search handles null or missing names and still searches IDs", () => {
  assert.equal(
    matchesTeacherSearch(
      { teacher_id: "T-001", teacher_name: null },
      "teacher",
    ),
    false,
  );
  assert.equal(
    matchesTeacherSearch(
      { teacher_id: "T-001", teacher_name: null },
      "t-001",
    ),
    true,
  );
  assert.equal(
    matchesTeacherSearch({ teacher_id: "T-002" }, "t-002"),
    true,
  );
  assert.equal(
    matchesTeacherSearch(
      { teacher_id: "T-003", teacher_name: "" },
      "t-003",
    ),
    true,
  );
});
