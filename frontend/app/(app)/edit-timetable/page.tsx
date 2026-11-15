"use client";

import { useEffect, useState } from "react";
import { useAuth } from "@clerk/nextjs";
import { LoaderCircle } from "lucide-react";
import { TimetableEditor } from "@/components/timetable-editor";
import { getTimetable } from "@/services/timetables";
import type { TimetableDocument, TimetableDraft } from "@/types/timetable";

export default function LegacyEditRoutePage() {
  const { getToken } = useAuth();
  const [item, setItem] = useState<TimetableDraft | null>(null);
  const [timetableId, setTimetableId] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    async function load() {
      const query = new URLSearchParams(window.location.search);
      const draftId = query.get("draft");
      const id = query.get("id");
      if (draftId) {
        const stored = sessionStorage.getItem(`smartschedule-draft-${draftId}`);
        if (!stored) throw new Error("This unsaved timetable is no longer available in this browser tab.");
        if (active) setItem(JSON.parse(stored) as TimetableDraft);
      } else if (id) {
        const stored = await getTimetable(() => getToken(), id);
        if (active) { setItem(stored as TimetableDocument); setTimetableId(id); }
      } else {
        throw new Error("Choose a timetable from your dashboard before opening the editor.");
      }
    }
    void load().catch((cause: unknown) => { if (active) setError(cause instanceof Error ? cause.message : "Could not load timetable."); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [getToken]);

  if (loading) return <main className="page-wrap"><div className="flex items-center gap-3 rounded-2xl bg-white p-8 text-slate-600"><LoaderCircle className="animate-spin" /> Loading timetable…</div></main>;
  if (error || !item) return <main className="page-wrap"><p role="alert" className="status-message status-error">{error || "Timetable not found."}</p></main>;
  return <TimetableEditor initialData={item} timetableId={timetableId || undefined} />;
}
