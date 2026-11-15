"use client";

import { useMemo, useState } from "react";
import { ArrowLeftRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { TimetableGridView } from "@/components/timetable-grid";
import { ExportActions } from "@/components/export-actions";
import { WorkloadSummary } from "@/components/workload-summary";
import type { TeacherInput, TimetableGrid } from "@/types/timetable";

interface TimetableViewerProps {
  classTimetable: TimetableGrid;
  teacherTimetable: TimetableGrid;
  teacherData: TeacherInput[];
  workingDays: number;
  periods: number;
  title: string;
  onEdit?: () => void;
}

export function TimetableViewer({ classTimetable, teacherTimetable, teacherData, workingDays, periods, title, onEdit }: TimetableViewerProps) {
  const [mode, setMode] = useState<"class" | "teacher">("class");
  const [startTime, setStartTime] = useState("08:00");
  const [periodMinutes, setPeriodMinutes] = useState(45);
  const grid = useMemo(() => mode === "class" ? classTimetable : teacherTimetable, [mode, classTimetable, teacherTimetable]);
  return <div>
    <div className="no-print mb-5 flex flex-wrap items-center justify-between gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <div className="inline-flex rounded-xl border border-slate-200 bg-white p-1">
          <Button type="button" size="sm" variant={mode === "class" ? "primary" : "ghost"} onClick={() => setMode("class")}>Class view</Button>
          <Button type="button" size="sm" variant={mode === "teacher" ? "primary" : "ghost"} onClick={() => setMode("teacher")}>Teacher view</Button>
        </div>
        <label className="flex items-center gap-2 text-xs font-semibold text-slate-600">Start <Input aria-label="First period start time" type="time" className="min-h-9 w-28 px-2" value={startTime} onChange={(e) => setStartTime(e.target.value)} /></label>
        <label className="flex items-center gap-2 text-xs font-semibold text-slate-600">Period min <Input aria-label="Period duration in minutes" type="number" min={1} max={180} className="min-h-9 w-20 px-2" value={periodMinutes} onChange={(e) => setPeriodMinutes(Math.max(1, Number(e.target.value)))} /></label>
      </div>
      <div className="flex flex-wrap gap-2"><ExportActions grid={grid} title={title} viewMode={mode} startTime={startTime} periodMinutes={periodMinutes} /><Button type="button" variant="secondary" onClick={() => window.print()}>Print</Button>{onEdit && <Button type="button" onClick={onEdit}><ArrowLeftRight size={16} /> Edit timetable</Button>}</div>
    </div>
    {mode === "class" && <WorkloadSummary classTimetable={classTimetable} teachers={teacherData} workingDays={workingDays} periods={periods} />}
    <div id="timetable-export" className="space-y-4"><TimetableGridView grid={grid} startTime={startTime} periodMinutes={periodMinutes} /></div>
  </div>;
}
