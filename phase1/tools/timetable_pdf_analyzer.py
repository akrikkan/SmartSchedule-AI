"""Phase 1D: Original timetable PDF structured parser and analysis tool.

Parses the raw text extraction output from the teacher timetable PDF to build:
  - Structured teacher-day-period assignment records
  - Cross-reference against workload data
  - Conflict and anomaly detection
  - Machine-readable JSON output

PDF Layout (each page has 2 teacher timetables side by side):
  - 9 pages × 2 teachers = 18 teacher slots (but teacher count is 34 overall)
  
Timetable structure per teacher block:
  - 4 day rows (Mo/Tu/We/Th/Fr) × subject cells at specific Y positions
  - 9 periods: 7:40-8:25, 8:25-9:05, 9:05-9:45, 9:45-10:25, [Interval], 
                10:40-11:20, 11:20-12:00, 12:00-12:40, 12:40-13:20, 13:20-14:00
  - Period 5 (index 4) is the Interval at 10:25-10:40

Each cell contains: subject_code  (sometimes with class qualifier)
The class row shows which class the subject belongs to.

This module is READ-ONLY. It never writes to the PDF or source XLSX.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

PDF_PATH = Path(__file__).parents[1] / "source" / "original-weekly-teacher-timetable-2026-05-14.pdf"
WORKLOAD_XLSX_PATH = Path(__file__).parents[1] / "source" / "2026-class-timetable.xlsx"

# Period definitions (1-indexed, period 5 = Interval)
PERIODS = [
    {"index": 1, "label": "P1", "time": "7:40-8:25"},
    {"index": 2, "label": "P2", "time": "8:25-9:05"},
    {"index": 3, "label": "P3", "time": "9:05-9:45"},
    {"index": 4, "label": "P4", "time": "9:45-10:25"},
    {"index": 5, "label": "Interval", "time": "10:25-10:40"},
    {"index": 6, "label": "P5", "time": "10:40-11:20"},
    {"index": 7, "label": "P6", "time": "11:20-12:00"},
    {"index": 8, "label": "P7", "time": "12:00-12:40"},
    {"index": 9, "label": "P8", "time": "12:40-13:20"},
    {"index": 10, "label": "P9", "time": "13:20-14:00"},
]

# Valid teaching periods (excluding Interval)
TEACHING_PERIODS = [p for p in PERIODS if p["label"] != "Interval"]

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
DAY_ABBREVS = {"Mo": "Monday", "Tu": "Tuesday", "We": "Wednesday", "Th": "Thursday", "Fr": "Friday"}


@dataclass
class RawToken:
    text: str
    x: float
    y: float
    page: int


@dataclass
class TeacherBlock:
    page: int
    side: str  # 'left' or 'right'
    teacher_name: str
    source_page_ref: str


@dataclass
class TimetableAssignment:
    teacher: str
    day: str
    period_index: int  # 1-9 (teaching periods only, 1=first teaching period P1)
    period_label: str  # P1..P9
    period_time: str
    subject: str
    classes: list[str]  # classes this applies to
    source_page: int
    source_side: str
    parse_evidence: str  # raw text evidence
    parse_status: str  # 'extracted', 'ambiguous', 'flagged'
    flags: list[str] = field(default_factory=list)


@dataclass 
class FreeSlot:
    teacher: str
    day: str
    period_index: int
    period_label: str
    period_time: str
    source_page: int
    note: str = "No assignment found — potential free period or extraction gap"


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def compute_pdf_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_extraction_file(path: Path) -> dict[int, list[dict]]:
    """Parse the raw text extraction output into page → rows structure."""
    pages: dict[int, list[dict]] = {}
    current_page = None
    
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        m = re.match(r"^PAGE\s+(\d+)$", line)
        if m:
            current_page = int(m.group(1))
            pages[current_page] = []
            continue
        m = re.match(r"^\[y=\s*([-\d.]+)\]\s*(.+)$", line)
        if m and current_page is not None:
            y = float(m.group(1))
            text = m.group(2).strip()
            pages[current_page].append({"y": y, "text": text})
    
    return pages


def identify_teacher_blocks(page_rows: list[dict]) -> list[dict]:
    """Find teacher name rows in the page data.
    
    Teacher rows have pattern: 'Teacher TEACHER_NAME' or two teacher names.
    Returns [{'teacher': name, 'y_anchor': y, 'side': 'left'|'right'|'full'}]
    """
    blocks = []
    for row in page_rows:
        text = row["text"]
        # Pattern: "Teacher NAME | Teacher NAME" or "Teacher NAME"
        # The | separator at ~x=400 means left vs right
        parts = [p.strip() for p in text.split("|")]
        teacher_parts = []
        for part in parts:
            m = re.match(r"Teacher\s+(.+)", part)
            if m:
                teacher_parts.append(m.group(1).strip())
        
        if len(teacher_parts) == 2:
            blocks.append({
                "left_teacher": teacher_parts[0],
                "right_teacher": teacher_parts[1],
                "y": row["y"],
            })
        elif len(teacher_parts) == 1:
            blocks.append({
                "left_teacher": teacher_parts[0],
                "right_teacher": None,
                "y": row["y"],
            })
    
    return blocks


def parse_period_row(row_text: str) -> tuple[list[str], list[str]]:
    """Parse a row that contains period numbers + 'Interval'.
    Returns (left_periods, right_periods) where each is list of period labels.
    """
    # e.g. "1 2 3 4 Interval | 5 6 7 8 9 | 1 2 3 4 Interval | 5 6 7 8 9"
    parts = [p.strip() for p in row_text.split("|")]
    if len(parts) >= 2:
        left = parts[0].split() + parts[1].split()
        right = parts[2].split() + parts[3].split() if len(parts) >= 4 else []
        return left, right
    return [], []


def extract_teacher_timetables(
    pages: dict[int, list[dict]],
) -> tuple[list[TimetableAssignment], list[FreeSlot], list[dict]]:
    """Extract all teacher timetable assignments from parsed pages.
    
    Returns (assignments, free_slots, anomalies).
    """
    all_assignments: list[TimetableAssignment] = []
    all_free_slots: list[FreeSlot] = []
    anomalies: list[dict] = []

    # Page layout: each page has 2 teacher timetables (left half, right half)
    # Each timetable has:
    #   - Header rows at high Y (title, generated date)
    #   - 5 day blocks (Fr/Th/We/Tu/Mo from top to bottom in PDF Y coords)
    #   - Period time row
    #   - Period number row (1 2 3 4 Interval 5 6 7 8 9)
    #   - School name + Teacher name at bottom
    
    # Strategy: for each page, find the two teacher names
    # Then for each day block, find subject rows and class rows
    
    for page_num, rows in sorted(pages.items()):
        # Find teacher blocks
        teacher_blocks = identify_teacher_blocks(rows)
        
        if not teacher_blocks:
            anomalies.append({
                "page": page_num,
                "code": "NO_TEACHER_FOUND",
                "detail": "No 'Teacher NAME' pattern found on this page",
            })
            continue
        
        # Usually 1 block per page with left+right teachers
        # (some pages like p.9 may have different layout)
        for block in teacher_blocks:
            left_teacher = block.get("left_teacher")
            right_teacher = block.get("right_teacher")
            
            teachers_to_process = []
            if left_teacher:
                teachers_to_process.append(("left", left_teacher))
            if right_teacher:
                teachers_to_process.append(("right", right_teacher))
            
            # For each teacher, extract their timetable
            for side, teacher_name in teachers_to_process:
                assignments, free_slots, teacher_anomalies = extract_single_teacher(
                    rows=rows,
                    teacher=teacher_name,
                    side=side,
                    page=page_num,
                )
                all_assignments.extend(assignments)
                all_free_slots.extend(free_slots)
                anomalies.extend(teacher_anomalies)
    
    return all_assignments, all_free_slots, anomalies


def extract_single_teacher(
    rows: list[dict],
    teacher: str,
    side: str,
    page: int,
) -> tuple[list[TimetableAssignment], list[FreeSlot], list[dict]]:
    """Extract timetable for one teacher from the page rows.
    
    The PDF page layout (Y coordinates, page-local space):
    - Y ~779: Header (Timetable generated)
    - Y ~768: Class name hints  
    - Y ~750: "Fr" (Friday label)
    - Y ~723, 707: Friday subject/class rows
    - Y ~689: "Th" (Thursday label)
    - Y ~662, 646: Thursday subject/class rows
    - Y ~629: "We" (Wednesday label)
    - Y ~601, 586: Wednesday subject/class rows
    - Y ~568: "Tu" (Tuesday label)
    - Y ~540, 525: Tuesday subject/class rows
    - Y ~507: "Mo" (Monday label)
    - Y ~480: Monday subject rows
    - Y ~466: Period times
    - Y ~456: Period numbers
    - Y ~434: School name
    - Y ~423: Teacher name
    
    For bottom timetable (Y < 456):
    - Similar structure but Y ~371 → class hints, etc.
    
    Both timetables share the same structure but different Y ranges.
    """
    assignments: list[TimetableAssignment] = []
    free_slots: list[FreeSlot] = []
    anomalies: list[dict] = []

    # Day marker patterns
    day_markers = {
        "Fr": "Friday",
        "Th": "Thursday", 
        "We": "Wednesday",
        "Tu": "Tuesday",
        "Mo": "Monday",
    }

    # Sort rows by Y descending (top to bottom in visual order)
    sorted_rows = sorted(rows, key=lambda r: -r["y"])
    
    # Find rows that have the teacher name to determine which timetable block we're in
    # The page has two timetable blocks: upper (y > 456) and lower (y < 420)
    # Find which block this teacher is in
    teacher_y = None
    for row in sorted_rows:
        if teacher in row["text"]:
            teacher_y = row["y"]
            break
    
    if teacher_y is None:
        anomalies.append({
            "page": page,
            "teacher": teacher,
            "code": "TEACHER_NOT_LOCATED",
            "detail": f"Could not locate teacher '{teacher}' in page rows",
        })
        return assignments, free_slots, anomalies

    # Determine the Y range for this teacher's block
    # Upper block: teacher_y ~423, content y: 456 to 779
    # Lower block: teacher_y ~27, content y: 27 to 420
    if teacher_y > 400:
        y_min, y_max = 456.0, 800.0
    else:
        y_min, y_max = 0.0, 420.0

    # Filter rows to this teacher's block
    block_rows = [r for r in sorted_rows if y_min <= r["y"] <= y_max]

    # Determine x-range for this teacher's side
    # Left side: x ~0–400 tokens; right side: x ~400+ tokens
    # We work with concatenated text, so we split by | separator
    # For the actual day rows: left timetable shows left side data
    # We need to split each row's text by side

    # Find day blocks
    # Each day block contains:
    #   1. Day label row (Fr/Th/We/Tu/Mo)
    #   2. Subject rows (1-2 rows with subject abbreviations)
    #   3. Class rows (1-2 rows with class names)
    
    # Group consecutive rows into day blocks based on day label
    current_day = None
    current_day_data: list[dict] = []
    day_blocks: list[tuple[str, list[dict]]] = []
    
    for row in block_rows:
        text = row["text"]
        # Check if this row contains a pure day label
        # Day labels appear alone or paired: "Fr  |  Fr"
        day_parts = [p.strip() for p in text.split("|")]
        is_day_label = all(
            p in day_markers or p == "" 
            for p in day_parts if p
        )
        
        if is_day_label and day_parts[0].strip() in day_markers:
            # Save previous day block
            if current_day and current_day_data:
                day_blocks.append((current_day, current_day_data))
            current_day = day_markers[day_parts[0].strip()]
            current_day_data = []
        elif current_day:
            current_day_data.append(row)
    
    if current_day and current_day_data:
        day_blocks.append((current_day, current_day_data))

    # For each day block, extract assignments
    for day_name, day_rows in day_blocks:
        # We expect subject rows (abbreviations like TAM, ENG, etc.)
        # and class rows (class names like 10A, 11B, etc.)
        # Sometimes subject appears on first row, classes on second

        subject_rows = []
        class_rows = []
        
        for row in day_rows:
            text_parts = [p.strip() for p in row["text"].split("|")]
            # Heuristic: if tokens look like class names → class row
            # Class names: digits, letters like "10A", "7B", "12Arts", "13 Years"
            # Subjects: ALL CAPS abbreviations like "TAM", "ENG"
            # Mixed rows exist: "TAM TAM | 6A 7B"
            
            # Get the side-appropriate text
            if side == "left":
                side_text = text_parts[0] if text_parts else ""
            else:
                side_text = text_parts[1] if len(text_parts) > 1 else ""
            
            # Categorize tokens
            tokens = side_text.split() if side_text else []
            has_subjects = any(is_subject_code(t) for t in tokens)
            has_classes = any(is_class_name(t) for t in tokens)
            
            if has_subjects:
                subject_rows.append((row["y"], side_text, tokens))
            if has_classes:
                class_rows.append((row["y"], side_text, tokens))
        
        # Build assignment: match subject to period position
        # The period order is left-to-right in the row, corresponding to P1..P4, Interval, P5..P9
        # We count teaching periods only
        all_subjects = []
        for _, _, tokens in sorted(subject_rows, key=lambda x: -x[0]):
            subjects_in_row = [t for t in tokens if is_subject_code(t)]
            all_subjects.extend(subjects_in_row)
        
        all_classes = []
        for _, _, tokens in sorted(class_rows, key=lambda x: -x[0]):
            classes_in_row = [t for t in tokens if is_class_name(t)]
            all_classes.extend(classes_in_row)
        
        # We have subject tokens in period order
        # But the extraction flattens multiple rows - we need count
        # Total teaching periods = 9 (P1-P9, skipping Interval)
        
        # Map subjects to periods
        # The subjects appear in period order
        # Free periods may cause gaps — we don't have explicit "Free" markers
        # from this extraction (they appear as empty cells not extracted)
        
        if all_subjects:
            for i, subject in enumerate(all_subjects):
                period_idx = i + 1  # 1-based teaching period
                if period_idx > 9:
                    anomalies.append({
                        "page": page,
                        "teacher": teacher,
                        "day": day_name,
                        "code": "EXTRA_SUBJECTS",
                        "detail": f"More than 9 subjects found in day: {all_subjects}",
                    })
                    break
                
                period_info = TEACHING_PERIODS[i] if i < len(TEACHING_PERIODS) else None
                if not period_info:
                    break
                
                assignment = TimetableAssignment(
                    teacher=teacher,
                    day=day_name,
                    period_index=period_idx,
                    period_label=period_info["label"],
                    period_time=period_info["time"],
                    subject=subject,
                    classes=all_classes,  # approximate - classes not perfectly aligned
                    source_page=page,
                    source_side=side,
                    parse_evidence=f"y={day_rows[0]['y'] if day_rows else '?'} | subjects={all_subjects}",
                    parse_status="extracted" if len(all_subjects) > 0 else "ambiguous",
                )
                assignments.append(assignment)
            
            # Check for free slots (periods with no assignment)
            if len(all_subjects) < 9:
                for period_idx in range(len(all_subjects) + 1, 10):
                    period_info = TEACHING_PERIODS[period_idx - 1] if period_idx - 1 < len(TEACHING_PERIODS) else None
                    if period_info:
                        free_slots.append(FreeSlot(
                            teacher=teacher,
                            day=day_name,
                            period_index=period_idx,
                            period_label=period_info["label"],
                            period_time=period_info["time"],
                            source_page=page,
                            note="No subject assignment extracted — likely free period",
                        ))
        else:
            # No subjects found — entirely free day for this teacher?
            for period_info in TEACHING_PERIODS:
                free_slots.append(FreeSlot(
                    teacher=teacher,
                    day=day_name,
                    period_index=period_info["index"],
                    period_label=period_info["label"],
                    period_time=period_info["time"],
                    source_page=page,
                    note="No subjects found in day block — entire day appears free",
                ))

    return assignments, free_slots, anomalies


def is_subject_code(token: str) -> bool:
    """Heuristic: is this token a subject code?"""
    # Subject codes: all caps, 2-10 chars, may contain / & _
    if not token:
        return False
    # Known multi-word subjects merged: "Media/Tamil", "ICT/HPE", "Com/Civics"
    # Pure abbreviations: TAM, ENG, SCI, MAT, ISL, etc.
    # Class names could be: 10A, 11B, 12Arts, 13Commerce, 13 Years, 2, 3...
    if re.match(r"^\d+[A-Za-z]*$", token):
        return False  # Class name
    if token in {"Mo", "Tu", "We", "Th", "Fr", "Interval"}:
        return False  # Day or interval
    if re.match(r"^\d+:\d+$", token):
        return False  # Time
    if token in {"Teacher", "aSc", "Timetables", "Timetable", "generated", "BT/BC/KANKEYANODAI"}:
        return False  # Header
    # Subjects are typically ≥2 chars, contain only letters/slash/ampersand/dot/space
    if re.match(r"^[A-Za-z][A-Za-z0-9/&.\-_ ]+$", token) and len(token) >= 2:
        # Check it's not a pure class name
        if not re.match(r"^\d", token):
            return True
    return False


def is_class_name(token: str) -> bool:
    """Heuristic: is this token a class name?"""
    if not token:
        return False
    # Class names: start with digit, possibly followed by A/B/Arts/Commerce/Years
    if re.match(r"^\d+[A-Za-z]*$", token):
        return True
    # "13 Years" gets split into "13" and "Years" - handle
    if token in {"Years", "Arts", "Commerce", "erce"}:  # "erce" = truncated "Commerce"
        return True
    return False


# ---------------------------------------------------------------------------
# Cross-reference against workload data
# ---------------------------------------------------------------------------

def load_workloads(path: Path) -> list[dict]:
    """Load workload rows from xlsx for cross-checking."""
    from zipfile import ZipFile
    from xml.etree import ElementTree
    import re as _re
    
    if not path.exists():
        return []
    
    workloads = []
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    
    with ZipFile(path) as zf:
        # Find shared strings
        shared_strings = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_root = ElementTree.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root.findall(f".//{{{ns}}}si"):
                texts = [t.text or "" for t in si.findall(f".//{{{ns}}}t")]
                shared_strings.append("".join(texts))
        
        # Find Workloads sheet
        wb_xml = zf.read("xl/workbook.xml")
        wb_root = ElementTree.fromstring(wb_xml)
        ns_r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        rel_xml = zf.read("xl/_rels/workbook.xml.rels")
        rel_root = ElementTree.fromstring(rel_xml)
        rid_to_target = {r.get("Id"): r.get("Target") for r in rel_root}
        
        sheets_el = wb_root.find(f"{{{ns}}}sheets")
        for sh in (sheets_el or []):
            if sh.get("name") == "Workloads":
                rid = sh.get(f"{{{ns_r}}}id")
                target = rid_to_target.get(rid, "")
                sheet_path = f"xl/worksheets/{target.split('/')[-1]}"
                
                sh_root = ElementTree.fromstring(zf.read(sheet_path))
                header_row = True
                for row_el in sh_root.findall(f".//{{{ns}}}row"):
                    row_vals = {}
                    for cell_el in row_el.findall(f"{{{ns}}}c"):
                        ref = cell_el.get("r", "")
                        t = cell_el.get("t", "")
                        v_el = cell_el.find(f"{{{ns}}}v")
                        is_el = cell_el.find(f".//{{{ns}}}t")
                        col_m = _re.match(r"([A-Z]+)", ref)
                        if not col_m:
                            continue
                        col = col_m.group(1)
                        value = ""
                        if t == "s" and v_el is not None:
                            value = shared_strings[int(v_el.text)]
                        elif t == "inlineStr" and is_el is not None:
                            value = is_el.text or ""
                        elif v_el is not None:
                            value = v_el.text or ""
                        row_vals[col] = value
                    
                    if header_row:
                        header_row = False
                        continue
                    if row_vals:
                        workloads.append({
                            "teacher": row_vals.get("A", ""),
                            "class_name": row_vals.get("B", ""),
                            "subject": row_vals.get("C", ""),
                            "periods": int(row_vals.get("D", 0)) if row_vals.get("D", "").isdigit() else 0,
                        })
    
    return workloads


def cross_check(
    assignments: list[TimetableAssignment],
    workloads: list[dict],
) -> list[dict]:
    """Cross-check PDF assignments against workload data."""
    findings = []
    
    # Build workload lookup
    workload_set: set[tuple[str, str]] = set()
    for wl in workloads:
        workload_set.add((wl["teacher"].upper(), wl["subject"].upper()))
    
    # Build assignment counts
    from collections import Counter
    teacher_subject_counts: Counter = Counter()
    for a in assignments:
        teacher_subject_counts[(a.teacher.upper(), a.subject.upper())] += 1
    
    # Check assignments not in workload
    for (teacher, subject), count in teacher_subject_counts.items():
        if (teacher, subject) not in workload_set and subject not in {"INTERVAL", "FREE"}:
            findings.append({
                "code": "ASSIGNMENT_NOT_IN_WORKLOAD",
                "teacher": teacher,
                "subject": subject,
                "pdf_count": count,
                "detail": "Subject found in PDF timetable but not in workload data",
            })
    
    # Check unresolved teachers in PDF
    pdf_teachers = {a.teacher for a in assignments}
    for t in pdf_teachers:
        if t.lower() == "sinhala teacher":
            findings.append({
                "code": "UNRESOLVED_TEACHER_IN_PDF",
                "teacher": t,
                "detail": "Unresolved placeholder teacher appears in PDF timetable",
            })
    
    return findings


# ---------------------------------------------------------------------------
# Main analysis
# ---------------------------------------------------------------------------

def run_analysis() -> dict[str, Any]:
    """Run the complete Phase 1D analysis. Returns structured report dict."""
    
    # 1. Hash the PDF
    pdf_sha256 = compute_pdf_sha256(PDF_PATH)
    
    # 2. Parse the raw extraction
    extraction_path = Path(__file__).parents[1] / "reports" / "pdf_text_extraction_full.txt"
    if not extraction_path.exists():
        return {
            "error": "Raw extraction file not found. Run pdf_definitive_extractor.py first.",
            "extraction_path": str(extraction_path),
        }
    
    pages = parse_extraction_file(extraction_path)
    
    # 3. Extract teacher timetables
    assignments, free_slots, anomalies = extract_teacher_timetables(pages)
    
    # 4. Load workloads for cross-checking
    workloads = load_workloads(WORKLOAD_XLSX_PATH)
    cross_check_findings = cross_check(assignments, workloads)
    
    # 5. Build statistics
    teachers_found = sorted({a.teacher for a in assignments})
    subjects_found = sorted({a.subject for a in assignments})
    
    from collections import Counter
    assignments_per_teacher: Counter = Counter(a.teacher for a in assignments)
    free_per_teacher: Counter = Counter(f.teacher for f in free_slots)
    
    # 6. Detect teacher conflicts (same teacher, same day, same period)
    conflicts = []
    seen: dict[tuple, TimetableAssignment] = {}
    for a in assignments:
        key = (a.teacher, a.day, a.period_index)
        if key in seen:
            conflicts.append({
                "code": "DUPLICATE_ASSIGNMENT",
                "teacher": a.teacher,
                "day": a.day,
                "period": a.period_label,
                "subjects": [seen[key].subject, a.subject],
                "detail": "Same teacher assigned to multiple subjects in same period",
            })
        else:
            seen[key] = a
    
    return {
        "metadata": {
            "source_pdf": str(PDF_PATH),
            "source_pdf_sha256": pdf_sha256,
            "workload_xlsx": str(WORKLOAD_XLSX_PATH),
            "extraction_file": str(extraction_path),
            "analysis_phase": "1D",
            "school": "BT/BC Kankeyanodai Al Aqsha M.V.",
            "timetable_generated": "5/14/2026",
            "pages_analyzed": len(pages),
            "total_tokens_processed": sum(len(rows) for rows in pages.values()),
        },
        "summary": {
            "teachers_found_in_pdf": len(teachers_found),
            "teachers_in_workload": len({w["teacher"] for w in workloads}),
            "total_assignments_extracted": len(assignments),
            "total_free_slots_identified": len(free_slots),
            "total_anomalies": len(anomalies),
            "total_conflicts": len(conflicts),
            "cross_check_findings": len(cross_check_findings),
        },
        "teachers": teachers_found,
        "subjects_found_in_pdf": subjects_found,
        "assignments_per_teacher": dict(assignments_per_teacher),
        "free_slots_per_teacher": dict(free_per_teacher),
        "anomalies": anomalies,
        "conflicts": conflicts,
        "cross_check": cross_check_findings,
        "assignments": [asdict(a) for a in assignments[:50]],  # first 50 for preview
        "note": f"Full assignments: {len(assignments)}, showing first 50 in this output.",
    }


def main():
    print("Phase 1D: Original Timetable Analysis")
    print(f"PDF: {PDF_PATH}")
    print()
    
    result = run_analysis()
    
    if "error" in result:
        print(f"ERROR: {result['error']}")
        return
    
    # Print summary
    print(f"=== ANALYSIS SUMMARY ===")
    for k, v in result["summary"].items():
        print(f"  {k}: {v}")
    
    print(f"\n=== TEACHERS FOUND IN PDF ({len(result['teachers'])}) ===")
    for t in result["teachers"]:
        count = result["assignments_per_teacher"].get(t, 0)
        free = result["free_slots_per_teacher"].get(t, 0)
        print(f"  {t}: {count} assignments, {free} potential free slots")
    
    print(f"\n=== SUBJECTS FOUND IN PDF ===")
    print(f"  {result['subjects_found_in_pdf']}")
    
    if result["anomalies"]:
        print(f"\n=== ANOMALIES ({len(result['anomalies'])}) ===")
        for a in result["anomalies"][:10]:
            print(f"  [{a['code']}] page={a.get('page')}, teacher={a.get('teacher')}: {a.get('detail')}")
    
    if result["conflicts"]:
        print(f"\n=== CONFLICTS ({len(result['conflicts'])}) ===")
        for c in result["conflicts"][:10]:
            print(f"  [{c['code']}] {c['teacher']} {c['day']} {c['period']}: {c['subjects']}")
    
    if result["cross_check"]:
        print(f"\n=== CROSS-CHECK FINDINGS ({len(result['cross_check'])}) ===")
        for f in result["cross_check"][:10]:
            print(f"  [{f['code']}] {f.get('teacher')}/{f.get('subject')}: {f.get('detail')}")
    
    # Save JSON output
    output_path = Path(__file__).parents[1] / "reports" / "phase1d-timetable-analysis.json"
    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    print(f"\nFull analysis written to: {output_path}")


if __name__ == "__main__":
    main()

