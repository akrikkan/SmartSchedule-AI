"""Complete corrected PDF text extractor with correct font→CMap mapping.

Font mapping (from PDF structure):
  F1 (obj 11) → ToUnicode obj 10 (56 entries: digits, punct, uppercase A-Z subset)
  F2 (obj 19) → ToUnicode obj 18 (12 entries: ST, abceilmst)
  F3 (obj 27) → ToUnicode obj 26 (45 entries: uppercase letters, &./)

This is the definitive extraction tool for Phase 1D.
Output: phase1/reports/pdf_text_extraction_full.txt
"""

import re
import zlib
from collections import defaultdict
from pathlib import Path

PDF_PATH = Path(__file__).parents[1] / "source" / "original-weekly-teacher-timetable-2026-05-14.pdf"
OUTPUT_PATH = Path(__file__).parents[1] / "reports" / "pdf_text_extraction_full.txt"


def find_obj_offset_in_raw(raw: bytes, obj_num: int) -> int | None:
    """Find the byte offset where 'N 0 obj' begins."""
    pattern = re.compile(rf"(?<!\d){obj_num} 0 obj".encode())
    m = pattern.search(raw)
    return m.start() if m else None


def read_stream_at_offset(raw: bytes, offset: int) -> tuple[bytes, bytes | None]:
    """Read a PDF object at given offset. Returns (header_bytes, stream_bytes|None)."""
    pos = offset
    # Skip 'N G obj'
    obj_header = re.match(rb"\d+ \d+ obj\s*", raw[pos:pos+30])
    if obj_header:
        pos += obj_header.end()

    # Find '>>' end of dict
    depth = 0
    dict_start = pos
    i = pos
    while i < len(raw):
        if raw[i:i+2] == b"<<":
            depth += 1
            i += 2
        elif raw[i:i+2] == b">>":
            depth -= 1
            i += 2
            if depth == 0:
                break
        else:
            i += 1
    dict_end = i
    dict_bytes = raw[dict_start:dict_end]

    # Check for stream
    after = raw[dict_end:dict_end+15]
    stream_m = re.match(rb"\s*stream\r?\n", after)
    if not stream_m:
        return dict_bytes, None

    stream_start = dict_end + stream_m.end()

    # Get /Length from dict
    length_m = re.search(rb"/Length\s+(\d+)", dict_bytes)
    if length_m:
        length = int(length_m.group(1))
        stream_data = raw[stream_start:stream_start + length]
    else:
        end = raw.find(b"\nendstream", stream_start)
        stream_data = raw[stream_start:end]

    return dict_bytes, stream_data


def decompress(dict_bytes: bytes, stream_data: bytes) -> bytes:
    fl_m = re.search(rb"/Filter\s*(/\w+|\[.*?\])", dict_bytes)
    if not fl_m:
        return stream_data
    fl = fl_m.group(1).decode("latin-1")
    if "FlateDecode" in fl or "Flate" in fl:
        try:
            return zlib.decompress(stream_data)
        except Exception:
            return zlib.decompress(stream_data, -15)
    return stream_data


def parse_cmap(cmap_text: str) -> dict[int, str]:
    table: dict[int, str] = {}
    for block in re.finditer(r"beginbfchar\s+(.*?)\s+endbfchar", cmap_text, re.DOTALL):
        for m in re.finditer(r"<([0-9A-Fa-f]+)>\s+<([0-9A-Fa-f]+)>", block.group(1)):
            src = int(m.group(1), 16)
            try:
                table[src] = bytes.fromhex(m.group(2)).decode("utf-16-be")
            except Exception:
                try:
                    table[src] = chr(int(m.group(2), 16))
                except Exception:
                    pass
    for block in re.finditer(r"beginbfrange\s+(.*?)\s+endbfrange", cmap_text, re.DOTALL):
        for m in re.finditer(
            r"<([0-9A-Fa-f]+)>\s+<([0-9A-Fa-f]+)>\s+<([0-9A-Fa-f]+)>",
            block.group(1)
        ):
            start, end, dst = int(m.group(1), 16), int(m.group(2), 16), int(m.group(3), 16)
            for i in range(end - start + 1):
                try:
                    table[start + i] = chr(dst + i)
                except Exception:
                    pass
    return table


def load_cmap_for_obj(raw: bytes, obj_num: int) -> dict[int, str]:
    offset = find_obj_offset_in_raw(raw, obj_num)
    if offset is None:
        return {}
    dict_bytes, stream_data = read_stream_at_offset(raw, offset)
    if stream_data is not None:
        try:
            data = decompress(dict_bytes, stream_data)
        except Exception:
            data = stream_data
        text = data.decode("latin-1", errors="replace")
    else:
        end = raw.find(b"endobj", offset)
        text = raw[offset:end].decode("latin-1", errors="replace")
    return parse_cmap(text)


def decode_hex_gids(hex_str: str, cmap: dict[int, str]) -> str:
    clean = re.sub(r"\s+", "", hex_str)
    result = []
    i = 0
    while i + 3 < len(clean):
        gid = int(clean[i:i+4], 16)
        result.append(cmap.get(gid, ""))
        i += 4
    return "".join(result)


def extract_tokens(content: bytes, font_cmaps: dict[str, dict[int, str]]) -> list[dict]:
    text = content.decode("latin-1", errors="replace")

    # Join multi-line TJ arrays
    lines = []
    current = ""
    depth = 0
    for ch in text:
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
        if ch == "\n" and depth == 0:
            lines.append(current.strip())
            current = ""
        else:
            current += ch
    if current.strip():
        lines.append(current.strip())

    tokens = []
    cur_x, cur_y = 0.0, 0.0
    cur_font = "F3"  # default to the most common font
    in_bt = False

    for line in lines:
        if not line:
            continue
        if line == "BT":
            in_bt = True
            continue
        if line == "ET":
            in_bt = False
            continue
        if not in_bt:
            continue

        # Tf: font selection
        m = re.match(r"^/(F\d+)\s+([\d.]+)\s+Tf$", line)
        if m:
            cur_font = m.group(1)
            continue

        # Tm: absolute position
        m = re.match(
            r"^([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+Tm$",
            line
        )
        if m:
            cur_x, cur_y = float(m.group(5)), float(m.group(6))
            continue

        # Td / TD: relative move
        m = re.match(r"^([-\d.]+)\s+([-\d.]+)\s+T[dD]$", line)
        if m:
            cur_x += float(m.group(1))
            cur_y += float(m.group(2))
            continue

        # TJ: array of hex strings with kern values
        m = re.match(r"^\[(.+)\]\s+TJ$", line, re.DOTALL)
        if m:
            tj = m.group(1)
            cmap = font_cmaps.get(cur_font, {})
            combined = ""
            # Extract spacing info to detect word breaks
            # Negative kern > some threshold means extra space
            last_end = 0
            full_tj = tj

            # Build combined text, treating large negative kern values as spaces
            prev_was_string = False
            combined = ""
            for item_m in re.finditer(r"<([0-9A-Fa-f\s]+)>|([-\d.]+)", full_tj):
                if item_m.group(1) is not None:
                    # Hex string
                    decoded = decode_hex_gids(item_m.group(1), cmap)
                    combined += decoded
                    prev_was_string = True
                else:
                    # Kern value: large negative = space between words
                    kern = float(item_m.group(2))
                    if kern < -100 and prev_was_string:
                        combined += " "
                    prev_was_string = False

            if combined.strip():
                tokens.append({
                    "text": combined.strip(),
                    "x": round(cur_x, 2),
                    "y": round(cur_y, 2),
                    "font": cur_font,
                })
            continue

        # Tj: single hex string
        m = re.match(r"^<([0-9A-Fa-f\s]+)>\s+Tj$", line)
        if m:
            cmap = font_cmaps.get(cur_font, {})
            decoded = decode_hex_gids(m.group(1), cmap)
            if decoded.strip():
                tokens.append({
                    "text": decoded.strip(),
                    "x": round(cur_x, 2),
                    "y": round(cur_y, 2),
                    "font": cur_font,
                })
            continue

    return tokens


def group_rows(tokens: list[dict], y_tol: float = 4.0) -> list[list[dict]]:
    if not tokens:
        return []
    srt = sorted(tokens, key=lambda t: (-t["y"], t["x"]))
    rows, cur = [], [srt[0]]
    last_y = srt[0]["y"]
    for tok in srt[1:]:
        if abs(tok["y"] - last_y) <= y_tol:
            cur.append(tok)
        else:
            rows.append(sorted(cur, key=lambda t: t["x"]))
            cur = [tok]
            last_y = tok["y"]
    rows.append(sorted(cur, key=lambda t: t["x"]))
    return rows


def build_row_text(row: list[dict]) -> str:
    """Build readable row text with column separators based on X gaps."""
    if not row:
        return ""
    parts = []
    last_x = row[0]["x"]
    for i, tok in enumerate(row):
        if i > 0:
            gap = tok["x"] - last_x
            if gap > 50:
                parts.append("  |  ")
            elif gap > 15:
                parts.append(" ")
        parts.append(tok["text"])
        last_x = tok["x"]
    return "".join(parts)


def main():
    print(f"Reading: {PDF_PATH}")
    raw = PDF_PATH.read_bytes()

    # Load font CMaps with correct object numbers
    print("Loading font CMaps...")
    font_cmaps = {
        "F1": load_cmap_for_obj(raw, 10),  # F1 obj 11 -> ToUnicode obj 10
        "F2": load_cmap_for_obj(raw, 18),  # F2 obj 19 -> ToUnicode obj 18
        "F3": load_cmap_for_obj(raw, 26),  # F3 obj 27 -> ToUnicode obj 26
    }

    for fname, cmap in font_cmaps.items():
        print(f"  {fname}: {len(cmap)} entries, "
              f"chars: {''.join(sorted(set(cmap.values())))!r}")

    # Page content objects: pages at 3,30,33,36,39,42,45,48,51
    # Content at: 28,31,34,37,40,43,46,49,52
    page_content_map = {
        1: 28, 2: 31, 3: 34, 4: 37, 5: 40,
        6: 43, 7: 46, 8: 49, 9: 52
    }

    all_pages: list[str] = []

    for page_num in range(1, 10):
        content_obj = page_content_map[page_num]
        offset = find_obj_offset_in_raw(raw, content_obj)
        if offset is None:
            print(f"Page {page_num}: obj {content_obj} not found")
            continue

        dict_bytes, stream_data = read_stream_at_offset(raw, offset)
        if stream_data is None:
            print(f"Page {page_num}: obj {content_obj} has no stream")
            continue

        try:
            content = decompress(dict_bytes, stream_data)
        except Exception as e:
            print(f"Page {page_num}: decompress error: {e}")
            continue

        tokens = extract_tokens(content, font_cmaps)
        # Filter out the spuriously high y-coordinates (header/footer artifacts at y>500)
        # Keep tokens in the actual page coordinate range
        # Actually the page is 841.92 x 595.32 (landscape A4)
        # But the content stream uses a transform matrix:
        # 0.75 0 0 -0.75 0 595.32 cm → inverted Y, scaled
        # So actual page coords need transformation
        
        rows = group_rows(tokens)

        page_lines = [
            f"\n{'='*70}",
            f"PAGE {page_num}",
            f"{'='*70}",
        ]
        for row in rows:
            y_val = row[0]["y"]
            row_text = build_row_text(row)
            page_lines.append(f"  [y={y_val:7.2f}] {row_text}")

        page_text = "\n".join(page_lines)
        all_pages.append(page_text)

        print(f"Page {page_num} (obj {content_obj}): {len(tokens)} tokens, "
              f"{len(rows)} rows")

        if page_num <= 2:
            print(page_text[:3000])

    full_output = "\n".join(all_pages)
    OUTPUT_PATH.write_text(full_output, encoding="utf-8")
    print(f"\nFull extraction written to: {OUTPUT_PATH} ({OUTPUT_PATH.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()

