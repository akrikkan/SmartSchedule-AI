
"use client";

import { useCallback, useMemo, useState } from "react";
import { useAuth, useUser } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  Download,
  FileUp,
  LoaderCircle,
  Save,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ErrorPanel } from "@/components/error-panel";
import { StringListEditor } from "@/components/string-list-editor";
import { TeacherFormList } from "@/components/teacher-form-list";
import { TimetableViewer } from "@/components/timetable-viewer";

import { ApiError } from "@/lib/api-client";
import {
  sheetField,
  sheetValue,
  workloadFromSheetRow,
  isValidWorkloadPeriodCount,
  type WorkloadSheetRow,
} from "@/lib/workload-import";

import {
  generateTimetable,
  saveTimetable,
} from "@/services/timetables";

import type {
  GenerateResponse,
  TeacherInput,
  TimetableDraft,
  TimetableRequest,
} from "@/types/timetable";

type SheetRow = WorkloadSheetRow;

const field = sheetField;

/**
 * Reads a positive whole number from an Excel cell.
 * Returns the supplied fallback for invalid values.
 */
function numberField(
  row: SheetRow,
  fallback: number,
  ...names: string[]
): number {
  const value = sheetValue(row, ...names);

  if (!isValidWorkloadPeriodCount(value)) {
    return fallback;
  }

  return Number(value);
}

/**
 * Normalizes teacher assignments before timetable generation.
 * Invalid period counts are excluded.
 */
function normalizeTeachers(
  teachers: TeacherInput[],
): TeacherInput[] {
  return teachers.map((teacher) => {
    const periods = teacher.periods.filter(
      (period) =>
        period.class_name.trim() &&
        period.subject.trim() &&
        isValidWorkloadPeriodCount(period.noOfPeriods),
    );

    const subjects = [
      ...new Set(
        [
          teacher.mainSubject,
          teacher.labPeriod || "",
          ...periods.map((period) => period.subject),
        ].filter(Boolean),
      ),
    ];

    return {
      ...teacher,
      subjects,
      labPeriod: teacher.labPeriod || null,
      assigned_class: teacher.assigned_class || null,
      periods: periods.map((period) => ({
        ...period,
        group_name: period.group_name || null,
      })),
    };
  });
}

export default function GeneratePage() {
  const { getToken, isLoaded: authLoaded } = useAuth();
  const { user, isLoaded: userLoaded } = useUser();
  const router = useRouter();

  const tokenProvider = useCallback(
    () => getToken(),
    [getToken],
  );

  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [title, setTitle] = useState("");
  const [workingDays, setWorkingDays] = useState(5);
  const [periods, setPeriods] = useState(8);

  const [classes, setClasses] = useState<string[]>([]);
  const [subjects, setSubjects] = useState<string[]>([]);
  const [teachers, setTeachers] = useState<TeacherInput[]>([]);

  const [classGroups, setClassGroups] = useState<
    Record<string, string[]>
  >({});

  const [importPreview, setImportPreview] = useState<string[]>([]);
  const [result, setResult] = useState<TimetableDraft | null>(null);

  const [generationMeta, setGenerationMeta] =
    useState<GenerateResponse | null>(null);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const steps = useMemo(
    () => [
      "School setup",
      "Teacher workload",
      "Review timetable",
    ],
    [],
  );

  /**
   * Downloads the existing five-sheet Excel template.
   */
  async function downloadTemplate() {
    try {
      setError("");

      const XLSX = await import("xlsx");
      const workbook = XLSX.utils.book_new();

      XLSX.utils.book_append_sheet(
        workbook,
        XLSX.utils.json_to_sheet([
          {
            Title: "Spring Term",
            WorkingDays: 5,
            PeriodsPerDay: 8,
          },
        ]),
        "Setup",
      );

      XLSX.utils.book_append_sheet(
        workbook,
        XLSX.utils.json_to_sheet([
          { ClassName: "10A" },
          { ClassName: "10B" },
        ]),
        "Classes",
      );

      XLSX.utils.book_append_sheet(
        workbook,
        XLSX.utils.json_to_sheet([
          { SubjectName: "Mathematics" },
          { SubjectName: "Science" },
          { SubjectName: "Science Lab" },
        ]),
        "Subjects",
      );

      XLSX.utils.book_append_sheet(
        workbook,
        XLSX.utils.json_to_sheet([
          {
            TeacherName: "Alex Green",
            MainSubject: "Mathematics",
            LabSubject: "",
            AssignedClass: "10A",
            UnavailableSlots: "0,0;0,1",
          },
        ]),
        "Teachers",
      );

      XLSX.utils.book_append_sheet(
        workbook,
        XLSX.utils.json_to_sheet([
          {
            TeacherName: "Alex Green",
            ClassName: "10A",
            SubjectName: "Mathematics",
            GroupName: "",
            NoOfPeriods: 5,
          },
        ]),
        "Workloads",
      );

      XLSX.writeFile(workbook, "Timetable_Template.xlsx");
    } catch {
      setError("Could not download the Excel template.");
    }
  }

  /**
   * Imports the existing five-sheet Excel workbook.
   */
  async function importWorkbook(file?: File) {
    if (!file) return;

    setBusy(true);
    setError("");
    setImportPreview([]);

    try {
      const XLSX = await import("xlsx");

      const workbook = XLSX.read(
        await file.arrayBuffer(),
        { type: "array" },
      );

      const getRows = (name: string): SheetRow[] => {
        const sheet = workbook.Sheets[name];

        return sheet
          ? XLSX.utils.sheet_to_json<SheetRow>(sheet)
          : [];
      };

      const requiredSheets = [
        "Setup",
        "Classes",
        "Subjects",
        "Teachers",
        "Workloads",
      ];

      const missingSheets = requiredSheets.filter(
        (name) => !workbook.Sheets[name],
      );

      if (missingSheets.length > 0) {
        throw new Error(
          `Missing required Excel sheets: ${missingSheets.join(", ")}.`,
        );
      }

      const setup = getRows("Setup")[0] || {};

      const importedClasses = getRows("Classes")
        .map((row) => field(row, "ClassName", "name"))
        .filter(Boolean);

      const importedSubjects = getRows("Subjects")
        .map((row) => field(row, "SubjectName", "name"))
        .filter(Boolean);

      const workloads = getRows("Workloads");

      const importErrors: string[] = [];

      const importedGroups: Record<string, string[]> = {};

      /**
       * Validate each workload row.
       */
      workloads.forEach((load, rowIndex) => {
        const teacherName = field(
          load,
          "TeacherName",
          "teacherName",
        );

        const className = field(
          load,
          "ClassName",
          "className",
        );

        const subjectName = field(
          load,
          "SubjectName",
          "subjectName",
        );

        const groupName = field(
          load,
          "GroupName",
          "groupName",
        );

        const periodValue = sheetValue(
          load,
          "NoOfPeriods",
          "noOfPeriods",
        );

        if (
          !teacherName ||
          !className ||
          !subjectName ||
          !isValidWorkloadPeriodCount(periodValue)
        ) {
          importErrors.push(
            `Workloads row ${rowIndex + 2}: teacher, class, subject and a positive whole-number NoOfPeriods are required.`,
          );

          return;
        }

        if (groupName) {
          importedGroups[className] = [
            ...new Set([
              ...(importedGroups[className] || []),
              groupName,
            ]),
          ];
        }
      });

      /**
       * Detect duplicate valid assignments.
       */
      const seen = new Set<string>();

      workloads.forEach((load, rowIndex) => {
        const teacherName = field(
          load,
          "TeacherName",
          "teacherName",
        );

        const className = field(
          load,
          "ClassName",
          "className",
        );

        const subjectName = field(
          load,
          "SubjectName",
          "subjectName",
        );

        const groupName = field(
          load,
          "GroupName",
          "groupName",
        );

        const periodValue = sheetValue(
          load,
          "NoOfPeriods",
          "noOfPeriods",
        );

        const validRow =
          Boolean(teacherName) &&
          Boolean(className) &&
          Boolean(subjectName) &&
          isValidWorkloadPeriodCount(periodValue);

        if (!validRow) return;

        const key = [
          teacherName.toLowerCase(),
          className.toLowerCase(),
          subjectName.toLowerCase(),
          groupName.toLowerCase(),
        ].join("|");

        if (seen.has(key)) {
          importErrors.push(
            `Workloads row ${rowIndex + 2}: duplicate teacher/class/subject/group assignment.`,
          );
        }

        seen.add(key);
      });

      /**
       * Convert Excel teacher records.
       */
      const importedTeachers = getRows("Teachers")
        .map((row): TeacherInput => {
          const name = field(row, "TeacherName", "name");

          const teacherLoads = workloads.filter(
            (load) =>
              field(load, "TeacherName", "teacherName")
                .toLowerCase() === name.toLowerCase(),
          );

          const unavailable = field(
            row,
            "UnavailableSlots",
            "unavailableSlots",
          )
            .split(";")
            .filter(Boolean)
            .flatMap((slot) => {
              const [day, period] = slot
                .split(",")
                .map(Number);

              return (
                Number.isInteger(day) &&
                Number.isInteger(period) &&
                day >= 0 &&
                period >= 0
              )
                ? [[day, period] as [number, number]]
                : [];
            });

          const mainSubject = field(
            row,
            "MainSubject",
            "mainSubject",
          );

          const labPeriod = field(
            row,
            "LabSubject",
            "labSubject",
            "labPeriod",
          );

          return {
            name,
            mainSubject,
            labPeriod: labPeriod || null,

            assigned_class: field(
              row,
              "AssignedClass",
              "assignedClass",
              "assigned_class",
            ) || null,

            subjects: [],

            periods: teacherLoads
              .map(workloadFromSheetRow)
              .filter(
                (period) =>
                  Boolean(period.class_name) &&
                  Boolean(period.subject) &&
                  isValidWorkloadPeriodCount(
                    period.noOfPeriods,
                  ),
              ),

            unavailable_slots: unavailable,
          };
        })
        .filter((teacher) => teacher.name);

      /**
       * Check setup sheet values.
       */
      const importedWorkingDays = numberField(
        setup,
        5,
        "WorkingDays",
        "workingDays",
      );

      const importedPeriods = numberField(
        setup,
        8,
        "PeriodsPerDay",
        "periods",
      );

      if (
        importedWorkingDays < 1 ||
        importedWorkingDays > 7
      ) {
        importErrors.push(
          "Setup: WorkingDays must be between 1 and 7.",
        );
      }

      if (
        importedPeriods < 1 ||
        importedPeriods > 12
      ) {
        importErrors.push(
          "Setup: PeriodsPerDay must be between 1 and 12.",
        );
      }

      if (importedClasses.length === 0) {
        importErrors.push(
          "Classes sheet must contain at least one class.",
        );
      }

      if (importedSubjects.length === 0) {
        importErrors.push(
          "Subjects sheet must contain at least one subject.",
        );
      }

      if (importedTeachers.length === 0) {
        importErrors.push(
          "Teachers sheet must contain at least one teacher.",
        );
      }

      /**
       * Update existing page state.
       */
      setTitle(
        field(setup, "Title", "title") ||
        "Imported timetable",
      );

      setWorkingDays(importedWorkingDays);
      setPeriods(importedPeriods);

      setClasses(importedClasses);
      setSubjects(importedSubjects);
      setTeachers(importedTeachers);
      setClassGroups(importedGroups);

      setImportPreview(
        importErrors.length > 0
          ? importErrors
          : [
              `Imported ${workloads.length} workload rows for ${importedTeachers.length} teachers.`,
            ],
      );

      if (importErrors.length > 0) {
        setError(importErrors.join(" "));
      }

      setStep(importedTeachers.length > 0 ? 2 : 1);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "This workbook could not be read.",
      );
    } finally {
      setBusy(false);
    }
  }

  /**
   * Validates school setup before continuing.
   */
  function validateSetup(): string {
    if (!title.trim()) {
      return "Enter a timetable title.";
    }

    if (
      !Number.isSafeInteger(workingDays) ||
      workingDays < 1 ||
      workingDays > 7
    ) {
      return "Working days must be a whole number between 1 and 7.";
    }

    if (
      !Number.isSafeInteger(periods) ||
      periods < 1 ||
      periods > 12
    ) {
      return "Periods per day must be a whole number between 1 and 12.";
    }

    if (!classes.length || !subjects.length) {
      return "Add at least one class and one subject.";
    }

    return "";
  }

  /**
   * Generates a timetable using the existing backend service.
   */
  async function runGeneration() {
    const setupProblem = validateSetup();

    if (setupProblem) {
      setError(setupProblem);
      setStep(1);
      return;
    }

    const cleanTeachers = normalizeTeachers(teachers);

    if (!user?.id) {
      setError("Sign in before generating a timetable.");
      return;
    }

    if (!cleanTeachers.length) {
      setError("Add at least one teacher.");
      return;
    }

    const invalid = cleanTeachers.find(
      (teacher) =>
        !teacher.name.trim() ||
        !teacher.mainSubject ||
        !teacher.periods.length,
    );

    if (invalid) {
      setError(
        `Complete the name, main subject, and workload assignments for ${invalid.name || "each teacher"}.`,
      );

      return;
    }

    setBusy(true);
    setError("");
    setGenerationMeta(null);
    setResult(null);

    const request: TimetableRequest = {
      userId: user.id,
      title: title.trim(),
      workingDays,
      periods,
      classes,
      subjects,
      teachers: cleanTeachers,
      class_groups: classGroups,
      versionName: "v1",
    };

    try {
      const response = await generateTimetable(
        tokenProvider,
        request,
      );

      setGenerationMeta(response);

      if (
        response.status !== "FEASIBLE" ||
        !response.class_timetable ||
        !Object.keys(response.class_timetable).length
      ) {
        setError(
          response.message ||
          "The solver did not find a feasible timetable.",
        );

        setStep(3);
        return;
      }

      setResult({
        title: request.title,
        versionName: "v1",
        parentGroupId: null,

        class_timetable: response.class_timetable,
        teacher_timetable: response.teacher_timetable || {},

        teacherData: cleanTeachers,
        classes,
        subjects,
        class_groups: classGroups,
        workingDays,
        periods,
      });

      setStep(3);
    } catch (cause) {
      setError(
        cause instanceof ApiError
          ? cause.message
          : "Could not generate the timetable.",
      );

      setStep(3);
    } finally {
      setBusy(false);
    }
  }

  /**
   * Opens the existing timetable editor.
   */
  function beginEditing() {
    if (!result) return;

    const key = crypto.randomUUID();

    sessionStorage.setItem(
      `smartschedule-draft-${key}`,
      JSON.stringify({
        ...result,
        userId: user?.id,
      }),
    );

    router.push(
      `/edit-timetable?draft=${encodeURIComponent(key)}`,
    );
  }

  /**
   * Saves the generated timetable using the existing service.
   */
  async function saveNewTimetable() {
    if (!result) return;

    if (!user?.id) {
      setError("Sign in before saving the timetable.");
      return;
    }

    setBusy(true);
    setError("");

    try {
      const saved = await saveTimetable(
        tokenProvider,
        {
          ...result,
          userId: user.id,
        },
      );

      router.push(`/timetable/${saved._id}`);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Could not save the timetable.",
      );
    } finally {
      setBusy(false);
    }
  }

  if (!authLoaded || !userLoaded) {
    return (
      <main className="page-wrap">
        <LoaderCircle className="animate-spin" />
      </main>
    );
  }

  return (
    <main className="page-wrap">
      <p className="text-sm font-bold uppercase tracking-[.2em] text-emerald-700">
        Timetable builder
      </p>

      <h1 className="page-title mt-3">
        Create a timetable
      </h1>

      <p className="page-subtitle mt-3">
        Set the school week, assign teacher workloads, and
        review the solver output before saving.
      </p>

      <ol
        className="mt-7 grid gap-2 sm:grid-cols-3"
        aria-label="Timetable creation steps"
      >
        {steps.map((label, index) => (
          <li
            key={label}
            className={`rounded-xl border px-4 py-3 text-sm font-semibold ${
              step === index + 1
                ? "border-emerald-300 bg-emerald-50 text-emerald-900"
                : "border-slate-200 bg-white text-slate-500"
            }`}
          >
            <span className="mr-2 text-xs">
              0{index + 1}
            </span>
            {label}
          </li>
        ))}
      </ol>

      {error && (
        <div className="mt-6">
          <ErrorPanel
            message={error}
            details={generationMeta?.error_details}
          />
        </div>
      )}

      {step === 1 && (
        <div className="mt-6 space-y-5">
          <Card>
            <CardHeader>
              <CardTitle>
                School timetable settings
              </CardTitle>
            </CardHeader>

            <CardContent className="space-y-5">
              <div className="grid gap-4 md:grid-cols-3">
                <label>
                  <span className="field-label">
                    Timetable title
                  </span>

                  <Input
                    value={title}
                    onChange={(event) =>
                      setTitle(event.target.value)
                    }
                    placeholder="e.g. Term 1 2026"
                  />
                </label>

                <label>
                  <span className="field-label">
                    Working days per week
                  </span>

                  <Input
                    type="number"
                    min={1}
                    max={7}
                    step={1}
                    value={workingDays}
                    onChange={(event) =>
                      setWorkingDays(Number(event.target.value))
                    }
                  />
                </label>

                <label>
                  <span className="field-label">
                    Periods per day
                  </span>

                  <Input
                    type="number"
                    min={1}
                    max={12}
                    step={1}
                    value={periods}
                    onChange={(event) =>
                      setPeriods(Number(event.target.value))
                    }
                  />
                </label>
              </div>

              <div className="grid gap-6 lg:grid-cols-2">
                <StringListEditor
                  label="Classes"
                  placeholder="Add a class, e.g. 10A"
                  values={classes}
                  onChange={setClasses}
                />

                <StringListEditor
                  label="Subjects"
                  placeholder="Add a subject"
                  values={subjects}
                  onChange={setSubjects}
                />
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>
                Import your setup from Excel
              </CardTitle>

              <p className="text-sm text-slate-500">
                Use the existing five-sheet workbook.
                GroupName is optional.
              </p>
            </CardHeader>

            <CardContent className="flex flex-wrap gap-3">
              <Button
                type="button"
                variant="secondary"
                disabled={busy}
                onClick={() => void downloadTemplate()}
              >
                <Download size={16} />
                Download template
              </Button>

              <label className="inline-flex min-h-10 cursor-pointer items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 text-sm font-semibold hover:bg-slate-50">
                <FileUp size={16} />

                {busy
                  ? "Reading workbook…"
                  : "Choose Excel file"}

                <input
                  className="sr-only"
                  type="file"
                  accept=".xlsx,.xls"
                  disabled={busy}
                  onChange={(event) => {
                    void importWorkbook(
                      event.target.files?.[0],
                    );

                    event.currentTarget.value = "";
                  }}
                />
              </label>

              {importPreview.length > 0 && (
                <div className="basis-full rounded-xl bg-slate-50 p-3 text-sm">
                  <strong>Import preview</strong>

                  {importPreview.map((item, index) => (
                    <p key={`${index}-${item}`}>
                      {item}
                    </p>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          <div className="flex justify-end">
            <Button
              type="button"
              onClick={() => {
                const problem = validateSetup();

                if (problem) {
                  setError(problem);
                  return;
                }

                setError("");
                setStep(2);

                if (!teachers.length) {
                  setTeachers([
                    {
                      name: "",
                      subjects: [],
                      mainSubject: "",
                      labPeriod: null,
                      assigned_class: null,
                      periods: [
                        {
                          class_name: "",
                          subject: "",
                          noOfPeriods: 1,
                        },
                      ],
                      unavailable_slots: [],
                    },
                  ]);
                }
              }}
            >
              Continue to teachers
              <ArrowRight size={16} />
            </Button>
          </div>
        </div>
      )}

      {step === 2 && (
        <div className="mt-6 space-y-5">
          <TeacherFormList
            teachers={teachers}
            classes={classes}
            subjects={subjects}
            workingDays={workingDays}
            periodsPerDay={periods}
            classGroups={classGroups}
            onClassGroupsChange={setClassGroups}
            onChange={setTeachers}
          />

          <div className="flex justify-between">
            <Button
              type="button"
              variant="secondary"
              onClick={() => setStep(1)}
            >
              <ArrowLeft size={16} />
              Back to setup
            </Button>

            <Button
              type="button"
              disabled={busy}
              onClick={() => void runGeneration()}
            >
              {busy ? (
                <>
                  <LoaderCircle
                    className="animate-spin"
                    size={16}
                  />
                  Generating…
                </>
              ) : (
                <>
                  Generate timetable
                  <ArrowRight size={16} />
                </>
              )}
            </Button>
          </div>
        </div>
      )}

      {step === 3 && result && (
        <div className="mt-6 space-y-5">
          <Card>
            <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
              <div>
                <CardTitle>
                  Generated timetable
                </CardTitle>

                <p className="mt-1 text-sm text-slate-500">
                  Review the result, edit it, or save it
                  to your dashboard.
                </p>
              </div>

              <Button
                type="button"
                variant="secondary"
                disabled={busy}
                onClick={() => {
                  setResult(null);
                  setStep(2);
                }}
              >
                <ArrowLeft size={16} />
                Back to teachers
              </Button>
            </CardHeader>

            <CardContent>
              <TimetableViewer
                classTimetable={result.class_timetable}
                teacherTimetable={result.teacher_timetable}
                teacherData={result.teacherData}
                workingDays={result.workingDays}
                periods={result.periods}
                title={result.title || "Timetable"}
                onEdit={beginEditing}
              />
            </CardContent>
          </Card>

          <div className="flex flex-wrap justify-end gap-3">
            <Button
              type="button"
              variant="secondary"
              disabled={busy}
              onClick={() => void runGeneration()}
            >
              Regenerate
            </Button>

            <Button
              type="button"
              disabled={busy}
              onClick={() => void saveNewTimetable()}
            >
              {busy ? (
                <LoaderCircle
                  className="animate-spin"
                  size={16}
                />
              ) : (
                <Save size={16} />
              )}

              Save timetable
            </Button>
          </div>
        </div>
      )}
    </main>
  );
}
