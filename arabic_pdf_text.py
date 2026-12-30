#!/usr/bin/env python3
"""
arabic_pdf_text.py - turn an Arabic PDF into clean UTF-8 text.

Pages that already carry a text layer are extracted directly (much better
quality). Scanned pages are rendered to images and OCR'd with Tesseract's
Arabic language data. Everything then goes through a light cleanup pass.

Usage:
    python arabic_pdf_text.py lecture.pdf -o lecture.txt
    python arabic_pdf_text.py scan.pdf --ocr always --pages 1-10 --dpi 400

Requires: PyMuPDF (pip), Tesseract with the Arabic data (system package).
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import unicodedata

try:  # PyMuPDF >= 1.24 exposes the "pymupdf" name; older wheels only "fitz"
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz  # type: ignore

# ---------------------------------------------------------------- characters

ARABIC = "\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF"
ARABIC_RE = re.compile(f"[{ARABIC}]")
ARABIC_LETTER_RE = re.compile(r"[\u0621-\u063A\u0641-\u064A\u066E-\u06D3\u06FA-\u06FF]")
PRESENTATION_RE = re.compile(r"[\uFB50-\uFDFF\uFE70-\uFEFF]")

# Bidi controls, zero-width characters and stray marks that PDF text layers
# (and OCR) leave behind. They are invisible but break copy-paste and search.
INVISIBLE = dict.fromkeys(
    map(ord, "\u200b\u200c\u200d\u200e\u200f\u202a\u202b\u202c\u202d\u202e"
             "\u2066\u2067\u2068\u2069\ufeff\u00ad"),
    None,
)

# Punctuation that ends a sentence or a heading, used by the reflow step.
SENTENCE_END = ".!?:؟۔،؛»)]}|"
# No space belongs before these.
TIGHT = "،؛؟!:.,»)]}"


def _is_arabic_run(text: str) -> bool:
    return bool(ARABIC_RE.search(text))


def visual_to_logical(line: str) -> str:
    """Reverse a line that a PDF stored in visual (glyph) order.

    Some generators write each Arabic glyph in left-to-right drawing order, so
    extracted text comes out backwards. Presence of Arabic presentation forms
    is the tell. We reverse the run order and each Arabic run's characters,
    leaving Latin words and digits readable.
    """
    runs = re.findall(f"[{ARABIC}]+|[^{ARABIC}]+", line)
    if not runs:
        return line
    out = []
    for run in reversed(runs):
        out.append(run[::-1] if _is_arabic_run(run) else run)
    return "".join(out)


def clean_line(line: str, fix_order: bool = True) -> str:
    if fix_order and PRESENTATION_RE.search(line):
        line = visual_to_logical(line)
    line = line.translate(INVISIBLE)
    # NFKC turns Arabic presentation forms (U+FEFB etc.) into ordinary letters,
    # which is what makes the text searchable and copyable.
    line = unicodedata.normalize("NFKC", line)
    line = line.replace("\u0640", "")          # tatweel: pure decoration
    line = line.replace("\u00a0", " ").replace("\t", " ")
    line = re.sub(r"[ ]{2,}", " ", line)
    line = re.sub(rf" +([{re.escape(TIGHT)}])", r"\1", line)
    line = re.sub(r"\s+([\u064B-\u0652])", r"\1", line)  # no space before harakat
    return line.strip()


def reflow(lines: list[str]) -> str:
    """Join wrapped lines back into paragraphs.

    A line is treated as finished when it ends with sentence punctuation or is
    short (a heading, a table cell). Otherwise the next line is a continuation.
    """
    paragraphs: list[str] = []
    buf = ""
    for raw in lines:
        line = raw.strip()
        if not line:
            if buf:
                paragraphs.append(buf)
                buf = ""
            continue
        if not buf:
            buf = line
            continue
        if buf.endswith("-") and len(buf) > 1:
            buf = buf[:-1] + line          # hyphenated word split at the margin
        elif buf[-1] in SENTENCE_END or len(buf) < 25:
            paragraphs.append(buf)
            buf = line
        else:
            buf = buf + " " + line
    if buf:
        paragraphs.append(buf)
    return "\n".join(paragraphs)


def clean_page_text(raw: str, fix_order: bool = True, join_lines: bool = True) -> str:
    lines = [clean_line(l, fix_order) for l in raw.splitlines()]
    # Drop lines that carry neither a letter nor a digit: leftovers of rules,
    # page furniture or OCR noise.
    lines = [l for l in lines if re.search(r"[0-9A-Za-z\u0660-\u0669\u0621-\u064A]", l)]
    if join_lines:
        return reflow(lines)
    return "\n".join(l for l in lines if l)


# ---------------------------------------------------------------------- pages

def arabic_count(text: str) -> int:
    return len(ARABIC_LETTER_RE.findall(text))


def looks_mojibake(text: str) -> bool:
    """A text layer that decodes to Latin-1 garbage is worse than OCR."""
    if not text:
        return False
    latin1_noise = sum(1 for c in text if 0x80 <= ord(c) <= 0xFF)
    return latin1_noise > 30 and latin1_noise > arabic_count(text)


def _assemble_line(words: list) -> str:
    """Join one PDF line's words in reading order (RTL when Arabic wins)."""
    words = sorted(words, key=lambda w: w[0])
    joined = "".join(w[4] for w in words)
    letters = [c for c in joined if c.isalpha()]
    rtl = bool(letters) and arabic_count(joined) * 2 >= len(letters)
    if rtl:
        words = words[::-1]
    out = [words[0][4]]
    for prev, word in zip(words, words[1:]):
        # No space when the two boxes nearly touch: those are fragments of one
        # word that the PDF happened to position separately.
        if word[0] >= prev[0]:
            gap = word[0] - prev[2]
        else:
            gap = prev[0] - word[2]
        out.append(("" if gap < 1.2 else " ") + word[4])
    return "".join(out)


def page_lines(page) -> list[str]:
    """Rebuild the text layer as lines, left-to-right documents read normally
    and Arabic lines read right-to-left."""
    words = page.get_text("words")
    if not words:
        return page.get_text("text", sort=True).splitlines()
    lines: dict[tuple[int, int], list] = {}
    for w in words:
        lines.setdefault((w[5], w[6]), []).append(w)
    whole = "".join(w[4] for w in words)
    letters = [c for c in whole if c.isalpha()]
    rtl_page = bool(letters) and arabic_count(whole) * 2 >= len(letters)

    blocks: dict[int, list] = {}
    for (block, line), ws in lines.items():
        blocks.setdefault(block, []).append((line, ws))

    def block_key(block: int):
        rows = blocks[block]
        y = min(w[1] for _, ws in rows for w in ws)
        xs = [w[0] for _, ws in rows for w in ws] + [w[2] for _, ws in rows for w in ws]
        return (round(y / 6), -max(xs) if rtl_page else min(xs))

    out: list[str] = []
    for block in sorted(blocks, key=block_key):
        for _, ws in sorted(blocks[block], key=lambda item: item[0]):
            out.append(_assemble_line(ws))
    return out


def page_text_layer(page, min_arabic: int) -> str | None:
    text = "\n".join(page_lines(page))
    if not text.strip():
        return None
    if looks_mojibake(text):
        return None
    if arabic_count(text) >= min_arabic:
        return text
    # A page with no Arabic at all is probably a cover, a blank or a figure
    # caption: keep what the text layer gives instead of OCR'ing it.
    if arabic_count(text) == 0 and len(text.strip()) > 40:
        return text
    return None


def ocr_page(page, dpi: int, lang: str, psm: int, tessdata_dir: str | None) -> str:
    pix = page.get_pixmap(dpi=dpi)
    with tempfile.TemporaryDirectory() as tmp:
        img = os.path.join(tmp, "page.png")
        pix.save(img)
        cmd = ["tesseract", img, "stdout", "-l", lang, "--psm", str(psm)]
        if tessdata_dir:
            cmd += ["--tessdata-dir", tessdata_dir]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace")
        except FileNotFoundError:
            sys.exit("error: tesseract is not installed (needed for scanned pages).\n"
                     "  Debian/Ubuntu: sudo apt install tesseract-ocr tesseract-ocr-ara\n"
                     "  macOS:         brew install tesseract tesseract-lang")
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "tesseract failed")
    return proc.stdout


# ------------------------------------------------------------------- helpers

def parse_pages(spec: str, total: int) -> set[int]:
    wanted: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            wanted.update(range(int(a), int(b) + 1))
        else:
            wanted.add(int(part))
    return {p for p in wanted if 1 <= p <= total}


def check_tesseract(lang: str, tessdata_dir: str | None) -> None:
    exe = "tesseract"
    try:
        proc = subprocess.run([exe, "--list-langs"], capture_output=True, text=True)
    except FileNotFoundError:
        sys.exit("error: tesseract is not installed.\n"
                 "  Debian/Ubuntu: sudo apt install tesseract-ocr tesseract-ocr-ara\n"
                 "  macOS:         brew install tesseract tesseract-lang")
    langs = [l.strip() for l in proc.stdout.splitlines()[1:] if l.strip()]
    if tessdata_dir and os.path.exists(os.path.join(tessdata_dir, f"{lang}.traineddata")):
        return
    if lang not in langs:
        sys.exit(f"error: tesseract has no '{lang}' language data.\n"
                 f"  installed: {', '.join(langs) or 'none'}\n"
                 "  Debian/Ubuntu: sudo apt install tesseract-ocr-ara\n"
                 "  macOS:         brew install tesseract-lang\n"
                 "  or pass --tessdata-dir /path/to/dir containing ara.traineddata")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Convert an Arabic PDF to clean UTF-8 text "
                    "(text layer when available, OCR for scanned pages).")
    ap.add_argument("pdf", help="input PDF")
    ap.add_argument("-o", "--output", help="output .txt (default: next to the PDF)")
    ap.add_argument("--ocr", choices=["auto", "always", "never"], default="auto",
                    help="auto (default): OCR only pages with no usable text layer")
    ap.add_argument("--pages", help="page range, e.g. 1-10 or 3,5,8-9")
    ap.add_argument("--dpi", type=int, default=300, help="render DPI for OCR (default 300)")
    ap.add_argument("--lang", default="ara", help="tesseract language (default ara)")
    ap.add_argument("--psm", type=int, default=3, help="tesseract page mode (default 3)")
    ap.add_argument("--tessdata-dir", help="folder holding ara.traineddata")
    ap.add_argument("--keep-lines", action="store_true",
                    help="keep the PDF's line breaks instead of re-joining paragraphs")
    ap.add_argument("--no-clean", action="store_true", help="write raw extracted text")
    ap.add_argument("--no-fix-order", action="store_true",
                    help="do not reverse lines stored in visual order")
    ap.add_argument("--page-markers", action="store_true",
                    help="add a '--- page N ---' line before each page")
    ap.add_argument("-q", "--quiet", action="store_true", help="no progress output")
    args = ap.parse_args(argv)

    if not os.path.isfile(args.pdf):
        sys.exit(f"error: no such file: {args.pdf}")

    doc = fitz.open(args.pdf)
    total = doc.page_count
    pages = parse_pages(args.pages, total) if args.pages else set(range(1, total + 1))
    if not pages:
        sys.exit("error: no pages selected")

    need_ocr = args.ocr != "never"
    if args.ocr == "always":
        check_tesseract(args.lang, args.tessdata_dir)
    checked = args.ocr == "always"

    out_path = args.output or os.path.splitext(args.pdf)[0] + ".txt"
    chunks: list[str] = []
    used_ocr = 0

    for number in sorted(pages):
        page = doc[number - 1]
        raw = None
        mode = "text"
        if args.ocr != "always":
            raw = page_text_layer(page, min_arabic=20)
        if raw is None and need_ocr:
            if not checked:
                check_tesseract(args.lang, args.tessdata_dir)
                checked = True
            mode = "ocr"
            used_ocr += 1
            raw = ocr_page(page, args.dpi, args.lang, args.psm, args.tessdata_dir)
        if raw is None:
            if not args.quiet:
                print(f"page {number}: skipped (no text layer, OCR disabled)",
                      file=sys.stderr)
            continue
        text = raw if args.no_clean else clean_page_text(
            raw, fix_order=not args.no_fix_order, join_lines=not args.keep_lines)
        if not text.strip():
            continue
        if args.page_markers:
            chunks.append(f"--- page {number} ---\n{text}")
        else:
            chunks.append(text)
        if not args.quiet:
            print(f"page {number}/{total}: {mode} ({arabic_count(text)} Arabic letters)",
                  file=sys.stderr)

    doc.close()
    if not chunks:
        sys.exit("error: nothing extracted. Try --ocr always or a higher --dpi.")

    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write("\n\n".join(chunks) + "\n")

    if not args.quiet:
        print(f"wrote {out_path} ({len(chunks)} pages, {used_ocr} OCR'd)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
