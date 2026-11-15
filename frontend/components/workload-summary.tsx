import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { TeacherInput, TimetableGrid } from "@/types/timetable";
import { parseTimetableCell } from "@/lib/timetable-assignments";

interface WorkloadSummaryProps {
  classTimetable: TimetableGrid;
  teachers: TeacherInput[];
  workingDays: number;
  periods: number;
}

export function WorkloadSummary({ classTimetable, teachers, workingDays, periods }: WorkloadSummaryProps) {
  if (!teachers.length) return null;
  const assigned = new Map<string, number>();
  for (const days of Object.values(classTimetable)) for (const slots of days) for (const entry of slots) {
    if (!entry || entry === "Free") continue;
    for (const assignment of parseTimetableCell(entry)) {
      const teacher = assignment.teacher;
      assigned.set(teacher, (assigned.get(teacher) || 0) + 1);
    }
  }
  return <Card className="mb-5">
    <CardHeader className="pb-3"><CardTitle>Teacher workload summary</CardTitle><p className="text-sm text-slate-500">Assigned periods compared with each teacher’s entered workload and available weekly slots.</p></CardHeader>
    <CardContent><div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{teachers.map((teacher) => {
      const scheduled = assigned.get(teacher.name) || 0;
      const requested = teacher.periods.reduce((sum, period) => sum + (Number(period.noOfPeriods) || 0), 0);
      const available = Math.max(0, workingDays * periods - (teacher.unavailable_slots || []).length);
      const over = scheduled > available || scheduled > requested;
      const width = Math.min(100, available ? scheduled / available * 100 : 0);
      return <article key={teacher.name} className="rounded-xl border border-slate-200 p-4">
        <div className="flex items-start justify-between gap-2"><div className="min-w-0"><h3 className="truncate font-semibold text-slate-900">{teacher.name}</h3><p className="mt-1 text-xs text-slate-500">{requested} requested · {available} available</p></div>{over ? <AlertTriangle size={18} className="shrink-0 text-amber-600" aria-label="Workload warning" /> : <CheckCircle2 size={18} className="shrink-0 text-emerald-600" aria-label="Workload within limits" />}</div>
        <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-100"><div className={`h-full rounded-full ${over ? "bg-amber-500" : "bg-emerald-600"}`} style={{ width: `${width}%` }} /></div>
        <p className={`mt-2 text-sm font-semibold ${over ? "text-amber-800" : "text-slate-700"}`}>{scheduled} periods scheduled{over ? " · review workload" : ""}</p>
      </article>;
    })}</div></CardContent>
  </Card>;
}
