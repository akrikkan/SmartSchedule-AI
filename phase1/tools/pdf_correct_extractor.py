"""Correct CIDFont PDF text extractor.

This fixes the CMap parsing: each bfchar entry is exactly:
  <src_2byte_hex> <dst_unicode_hex>

The TJ operator is an array of hex strings and negative kern values.
Each hex string contains 2-byte glyph IDs to be decoded via CMap.

Read-only. Output written to phase1/reports/pdf_text_extraction_full.txt
"""

import re
import zlib
from collections import defaultdict
from pathlib import Path

PDF_PATH = Path(__file__).parents[1] / "source" / "original-weekly-teacher-timetable-2026-05-14.pdf"
OUTPUT_PATH = Path(__file__).parents[1] / "reports" / "pdf_text_extraction_full.txt"


def decompress(data: bytes) -> bytes:
    try:
        return zlib.decompress(data)
    except Exception:
        return zlib.decompress(data, -15)


def find_all_objects(raw: bytes):
    """Find stream and non-stream objects."""
    streams = {}
    pattern = re.compile(
        rb"(\d+)\s+\d+\s+obj\s*(.*?)\s*stream\r?\n(.*?)\r?\nendstream",
        re.DOTALL
    )
    for m in pattern.finditer(raw):
        num = int(m.group(1))
        streams[num] = (m.group(2), m.group(3))
    return streams


def parse_cmap_correct(cmap_text: str) -> dict[int, str]:
    """Parse a ToUnicode CMap correctly.
    
    bfchar syntax: <src> <dst>
    where src is 2-byte hex glyph ID, dst is 4-byte hex UTF-16BE.
    """
    table: dict[int, str] = {}

    # Find beginbfchar...endbfchar blocks
    for block in re.finditer(r"beginbfchar\s+(.*?)\s+endbfchar", cmap_text, re.DOTALL):
        entries = block.group(1)
        # Each entry: <SSSS> <DDDD>
        for m in re.finditer(r"<([0-9A-Fa-f]+)>\s+<([0-9A-Fa-f]+)>", entries):
            src_hex = m.group(1)
            dst_hex = m.group(2)
            try:
                src_id = int(src_hex, 16)
                # Destination is UTF-16BE or direct Unicode codepoint
                dst_bytes = bytes.fromhex(dst_hex.zfill(4))
                if len(dst_bytes) == 2:
                    char = dst_bytes.decode("utf-16-be")
                elif len(dst_bytes) == 4:
                    # Supplementary plane
                    char = dst_bytes.decode("utf-16-be")
                else:
                    char = chr(int(dst_hex, 16))
                table[src_id] = char
            except Exception:
                pass

    # Find beginbfrange...endbfrange blocks
    for block in re.finditer(r"beginbfrange\s+(.*?)\s+endbfrange", cmap_text, re.DOTALL):
        entries = block.group(1)
        for m in re.finditer(
            r"<([0-9A-Fa-f]+)>\s+<([0-9A-Fa-f]+)>\s+<([0-9A-Fa-f]+)>", entries
        ):
            start_hex, end_hex, dst_hex = m.group(1), m.group(2), m.group(3)
            try:
                start = int(start_hex, 16)
                end = int(end_hex, 16)
                dst = int(dst_hex, 16)
                for i in range(end - start + 1):
                    table[start + i] = chr(dst + i)
            except Exception:
                pass

    return table


def decode_hex_string(hex_str: str, cmap: dict[int, str]) -> str:
    """Decode a hex string from TJ array using the CMap.
    
    Each 2 hex digits = 1 byte; pairs of bytes = 1 glyph ID.
    """
    # Clean whitespace
    clean = re.sub(r"\s+", "", hex_str)
    result = []
    # 2-byte glyph IDs: 4 hex chars each
    i = 0
    while i + 3 < len(clean):
        gid_hex = clean[i:i+4]
        try:
            gid = int(gid_hex, 16)
            char = cmap.get(gid, "")
            if char:
                result.append(char)
        except ValueError:
            pass
        i += 4
    return "".join(result)


def extract_page_text(content: bytes, cmaps: dict[str, dict[int, str]]) -> list[dict]:
    """Extract text with positions from a page content stream."""
    text = content.decode("latin-1", errors="replace")

    tokens = []
    cur_x, cur_y = 0.0, 0.0
    cur_font = "F1"  # default
    cur_size = 10.0
    in_bt = False

    lines = text.split("\n")
    for line in lines:
        line = line.strip()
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

        # Tf: set font
        m = re.match(r"^/(\w+)\s+([\d.]+)\s+Tf$", line)
        if m:
            cur_font = m.group(1)
            cur_size = float(m.group(2))
            continue

        # Tm: text matrix (a b c d e f Tm) — absolute position
        m = re.match(
            r"^([-+]?[\d.]+)\s+([-+]?[\d.]+)\s+([-+]?[\d.]+)\s+"
            r"([-+]?[\d.]+)\s+([-+]?[\d.]+)\s+([-+]?[\d.]+)\s+Tm$",
            line
        )
        if m:
            cur_x = float(m.group(5))
            cur_y = float(m.group(6))
            continue

        # Td / TD: relative move
        m = re.match(r"^([-+]?[\d.]+)\s+([-+]?[\d.]+)\s+T[dD]$", line)
        if m:
            cur_x += float(m.group(1))
            cur_y += float(m.group(2))
            continue

        # TJ operator: [ ... ] TJ
        m = re.match(r"^\[(.+)\]\s+TJ$", line, re.DOTALL)
        if m:
            tj_content = m.group(1)
            cmap = cmaps.get(cur_font, {})

            # Extract all hex strings from the TJ array
            combined = ""
            # TJ array contains alternating: hex strings <...> and kern values
            for part_m in re.finditer(r"<([0-9A-Fa-f\s]+)>", tj_content):
                hex_data = part_m.group(1)
                decoded = decode_hex_string(hex_data, cmap)
                combined += decoded

            if combined.strip():
                tokens.append({
                    "text": combined,
                    "x": round(cur_x, 2),
                    "y": round(cur_y, 2),
                    "font": cur_font,
                    "size": cur_size,
                })
            continue

        # Tj operator: single string
        # Both hex <...> Tj and literal (...) Tj
        m = re.match(r"^<([0-9A-Fa-f\s]+)>\s+Tj$", line)
        if m:
            cmap = cmaps.get(cur_font, {})
            decoded = decode_hex_string(m.group(1), cmap)
            if decoded.strip():
                tokens.append({
                    "text": decoded,
                    "x": round(cur_x, 2),
                    "y": round(cur_y, 2),
                    "font": cur_font,
                    "size": cur_size,
                })
            continue

    return tokens


def group_into_rows(tokens: list[dict], y_tol: float = 4.0) -> list[list[dict]]:
    """Group tokens into approximate rows by Y coordinate."""
    if not tokens:
        return []
    
    sorted_tokens = sorted(tokens, key=lambda t: (-t["y"], t["x"]))
    rows = []
    cur_row = [sorted_tokens[0]]
    last_y = sorted_tokens[0]["y"]
    
    for tok in sorted_tokens[1:]:
        if abs(tok["y"] - last_y) <= y_tol:
            cur_row.append(tok)
            last_y = tok["y"]
        else:
            rows.append(sorted(cur_row, key=lambda t: t["x"]))
            cur_row = [tok]
            last_y = tok["y"]
    
    if cur_row:
        rows.append(sorted(cur_row, key=lambda t: t["x"]))
    
    return rows


def main():
    raw = PDF_PATH.read_bytes()
    objects = find_all_objects(raw)

    # Page structure from non-stream objects
    # Pages: obj 2 /Kids [3, 30, 33, 36, 39, 42, 45, 48, 51]
    # Each page /Contents [obj_id]
    # Resources: obj 29, etc.
    
    # Page objects → their content stream object numbers
    # From the probe: pages 3,30,33,36,39,42,45,48,51 have /Contents [28,...]
    # Content streams: 27(=obj 27 w/ resources?), 28,31,34,37,40,43,46,49,52?
    # Actually from probe: page content in objects 27,29,32,35,38,41,44,47,50
    # Let's find font resources first

    # Parse all ToUnicode CMaps and associate with font names
    # Font definitions: obj 11 (/F1 reference), obj 19 (/F2 reference), obj 27 (/F3 reference)
    # ToUnicode: obj 9 (F1? or F2?), obj 17, obj 53

    # From the content stream we see /F1, /F2, /F3 Tf operators.
    # We need to map font resource names to their ToUnicode CMaps.
    
    # Let's find font resources in page resource dictionaries
    # Page 1 (obj 3) has /Resources 29 0 R
    # But obj 29 is a content stream... Let me check obj 27
    
    # Actually let's read the page objects directly
    raw_text = raw.decode("latin-1", errors="replace")
    
    # Find page objects and their resources
    page_pattern = re.compile(
        r"(\d+)\s+\d+\s+obj\s*<<[^>]*?/Type\s*/Page\b.*?>>",
        re.DOTALL
    )
    
    # Find font references in resource dictionaries
    # Pattern: /Fn << ... /ToUnicode N 0 R ... >>
    # or /Resources << /Font << /F1 11 0 R /F2 19 0 R /F3 27 0 R >> >>

    # Let's find all ToUnicode CMap objects
    tounicode_cmaps = {}  # obj_num → parsed cmap
    for num, (header, stream) in objects.items():
        filters_m = re.search(rb"/Filter\s*(/\w+|\[.*?\])", header)
        filters = []
        if filters_m:
            fl = filters_m.group(1).decode("latin-1")
            if "FlateDecode" in fl or "Flate" in fl:
                filters = ["FlateDecode"]
        
        data = stream
        for fl in filters:
            if "FlateDecode" in fl:
                try:
                    data = decompress(data)
                except Exception:
                    pass
        
        text = data.decode("latin-1", errors="replace")
        if "begincmap" in text and "bfchar" in text:
            cmap = parse_cmap_correct(text)
            if cmap:
                tounicode_cmaps[num] = cmap
                print(f"CMap obj {num}: {len(cmap)} entries")
                # Show first 5 entries
                for gid, char in sorted(list(cmap.items()))[:8]:
                    print(f"  GID {gid:#06x} ({gid}) -> U+{ord(char):04X} ({char!r})")

    print(f"\nTotal CMaps: {len(tounicode_cmaps)}")

    # Find font→CMap mapping from non-stream objects
    # Font objects have /ToUnicode N 0 R
    font_cmap_map: dict[str, dict[int, str]] = {}
    
    # Parse font objects from raw
    font_objects = re.findall(
        r"(\d+)\s+\d+\s+obj\s*<<.*?/Type\s*/Font.*?/ToUnicode\s+(\d+)\s+0\s+R.*?>>",
        raw_text, re.DOTALL
    )
    
    for font_obj_num, tounicode_ref in font_objects:
        tu_num = int(tounicode_ref)
        if tu_num in tounicode_cmaps:
            print(f"Font obj {font_obj_num} uses ToUnicode obj {tu_num}")
    
    # Also look for resource dictionaries with font names
    # /Font << /F1 11 0 R /F2 19 0 R /F3 27 0 R >>
    font_name_map = {}
    for m in re.finditer(r"/Font\s*<<([^>]*?)>>", raw_text):
        inner = m.group(1)
        for fm in re.finditer(r"/(F\d+)\s+(\d+)\s+0\s+R", inner):
            fname = fm.group(1)
            fobj = int(fm.group(2))
            font_name_map[fname] = fobj
    
    print(f"\nFont name → object: {font_name_map}")
    
    # For each font object, find its ToUnicode
    # Font obj 11 /F1, 19 /F2, 27 /F3 (or whichever)
    # ToUnicode refs: search in font objects
    font_to_cmap: dict[str, dict[int, str]] = {}
    for fname, fobj_num in font_name_map.items():
        # Find this font object in raw
        font_obj_m = re.search(
            rf"{fobj_num}\s+\d+\s+obj\s*<<(.*?)>>",
            raw_text, re.DOTALL
        )
        if font_obj_m:
            font_dict = font_obj_m.group(1)
            tu_m = re.search(r"/ToUnicode\s+(\d+)\s+0\s+R", font_dict)
            if tu_m:
                tu_obj = int(tu_m.group(1))
                if tu_obj in tounicode_cmaps:
                    font_to_cmap[fname] = tounicode_cmaps[tu_obj]
                    print(f"  {fname} (obj {fobj_num}) -> ToUnicode obj {tu_obj} ({len(tounicode_cmaps[tu_obj])} entries)")
            else:
                # Check descendant fonts
                desc_m = re.search(r"/DescendantFonts\s*\[\s*<<(.*?)>>\s*\]", font_dict, re.DOTALL)
                if desc_m:
                    desc_dict = desc_m.group(1)
                    # Sometimes ToUnicode is on the Type0 font
                    tu2_m = re.search(r"/ToUnicode\s+(\d+)\s+0\s+R", desc_dict)
                    if tu2_m:
                        tu_obj = int(tu2_m.group(1))
                        if tu_obj in tounicode_cmaps:
                            font_to_cmap[fname] = tounicode_cmaps[tu_obj]

    # Fallback: assign cmaps by font number order
    if not font_to_cmap:
        print("\nWarning: could not map fonts to CMaps via obj refs, using order heuristic")
        sorted_cmap_objs = sorted(tounicode_cmaps.keys())
        sorted_fonts = sorted(font_name_map.keys())
        for i, fname in enumerate(sorted_fonts):
            if i < len(sorted_cmap_objs):
                font_to_cmap[fname] = tounicode_cmaps[sorted_cmap_objs[i]]
                print(f"  Heuristic: {fname} -> CMap obj {sorted_cmap_objs[i]}")

    # Page content stream objects (from probe: 27,29,32,35,38,41,44,47,50)
    # Actually let's find them from the page /Contents refs
    page_content_objs = []
    for m in re.finditer(r"/Contents\s*\[\s*(\d+)\s+0\s+R\s*\]", raw_text):
        page_content_objs.append(int(m.group(1)))
    
    if not page_content_objs:
        # Also try without brackets
        for m in re.finditer(r"/Contents\s+(\d+)\s+0\s+R", raw_text):
            page_content_objs.append(int(m.group(1)))
    
    print(f"\nPage content objects: {page_content_objs}")

    # Extract text from each page
    all_pages_text: list[str] = []
    
    for page_idx, content_obj_num in enumerate(page_content_objs, 1):
        if content_obj_num not in objects:
            print(f"Page {page_idx}: content obj {content_obj_num} not found")
            continue
        
        header, stream = objects[content_obj_num]
        
        # Decompress
        filters_m = re.search(rb"/Filter", header)
        data = stream
        if filters_m:
            try:
                data = decompress(stream)
            except Exception:
                pass
        
        tokens = extract_page_text(data, font_to_cmap)
        print(f"Page {page_idx} (obj {content_obj_num}): {len(tokens)} text tokens")
        
        if not tokens:
            continue
        
        rows = group_into_rows(tokens)
        
        page_lines = [f"\n{'='*70}", f"PAGE {page_idx}", f"{'='*70}"]
        for row in rows:
            y_val = row[0]["y"]
            row_text = "  |  ".join(t["text"] for t in row)
            page_lines.append(f"  [y={y_val:7.2f}] {row_text}")
        
        page_text = "\n".join(page_lines)
        all_pages_text.append(page_text)
        
        # Print first page to console
        if page_idx == 1:
            print(page_text)

    # Write full output
    full_output = "\n".join(all_pages_text)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(full_output, encoding="utf-8")
    print(f"\n\nFull text written to: {OUTPUT_PATH}")
    print(f"Total pages extracted: {len(all_pages_text)}")


if __name__ == "__main__":
    main()

