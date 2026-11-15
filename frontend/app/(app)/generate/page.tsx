"use client";

import { useCallback, useMemo, useState } from "react";
import { useAuth, useUser } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import { ArrowLeft, ArrowRight, Download, FileUp, LoaderCircle, Save } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ErrorPanel } from "@/components/error-panel";
import { StringListEditor } from "@/components/string-list-editor";
import { TeacherFormList } from "@/components/teacher-form-list";
import { TimetableViewer } from "@/components/timetable-viewer";
import { ApiError } from "@/lib/api-client";
import { generateTimetable, saveTimetable } from "@/services/timetables";
import { sheetField, workloadFromSheetRow, type WorkloadSheetRow } from "@/lib/workload-import";
import type { GenerateResponse, TeacherInput, TimetableDraft, TimetableRequest } from "@/types/timetable";

type SheetRow = WorkloadSheetRow;

const field = sheetField;

function numberField(row: SheetRow, fallback: number, ...names: string[]): number {
  const parsed = Number(field(row, ...names));
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

function normalizeTeachers(teachers: TeacherInput[]): TeacherInput[] {
  return teachers.map((teacher) => {
    const periods = teacher.periods.filter((period) => period.class_name.trim() && period.subject.trim() && period.noOfPeriods > 0);
    const subjects = [...new Set([teacher.mainSubject, teacher.labPeriod || "", ...periods.map((period) => period.subject)].filter(Boolean))];
    return { ...teacher, subjects, labPeriod: teacher.labPeriod || null, assigned_class: teacher.assigned_class || null, periods: periods.map((period) => ({ ...period, group_name: period.group_name || null })) };
  });
}

export default function GeneratePage() {
  const { getToken, isLoaded: authLoaded } = useAuth();
  const { user, isLoaded: userLoaded } = useUser();
  const router = useRouter();
  const tokenProvider = useCallback(() => getToken(), [getToken]);
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [title, setTitle] = useState("");
  const [workingDays, setWorkingDays] = useState(5);
  const [periods, setPeriods] = useState(8);
  const [classes, setClasses] = useState<string[]>([]);
  const [subjects, setSubjects] = useState<string[]>([]);
  const [teachers, setTeachers] = useState<TeacherInput[]>([]);
  const [classGroups, setClassGroups] = useState<Record<string, string[]>>({});
  const [importPreview, setImportPreview] = useState<string[]>([]);
  const [result, setResult] = useState<TimetableDraft | null>(null);
  const [generationMeta, setGenerationMeta] = useState<GenerateResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const steps = useMemo(() => ["School setup", "Teacher workload", "Review timetable"], []);

  async function downloadTemplate() {
    const XLSX = await import("xlsx");
    const workbook = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(workbook, XLSX.utils.json_to_sheet([{ Title: "Spring Term", WorkingDays: 5, PeriodsPerDay: 8 }]), "Setup");
    XLSX.utils.book_append_sheet(workbook, XLSX.utils.json_to_sheet([{ ClassName: "10A" }, { ClassName: "10B" }]), "Classes");
    XLSX.utils.book_append_sheet(workbook, XLSX.utils.json_to_sheet([{ SubjectName: "Mathematics" }, { SubjectName: "Science" }, { SubjectName: "Science Lab" }]), "Subjects");
    XLSX.utils.book_append_sheet(workbook, XLSX.utils.json_to_sheet([{ TeacherName: "Alex Green", MainSubject: "Mathematics", LabSubject: "", AssignedClass: "10A", UnavailableSlots: "0,0;0,1" }]), "Teachers");
    XLSX.utils.book_append_sheet(workbook, XLSX.utils.json_to_sheet([{ TeacherName: "Alex Green", ClassName: "10A", SubjectName: "Mathematics", GroupName: "", NoOfPeriods: 5 }]), "Workloads");
    XLSX.writeFile(workbook, "Timetable_Template.xlsx");
  }

  async function importWorkbook(file?: File) {
    if (!file) return;
    setBusy(true); setError("");
    try {
      const XLSX = await import("xlsx");
      const workbook = XLSX.read(await file.arrayBuffer(), { type: "array" });
      const getRows = (name: string): SheetRow[] => workbook.Sheets[name] ? XLSX.utils.sheet_to_json<SheetRow>(workbook.Sheets[name]) : [];
      const setup = getRows("Setup")[0] || {};
      const importedClasses = getRows("Classes").map((row) => field(row, "ClassName", "name")).filter(Boolean);
      const importedSubjects = getRows("Subjects").map((row) => field(row, "SubjectName", "name")).filter(Boolean);
      const workloads = getRows("Workloads");
      const importErrors: string[] = [];
      const importedGroups: Record<string, string[]> = {};
      workloads.forEach((load, rowIndex) => {
        const className = field(load, "ClassName", "className");
        const groupName = field(load, "GroupName", "groupName");
        if (groupName) importedGroups[className] = [...new Set([...(importedGroups[className] || []), groupName])];
        if (!field(load, "TeacherName", "teacherName") || !className || !field(load, "SubjectName", "subjectName") || numberField(load, 0, "NoOfPeriods", "noOfPeriods") <= 0) importErrors.push(`Workloads row ${rowIndex + 2}: teacher, class, subject and positive NoOfPeriods are required.`);
      });
      const seen = new Set<string>();
      workloads.forEach((load, rowIndex) => {
        const key = [field(load, "TeacherName", "teacherName").toLowerCase(), field(load, "ClassName", "className"), field(load, "SubjectName", "subjectName"), field(load, "GroupName", "groupName")].join("|");
        if (seen.has(key)) importErrors.push(`Workloads row ${rowIndex + 2}: duplicate teacher/class/subject/group assignment.`);
        seen.add(key);
      });
      const importedTeachers = getRows("Teachers").map((row): TeacherInput => {
        const name = field(row, "TeacherName", "name");
        const teacherLoads = workloads.filter((load) => field(load, "TeacherName", "teacherName").toLowerCase() === name.toLowerCase());
        const unavailable = field(row, "UnavailableSlots", "unavailableSlots").split(";").filter(Boolean).flatMap((slot) => {
          const [day, period] = slot.split(",").map(Number);
          return Number.isInteger(day) && Number.isInteger(period) ? [[day, period] as [number, number]] : [];
        });
        const mainSubject = field(row, "MainSubject", "mainSubject");
        const labPeriod = field(row, "LabSubject", "labSubject", "labPeriod");
        return {
          name,
          mainSubject,
          labPeriod: labPeriod || null,
          assigned_class: field(row, "AssignedClass", "assignedClass", "assigned_class") || null,
          subjects: [],
          periods: teacherLoads.map(workloadFromSheetRow).filter((period) => period.class_name && period.subject && period.noOfPeriods > 0),
          unavailable_slots: unavailable,
        };
      }).filter((teacher) => teacher.name);
      setTitle(field(setup, "Title", "title") || "Imported timetable");
      setWorkingDays(numberField(setup, 5, "WorkingDays", "workingDays"));
      setPeriods(numberField(setup, 8, "PeriodsPerDay", "periods"));
      setClasses(importedClasses); setSubjects(importedSubjects); setTeachers(importedTeachers);
      setClassGroups(importedGroups); setImportPreview(importErrors.length ? importErrors : [`Imported ${workloads.length} workload rows for ${importedTeachers.length} teachers.`]);
      if (importErrors.length) setError(importErrors.join(" "));
      setStep(importedTeachers.length ? 2 : 1);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "This workbook could not be read.");
    } finally { setBusy(false); }
  }

  function validateSetup() {
    if (!title.trim()) return "Enter a timetable title.";
    if (workingDays < 1 || workingDays > 7) return "Working days must be between 1 and 7.";
    if (periods < 1 || periods > 12) return "Periods per day must be between 1 and 12.";
    if (!classes.length || !subjects.length) return "Add at least one class and one subject.";
    return "";
  }

  async function runGeneration() {
    const cleanTeachers = normalizeTeachers(teachers);
    if (!user?.id) { setError("Sign in before generating a timetable."); return; }
    if (!cleanTeachers.length) { setError("Add at least one teacher."); return; }
    const invalid = cleanTeachers.find((teacher) => !teacher.name.trim() || !teacher.mainSubject || !teacher.periods.length);
    if (invalid) { setError(`Complete the name, main subject, and workload assignments for ${invalid.name || "each teacher"}.`); return; }
    setBusy(true); setError(""); setGenerationMeta(null); setResult(null);
    const request: TimetableRequest = { userId: user.id, title: title.trim(), workingDays, periods, classes, subjects, teachers: cleanTeachers, class_groups: classGroups, versionName: "v1" };
    try {
      const response = await generateTimetable(tokenProvider, request);
      setGenerationMeta(response);
      if (response.status !== "FEASIBLE" || !response.class_timetable || !Object.keys(response.class_timetable).length) {
        setError(response.message || "The solver did not find a feasible timetable.");
        setStep(3); return;
      }
      setResult({
        title: request.title, versionName: "v1", parentGroupId: null,
        class_timetable: response.class_timetable,
        teacher_timetable: response.teacher_timetable || {},
        teacherData: cleanTeachers, classes, subjects, class_groups: classGroups, workingDays, periods,
      });
      setStep(3);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not generate the timetable.");
      setStep(3);
    } finally { setBusy(false); }
  }

  function beginEditing() {
    if (!result) return;
    const key = crypto.randomUUID();
    sessionStorage.setItem(`smartschedule-draft-${key}`, JSON.stringify({ ...result, userId: user?.id }));
    router.push(`/edit-timetable?draft=${encodeURIComponent(key)}`);
  }

  async function saveNewTimetable() {
    if (!result) return;
    setBusy(true); setError("");
    try {
      const saved = await saveTimetable(tokenProvider, { ...result, userId: user?.id || "" });
      router.push(`/timetable/${saved._id}`);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not save this timetable."); }
    finally { setBusy(false); }
  }

  if (!authLoaded || !userLoaded) return <main className="page-wrap"><LoaderCircle className="animate-spin" /></main>;

  return <main className="page-wrap">
    <p className="text-sm font-bold uppercase tracking-[.2em] text-emerald-700">Timetable builder</p>
    <h1 className="page-title mt-3">Create a timetable</h1>
    <p className="page-subtitle mt-3">Set the school week, assign teacher workloads, and review the solver output before saving.</p>
    <ol className="mt-7 grid gap-2 sm:grid-cols-3" aria-label="Timetable creation steps">{steps.map((label, index) => <li key={label} className={`rounded-xl border px-4 py-3 text-sm font-semibold ${step === index + 1 ? "border-emerald-300 bg-emerald-50 text-emerald-900" : "border-slate-200 bg-white text-slate-500"}`}><span className="mr-2 text-xs">0{index + 1}</span>{label}</li>)}</ol>
    {error && <div className="mt-6"><ErrorPanel message={error} details={generationMeta?.error_details} /></div>}

    {step === 1 && <div className="mt-6 space-y-5">
      <Card><CardHeader><CardTitle>School timetable settings</CardTitle></CardHeader><CardContent className="space-y-5">
        <div className="grid gap-4 md:grid-cols-3"><label><span className="field-label">Timetable title</span><Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Term 1 2026" /></label><label><span className="field-label">Working days per week</span><Input type="number" min={1} max={7} value={workingDays} onChange={(e) => setWorkingDays(Number(e.target.value))} /></label><label><span className="field-label">Periods per day</span><Input type="number" min={1} max={12} value={periods} onChange={(e) => setPeriods(Number(e.target.value))} /></label></div>
        <div className="grid gap-6 lg:grid-cols-2"><StringListEditor label="Classes" placeholder="Add a class, e.g. 10A" values={classes} onChange={setClasses} /><StringListEditor label="Subjects" placeholder="Add a subject" values={subjects} onChange={setSubjects} /></div>
      </CardContent></Card>
      <Card><CardHeader><CardTitle>Import your setup from Excel</CardTitle><p className="text-sm text-slate-500">Use the existing five-sheet workbook. GroupName is optional.</p></CardHeader><CardContent className="flex flex-wrap gap-3"><Button type="button" variant="secondary" onClick={() => void downloadTemplate()}><Download size={16} /> Download template</Button><label className="inline-flex min-h-10 cursor-pointer items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 text-sm font-semibold hover:bg-slate-50"><FileUp size={16} />{busy ? "Reading workbook…" : "Choose Excel file"}<input className="sr-only" type="file" accept=".xlsx,.xls" disabled={busy} onChange={(event) => { void importWorkbook(event.target.files?.[0]); event.currentTarget.value = ""; }} /></label>{importPreview.length > 0 && <div className="basis-full rounded-xl bg-slate-50 p-3 text-sm"><strong>Import preview</strong>{importPreview.map((item) => <p key={item}>{item}</p>)}</div>}</CardContent></Card>
      <div className="flex justify-end"><Button type="button" onClick={() => { const problem = validateSetup(); if (problem) setError(problem); else { setError(""); setStep(2); if (!teachers.length) setTeachers([{ name: "", subjects: [], mainSubject: "", labPeriod: null, assigned_class: null, periods: [{ class_name: "", subject: "", noOfPeriods: 1 }], unavailable_slots: [] }]); } }}>Continue to teachers <ArrowRight size={16} /></Button></div>
    </div>}

    {step === 2 && <div className="mt-6 space-y-5"><TeacherFormList teachers={teachers} classes={classes} subjects={subjects} workingDays={workingDays} periodsPerDay={periods} classGroups={classGroups} onClassGroupsChange={setClassGroups} onChange={setTeachers} /><div className="flex justify-between"><Button type="button" variant="secondary" onClick={() => setStep(1)}><ArrowLeft size={16} /> Back to setup</Button><Button type="button" disabled={busy} onClick={() => void runGeneration()}>{busy ? <><LoaderCircle className="animate-spin" size={16} /> Generating…</> : <>Generate timetable <ArrowRight size={16} /></>}</Button></div></div>}

    {step === 3 && result && <div className="mt-6 space-y-5"><Card><CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3"><div><CardTitle>Generated timetable</CardTitle><p className="mt-1 text-sm text-slate-500">Review the result, edit it, or save it to your dashboard.</p></div><Button type="button" variant="secondary" onClick={() => { setResult(null); setStep(2); }}><ArrowLeft size={16} /> Back to teachers</Button></CardHeader><CardContent><TimetableViewer classTimetable={result.class_timetable} teacherTimetable={result.teacher_timetable} teacherData={result.teacherData} workingDays={result.workingDays} periods={result.periods} title={result.title || "Timetable"} onEdit={beginEditing} /></CardContent></Card><div className="flex flex-wrap justify-end gap-3"><Button type="button" variant="secondary" disabled={busy} onClick={() => void runGeneration()}>Regenerate</Button><Button type="button" disabled={busy} onClick={() => void saveNewTimetable()}>{busy ? <LoaderCircle className="animate-spin" size={16} /> : <Save size={16} />} Save timetable</Button></div></div>}
  </main>;
}
