"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@clerk/nextjs";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, LoaderCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { TimetableViewer } from "@/components/timetable-viewer";
import { ApiError } from "@/lib/api-client";
import { getTimetable } from "@/services/timetables";
import type { TimetableDocument } from "@/types/timetable";

export default function TimetableDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { getToken } = useAuth();
  const router = useRouter();
  const [item, setItem] = useState<TimetableDocument | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const tokenProvider = useCallback(() => getToken(), [getToken]);

  useEffect(() => {
    let active = true;
    void getTimetable(tokenProvider, id).then((data) => { if (active) setItem(data); }).catch((cause: unknown) => {
      if (active) setError(cause instanceof ApiError ? cause.message : "Could not load this timetable.");
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [id, tokenProvider]);

  if (loading) return <main className="page-wrap"><div className="flex items-center gap-3 rounded-2xl bg-white p-8 text-slate-600"><LoaderCircle className="animate-spin" /> Loading timetable…</div></main>;
  if (error || !item) return <main className="page-wrap"><p role="alert" className="status-message status-error">{error || "Timetable not found."}</p><Link href="/dashboard" className="mt-4 inline-block font-semibold text-emerald-800">Return to dashboard</Link></main>;

  return <main className="page-wrap">
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4"><div><Button type="button" variant="ghost" size="sm" onClick={() => router.push("/dashboard")}><ArrowLeft size={16} /> Dashboard</Button><h1 className="page-title mt-3">{item.title || "Untitled timetable"}</h1><p className="mt-2 text-sm text-slate-500">{item.versionName || "v1"} · {item.classes?.length || 0} classes · {item.workingDays} working days</p></div><Link href={`/timetable/${item._id}/edit`} className="rounded-xl bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800">Edit timetable</Link></div>
    <TimetableViewer classTimetable={item.class_timetable} teacherTimetable={item.teacher_timetable} teacherData={item.teacherData || []} workingDays={item.workingDays} periods={item.periods} title={item.title || "Timetable"} onEdit={() => router.push(`/timetable/${item._id}/edit`)} />
  </main>;
}
