"""
Run this on your own machine (not in the cloud sandbox) to generate a
bilingual Arabic+English test PDF for the RAG assistant.

Why this can't be generated remotely: rendering Arabic correctly needs
(1) a font with Arabic glyphs, and (2) reshaping + bidi reordering so the
letters join and read right-to-left instead of appearing as isolated,
reversed characters. Neither the font nor the reshaping libraries could
be installed in the sandbox this was drafted in (no package-index
access there) — but your machine should have normal internet access,
so this will just work.

Setup (once):
    pip install reportlab arabic-reshaper python-bidi

Then a font that actually has Arabic glyphs. Two easy options:
  - Windows/Mac usually already has "Arial" or "Tahoma" with Arabic
    coverage — point ARABIC_FONT_PATH at it (see the comment below).
  - Or download a free one, e.g. Noto Naskh Arabic:
    https://fonts.google.com/noto/specimen/Noto+Naskh+Arabic
    and point ARABIC_FONT_PATH at the .ttf file.

Run:
    python make_bilingual_sample_pdf.py
"""

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.enums import TA_RIGHT
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

# --- point this at any TTF font on your machine that includes Arabic glyphs ---
# Windows examples: r"C:\Windows\Fonts\arial.ttf" or r"C:\Windows\Fonts\tahoma.ttf"
# Mac example:      "/System/Library/Fonts/Supplemental/Arial.ttf"
ARABIC_FONT_PATH = r"C:\Windows\Fonts\arial.ttf"
ARABIC_FONT_NAME = "ArabicFont"

pdfmetrics.registerFont(TTFont(ARABIC_FONT_NAME, ARABIC_FONT_PATH))


def ar(text: str) -> str:
    """Reshape + reorder Arabic text so it renders correctly in the PDF."""
    return get_display(arabic_reshaper.reshape(text))


doc = SimpleDocTemplate(
    "Nile-Trust-Bank-Q2-2026-Report-AR.pdf",
    pagesize=letter,
    topMargin=0.75 * inch, bottomMargin=0.75 * inch,
)
styles = getSampleStyleSheet()
styles.add(ParagraphStyle(
    name="Arabic", fontName=ARABIC_FONT_NAME, fontSize=11,
    alignment=TA_RIGHT, leading=18,
))
styles.add(ParagraphStyle(
    name="ArabicHeading", fontName=ARABIC_FONT_NAME, fontSize=15,
    alignment=TA_RIGHT, leading=20, spaceAfter=8,
))

story = []

story.append(Paragraph("Nile Trust Bank — Q2 2026 Report", styles["Title"]))
story.append(Spacer(1, 12))

story.append(Paragraph(ar("بنك النيل المصرفي — تقرير الربع الثاني 2026"), styles["ArabicHeading"]))
story.append(Paragraph(
    ar(
        "حققت الخدمات المصرفية للأفراد في بنك النيل نموًا في إجمالي الودائع بنسبة 6.2٪ "
        "مقارنة بالربع السابق، مدفوعًا بشكل رئيسي بنمو حسابات التوفير بلس وحسابات توفير "
        "الشباب. بلغ صافي الدخل من الفوائد 412 مليون جنيه مصري."
    ),
    styles["Arabic"],
))
story.append(Spacer(1, 16))

story.append(Paragraph(ar("الحد الأدنى للرصيد والرسوم"), styles["ArabicHeading"]))
story.append(Paragraph(
    ar(
        "يتطلب حساب التوفير بلس حدًا أدنى للرصيد قدره 2000 جنيه مصري شهريًا. "
        "في حالة انخفاض الرصيد عن الحد الأدنى لمدة شهرين متتاليين، يتم تطبيق رسوم "
        "صيانة الحساب، باستثناء حسابات توفير الشباب المعفاة من هذا الشرط."
    ),
    styles["Arabic"],
))
story.append(Spacer(1, 16))

story.append(Paragraph("English summary", styles["Heading2"]))
story.append(Paragraph(
    "Savings Plus accounts require a minimum monthly balance of EGP 2,000. Falling below "
    "this threshold for two consecutive months triggers a maintenance fee — Youth Savings "
    "accounts are exempt from this requirement.",
    styles["Normal"],
))

doc.build(story)
print("Wrote Nile-Trust-Bank-Q2-2026-Report-AR.pdf")
