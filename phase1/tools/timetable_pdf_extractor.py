"""Phase 1D: Complete Timetable PDF Extraction and Projection Engine.

Extracts all 34 teacher timetables across 9 pages from the original PDF:
  - Source: phase1/source/original-weekly-teacher-timetable-2026-05-14.pdf
  - Generates verified machine-readable JSON datasets
  - Projects class timetable schedules
  - Detects parallel/bucket lessons and free periods
  - Completely read-only and deterministic

Output files:
  - phase1/reports/original-teacher-timetable-data.json
  - phase1/reports/original-class-timetable-projection.json
  - phase1/reports/phase1d-timetable-summary.json
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from pdf_definitive_extractor import (
    PDF_PATH, load_cmap_for_obj, find_obj_offset_in_raw,
    read_stream_at_offset, decompress, extract_tokens
)

WORKLOAD_XLSX_PATH = Path(__file__).parents[1] / "source" / "original-weekly-teacher-timetable-2026-05-14.pdf.xlsx"
if not WORKLOAD_XLSX_PATH.exists():
    WORKLOAD_XLSX_PATH = Path(__file__).parents[1] / "source" / "2026-class-timetable.xlsx"

REPORTS_DIR = Path(__file__).parents[1] / "reports"

# ---------------------------------------------------------------------------
# Grid Coordinates Calibration (PDF local stream space)
# ---------------------------------------------------------------------------

PERIOD_X_RANGES_LEFT = [
    (1, 55.0, 110.0, "7:40 - 8:25"),
    (2, 110.0, 155.0, "8:25 - 9:05"),
    (3, 155.0, 205.0, "9:05 - 9:45"),
    (4, 205.0, 255.0, "9:45 - 10:25"),
    # Interval at 255..300 ("10:25 - 10:40")
    (5, 300.0, 350.0, "10:40 - 11:20"),
    (6, 350.0, 400.0, "11:20 - 12:00"),
    (7, 400.0, 450.0, "12:00 - 12:40"),
    (8, 450.0, 500.0, "12:40 - 13:20"),
    (9, 500.0, 555.0, "13:20 - 14:00"),
]

PERIOD_X_RANGES_RIGHT = [
    (1, 615.0, 670.0, "7:40 - 8:25"),
    (2, 670.0, 720.0, "8:25 - 9:05"),
    (3, 720.0, 770.0, "9:05 - 9:45"),
    (4, 770.0, 815.0, "9:45 - 10:25"),
    # Interval at 815..860 ("10:25 - 10:40")
    (5, 860.0, 910.0, "10:40 - 11:20"),
    (6, 910.0, 960.0, "11:20 - 12:00"),
    (7, 960.0, 1010.0, "12:00 - 12:40"),
    (8, 1010.0, 1060.0, "12:40 - 13:20"),
    (9, 1060.0, 1115.0, "13:20 - 14:00"),
]

TOP_DAY_Y_RANGES = [
    ("Friday", 715.0, 775.0),
    ("Thursday", 655.0, 715.0),
    ("Wednesday", 595.0, 655.0),
    ("Tuesday", 535.0, 595.0),
    ("Monday", 475.0, 535.0),
]

BOTTOM_DAY_Y_RANGES = [
    ("Friday", 315.0, 375.0),
    ("Thursday", 255.0, 315.0),
    ("Wednesday", 195.0, 255.0),
    ("Tuesday", 135.0, 195.0),
    ("Monday", 75.0, 135.0),
]

PAGE_CONTENT_OBJS = {
    1: 28, 2: 31, 3: 34, 4: 37, 5: 40,
    6: 43, 7: 46, 8: 49, 9: 52
}

DAYS_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

KNOWN_CLASSES = {
    "1", "2", "3", "4", "5", "6A", "6B", "7A", "7B", "8A", "8B",
    "9A", "9B", "10A", "10B", "11A", "11B", "12Arts", "12Commerce",
    "12Comm", "13Arts", "13Commerce", "13Com", "13 Years", "13", "Years",
    "erce"
}

def clean_teacher_name(raw_text: str) -> str:
    return re.sub(r"^Teacher\s+", "", raw_text).strip()


def separate_cell_tokens(tokens_in_cell: list[dict]) -> tuple[list[str], list[str], str]:
    raw_texts = [t["text"] for t in tokens_in_cell]
    evidence = " ".join(raw_texts)
    classes = []
    subjects = []
    
    for tok in tokens_in_cell:
        text = tok["text"].strip()
        if not text:
            continue
        if text in KNOWN_CLASSES or re.match(r"^\d+[A-Za-z]+$", text) or text in {"12Comm", "13Com", "erce"}:
            norm_class = text
            if text in {"12Comm", "erce"}:
                norm_class = "12Commerce"
            elif text == "13Com":
                norm_class = "13Commerce"
            classes.append(norm_class)
        else:
            subjects.append(text)
    
    dedup_classes = list(dict.fromkeys(classes))
    dedup_subjects = list(dict.fromkeys(subjects))
    return dedup_classes, dedup_subjects, evidence


def extract_all_timetables() -> dict[str, Any]:
    raw_bytes = PDF_PATH.read_bytes()
    pdf_sha256 = hashlib.sha256(raw_bytes).hexdigest()

    font_cmaps = {
        "F1": load_cmap_for_obj(raw_bytes, 10),
        "F2": load_cmap_for_obj(raw_bytes, 18),
        "F3": load_cmap_for_obj(raw_bytes, 26),
    }

    teacher_timetables: list[dict[str, Any]] = []
    all_assignments: list[dict[str, Any]] = []
    all_free_slots: list[dict[str, Any]] = []
    anomalies: list[dict[str, Any]] = []

    for page_num in range(1, 10):
        content_obj = PAGE_CONTENT_OBJS[page_num]
        offset = find_obj_offset_in_raw(raw_bytes, content_obj)
        dict_bytes, stream_data = read_stream_at_offset(raw_bytes, offset)
        content = decompress(dict_bytes, stream_data)
        tokens = extract_tokens(content, font_cmaps)

        quadrants = []
        if page_num < 9:
            quadrants.extend([
                ("Top-Left", "left", "top", (400.0, 800.0), (0.0, 560.0)),
                ("Top-Right", "right", "top", (400.0, 800.0), (560.0, 1150.0)),
            ])
        quadrants.extend([
            ("Bottom-Left", "left", "bottom", (0.0, 400.0), (0.0, 560.0)),
            ("Bottom-Right", "right", "bottom", (0.0, 400.0), (560.0, 1150.0)),
        ])

        for quad_name, side, vert_block, (ymin, ymax), (xmin, xmax) in quadrants:
            quad_tokens = [
                t for t in tokens
                if ymin <= t["y"] <= ymax and xmin <= t["x"] <= xmax
            ]

            teacher_name = None
            for t in quad_tokens:
                if "Teacher" in t["text"]:
                    teacher_name = clean_teacher_name(t["text"])
                    break

            if not teacher_name:
                anomalies.append({
                    "page": page_num,
                    "quadrant": quad_name,
                    "code": "MISSING_TEACHER_HEADER",
                    "detail": f"No 'Teacher' token in {quad_name} on page {page_num}",
                })
                continue

            x_ranges = PERIOD_X_RANGES_LEFT if side == "left" else PERIOD_X_RANGES_RIGHT
            y_ranges = TOP_DAY_Y_RANGES if vert_block == "top" else BOTTOM_DAY_Y_RANGES

            cells: dict[tuple[str, int], list[dict]] = {
                (d, p): [] for d, _, _ in y_ranges for p in range(1, 10)
            }

            for t in quad_tokens:
                if t["text"].startswith("BT/BC") or "Timetable" in t["text"] or "Teacher" in t["text"]:
                    continue
                if t["text"] in {"Mo", "Tu", "We", "Th", "Fr", "Interval"}:
                    continue
                if re.match(r"^\d+:\d+", t["text"]):
                    continue

                matched_day = None
                for day_name, d_ymin, d_ymax in y_ranges:
                    if d_ymin <= t["y"] <= d_ymax:
                        matched_day = day_name
                        break

                matched_period = None
                for p_idx, p_xmin, p_xmax, _ in x_ranges:
                    if p_xmin <= t["x"] <= p_xmax:
                        matched_period = p_idx
                        break

                if matched_day and matched_period:
                    cells[(matched_day, matched_period)].append(t)

            weekly_schedule: dict[str, list[dict[str, Any]]] = {d: [] for d in DAYS_ORDER}
            occupied_count = 0
            free_count = 0

            for day_name in DAYS_ORDER:
                for period_idx in range(1, 10):
                    period_info = next(p for p in x_ranges if p[0] == period_idx)
                    period_time = period_info[3]
                    period_tokens = cells.get((day_name, period_idx), [])

                    if not period_tokens:
                        slot = {
                            "teacher": teacher_name,
                            "day": day_name,
                            "period_index": period_idx,
                            "period_label": f"P{period_idx}",
                            "period_time": period_time,
                            "status": "FREE",
                            "category": "BLANK",
                            "source_page": page_num,
                            "source_quadrant": quad_name,
                        }
                        weekly_schedule[day_name].append(slot)
                        all_free_slots.append(slot)
                        free_count += 1
                    else:
                        classes, subjects, evidence = separate_cell_tokens(period_tokens)
                        is_group = len(subjects) > 1 or len(classes) > 1 or any("/" in s for s in subjects)
                        
                        assignment = {
                            "teacher": teacher_name,
                            "day": day_name,
                            "period_index": period_idx,
                            "period_label": f"P{period_idx}",
                            "period_time": period_time,
                            "status": "OCCUPIED",
                            "category": "ASSIGNED",
                            "classes": classes,
                            "subjects": subjects,
                            "is_group_or_parallel": is_group,
                            "raw_evidence": evidence,
                            "source_page": page_num,
                            "source_quadrant": quad_name,
                            "token_count": len(period_tokens),
                        }
                        weekly_schedule[day_name].append(assignment)
                        all_assignments.append(assignment)
                        occupied_count += 1

            teacher_timetables.append({
                "teacher_name": teacher_name,
                "source_page": page_num,
                "source_quadrant": quad_name,
                "occupied_periods": occupied_count,
                "free_periods": free_count,
                "total_periods": occupied_count + free_count,
                "weekly_schedule": weekly_schedule,
            })

    class_timetables = project_class_timetables(all_assignments)
    conflicts = detect_conflicts(all_assignments)

    return {
        "metadata": {
            "source_pdf": str(PDF_PATH),
            "source_pdf_sha256": pdf_sha256,
            "school_title": "BT/BC Kankeyanodai Al Aqsha M.V.",
            "timetable_generated_date": "5/14/2026",
            "total_pages": 9,
            "total_teachers_extracted": len(teacher_timetables),
            "total_occupied_periods": len(all_assignments),
            "total_free_periods": len(all_free_slots),
            "total_slots": len(all_assignments) + len(all_free_slots),
            "total_assigned": len(all_assignments),
            "total_explicit_free": 0,
            "total_blank": len(all_free_slots),
            "total_unreadable": 0,
            "total_classes_projected": len(class_timetables),
            "total_teacher_conflicts": len(conflicts),
        },
        "teachers": teacher_timetables,
        "class_projection": class_timetables,
        "all_assignments": all_assignments,
        "all_free_slots": all_free_slots,
        "conflicts": conflicts,
        "anomalies": anomalies,
    }


def project_class_timetables(assignments: list[dict[str, Any]]) -> dict[str, Any]:
    class_slots = defaultdict(lambda: defaultdict(list))
    all_classes = set()

    for a in assignments:
        for c in a["classes"]:
            if c:
                all_classes.add(c)
                class_slots[c][(a["day"], a["period_index"])].append({
                    "teacher": a["teacher"],
                    "subjects": a["subjects"],
                    "period_label": a["period_label"],
                    "period_time": a["period_time"],
                    "raw_evidence": a["raw_evidence"],
                    "source_page": a["source_page"],
                    "source_quadrant": a["source_quadrant"],
                })

    projected = {}
    for c in sorted(all_classes):
        weekly = {d: [] for d in DAYS_ORDER}
        occupied_count = 0
        free_count = 0

        for day in DAYS_ORDER:
            for p in range(1, 10):
                lessons = class_slots[c].get((day, p), [])
                if not lessons:
                    weekly[day].append({
                        "period_index": p,
                        "period_label": f"P{p}",
                        "status": "FREE",
                        "lessons": [],
                    })
                    free_count += 1
                else:
                    weekly[day].append({
                        "period_index": p,
                        "period_label": f"P{p}",
                        "status": "OCCUPIED",
                        "is_parallel": len(lessons) > 1,
                        "lessons": lessons,
                    })
                    occupied_count += 1

        projected[c] = {
            "class_name": c,
            "occupied_periods": occupied_count,
            "free_periods": free_count,
            "total_periods": occupied_count + free_count,
            "weekly_schedule": weekly,
        }

    return projected


def detect_conflicts(assignments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    teacher_slots = defaultdict(list)
    conflicts = []

    for a in assignments:
        key = (a["teacher"], a["day"], a["period_index"])
        teacher_slots[key].append(a)

    for (t, d, p), items in teacher_slots.items():
        if len(items) > 1:
            conflicts.append({
                "teacher": t,
                "day": d,
                "period": p,
                "assignments": items,
            })

    return conflicts


def export_reports():
    data = extract_all_timetables()
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    teacher_file = REPORTS_DIR / "original-teacher-timetable-data.json"
    teacher_file.write_text(json.dumps({
        "metadata": data["metadata"],
        "teachers": data["teachers"],
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    class_file = REPORTS_DIR / "original-class-timetable-projection.json"
    class_file.write_text(json.dumps({
        "metadata": data["metadata"],
        "classes": data["class_projection"],
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    summary_file = REPORTS_DIR / "phase1d-timetable-summary.json"
    summary_file.write_text(json.dumps({
        "metadata": data["metadata"],
        "teacher_occupancy": [
            {
                "teacher_name": t["teacher_name"],
                "source_page": t["source_page"],
                "source_quadrant": t["source_quadrant"],
                "occupied_periods": t["occupied_periods"],
                "free_periods": t["free_periods"],
                "total_periods": t["total_periods"],
            }
            for t in data["teachers"]
        ],
        "class_occupancy": [
            {
                "class_name": c_data["class_name"],
                "occupied_periods": c_data["occupied_periods"],
                "free_periods": c_data["free_periods"],
                "total_periods": c_data["total_periods"],
            }
            for c_data in data["class_projection"].values()
        ],
        "conflicts": data["conflicts"],
        "anomalies": data["anomalies"],
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Exported:\n  {teacher_file}\n  {class_file}\n  {summary_file}")
    return data


if __name__ == "__main__":
    export_reports()
