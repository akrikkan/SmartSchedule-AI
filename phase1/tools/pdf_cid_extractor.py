"""CIDFont-aware PDF text extractor using stdlib only.

The PDF uses CIDFont/Type2 fonts with ToUnicode CMaps. Each character in the
content stream is a 2-byte glyph ID mapped to Unicode via the ToUnicode CMap.
This extractor:
  1. Parses all ToUnicode CMaps to build glyph→char tables.
  2. Decompresses all page content streams.
  3. Extracts text using Tj/TJ operators with the CMap applied.
  4. Reconstructs text with approximate word-level spacing.
  5. Attempts to associate each text token with its X/Y position (Td/Tm).

Read-only: file opened with 'rb'.
"""

import re
import struct
import zlib
from pathlib import Path

PDF_PATH = Path(__file__).parents[1] / "source" / "original-weekly-teacher-timetable-2026-05-14.pdf"
OUTPUT_PATH = Path(__file__).parents[1] / "reports" / "pdf_text_extraction_raw.txt"


# ---------------------------------------------------------------------------
# Step 1: Low-level PDF reader (no external library)
# ---------------------------------------------------------------------------

def read_pdf(path: Path) -> bytes:
    return path.read_bytes()


def find_objects(raw: bytes) -> dict[int, tuple[bytes, bytes]]:
    """Return {obj_num: (header_bytes, stream_bytes)} for every stream object."""
    result = {}
    pattern = re.compile(
        rb"(\d+)\s+\d+\s+obj\s*(.*?)\s*stream\r?\n(.*?)\r?\nendstream",
        re.DOTALL
    )
    for m in pattern.finditer(raw):
        num = int(m.group(1))
        result[num] = (m.group(2), m.group(3))
    return result


def decompress_stream(filters: list[str], data: bytes) -> bytes:
    for fl in filters:
        if "FlateDecode" in fl:
            try:
                data = zlib.decompress(data)
            except Exception:
                data = zlib.decompress(data, -15)
    return data


def get_filters(header: bytes) -> list[str]:
    m = re.search(rb"/Filter\s*(/\w+|\[.*?\])", header)
    if not m:
        return []
    raw = m.group(1).decode()
    return [raw.strip("[]").strip()]


# ---------------------------------------------------------------------------
# Step 2: Parse ToUnicode CMaps → glyph_id → unicode char
# ---------------------------------------------------------------------------

def parse_tounicode(cmap_text: str) -> dict[int, str]:
    """Parse a ToUnicode CMap and return {glyph_id: unicode_string}."""
    table: dict[int, str] = {}

    # bfchar entries: <src_hex> <dst_hex>
    for m in re.finditer(r"<([0-9A-Fa-f]+)>\s+<([0-9A-Fa-f]+)>", cmap_text):
        src = int(m.group(1), 16)
        dst_hex = m.group(2)
        # dst_hex encodes a UTF-16BE codepoint (usually 4 hex digits = 2 bytes)
        try:
            dst_bytes = bytes.fromhex(dst_hex)
            char = dst_bytes.decode("utf-16-be")
            table[src] = char
        except Exception:
            pass

    # bfrange entries: <start> <end> <dst_start>
    for m in re.finditer(
        r"<([0-9A-Fa-f]+)>\s+<([0-9A-Fa-f]+)>\s+<([0-9A-Fa-f]+)>",
        cmap_text
    ):
        start = int(m.group(1), 16)
        end = int(m.group(2), 16)
        dst_start = int(m.group(3), 16)
        for i in range(end - start + 1):
            gid = start + i
            ucp = dst_start + i
            try:
                char = chr(ucp)
                table[gid] = char
            except Exception:
                pass

    return table


# ---------------------------------------------------------------------------
# Step 3: Extract text from content stream with glyph mapping
# ---------------------------------------------------------------------------

def decode_string(s: bytes, cmap: dict[int, str]) -> str:
    """Decode a PDF string (hex or literal) using the CIDFont CMap."""
    result = []
    # Treat as 2-byte glyph IDs
    i = 0
    while i + 1 < len(s):
        gid = (s[i] << 8) | s[i + 1]
        result.append(cmap.get(gid, f"\\u{gid:04X}"))
        i += 2
    if i < len(s):
        gid = s[i]
        result.append(cmap.get(gid, f"\\u{gid:04X}"))
    return "".join(result)


def extract_strings_from_tj(tj_arg: bytes) -> list[bytes]:
    """Extract raw byte strings from a Tj or TJ argument."""
    strings = []
    # Hex strings
    for m in re.finditer(rb"<([0-9A-Fa-f\s]+)>", tj_arg):
        hex_str = re.sub(rb"\s", b"", m.group(1))
        try:
            strings.append(bytes.fromhex(hex_str.decode()))
        except Exception:
            pass
    # Literal strings (parenthesized)
    if not strings:
        for m in re.finditer(rb"\(((?:[^\\()]|\\.)*)\)", tj_arg):
            strings.append(m.group(1))
    return strings


def extract_text_with_positions(content: bytes, cmap: dict[int, str]) -> list[dict]:
    """Extract text tokens with approximate page positions."""
    tokens = []
    text = content.decode("latin-1", errors="replace")

    # Current text matrix state (we track Tm and Td for position)
    cur_x, cur_y = 0.0, 0.0
    cur_font = None

    # Tokenize the content stream into operators
    # We process line by line looking for text state changes
    pos = 0
    lines = text.split("\n")

    # State machine over PDF operators
    stack = []
    cur_x, cur_y = 0.0, 0.0
    text_x, text_y = 0.0, 0.0

    for line in lines:
        line = line.strip()
        if not line:
            continue

        # Tm: set text matrix - gives absolute position
        # Tm a b c d e f => x=e, y=f
        m = re.match(
            r"^([-+]?\d*\.?\d+)\s+([-+]?\d*\.?\d+)\s+([-+]?\d*\.?\d+)\s+"
            r"([-+]?\d*\.?\d+)\s+([-+]?\d*\.?\d+)\s+([-+]?\d*\.?\d+)\s+Tm$",
            line
        )
        if m:
            cur_x = float(m.group(5))
            cur_y = float(m.group(6))
            text_x, text_y = cur_x, cur_y
            continue

        # Td: move text position
        m = re.match(r"^([-+]?\d*\.?\d+)\s+([-+]?\d*\.?\d+)\s+Td$", line)
        if m:
            cur_x += float(m.group(1))
            cur_y += float(m.group(2))
            text_x, text_y = cur_x, cur_y
            continue

        # TD (also moves text position, with leading)
        m = re.match(r"^([-+]?\d*\.?\d+)\s+([-+]?\d*\.?\d+)\s+TD$", line)
        if m:
            cur_x += float(m.group(1))
            cur_y += float(m.group(2))
            text_x, text_y = cur_x, cur_y
            continue

        # T*: move to start of next line
        if line == "T*":
            cur_y -= 12  # approximate
            text_x, text_y = cur_x, cur_y
            continue

        # Tf: set font
        m = re.match(r"^/(\w+)\s+([-+]?\d*\.?\d+)\s+Tf$", line)
        if m:
            cur_font = m.group(1)
            continue

        # Tj operator: (string) Tj or <hex> Tj
        # Look for hex or literal string followed by Tj
        m = re.match(r"^(<[0-9A-Fa-f\s]+>|(?:\((?:[^\\()]|\\.)*\)))\s+Tj$", line)
        if m:
            raw_arg = m.group(1).encode("latin-1")
            byte_strings = extract_strings_from_tj(raw_arg)
            for bs in byte_strings:
                decoded = decode_string(bs, cmap)
                if decoded.strip():
                    tokens.append({
                        "text": decoded,
                        "x": round(text_x, 2),
                        "y": round(text_y, 2),
                        "op": "Tj",
                    })
            continue

        # TJ operator: array of strings and spacing
        m = re.match(r"^(\[.*\])\s+TJ$", line, re.DOTALL)
        if m:
            raw_arg = m.group(1).encode("latin-1")
            byte_strings = extract_strings_from_tj(raw_arg)
            combined = ""
            for bs in byte_strings:
                combined += decode_string(bs, cmap)
            if combined.strip():
                tokens.append({
                    "text": combined,
                    "x": round(text_x, 2),
                    "y": round(text_y, 2),
                    "op": "TJ",
                })
            continue

    return tokens


# ---------------------------------------------------------------------------
# Step 4: Main extraction
# ---------------------------------------------------------------------------

def extract_all(path: Path) -> list[dict]:
    raw = path.read_bytes()
    objects = find_objects(raw)

    # Find ToUnicode CMaps (uncompressed objects with CMap content)
    cmaps: list[dict[int, str]] = []
    for num, (header, stream) in objects.items():
        filters = get_filters(header)
        data = decompress_stream(filters, stream)
        text = data.decode("latin-1", errors="replace")
        if "begincmap" in text and "endbfchar" in text or "endbfrange" in text:
            cmap = parse_tounicode(text)
            if cmap:
                cmaps.append(cmap)
                print(f"CMap from object {num}: {len(cmap)} entries, "
                      f"sample: {list(cmap.items())[:3]}")

    if not cmaps:
        print("WARNING: No ToUnicode CMaps found!")
        return []

    # Merge all CMaps (in this PDF likely font-specific, but we merge for simplicity)
    merged_cmap: dict[int, str] = {}
    for c in cmaps:
        merged_cmap.update(c)
    print(f"\nMerged CMap: {len(merged_cmap)} total entries")

    # Find page content streams (non-font, high printable ratio)
    all_tokens = []
    page_num = 0
    for num in sorted(objects.keys()):
        header, stream = objects[num]
        subtype_m = re.search(rb"/Subtype\s*/(\w+)", header)
        subtype = subtype_m.group(1).decode() if subtype_m else None

        # Skip font programs and CMap streams
        if subtype in ("CIDFontType2", "Type1C", "OpenType"):
            continue

        filters = get_filters(header)
        data = decompress_stream(filters, stream)
        decoded = data.decode("latin-1", errors="replace")

        # Only process page content (has BT/ET blocks)
        if "BT" not in decoded and "Tj" not in decoded and "TJ" not in decoded:
            continue

        page_num += 1
        tokens = extract_text_with_positions(data, merged_cmap)
        for t in tokens:
            t["page"] = page_num
            t["obj"] = num
        all_tokens.extend(tokens)
        print(f"Page content object {num} (page ~{page_num}): {len(tokens)} tokens")

    return all_tokens


def main():
    print(f"Extracting text from: {PDF_PATH}")
    tokens = extract_all(PDF_PATH)

    if not tokens:
        print("\nNo text tokens extracted.")
        return

    # Group by page and sort by Y (descending = top to bottom), then X
    from collections import defaultdict
    pages: dict[int, list[dict]] = defaultdict(list)
    for t in tokens:
        pages[t["page"]].append(t)

    lines_out = []
    for pg in sorted(pages.keys()):
        lines_out.append(f"\n{'='*60}")
        lines_out.append(f"PAGE {pg}")
        lines_out.append(f"{'='*60}")

        page_tokens = sorted(pages[pg], key=lambda t: (-t["y"], t["x"]))

        # Group into approximate rows by Y position (within 3 units)
        row_toks: list[list[dict]] = []
        cur_row: list[dict] = []
        last_y = None
        for tok in page_tokens:
            if last_y is None or abs(tok["y"] - last_y) <= 4:
                cur_row.append(tok)
                last_y = tok["y"]
            else:
                if cur_row:
                    row_toks.append(sorted(cur_row, key=lambda t: t["x"]))
                cur_row = [tok]
                last_y = tok["y"]
        if cur_row:
            row_toks.append(sorted(cur_row, key=lambda t: t["x"]))

        for row in row_toks:
            row_text = "  ".join(t["text"] for t in row)
            y_val = row[0]["y"]
            lines_out.append(f"  [y={y_val:7.2f}] {row_text}")

    output = "\n".join(lines_out)
    print("\n" + output[:5000])
    if len(output) > 5000:
        print(f"\n... [showing first 5000 of {len(output)} chars] ...")

    # Write full output to report file
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(output, encoding="utf-8")
    print(f"\nFull extraction written to: {OUTPUT_PATH}")
    print(f"Total tokens: {len(tokens)}")


if __name__ == "__main__":
    main()

