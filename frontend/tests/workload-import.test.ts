
import assert from "node:assert/strict";
import test from "node:test";

import {
  sheetField,
  sheetValue,
  workloadFromSheetRow,
  isValidWorkloadPeriodCount,
} from "../lib/workload-import.js";

test("Excel workload headers support different casing and spaces", () => {
  const row = {
    " TeacherName ": "Teacher A",
    " classname ": "10A",
    SUBJECTNAME: "Arabic Lit",
    " GroupName ": "Group A",
    NOOFPERIODS: 3,
  };

  assert.equal(sheetField(row, "ClassName", "className"), "10A");
  assert.equal(sheetField(row, "SubjectName", "subjectName"), "Arabic Lit");
  assert.equal(sheetField(row, "GroupName", "groupName"), "Group A");
  assert.equal(sheetValue(row, "NoOfPeriods", "noOfPeriods"), 3);
});

test("Excel workload conversion preserves existing assignment structure", () => {
  assert.deepEqual(
    workloadFromSheetRow({
      ClassName: "10A",
      SubjectName: "Mathematics",
      GroupName: "Group A",
      NoOfPeriods: 5,
    }),
    {
      class_name: "10A",
      subject: "Mathematics",
      group_name: "Group A",
      noOfPeriods: 5,
    },
  );
});

test("blank or missing GroupName remains an ungrouped assignment", () => {
  assert.equal(
    sheetField(
      {
        ClassName: "10A",
        SubjectName: "Math",
        GroupName: " ",
      },
      "GroupName",
      "groupName",
    ),
    "",
  );

  assert.equal(
    workloadFromSheetRow({
      ClassName: "10A",
      SubjectName: "Math",
      NoOfPeriods: 2,
    }).group_name,
    null,
  );
});

test("accepts valid positive integer workload period counts", () => {
  assert.equal(isValidWorkloadPeriodCount(1), true);
  assert.equal(isValidWorkloadPeriodCount(5), true);
  assert.equal(isValidWorkloadPeriodCount(8), true);
  assert.equal(isValidWorkloadPeriodCount("3"), true);
  assert.equal(isValidWorkloadPeriodCount("10"), true);
});

test("rejects invalid workload period counts", () => {
  assert.equal(isValidWorkloadPeriodCount(2.5), false);
  assert.equal(isValidWorkloadPeriodCount(0), false);
  assert.equal(isValidWorkloadPeriodCount(-2), false);
  assert.equal(isValidWorkloadPeriodCount(""), false);
  assert.equal(isValidWorkloadPeriodCount("abc"), false);
  assert.equal(isValidWorkloadPeriodCount(null), false);
  assert.equal(isValidWorkloadPeriodCount(undefined), false);
  assert.equal(isValidWorkloadPeriodCount(true), false);
  assert.equal(isValidWorkloadPeriodCount(Number.NaN), false);
  assert.equal(isValidWorkloadPeriodCount(Infinity), false);
});
