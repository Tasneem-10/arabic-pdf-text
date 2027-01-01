#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for arabic_pdf_text.py. Run with:  python -m unittest -v

The text helpers are tested directly with real Arabic strings and exact
expected output, so a regression shows up as a diff. The end-to-end test
builds a tiny PDF with PyMuPDF and runs the CLI on it, which needs PyMuPDF
but not Tesseract (OCR is disabled for that case).
"""

import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from arabic_pdf_text import (  # noqa: E402
    _assemble_line,
    arabic_count,
    clean_line,
    clean_page_text,
    looks_mojibake,
    parse_pages,
    reflow,
    visual_to_logical,
)

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover - PyMuPDF not installed
    try:
        import fitz  # type: ignore
    except ImportError:
        fitz = None

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "arabic_pdf_text.py")


class TestCleanLine(unittest.TestCase):
    def test_invisible_bidi_marks_are_removed(self):
        # RLM, LRM and a zero-width space around a real word.
        self.assertEqual(clean_line("\u200fمرحبا\u200e بالعالم\u200b"), "مرحبا بالعالم")

    def test_soft_hyphen_is_removed(self):
        # U+00AD survives a copy from many PDFs and breaks search.
        self.assertEqual(clean_line("مرح\u00adبا"), "مرحبا")

    def test_tatweel_is_removed(self):
        self.assertEqual(clean_line("مـــرحبا"), "مرحبا")

    def test_nbsp_and_tab_become_one_space(self):
        self.assertEqual(clean_line("مرحبا\u00a0\u00a0بالعالم\tثم"), "مرحبا بالعالم ثم")

    def test_repeated_spaces_collapse(self):
        self.assertEqual(clean_line("مرحبا    بالعالم"), "مرحبا بالعالم")

    def test_presentation_form_is_normalised(self):
        # U+FEFB is the isolated lam-alef glyph, not two letters.
        self.assertEqual(clean_line("\ufefb"), "\u0644\u0627")

    def test_no_space_before_arabic_comma(self):
        self.assertEqual(clean_line("قال المعلم ، ثم خرج"), "قال المعلم، ثم خرج")

    def test_no_space_before_harakat(self):
        # A PDF text layer often puts the fatha on its own position.
        self.assertEqual(clean_line("كتاب َ الطالب"), "كتابَ الطالب")

    def test_ends_are_trimmed(self):
        self.assertEqual(clean_line("   مرحبا   "), "مرحبا")

    def test_latin_line_is_untouched(self):
        self.assertEqual(clean_line("Chapter 1: Introduction."), "Chapter 1: Introduction.")


class TestVisualToLogical(unittest.TestCase):
    def test_arabic_line_is_reversed(self):
        # A PDF that draws glyphs left to right hands back "ب ج د" for "د ج ب".
        self.assertEqual(visual_to_logical("ب ج د"), "د ج ب")

    def test_latin_line_is_left_alone(self):
        self.assertEqual(visual_to_logical("Hello world"), "Hello world")

    def test_glyph_order_within_a_word_is_reversed(self):
        # "بحر" drawn left to right comes back as "رحب"; reversing the run
        # gives the word back.
        self.assertEqual(visual_to_logical("رحب"), "بحر")


class TestReflow(unittest.TestCase):
    def test_wrapped_lines_are_joined(self):
        first = "هذا نص عربي طويل يكتب في عدة"
        second = "أسطر متتابعة"
        self.assertEqual(reflow([first, second]), first + " " + second)

    def test_sentence_end_closes_the_paragraph(self):
        first = "هذا نص عربي طويل ينتهي بنقطة."
        second = "وهذا سطر جديد يبدأ بعده"
        self.assertEqual(reflow([first, second]), first + "\n" + second)

    def test_short_line_closes_the_paragraph(self):
        heading = "مقدمة"
        body = "هذا نص عربي طويل بما يكفي ليكمل السطر الذي قبله في الفقرة"
        self.assertEqual(reflow([heading, body]), heading + "\n" + body)

    def test_blank_line_splits_paragraphs(self):
        out = reflow(["هذا نص عربي طويل يكتب هنا", "", "وهذا نص آخر منفصل عنه"])
        self.assertEqual(
            out, "هذا نص عربي طويل يكتب هنا\nوهذا نص آخر منفصل عنه"
        )

    def test_hyphenated_word_is_rejoined(self):
        self.assertEqual(reflow(["inter-", "national"],), "international")

    def test_empty_input(self):
        self.assertEqual(reflow([]), "")


class TestCleanPageText(unittest.TestCase):
    def test_lines_without_letters_are_dropped(self):
        raw = "-----\nمرحبا بالعالم\n•\n"
        self.assertEqual(clean_page_text(raw, join_lines=False), "مرحبا بالعالم")

    def test_join_lines_off_keeps_one_line_per_line(self):
        raw = "مرحبا بالعالم\nكيف حالك اليوم\n"
        self.assertEqual(
            clean_page_text(raw, join_lines=False), "مرحبا بالعالم\nكيف حالك اليوم"
        )

    def test_join_lines_on_reflows(self):
        raw = "هذا نص عربي طويل يكتب في عدة\nأسطر متتابعة\n"
        self.assertEqual(
            clean_page_text(raw, join_lines=True),
            "هذا نص عربي طويل يكتب في عدة أسطر متتابعة",
        )

    def test_presentation_forms_normalise_without_fix_order(self):
        # fix_order only touches glyph order; NFKC still turns the
        # presentation form into real letters.
        self.assertEqual(
            clean_page_text("\ufefb", fix_order=False, join_lines=False),
            "\u0644\u0627",
        )


class TestParsePages(unittest.TestCase):
    def test_range(self):
        self.assertEqual(parse_pages("1-3", 10), {1, 2, 3})

    def test_mixed_spec(self):
        self.assertEqual(parse_pages("3,5,8-9", 10), {3, 5, 8, 9})

    def test_spaces_are_ignored(self):
        self.assertEqual(parse_pages(" 1 , 4 ", 10), {1, 4})

    def test_out_of_range_pages_are_dropped(self):
        self.assertEqual(parse_pages("1-10", 4), {1, 2, 3, 4})

    def test_page_zero_is_dropped(self):
        self.assertEqual(parse_pages("0-2", 10), {1, 2})

    def test_empty_spec(self):
        self.assertEqual(parse_pages("", 10), set())


class TestMojibake(unittest.TestCase):
    def test_latin1_noise_is_flagged(self):
        noise = "Ã" * 40 + " مرحبا"
        self.assertTrue(looks_mojibake(noise))

    def test_clean_arabic_is_not_flagged(self):
        self.assertFalse(looks_mojibake("هذا نص عربي سليم ومقروء بالكامل"))

    def test_empty_text_is_not_flagged(self):
        self.assertFalse(looks_mojibake(""))


class TestArabicCount(unittest.TestCase):
    def test_counts_letters_only(self):
        self.assertEqual(arabic_count("مرحبا 123 ."), 5)

    def test_latin_only(self):
        self.assertEqual(arabic_count("hello"), 0)


class TestAssembleLine(unittest.TestCase):
    def test_latin_words_keep_reading_order(self):
        words = [
            (0.0, 0.0, 40.0, 10.0, "Hello", 0, 0),
            (48.0, 0.0, 90.0, 10.0, "world", 0, 0),
        ]
        self.assertEqual(_assemble_line(words), "Hello world")

    def test_arabic_words_start_from_the_right(self):
        # Visually left to right the boxes hold "ب" then "ج"; the reading
        # order is right to left, so the rightmost box comes first.
        words = [
            (0.0, 0.0, 20.0, 10.0, "ب", 0, 0),
            (30.0, 0.0, 50.0, 10.0, "ج", 0, 0),
        ]
        self.assertEqual(_assemble_line(words), "ج ب")

    def test_nearly_touching_boxes_are_one_word(self):
        # Two fragments of the same word, no space between the boxes.
        words = [
            (0.0, 0.0, 20.0, 10.0, "Hello", 0, 0),
            (20.5, 0.0, 45.0, 10.0, "there", 0, 0),
        ]
        self.assertEqual(_assemble_line(words), "Hellothere")


@unittest.skipIf(fitz is None, "PyMuPDF is not installed")
class TestCommandLine(unittest.TestCase):
    """Runs the real CLI on a generated PDF, no Tesseract needed."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pdf = os.path.join(self.tmp.name, "sample.pdf")
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text(
            (72, 100),
            "Page one of the plain Latin sample document used by the tests.",
        )
        page = doc.new_page()
        page.insert_text(
            (72, 100),
            "Page two of the plain Latin sample document used by the tests.",
        )
        doc.save(self.pdf)
        doc.close()

    def run_cli(self, *extra):
        out = os.path.join(self.tmp.name, "out.txt")
        proc = subprocess.run(
            [sys.executable, SCRIPT, self.pdf, "-o", out, "--ocr", "never", "-q"]
            + list(extra),
            capture_output=True,
            text=True,
        )
        return proc, out

    def test_writes_every_page(self):
        proc, out = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        with open(out, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("Page one", text)
        self.assertIn("Page two", text)

    def test_page_markers(self):
        proc, out = self.run_cli("--page-markers")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        with open(out, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("--- page 1 ---", text)
        self.assertIn("--- page 2 ---", text)

    def test_pages_selection(self):
        proc, out = self.run_cli("--pages", "2")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        with open(out, encoding="utf-8") as fh:
            text = fh.read()
        self.assertNotIn("Page one", text)
        self.assertIn("Page two", text)

    def test_missing_input_exits_with_an_error(self):
        proc = subprocess.run(
            [sys.executable, SCRIPT, os.path.join(self.tmp.name, "nope.pdf"), "-q"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("no such file", proc.stderr)


if __name__ == "__main__":
    unittest.main()
