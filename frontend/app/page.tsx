import Link from "next/link";
import { ArrowRight, CalendarCheck2, FileSpreadsheet, SlidersHorizontal, Sparkles } from "lucide-react";
import { SiteHeader } from "@/components/site-header";

const features = [
  { icon: SlidersHorizontal, title: "Set up your school", body: "Enter classes, subjects, periods, and teacher workloads in a guided flow." },
  { icon: Sparkles, title: "Generate a balanced plan", body: "Use the existing OR-Tools scheduler to find a timetable that satisfies your constraints." },
  { icon: FileSpreadsheet, title: "Review and share", body: "Edit schedules, compare saved versions, and export them in familiar formats." },
];

export default function HomePage() {
  return (
    <>
      <SiteHeader />
      <main>
        <section className="relative isolate overflow-hidden bg-[radial-gradient(ellipse_at_75%_0%,#d1fae5,transparent_45%),linear-gradient(135deg,#f8fbfa,#eef5f2)]">
          <div className="page-wrap grid min-h-[34rem] items-center gap-10 py-16 md:grid-cols-[1.1fr_.9fr] md:py-24">
            <div className="max-w-2xl">
              <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-white/80 px-3 py-1.5 text-sm font-semibold text-emerald-800"><CalendarCheck2 size={16} /> School timetable planning</div>
              <h1 className="text-4xl font-extrabold tracking-[-.045em] text-slate-950 sm:text-6xl">Make room for a better school day.</h1>
              <p className="mt-6 max-w-xl text-lg leading-8 text-slate-600">Create clash-aware weekly timetables, review teacher workloads, and make schedule changes with confidence.</p>
              <div className="mt-8 flex flex-wrap gap-3">
                <Link href="/generate" className="inline-flex min-h-12 items-center gap-2 rounded-xl bg-emerald-700 px-5 font-semibold text-white shadow-sm hover:bg-emerald-800">Create a timetable <ArrowRight size={17} /></Link>
                <Link href="/guide" className="inline-flex min-h-12 items-center rounded-xl border border-slate-300 bg-white px-5 font-semibold text-slate-800 hover:bg-slate-50">Read the guide</Link>
              </div>
              <p className="mt-4 text-xs text-slate-500">Prototype using your configured FastAPI service. Generated schedules are saved to your account when you choose Save.</p>
            </div>
            <div className="rounded-3xl border border-emerald-100 bg-white/90 p-4 shadow-[0_30px_80px_-45px_rgba(15,80,63,.35)] sm:p-6">
              <div className="flex items-center justify-between border-b border-slate-100 pb-4"><div><p className="text-xs font-semibold uppercase tracking-wider text-emerald-700">Weekly overview</p><h2 className="mt-1 text-lg font-bold text-slate-900">Class 10A</h2></div><span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-800">5 days</span></div>
              <div className="mt-4 grid grid-cols-[70px_repeat(3,minmax(0,1fr))] gap-2 text-xs">
                <span className="p-2 text-slate-400">Period</span><span className="p-2 font-semibold text-slate-600">Mon</span><span className="p-2 font-semibold text-slate-600">Tue</span><span className="p-2 font-semibold text-slate-600">Wed</span>
                {[["1", "Mathematics", "English", "Science"], ["2", "History", "Mathematics", "Art"], ["3", "Science Lab", "Geography", "Mathematics"]].flatMap((row) => [<span key={`${row[0]}-p`} className="p-2 font-medium text-slate-500">Period {row[0]}</span>, ...row.slice(1).map((subject, i) => <span key={`${row[0]}-${i}`} className="rounded-lg bg-emerald-50 p-2 font-medium text-emerald-900">{subject}</span>)] )}
              </div>
              <p className="mt-4 border-t border-slate-100 pt-3 text-xs text-slate-500">Illustrative preview · your schedules use the data you enter.</p>
            </div>
          </div>
        </section>
        <section className="page-wrap py-16">
          <p className="text-sm font-bold uppercase tracking-[.2em] text-emerald-700">Simple planning tools</p>
          <h2 className="mt-3 text-3xl font-bold tracking-tight text-slate-950">From setup to a schedule you can use</h2>
          <div className="mt-8 grid gap-4 md:grid-cols-3">
            {features.map(({ icon: Icon, title, body }, index) => <article key={title} className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"><span className="grid size-11 place-items-center rounded-xl bg-emerald-50 text-emerald-700"><Icon size={21} /></span><p className="mt-5 text-xs font-bold uppercase tracking-wider text-slate-400">Step 0{index + 1}</p><h3 className="mt-2 text-lg font-bold text-slate-900">{title}</h3><p className="mt-2 leading-6 text-slate-600">{body}</p></article>)}
          </div>
        </section>
      </main>
    </>
  );
}
