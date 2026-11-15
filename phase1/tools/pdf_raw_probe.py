"""Quick read-only PDF text probe using stdlib only.

Extracts raw content streams from the PDF to show us what text is embedded.
No external library required. Read-only: file is opened in binary 'rb' mode
and never written.
"""

import re
import sys
import zlib
from pathlib import Path


PDF_PATH = Path(__file__).parents[1] / "source" / "original-weekly-teacher-timetable-2026-05-14.pdf"


def _extract_streams(raw: bytes) -> list[bytes]:
    """Return raw bytes of every stream object in the PDF."""
    streams = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, re.DOTALL):
        streams.append(m.group(1))
    return streams


def _try_decompress(data: bytes) -> bytes:
    """Try zlib/deflate decompress; return original on failure."""
    try:
        return zlib.decompress(data)
    except Exception:
        pass
    try:
        return zlib.decompress(data, -15)  # raw deflate
    except Exception:
        return data


def _extract_text_from_stream(data: bytes) -> str:
    """Very simple BT…ET text extractor for unencrypted PDFs."""
    text_chunks = []
    for block in re.finditer(rb"BT(.*?)ET", data, re.DOTALL):
        inner = block.group(1)
        # Match (text) Tj or (text) TJ operators
        for t in re.finditer(rb"\(((?:[^\\)]|\\.)*)\)\s*Tj", inner):
            try:
                text_chunks.append(t.group(1).decode("latin-1"))
            except Exception:
                pass
        # Match [(text)] TJ arrays
        for t in re.finditer(rb"\[([^\]]*)\]\s*TJ", inner):
            for sub in re.finditer(rb"\(((?:[^\\)]|\\.)*)\)", t.group(1)):
                try:
                    text_chunks.append(sub.group(1).decode("latin-1"))
                except Exception:
                    pass
    return " ".join(text_chunks)


def probe_pdf(path: Path) -> None:
    print(f"PDF path : {path}")
    print(f"File size: {path.stat().st_size:,} bytes")
    raw = path.read_bytes()

    # Count pages
    page_count = len(re.findall(rb"/Type\s*/Page\b", raw))
    print(f"Pages    : {page_count}")

    streams = _extract_streams(raw)
    print(f"Streams  : {len(streams)}")

    all_text: list[str] = []
    for idx, stream in enumerate(streams):
        decompressed = _try_decompress(stream)
        text = _extract_text_from_stream(decompressed)
        if text.strip():
            all_text.append(f"\n--- stream {idx} ---\n{text}")

    combined = "\n".join(all_text)
    print(f"\nTotal extracted text characters: {len(combined)}")
    print("\n=== EXTRACTED TEXT (first 8000 chars) ===")
    print(combined[:8000])
    if len(combined) > 8000:
        print(f"\n... [truncated, {len(combined) - 8000} more chars] ...")

    # Also look for plain ASCII text directly in raw (uncompressed objects)
    raw_text = raw.decode("latin-1", errors="replace")
    # Find BT blocks in uncompressed content
    bt_blocks = re.findall(r"BT(.*?)ET", raw_text, re.DOTALL)
    plain_texts = []
    for block in bt_blocks:
        for t in re.finditer(r"\(((?:[^\\)]|\\.)*)\)\s*Tj", block):
            plain_texts.append(t.group(1))
        for t in re.finditer(r"\[([^\]]*)\]\s*TJ", block):
            for sub in re.finditer(r"\(((?:[^\\)]|\\.)*)\)", t.group(1)):
                plain_texts.append(sub.group(1))

    if plain_texts:
        print(f"\n=== PLAIN (uncompressed) TEXT TOKENS (first 200) ===")
        for tok in plain_texts[:200]:
            print(repr(tok))


if __name__ == "__main__":
    probe_pdf(PDF_PATH)

