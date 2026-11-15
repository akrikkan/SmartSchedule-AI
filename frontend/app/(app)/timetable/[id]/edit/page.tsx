"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@clerk/nextjs";
import { useParams } from "next/navigation";
import { LoaderCircle } from "lucide-react";
import { TimetableEditor } from "@/components/timetable-editor";
import { ApiError } from "@/lib/api-client";
import { getTimetable } from "@/services/timetables";
import type { TimetableDocument } from "@/types/timetable";

export default function EditSavedTimetablePage() {
  const { id } = useParams<{ id: string }>();
  const { getToken } = useAuth();
  const tokenProvider = useCallback(() => getToken(), [getToken]);
  const [item, setItem] = useState<TimetableDocument | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    void getTimetable(tokenProvider, id).then((data) => { if (active) setItem(data); }).catch((cause: unknown) => { if (active) setError(cause instanceof ApiError ? cause.message : "Could not load this timetable."); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [id, tokenProvider]);

  if (loading) return <main className="page-wrap"><div className="flex items-center gap-3 rounded-2xl bg-white p-8 text-slate-600"><LoaderCircle className="animate-spin" /> Loading timetable…</div></main>;
  if (error || !item) return <main className="page-wrap"><p role="alert" className="status-message status-error">{error || "Timetable not found."}</p></main>;
  return <TimetableEditor initialData={item} timetableId={item._id} />;
}
