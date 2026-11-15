"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useAuth, useUser } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import { ArrowLeft, LoaderCircle, Save, Undo2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { TimetableGridView } from "@/components/timetable-grid";
import { validateTimetable, saveTimetable, updateTimetable } from "@/services/timetables";
import type { TeacherInput, TimetableDraft, TimetableGrid, ValidationRequest } from "@/types/timetable";
import { parseTimetableCell } from "@/lib/timetable-assignments";

interface TimetableEditorProps {
  initialData: TimetableDraft;
  timetableId?: string;
}

interface Cell { entity: string; day: number; period: number }

function cloneGrid(grid: TimetableGrid): TimetableGrid {
  return Object.fromEntries(Object.entries(grid).map(([name, days]) => [name, days.map((slots) => [...slots])]));
}

function teacherGridFromClasses(classGrid: TimetableGrid, teachers: TeacherInput[], daysCount: number, periodsCount: number): TimetableGrid {
  const names = new Set(teachers.map((teacher) => teacher.name));
  for (const days of Object.values(classGrid)) for (const slots of days) for (const entry of slots) {
    for (const assignment of parseTimetableCell(entry)) names.add(assignment.teacher);
  }
  const result: TimetableGrid = Object.fromEntries([...names].map((name) => [name, Array.from({ length: daysCount }, () => Array.from({ length: periodsCount }, () => "Free"))]));
  for (const [className, days] of Object.entries(classGrid)) days.forEach((slots, day) => slots.forEach((entry, period) => {
    for (const assignment of parseTimetableCell(entry)) {
      const teacherName = assignment.teacher;
      if (!result[teacherName]) result[teacherName] = Array.from({ length: daysCount }, () => Array.from({ length: periodsCount }, () => "Free"));
      if (result[teacherName][day] && period < result[teacherName][day].length) result[teacherName][day][period] = `${assignment.subject}${assignment.groupName ? ` [${assignment.groupName}]` : ""} - ${className}`;
    }
  }));
  return result;
}

function nextVersion(current?: string) {
  const match = /^v(\d+)$/i.exec(current || "v1");
  return match ? `v${Number(match[1]) + 1}` : `${current || "v1"} (New)`;
}

export function TimetableEditor({ initialData, timetableId }: TimetableEditorProps) {
  const { getToken } = useAuth();
  const { user } = useUser();
  const router = useRouter();
  const tokenProvider = useCallback(() => getToken(), [getToken]);
  const id = timetableId || initialData._id;
  const days = initialData.workingDays || Math.max(1, ...Object.values(initialData.class_timetable).map((items) => items.length));
  const periods = initialData.periods || Math.max(1, ...Object.values(initialData.class_timetable).flat().map((items) => items.length));
  const [classGrid, setClassGrid] = useState<TimetableGrid>(() => cloneGrid(initialData.class_timetable));
  const [history, setHistory] = useState<TimetableGrid[]>([]);
  const [selected, setSelected] = useState<Cell | null>(null);
  const [showSave, setShowSave] = useState(false);
  const [versionName, setVersionName] = useState(id ? nextVersion(initialData.versionName) : "v1");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [validationWarnings, setValidationWarnings] = useState<string[]>([]);
  const teacherGrid = useMemo(() => teacherGridFromClasses(classGrid, initialData.teacherData || [], days, periods), [classGrid, initialData.teacherData, days, periods]);

  function chooseCell(entity: string, day: number, period: number) {
    const clicked = { entity, day, period };
    if (!selected) { setSelected(clicked); return; }
    if (selected.entity === entity && selected.day === day && selected.period === period) { setSelected(null); return; }
    const next = cloneGrid(classGrid);
    const first = next[selected.entity]?.[selected.day]?.[selected.period];
    const second = next[entity]?.[day]?.[period];
    if (first === undefined || second === undefined) { setSelected(clicked); return; }
    if (parseTimetableCell(first).length > 1 || parseTimetableCell(second).length > 1) {
      setError("Cells with multiple group assignments cannot be swapped because partial editing could lose assignments.");
      setSelected(null);
      return;
    }
    next[selected.entity][selected.day][selected.period] = second;
    next[entity][day][period] = first;
    setHistory((current) => [...current, cloneGrid(classGrid)].slice(-20));
    setClassGrid(next); setSelected(null); setError(""); setValidationWarnings([]);
  }

  const undo = useCallback(() => {
    if (!history.length) return;
    setClassGrid(history[history.length - 1]);
    setHistory(history.slice(0, -1));
    setSelected(null);
  }, [history]);

  const openSave = useCallback(() => { setVersionName(id ? nextVersion(initialData.versionName) : "v1"); setShowSave(true); }, [id, initialData.versionName]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z") { event.preventDefault(); undo(); }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") { event.preventDefault(); openSave(); }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [openSave, undo]);

  async function persist(asNewVersion: boolean) {
    if (asNewVersion && !versionName.trim()) { setError("Enter a version name before saving."); return; }
    setBusy(true); setError(""); setValidationWarnings([]);
    try {
      const teachers = initialData.teacherData || [];
      const validation: ValidationRequest = {
        class_timetable: classGrid,
        teacher_timetable: teacherGrid,
        workingDays: days,
        periods,
        classes: initialData.classes || Object.keys(classGrid),
        subjects: initialData.subjects || [],
        teachers,
      };
      const checked = await validateTimetable(tokenProvider, validation);
      if (!checked.valid) {
        setError(checked.errors.join(" ") || "The edited timetable did not pass validation.");
        return;
      }
      setValidationWarnings(checked.warnings || []);
      const body: TimetableDraft = {
        title: initialData.title || "Timetable",
        class_timetable: classGrid,
        teacher_timetable: teacherGrid,
        teacherData: teachers,
        classes: validation.classes,
        subjects: validation.subjects,
        workingDays: days,
        periods,
        versionName: asNewVersion ? versionName.trim() : (initialData.versionName || "v1"),
        parentGroupId: asNewVersion ? (initialData.parentGroupId || id || null) : (initialData.parentGroupId || null),
        class_groups: initialData.class_groups,
        userId: user?.id || initialData.userId,
      };
      const saved = asNewVersion || !id
        ? await saveTimetable(tokenProvider, body)
        : await updateTimetable(tokenProvider, id, body);
      if (id && asNewVersion) sessionStorage.removeItem(`smartschedule-draft-${id}`);
      router.push(`/timetable/${saved._id}`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save the timetable.");
    } finally { setBusy(false); }
  }

  return <main className="page-wrap">
    <div className="flex flex-wrap items-end justify-between gap-4"><div><p className="text-sm font-bold uppercase tracking-[.2em] text-emerald-700">Timetable editor</p><h1 className="page-title mt-3">{initialData.title || "Edit timetable"}</h1><p className="page-subtitle mt-3">Select two periods to swap them. Changes are checked by the FastAPI validator before they can be saved.</p></div><div className="no-print flex flex-wrap gap-2"><Button type="button" variant="secondary" disabled={!history.length || busy} onClick={undo}><Undo2 size={16} /> Undo</Button><Button type="button" variant="secondary" onClick={() => router.back()}><ArrowLeft size={16} /> Back</Button><Button type="button" disabled={busy} onClick={openSave}><Save size={16} /> Save changes</Button></div></div>
    <div className="mt-6 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900"><strong>How to edit:</strong> Choose one timetable cell, then choose another cell to swap their lessons. Use Ctrl+Z to undo the last 20 swaps and Ctrl+S to open save options.</div>
    {error && <p role="alert" className="status-message status-error mt-4">{error}</p>}
    {validationWarnings.map((warning) => <p key={warning} className="status-message status-info mt-3">Warning: {warning}</p>)}
    <div className="mt-6"><TimetableGridView grid={classGrid} onCellClick={chooseCell} selectedCell={selected} /></div>

    {showSave && <div className="fixed inset-0 z-50 grid place-items-center bg-slate-950/50 p-4" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setShowSave(false); }}><section role="dialog" aria-modal="true" aria-labelledby="save-title" className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-2xl"><h2 id="save-title" className="text-xl font-bold text-slate-950">Save timetable changes</h2><p className="mt-2 text-sm leading-6 text-slate-600">The FastAPI validation service will check the updated schedule first. You can overwrite this saved version or save another version in its group.</p><div className="mt-5 space-y-3">
      {id && <Button type="button" className="w-full" disabled={busy} onClick={() => void persist(false)}>{busy ? <LoaderCircle className="animate-spin" size={16} /> : <Save size={16} />} Overwrite current version</Button>}
      <label className="block"><span className="field-label">New version name</span><Input value={versionName} onChange={(event) => setVersionName(event.target.value)} placeholder="e.g. v2" /></label>
      <Button type="button" variant="secondary" className="w-full" disabled={busy} onClick={() => void persist(true)}>{busy ? <LoaderCircle className="animate-spin" size={16} /> : <Save size={16} />} {id ? "Save as new version" : "Save timetable"}</Button>
      <Button type="button" variant="ghost" className="w-full" disabled={busy} onClick={() => setShowSave(false)}>Cancel</Button>
    </div></section></div>}
  </main>;
}
