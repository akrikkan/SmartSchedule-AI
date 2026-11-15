import Link from "next/link";
import { CalendarDays } from "lucide-react";

export default function AuthLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <main className="grid min-h-screen bg-slate-950 lg:grid-cols-[minmax(20rem,0.9fr)_1.1fr]">
      <aside className="hidden flex-col justify-between bg-gradient-to-br from-emerald-700 via-teal-800 to-slate-950 p-12 text-white lg:flex">
        <Link href="/" className="flex items-center gap-3 text-xl font-bold"><CalendarDays /> SmartSchedule AI</Link>
        <div className="max-w-md"><p className="mb-4 text-sm font-semibold uppercase tracking-[.22em] text-emerald-200">A clearer school day</p><h1 className="text-4xl font-extrabold leading-tight">Build a timetable that works for everyone.</h1><p className="mt-5 leading-7 text-emerald-50/80">Plan teaching periods, balance workloads, and keep your schedules easy to review.</p></div>
        <p className="text-sm text-emerald-100/70">SmartSchedule AI · University prototype</p>
      </aside>
      <section className="grid place-items-center p-4 sm:p-8">
        <div className="w-full max-w-lg rounded-3xl bg-white p-5 shadow-2xl sm:p-8">{children}</div>
      </section>
    </main>
  );
}
