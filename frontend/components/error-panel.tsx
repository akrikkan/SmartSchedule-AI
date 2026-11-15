import { AlertTriangle } from "lucide-react";

export function ErrorPanel({ message, details }: { message: string; details?: unknown }) {
  const diagnostics = details && typeof details === "object" ? (details as Record<string, unknown>).conflict_diagnostics : null;
  return <section role="alert" className="rounded-2xl border border-rose-200 bg-rose-50 p-5 text-rose-950">
    <div className="flex items-start gap-3"><AlertTriangle className="mt-0.5 shrink-0 text-rose-700" /><div><h2 className="font-bold">The timetable could not be generated</h2><p className="mt-1 text-sm leading-6">{message}</p>{Array.isArray(diagnostics) && diagnostics.length > 0 && <ul className="mt-3 list-disc space-y-1 pl-5 text-sm">{diagnostics.map((item, index) => <li key={index}>{String(item)}</li>)}</ul>}</div></div>
  </section>;
}
