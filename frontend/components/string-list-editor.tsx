"use client";

import { useState } from "react";
import { Plus, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

interface StringListEditorProps {
  label: string;
  placeholder: string;
  values: string[];
  onChange: (values: string[]) => void;
}

export function StringListEditor({ label, placeholder, values, onChange }: StringListEditorProps) {
  const [draft, setDraft] = useState("");
  function addValue() {
    const value = draft.trim();
    if (!value || values.some((item) => item.toLowerCase() === value.toLowerCase())) return;
    onChange([...values, value]);
    setDraft("");
  }
  return <div>
    <label className="field-label">{label}</label>
    <div className="flex gap-2"><Input value={draft} onChange={(event) => setDraft(event.target.value)} placeholder={placeholder} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); addValue(); } }} /><Button type="button" variant="secondary" onClick={addValue}><Plus size={16} /> Add</Button></div>
    <ul className="mt-3 flex flex-wrap gap-2">{values.map((value) => <li key={value} className="inline-flex items-center gap-1 rounded-full border border-emerald-100 bg-emerald-50 px-3 py-1.5 text-sm font-medium text-emerald-900">{value}<button type="button" className="ml-1 rounded-full p-0.5 text-emerald-800 hover:bg-emerald-100" aria-label={`Remove ${value}`} onClick={() => onChange(values.filter((item) => item !== value))}><X size={14} /></button></li>)}</ul>
  </div>;
}
