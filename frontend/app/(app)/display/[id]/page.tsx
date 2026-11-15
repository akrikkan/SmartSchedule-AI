"use client";

import { useEffect } from "react";
import { useParams, useRouter } from "next/navigation";

export default function LegacyDisplayRoutePage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  useEffect(() => { router.replace(`/timetable/${encodeURIComponent(id)}`); }, [id, router]);
  return <main className="page-wrap"><p className="text-slate-600">Opening timetable…</p></main>;
}
