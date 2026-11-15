"use client";

import { useState } from "react";
import { Download, FileSpreadsheet, FileText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { buildCalendarContent, buildWorkbookRows, type TimetableViewMode } from "@/lib/timetable-export";
import type { TimetableGrid } from "@/types/timetable";

interface ExportActionsProps {
  grid: TimetableGrid;
  title: string;
  viewMode: TimetableViewMode;
  startTime: string;
  periodMinutes: number;
}

export function ExportActions({ grid, title, viewMode, startTime, periodMinutes }: ExportActionsProps) {
  const [busy, setBusy] = useState<string | null>(null);
  const safeName = title.trim().replace(/[^a-z0-9-_]+/gi, "_") || "timetable";

  async function exportPdf() {
    setBusy("pdf");
    try {
      const element = document.getElementById("timetable-export");
      if (!element) throw new Error("Timetable preview is unavailable.");
      const [{ default: html2canvas }, { default: JsPDF }] = await Promise.all([import("html2canvas"), import("jspdf")]);
      const canvas = await html2canvas(element, { scale: 2, backgroundColor: "#ffffff", useCORS: true });
      const pdf = new JsPDF({ orientation: "landscape", unit: "mm", format: "a4" });
      const pageWidth = pdf.internal.pageSize.getWidth();
      const pageHeight = pdf.internal.pageSize.getHeight();
      const imageHeight = canvas.height * pageWidth / canvas.width;
      let offset = 0;
      let remaining = imageHeight;
      while (remaining > 0) {
        pdf.addImage(canvas.toDataURL("image/png"), "PNG", 0, offset, pageWidth, imageHeight);
        remaining -= pageHeight;
        if (remaining > 0) { pdf.addPage(); offset -= pageHeight; }
      }
      pdf.save(`${safeName}_${viewMode}.pdf`);
    } catch (error) {
      window.alert(error instanceof Error ? error.message : "PDF export failed.");
    } finally { setBusy(null); }
  }

  async function exportExcel() {
    setBusy("excel");
    try {
      const XLSX = await import("xlsx");
      const rows = buildWorkbookRows(grid, viewMode, startTime, periodMinutes);
      const workbook = XLSX.utils.book_new();
      XLSX.utils.book_append_sheet(workbook, XLSX.utils.aoa_to_sheet(rows), "Timetable");
      XLSX.writeFile(workbook, `${safeName}_${viewMode}.xlsx`);
    } catch (error) {
      window.alert(error instanceof Error ? error.message : "Excel export failed.");
    } finally { setBusy(null); }
  }

  function exportCalendar() {
    const content = buildCalendarContent(grid, viewMode, startTime, periodMinutes);
    const url = URL.createObjectURL(new Blob([content], { type: "text/calendar;charset=utf-8" }));
    const anchor = document.createElement("a"); anchor.href = url; anchor.download = `${safeName}_${viewMode}.ics`; anchor.click(); URL.revokeObjectURL(url);
  }

  return <div className="flex flex-wrap gap-2">
    <Button type="button" size="sm" variant="secondary" disabled={busy !== null} onClick={exportPdf}><FileText size={15} /> {busy === "pdf" ? "Creating PDF…" : "PDF"}</Button>
    <Button type="button" size="sm" variant="secondary" disabled={busy !== null} onClick={exportExcel}><FileSpreadsheet size={15} /> {busy === "excel" ? "Creating Excel…" : "Excel"}</Button>
    <Button type="button" size="sm" variant="secondary" onClick={exportCalendar}><Download size={15} /> iCalendar</Button>
  </div>;
}
