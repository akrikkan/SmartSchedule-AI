import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { TimetableGrid } from "@/types/timetable";
import { periodRange } from "@/lib/timetable-export";
import { parseTimetableCell } from "@/lib/timetable-assignments";

const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

interface TimetableGridProps {
  grid: TimetableGrid;
  onCellClick?: (entity: string, day: number, period: number) => void;
  selectedCell?: { entity: string; day: number; period: number } | null;
  startTime?: string;
  periodMinutes?: number;
}

export function TimetableGridView({ grid, onCellClick, selectedCell, startTime = "08:00", periodMinutes = 45 }: TimetableGridProps) {
  const entities = Object.entries(grid);
  if (!entities.length) return <p className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-slate-500">No timetable data is available.</p>;
  return <div className="space-y-5">
    {entities.map(([entity, days]) => {
      const periodCount = Math.max(0, ...days.map((slots) => slots.length));
      return <Card key={entity}>
        <CardHeader className="pb-3"><CardTitle>{entity}</CardTitle></CardHeader>
        <CardContent><div className="table-wrap"><table className="timetable"><thead><tr><th>Day</th>{Array.from({ length: periodCount }, (_, p) => <th key={p}><span className="block">Period {p + 1}</span><span className="mt-1 block font-normal text-slate-500">{periodRange(startTime, periodMinutes, p)}</span></th>)}</tr></thead><tbody>{days.map((slots, day) => <tr key={day}><th>{weekdays[day] || `Day ${day + 1}`}</th>{Array.from({ length: periodCount }, (_, period) => {
          const selected = selectedCell?.entity === entity && selectedCell.day === day && selectedCell.period === period;
          const value = slots[period] || "Free";
          const assignments = parseTimetableCell(value);
          return <td key={period}><button type="button" disabled={!onCellClick} onClick={() => onCellClick?.(entity, day, period)} className={`min-h-8 w-full rounded-md text-left ${onCellClick ? "cursor-pointer hover:bg-emerald-50" : "cursor-default"} ${selected ? "bg-emerald-100 ring-2 ring-emerald-500" : ""} ${value === "Free" ? "text-slate-400" : "font-medium text-slate-800"}`}>{assignments.length ? <span className="space-y-1">{assignments.map((assignment) => <span className="block" key={`${assignment.subject}-${assignment.groupName || "all"}-${assignment.teacher}`}>{assignment.subject}{assignment.groupName ? ` [${assignment.groupName}]` : ""}<span className="block text-xs font-normal text-slate-500">{assignment.teacher}</span></span>)}</span> : "Free"}</button></td>;
        })}</tr>)}</tbody></table></div></CardContent>
      </Card>;
    })}
  </div>;
}
