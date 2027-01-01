# arabic-pdf-text

Convert an Arabic PDF into clean UTF-8 text you can copy, search and paste.

It handles both kinds of PDF you actually get: the ones exported from Word or a
website, where the text is already inside and comes out letter for letter, and
the ones that are only scanned page images, which it reads with Tesseract's
Arabic OCR. It decides page by page, so a PDF that is half text and half scan
still works.

```bash
python arabic_pdf_text.py lecture.pdf -o lecture.txt
```

One command. No config file, no API key, no cloud upload: the PDF never leaves
your machine.

## Measured on real PDFs

* **Text-layer PDF, 46 pages** (an Arabic Wikipedia article exported to PDF):
  converted in **0.39 s**, 79,080 Arabic letters, no OCR needed.
* **Scanned, 52 pages** (an Arabic journal article from archive.org, ~200 dpi
  page images, no text layer at all): every page detected as a scan and OCR'd
  automatically at about **5.5 s per page**.

Text-layer pages keep the PDF's own letters, which is why they are fast and
exact. Only the scanned pages pay the OCR cost.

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

Text-layer pages are rebuilt word by word: for a line whose letters are mostly
Arabic the words are put back in right-to-left order, and word boxes that
nearly touch are joined without a space. That fixes the reversed word order
some PDF generators produce. Then the text goes through a light cleanup pass:
invisible bidi and zero-width characters removed, Arabic presentation forms
(`ﻻ`, `ﻣ`, …) turned into ordinary letters with NFKC, tatweel dropped, wrapped
lines re-joined, hyphen splits repaired, letter-free noise lines dropped.

## Tests

41 standard-library `unittest` tests, nothing to install:

```bash
python -m unittest -v
```

```
Ran 41 tests in 0.391s

OK
```

They assert exact output for the text helpers (invisible bidi and zero-width
characters, tatweel, presentation forms, right-to-left word order, word boxes
that nearly touch, paragraph re-joining, page selection, mojibake detection),
and the last class runs the CLI on a PDF it generates. Tesseract is not needed:
OCR is switched off for that run.

## Known limitations

* OCR makes letter errors on scans: a few per line on a good 300 dpi scan, more
  on old or low-resolution pages. Check the page image before quoting a name,
  date or number.
* Digits and brackets inside a mixed Arabic/English line can stay in visual
  order, e.g. `]4[▲109,531,302` instead of `[4]▲109,531,302`.
* Tables are flattened into text, and multi-column layouts may interleave.
* Output is `.txt` only.

## License

MIT. See `LICENSE`.

---

## بالعربية

**تحويل ملف PDF عربي إلى نص نظيف** يمكن نسخه والبحث فيه.

الأداة تختار لكل صفحة الطريقة المناسبة تلقائيًا:

* صفحة فيها نص أصلي: يُستخرج كما هو، فيكون دقيقًا وسريعًا (46 صفحة في أقل من
  نصف ثانية في اختبارنا)، مع تصحيح ترتيب الكلمات من اليمين إلى اليسار.
* صفحة ممسوحة ضوئيًا: تُحوَّل إلى صورة بدقة 300 ثم تُقرأ بمحرك Tesseract
  باللغة العربية، بمعدل خمس ثوانٍ تقريبًا للصفحة.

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

**حدود معروفة:** القراءة الضوئية تخطئ في بعض الحروف، خاصة في المسح القديم أو
منخفض الدقة، والأرقام داخل السطر المختلط عربي/إنجليزي قد تبقى بترتيب معكوس،
والجداول تُفقد تقسيماتها. راجع الصفحة نفسها قبل الاعتماد على اقتباس أو رقم.
