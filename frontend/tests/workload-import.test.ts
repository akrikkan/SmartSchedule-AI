import assert from "node:assert/strict";
import test from "node:test";
import { sheetField, workloadFromSheetRow } from "../lib/workload-import.js";

test("Excel GroupName reaches frontend workload state with normalized headers", () => {
  assert.deepEqual(
    workloadFromSheetRow({
      " TeacherName ": "Teacher A",
      " classname ": "10A",
      "SUBJECTNAME": "Arabic Lit",
      " GroupName ": "Group A",
      "NOOFPERIODS": 3,
    }),
    {
      class_name: "10A",
      subject: "Arabic Lit",
      group_name: "Group A",
      noOfPeriods: 3,
    },
  );
});

test("blank or missing GroupName remains an ungrouped assignment", () => {
  assert.equal(sheetField({ ClassName: "10A", SubjectName: "Math", GroupName: " " }, "GroupName", "groupName"), "");
  assert.equal(workloadFromSheetRow({ ClassName: "10A", SubjectName: "Math", NoOfPeriods: 2 }).group_name, null);
});
