import Link from "next/link";
import { ArrowRight, FileSpreadsheet, PencilLine, Settings2 } from "lucide-react";
import { SiteHeader } from "@/components/site-header";

const steps = [
  { icon: Settings2, title: "Enter schedule settings", text: "Choose a title, the number of working days and periods per day, then add each class and subject." },
  { icon: FileSpreadsheet, title: "Add teachers and workloads", text: "For each teacher, select their main subject, classes and weekly subject periods. Mark unavailable day and period slots when needed." },
  { icon: PencilLine, title: "Generate, check and save", text: "Review any constraint diagnostics, inspect class or teacher views, edit and validate changes, then save a new version or overwrite the current schedule." },
];

export default function GuidePage() {
  return <><SiteHeader /><main className="page-wrap"><p className="text-sm font-bold uppercase tracking-[.2em] text-emerald-700">Getting started</p><h1 className="page-title mt-3">A practical guide to timetable planning</h1><p className="page-subtitle mt-4">Build your schedule in three steps. You can also download the five-sheet Excel template from the setup page and import your school data.</p><div className="mt-9 grid gap-4 md:grid-cols-3">{steps.map(({ icon: Icon, title, text }, i) => <section key={title} className="rounded-2xl border border-slate-200 bg-white p-6"><div className="flex items-center justify-between"><span className="grid size-11 place-items-center rounded-xl bg-emerald-50 text-emerald-700"><Icon /></span><span className="text-sm font-bold text-slate-300">0{i + 1}</span></div><h2 className="mt-5 text-lg font-bold text-slate-950">{title}</h2><p className="mt-2 leading-6 text-slate-600">{text}</p></section>)}</div><div className="mt-8 rounded-2xl border border-emerald-200 bg-emerald-50 p-5 text-emerald-950"><h2 className="font-bold">Export or print your timetable</h2><p className="mt-1 text-sm leading-6">Saved timetables can be exported as PDF, Excel, or iCalendar files. Print layout is formatted for landscape paper.</p></div><Link href="/generate" className="mt-8 inline-flex items-center gap-2 rounded-xl bg-emerald-700 px-5 py-3 font-semibold text-white hover:bg-emerald-800">Start a timetable <ArrowRight size={17} /></Link></main></>;
}
