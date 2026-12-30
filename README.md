# arabic-pdf-text

Turn an Arabic PDF into clean UTF-8 text you can copy, search and paste.

Built for the two kinds of PDF students actually get: the ones exported from
Word or a website (they already contain text) and the ones that are just
scanned page images (they contain nothing you can select). The first kind is
extracted directly because that keeps 100% of the letters. The second kind is
rendered and read with Tesseract's Arabic OCR.

```
python arabic_pdf_text.py lecture.pdf -o lecture.txt
```

## Install

```bash
pip install -r requirements.txt

# Tesseract + Arabic language data (only needed for scanned PDFs)
sudo apt install tesseract-ocr tesseract-ocr-ara    # Debian / Ubuntu
brew install tesseract tesseract-lang               # macOS
```

Check that the Arabic data is there:

```bash
tesseract --list-langs | grep ara
```

If you keep `ara.traineddata` somewhere else, pass `--tessdata-dir /path/to/dir`.

## Usage

```bash
# normal use: text layer where it exists, OCR where it does not
python arabic_pdf_text.py lecture.pdf

# force OCR (e.g. the text layer is garbage)
python arabic_pdf_text.py lecture.pdf --ocr always --dpi 400

# only some pages, with page markers in the output
python arabic_pdf_text.py book.pdf --pages 12-24 --page-markers -o chapter.txt

# keep the PDF's line breaks instead of re-joining wrapped lines
python arabic_pdf_text.py notes.pdf --keep-lines
```

| Option | What it does |
| --- | --- |
| `-o, --output` | output file (default: the PDF's name with `.txt`) |
| `--ocr auto\|always\|never` | `auto` (default) OCRs only pages without a usable text layer |
| `--pages 1-10,15` | page selection |
| `--dpi` | render resolution for OCR, default 300 |
| `--lang` | Tesseract language, default `ara` |
| `--psm` | Tesseract page segmentation mode, default 3 |
| `--tessdata-dir` | folder containing `ara.traineddata` |
| `--keep-lines` | do not re-join wrapped lines into paragraphs |
| `--no-clean` | write the raw extracted text |
| `--no-fix-order` | do not reverse lines stored in visual glyph order |
| `--page-markers` | insert `--- page N ---` before each page |

Progress is printed per page (`text` or `ocr`, plus how many Arabic letters
came out), so you can see at a glance which pages were read and which were
recognised.

## How it decides, per page

1. Read the page's text layer. Count Arabic letters.
2. 20 or more, and it is not mojibake (a broken encoding that decodes to
   Latin-1 noise) → use the text layer.
3. Otherwise render the page with PyMuPDF at `--dpi` and run
   `tesseract -l ara`.

Text-layer pages are rebuilt word by word: for a line whose letters are
mostly Arabic the words are put back in right-to-left order, and word boxes
that nearly touch are joined without a space. That fixes the reversed word
order some PDF generators produce.

## Cleanup pass

* removes invisible bidi controls, zero-width characters and soft hyphens
  that break copy-paste and search;
* converts Arabic presentation forms (`ﻻ`, `ﻣ`, …) to ordinary letters with
  NFKC, so the text is searchable;
* reverses lines a PDF stored in visual glyph order (best effort, see limits);
* drops tatweel (`ـ`, the decorative letter-stretching character);
* collapses double spaces, removes spaces before `،؛؟!:.,`;
* re-joins lines that were only wrapped at the margin, and removes a hyphen
  when a word was split at the end of a line;
* drops lines that contain neither a letter nor a digit.

## Honest limits

This is a helper, not a magic wand. What it does not do well:

* **OCR is OCR.** On a clean 300 dpi scan of printed Arabic you get readable
  text with a few wrong letters per line (`البحث` → `اليبحث`, `تتعلق` →
  `تتعسلق`). On old, low-resolution or heavily decorated pages the error rate
  goes up a lot. Read the output; do not trust it for quotes, names, dates or
  numbers without checking the page image.
* **Short vowels (تشكيل) are unreliable.** They are often dropped or shifted
  by OCR, and they are not reconstructed.
* **Numbers and brackets inside a mixed Arabic/English line** can still come
  out in visual order, e.g. `]4[▲109,531,302` instead of `[4]▲109,531,302`.
  The PDF itself stores them that way; the tool does not re-order them.
* **Tables become text.** Cell structure is lost, cells are flattened into
  lines.
* **Multi-column layouts** (newspapers, two-column papers) may interleave
  columns, because reading order is guessed from position.
* **Handwriting, calligraphy and Quranic script styles** are mostly beyond
  Tesseract.
* **No PDF output.** You get a `.txt` file, nothing else.

## Tested on

Two real PDFs, end to end:

1. An Arabic Wikipedia article exported to PDF (46 pages, text layer):
   `python arabic_pdf_text.py wiki.pdf --pages 2-3` → correct words, correct
   right-to-left order, no OCR used.
2. A scanned Arabic journal article (52 pages, image only, ~200 dpi):
   `python arabic_pdf_text.py book.pdf --pages 12-13` → readable Arabic text
   with the typical OCR letter errors listed above.

No accuracy percentage is claimed: a single test pair would not support one.

## License

MIT. See `LICENSE`.

---

## بالعربية

**تحويل ملف PDF عربي إلى نص نظيف.**

الأداة تتعامل مع نوعين من الملفات:

* ملف فيه طبقة نص أصلية: يُستخرج النص مباشرة، فتكون الجودة كاملة تقريبًا،
  مع تصحيح ترتيب الكلمات من اليمين إلى اليسار.
* ملف ممسوح ضوئيًا (صور صفحات): تُحوَّل كل صفحة إلى صورة بدقة 300 ثم يُقرأ
  النص بمحرك Tesseract باللغة العربية.

**التثبيت:**

```bash
pip install -r requirements.txt
sudo apt install tesseract-ocr tesseract-ocr-ara
```

**الاستخدام:**

```bash
python arabic_pdf_text.py lecture.pdf -o lecture.txt
python arabic_pdf_text.py scan.pdf --ocr always --dpi 400
```

**بعد الاستخراج** تُنظَّف النتيجة من علامات الاتجاه الخفية، وتُحوَّل الحروف
الزخرفية إلى حروف عادية، وتُحذف الكشيدة، وتُضم الأسطر المقطوعة إلى فقرات.

**حدود الأداة بصراحة:** القراءة الضوئية ليست مثالية. في المسح الجيد تظهر
أخطاء في بعض الحروف (`البحث` ← `اليبحث`)، وفي المسح الرديء أو القديم يزيد
الخطأ كثيرًا. التشكيل غير موثوق، والجداول تُفقد تقسيماتها، والأعمدة
المتعددة قد تتداخل، والخط اليدوي والزخرفي خارج قدرة الأداة. راجع الصفحة
نفسها قبل الاعتماد على اقتباس أو رقم.
