"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function LegacyTeacherSetupRoutePage() {
  const router = useRouter();
  useEffect(() => { router.replace("/generate"); }, [router]);
  return <main className="page-wrap"><p className="text-slate-600">Opening the timetable builder…</p></main>;
}
