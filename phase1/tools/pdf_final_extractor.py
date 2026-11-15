"""Final correct PDF text extractor for the teacher timetable PDF.

Uses manual byte-offset parsing to correctly locate each object's stream data.
This handles adjacent streams that confuse regex-based parsers.
Maps fonts F1/F2/F3 to their correct ToUnicode CMaps using PDF xref.

Output: phase1/reports/pdf_text_extraction_full.txt
"""

import re
import zlib
from collections import defaultdict
from pathlib import Path

PDF_PATH = Path(__file__).parents[1] / "source" / "original-weekly-teacher-timetable-2026-05-14.pdf"
OUTPUT_PATH = Path(__file__).parents[1] / "reports" / "pdf_text_extraction_full.txt"


# ---------------------------------------------------------------------------
# 1. Low-level PDF parser using xref table for byte offsets
# ---------------------------------------------------------------------------

def read_xref(raw: bytes) -> dict[int, int]:
    """Parse the xref table to get byte offsets for each object."""
    # Find startxref
    sx_m = re.search(rb"startxref\s+(\d+)\s*%%EOF", raw)
    if not sx_m:
        raise ValueError("Cannot find startxref in PDF")
    xref_offset = int(sx_m.group(1))

    offsets: dict[int, int] = {}
    pos = xref_offset
    # Read 'xref' keyword
    if raw[pos:pos+4] != b"xref":
        # PDF 1.5+ cross-reference stream — handle via linear scan
        return {}

    pos += 4
    # Parse subsections
    while True:
        # Skip whitespace
        while pos < len(raw) and raw[pos:pos+1] in (b" ", b"\t", b"\r", b"\n"):
            pos += 1

        if raw[pos:pos+7] == b"trailer":
            break

        # Read subsection header: start count
        line_end = raw.index(b"\n", pos)
        line = raw[pos:line_end].decode("ascii").strip()
        pos = line_end + 1

        parts = line.split()
        if len(parts) != 2:
            break
        start_obj = int(parts[0])
        count = int(parts[1])

        for i in range(count):
            entry_line = raw[pos:pos+20].decode("ascii", errors="replace")
            pos += 20
            parts2 = entry_line.split()
            if len(parts2) >= 3 and parts2[2] == "n":
                offset = int(parts2[0])
                offsets[start_obj + i] = offset

    return offsets


def get_object_at_offset(raw: bytes, offset: int) -> tuple[bytes, bytes | None]:
    """Read a PDF object at a given byte offset.
    Returns (dict_bytes, stream_bytes_or_None).
    """
    pos = offset
    # Skip object header: N G obj
    m = re.match(rb"\s*\d+\s+\d+\s+obj\s*", raw[pos:pos+30])
    if m:
        pos += m.end()

    # Find the dictionary
    dict_end = raw.find(b">>", pos) + 2
    dict_bytes = raw[pos:dict_end]

    # Check if followed by stream
    after_dict = raw[dict_end:dict_end+20]
    stream_m = re.match(rb"\s*stream\r?\n", after_dict)
    if not stream_m:
        return dict_bytes, None

    stream_start = dict_end + stream_m.end()

    # Get length from dict
    length_m = re.search(rb"/Length\s+(\d+)", dict_bytes)
    if length_m:
        length = int(length_m.group(1))
        stream_data = raw[stream_start:stream_start + length]
    else:
        # Find endstream
        endstream_pos = raw.find(b"endstream", stream_start)
        # Back up past \r\n
        end = endstream_pos
        if raw[end-2:end] == b"\r\n":
            end -= 2
        elif raw[end-1:end] == b"\n":
            end -= 1
        stream_data = raw[stream_start:end]

    return dict_bytes, stream_data


def decompress_stream(dict_bytes: bytes, stream_data: bytes) -> bytes:
    filter_m = re.search(rb"/Filter\s*(/\w+|\[.*?\])", dict_bytes)
    if not filter_m:
        return stream_data
    filter_str = filter_m.group(1).decode("latin-1")
    if "FlateDecode" in filter_str:
        try:
            return zlib.decompress(stream_data)
        except Exception:
            return zlib.decompress(stream_data, -15)
    return stream_data


# ---------------------------------------------------------------------------
# 2. ToUnicode CMap parsing
# ---------------------------------------------------------------------------

def parse_cmap(cmap_text: str) -> dict[int, str]:
    table: dict[int, str] = {}
    for block in re.finditer(r"beginbfchar\s+(.*?)\s+endbfchar", cmap_text, re.DOTALL):
        for m in re.finditer(r"<([0-9A-Fa-f]+)>\s+<([0-9A-Fa-f]+)>", block.group(1)):
            src = int(m.group(1), 16)
            dst_bytes = bytes.fromhex(m.group(2))
            try:
                table[src] = dst_bytes.decode("utf-16-be")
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
            start = int(m.group(1), 16)
            end = int(m.group(2), 16)
            dst = int(m.group(3), 16)
            for i in range(end - start + 1):
                try:
                    table[start + i] = chr(dst + i)
                except Exception:
                    pass
    return table


# ---------------------------------------------------------------------------
# 3. Text extraction from content stream
# ---------------------------------------------------------------------------

def decode_hex_gids(hex_str: str, cmap: dict[int, str]) -> str:
    clean = re.sub(r"\s+", "", hex_str)
    result = []
    i = 0
    while i + 3 < len(clean):
        gid = int(clean[i:i+4], 16)
        char = cmap.get(gid, "")
        result.append(char)
        i += 4
    return "".join(result)


def extract_text_tokens(content: bytes, font_cmaps: dict[str, dict[int, str]]) -> list[dict]:
    text = content.decode("latin-1", errors="replace")
    tokens = []
    cur_x, cur_y = 0.0, 0.0
    cur_font = "F1"
    in_bt = False

    # Process token by token with a simple line-based parser
    # Handle multi-line TJ arrays
    lines = []
    current = ""
    bracket_depth = 0
    for ch in text:
        if ch == "[":
            bracket_depth += 1
            current += ch
        elif ch == "]":
            bracket_depth -= 1
            current += ch
        elif ch == "\n" and bracket_depth == 0:
            lines.append(current.strip())
            current = ""
        else:
            current += ch
    if current.strip():
        lines.append(current.strip())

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

        # Font
        m = re.match(r"^/(F\d+)\s+([\d.]+)\s+Tf$", line)
        if m:
            cur_font = m.group(1)
            continue

        # Tm
        m = re.match(
            r"^([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+Tm$",
            line
        )
        if m:
            cur_x = float(m.group(5))
            cur_y = float(m.group(6))
            continue

        # Td / TD
        m = re.match(r"^([-\d.]+)\s+([-\d.]+)\s+T[dD]$", line)
        if m:
            cur_x += float(m.group(1))
            cur_y += float(m.group(2))
            continue

        # TJ
        m = re.match(r"^\[(.+)\]\s+TJ$", line, re.DOTALL)
        if m:
            tj = m.group(1)
            cmap = font_cmaps.get(cur_font, {})
            combined = ""
            for hex_m in re.finditer(r"<([0-9A-Fa-f\s]+)>", tj):
                combined += decode_hex_gids(hex_m.group(1), cmap)
            if combined.strip():
                tokens.append({"text": combined, "x": round(cur_x, 2), "y": round(cur_y, 2)})
            continue

        # Tj (hex)
        m = re.match(r"^<([0-9A-Fa-f\s]+)>\s+Tj$", line)
        if m:
            cmap = font_cmaps.get(cur_font, {})
            decoded = decode_hex_gids(m.group(1), cmap)
            if decoded.strip():
                tokens.append({"text": decoded, "x": round(cur_x, 2), "y": round(cur_y, 2)})
            continue

    return tokens


# ---------------------------------------------------------------------------
# 4. Layout reconstruction
# ---------------------------------------------------------------------------

def group_rows(tokens: list[dict], y_tol: float = 4.0) -> list[list[dict]]:
    if not tokens:
        return []
    srt = sorted(tokens, key=lambda t: (-t["y"], t["x"]))
    rows, cur = [], [srt[0]]
    last_y = srt[0]["y"]
    for tok in srt[1:]:
        if abs(tok["y"] - last_y) <= y_tol:
            cur.append(tok)
            last_y = tok["y"]
        else:
            rows.append(sorted(cur, key=lambda t: t["x"]))
            cur = [tok]
            last_y = tok["y"]
    rows.append(sorted(cur, key=lambda t: t["x"]))
    return rows


# ---------------------------------------------------------------------------
# 5. Main
# ---------------------------------------------------------------------------

def main():
    print(f"Reading: {PDF_PATH}")
    raw = PDF_PATH.read_bytes()
    raw_text = raw.decode("latin-1", errors="replace")

    # Build xref
    xref = read_xref(raw)
    print(f"xref entries: {len(xref)}")
    if not xref:
        print("Warning: xref not parseable, using object number scan")

    # Find all object offsets (from xref or by scan)
    if not xref:
        for m in re.finditer(rb"(\d+)\s+\d+\s+obj", raw):
            num = int(m.group(1))
            xref[num] = m.start()

    print(f"Object offsets found: {sorted(xref.keys())}")

    # Pages: obj 2 has /Kids [3, 30, 33, 36, 39, 42, 45, 48, 51]
    # Page obj N has /Contents [M 0 R] and /Resources P 0 R
    # Font resources: /Font << /F1 11 0 R /F2 19 0 R /F3 27 0 R >>

    # Parse font → ToUnicode mapping
    # Font objs: 11, 19, 27 (from earlier probe)
    # ToUnicode objs: search in each font obj
    tounicode_objs: dict[int, dict[int, str]] = {}
    for obj_num in sorted(xref.keys()):
        if obj_num not in xref:
            continue
        try:
            dict_bytes, stream_data = get_object_at_offset(raw, xref[obj_num])
        except Exception:
            continue
        
        if stream_data is None:
            continue
        
        try:
            decompressed = decompress_stream(dict_bytes, stream_data)
        except Exception:
            decompressed = stream_data
        
        text = decompressed.decode("latin-1", errors="replace")
        if "begincmap" in text and ("bfchar" in text or "bfrange" in text):
            cmap = parse_cmap(text)
            if cmap:
                tounicode_objs[obj_num] = cmap
                print(f"CMap at obj {obj_num}: {len(cmap)} entries, "
                      f"sample={list(cmap.items())[:3]}")

    # Map font names to CMaps
    # From raw text: /F1 11 0 R /F2 19 0 R /F3 27 0 R
    # Font 11's ToUnicode, Font 19's ToUnicode, Font 27's ToUnicode
    font_name_to_obj = {}
    for m in re.finditer(r"/(F\d+)\s+(\d+)\s+0\s+R", raw_text):
        font_name_to_obj[m.group(1)] = int(m.group(2))
    
    # Deduplicate (keep unique)
    font_name_to_obj = dict(set(font_name_to_obj.items()))
    print(f"\nFont name → obj: {font_name_to_obj}")

    font_cmaps: dict[str, dict[int, str]] = {}
    for fname, fobj in sorted(font_name_to_obj.items()):
        if fobj not in xref:
            continue
        try:
            dict_bytes, _ = get_object_at_offset(raw, xref[fobj])
            dict_text = dict_bytes.decode("latin-1", errors="replace")
            tu_m = re.search(r"/ToUnicode\s+(\d+)\s+0\s+R", dict_text)
            if tu_m:
                tu_obj = int(tu_m.group(1))
                if tu_obj in tounicode_objs:
                    font_cmaps[fname] = tounicode_objs[tu_obj]
                    print(f"  {fname} → ToUnicode obj {tu_obj} ({len(tounicode_objs[tu_obj])} entries)")
        except Exception as e:
            print(f"  {fname}: error reading font obj {fobj}: {e}")

    # Fallback: assign in order
    if not font_cmaps:
        sorted_tu = sorted(tounicode_objs.keys())
        sorted_fonts = sorted(font_name_to_obj.keys())
        for i, fn in enumerate(sorted_fonts):
            if i < len(sorted_tu):
                font_cmaps[fn] = tounicode_objs[sorted_tu[i]]
                print(f"  Fallback: {fn} → CMap obj {sorted_tu[i]}")

    print(f"\nFont CMaps assigned: {list(font_cmaps.keys())}")

    # Page structure: pages 3,30,33,36,39,42,45,48,51
    # Page N /Contents [M 0 R]
    page_obj_nums = []
    kids_m = re.search(r"/Kids\s*\[([^\]]+)\]", raw_text)
    if kids_m:
        for m in re.finditer(r"(\d+)\s+0\s+R", kids_m.group(1)):
            page_obj_nums.append(int(m.group(1)))
    print(f"Page objects: {page_obj_nums}")

    # For each page, find content stream
    all_page_texts = []
    for page_idx, page_obj in enumerate(page_obj_nums, 1):
        if page_obj not in xref:
            print(f"Page {page_idx} (obj {page_obj}): not in xref")
            continue

        try:
            dict_bytes, _ = get_object_at_offset(raw, xref[page_obj])
            dict_text = dict_bytes.decode("latin-1", errors="replace")
        except Exception as e:
            print(f"Page {page_idx} (obj {page_obj}): error: {e}")
            continue

        # Find /Contents [N 0 R]
        contents_m = re.search(r"/Contents\s*\[\s*(\d+)\s+0\s+R\s*\]", dict_text)
        if not contents_m:
            contents_m = re.search(r"/Contents\s+(\d+)\s+0\s+R", dict_text)
        if not contents_m:
            print(f"Page {page_idx}: no /Contents found")
            continue

        content_obj = int(contents_m.group(1))
        print(f"Page {page_idx} (page obj {page_obj}): content obj {content_obj}")

        if content_obj not in xref:
            print(f"  Content obj {content_obj} not in xref!")
            continue

        try:
            cd_bytes, cs_data = get_object_at_offset(raw, xref[content_obj])
        except Exception as e:
            print(f"  Error reading content obj {content_obj}: {e}")
            continue

        if cs_data is None:
            print(f"  Content obj {content_obj} has no stream")
            continue

        try:
            decompressed = decompress_stream(cd_bytes, cs_data)
        except Exception as e:
            print(f"  Decompress error: {e}")
            continue

        tokens = extract_text_tokens(decompressed, font_cmaps)
        print(f"  → {len(tokens)} tokens")

        rows = group_rows(tokens)
        page_lines = [
            f"\n{'='*70}",
            f"PAGE {page_idx}  (page obj {page_obj}, content obj {content_obj})",
            f"{'='*70}",
        ]
        for row in rows:
            y_val = row[0]["y"]
            # Build row text with spacing approximation
            row_parts = []
            last_x = None
            for tok in row:
                if last_x is not None and tok["x"] - last_x > 30:
                    row_parts.append(" | ")
                row_parts.append(tok["text"])
                last_x = tok["x"]
            row_text = "".join(row_parts)
            page_lines.append(f"  [y={y_val:7.2f}] {row_text}")
        
        all_page_texts.append("\n".join(page_lines))

    full_output = "\n".join(all_page_texts)
    OUTPUT_PATH.write_text(full_output, encoding="utf-8")
    print(f"\nFull extraction written to: {OUTPUT_PATH}")
    print(f"File size: {OUTPUT_PATH.stat().st_size:,} bytes")

    # Also print page 1
    if all_page_texts:
        print("\n" + all_page_texts[0][:4000])


if __name__ == "__main__":
    main()

