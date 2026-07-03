"""Generate a PDF summary of device production costs by quantity range."""

import datetime
import os
import tempfile
import urllib.request
from pathlib import Path

from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from svglib.svglib import svg2rlg

# ── Fonts ─────────────────────────────────────────────────────────────────────
_FONTS_DIR = "C:/Windows/Fonts"
pdfmetrics.registerFont(TTFont("Arial", f"{_FONTS_DIR}/arial.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Bold", f"{_FONTS_DIR}/arialbd.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Italic", f"{_FONTS_DIR}/ariali.ttf"))
pdfmetrics.registerFont(TTFont("Arial-BoldItalic", f"{_FONTS_DIR}/arialbi.ttf"))
pdfmetrics.registerFontFamily(
    "Arial",
    normal="Arial",
    bold="Arial-Bold",
    italic="Arial-Italic",
    boldItalic="Arial-BoldItalic",
)

# ── Brand colours (Yosensi) ───────────────────────────────────────────────────
YO_GREEN      = colors.HexColor("#46c805")
YO_GREEN_DARK = colors.HexColor("#5eb030")
YO_BLACK      = colors.HexColor("#1A1A1A")
YO_DARK_BG    = colors.HexColor("#111111")
ROW_ALT       = colors.HexColor("#F3F3F3")
ROW_WHITE     = colors.white
BORDER_COLOR  = colors.HexColor("#D0D0D0")
TEXT_DARK     = colors.HexColor("#1A1A1A")
TEXT_LIGHT    = colors.white
TEXT_MUTED    = colors.HexColor("#666666")

OUTPUT_PATH = str(Path(__file__).parent.parent / "data" / "Final" / "fallback_device_price_summary.pdf")
LOGO_URL    = "https://yosensi.io/images/yosensi_logo.svg"

# ── Device data ───────────────────────────────────────────────────────────────
DEVICES = [
    {"name": "YO Airflow Pro",                      "lt100": 0.0, "lt1000": 0.0, "gt1000": 0.0, "note": ""},
    {"name": "YO PMx",                              "lt100": 0.0, "lt1000": 0.0, "gt1000": 0.0, "note": ""},
    {"name": "YO Power",                            "lt100": 0.0, "lt1000": 0.0, "gt1000": 0.0, "note": ""},
    {"name": "YO Atmos",                            "lt100": 0.0, "lt1000": 0.0, "gt1000": 0.0, "note": ""},
    {"name": "YO Vibration Monitor  (node)",       "lt100": 0.0, "lt1000": 0.0, "gt1000": 0.0, "note": "only node"},
    {"name": "YO Vibration Monitor  (sensor)",     "lt100": 0.0, "lt1000": 0.0, "gt1000": 0.0, "note": "only sensor"},
    {"name": "YO Vibration Monitor  (set)",     "lt100": 0.0, "lt1000": 0.0, "gt1000": 0.0, "note": "node + sensor"},
    {"name": "YO Everlink Pro",                     "lt100": 0.0, "lt1000": 0.0, "gt1000": 0.0, "note": ""},
    {"name": "YO Everlink Pro  (Supercap)",          "lt100": 0.0, "lt1000": 0.0, "gt1000": 0.0, "note": "Additional module"},
    {"name": "YO CoMod v2.0",                       "lt100": 0.0, "lt1000": 0.0, "gt1000": 0.0, "note": "Communication module"},
]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _style(name, font="Arial", size=10, color=TEXT_DARK, align=TA_LEFT,
           bold=False, leading=None, space_before=0, space_after=0):
    return ParagraphStyle(
        name,
        fontName="Arial-Bold" if bold else font,
        fontSize=size,
        textColor=color,
        alignment=align,
        leading=leading or (size + 4),
        spaceBefore=space_before,
        spaceAfter=space_after,
    )


def _price(value: float) -> str:
    """Format as Polish PLN with dot-thousands and comma-decimal."""
    formatted = f"{value:,.2f}".replace(",", " ").replace(".", ",")
    return f"{formatted} zł"


def _fetch_logo(target_width_cm: float) -> Drawing | None:
    """Download the Yosensi SVG logo and return a scaled ReportLab Drawing."""
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(suffix=".svg")
        os.close(fd)
        urllib.request.urlretrieve(LOGO_URL, tmp_path)
        drawing = svg2rlg(tmp_path)
        if drawing is None:
            return None
        target_w = target_width_cm * cm
        scale = target_w / drawing.width
        drawing.width  = target_w
        drawing.height = drawing.height * scale
        drawing.transform = (scale, 0, 0, scale, 0, 0)
        return drawing
    except Exception as e:
        print(f"Warning: could not load logo – {e}")
        return None
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


# ── Main builder ──────────────────────────────────────────────────────────────

def build_pdf():
    page_w, page_h = A4
    margin = 2 * cm
    content_w = page_w - 2 * margin   # ≈ 17.1 cm

    doc = SimpleDocTemplate(
        OUTPUT_PATH,
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=margin,
    )

    elements = []

    # ── Header bar (dark background, title left / logo right) ─────────────────
    logo_drawing = _fetch_logo(target_width_cm=4.6)

    title_para = Paragraph(
        "Zestawienie kosztów produkcji",
        _style("hdr_title", size=18, color=TEXT_LIGHT, bold=True, leading=22),
    )

    logo_col_w = 5.2 * cm
    title_col_w = content_w - logo_col_w

    logo_cell = logo_drawing if logo_drawing else Paragraph("YOSENSI", _style("logo_fb", size=16, color=YO_GREEN, bold=True, align=TA_RIGHT))

    header_table = Table(
        [[title_para, logo_cell]],
        colWidths=[title_col_w, logo_col_w],
    )
    header_table.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, -1), YO_DARK_BG),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN",         (1, 0), (1,  0),  "RIGHT"),
        ("LEFTPADDING",   (0, 0), (0,  0),  16),
        ("RIGHTPADDING",  (1, 0), (1,  0),  14),
        ("TOPPADDING",    (0, 0), (-1, -1), 14),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
    ]))
    elements.append(header_table)

    # Green accent line
    elements.append(HRFlowable(
        width="100%", thickness=3, color=YO_GREEN, spaceAfter=8,
    ))

    # ── Subtitle (date / note) ────────────────────────────────────────────────
    today = datetime.date.today().strftime("%d.%m.%Y")
    elements.append(Paragraph(
        f"Wygenerowano: {today}  ·  Ceny netto w PLN (bez VAT)",
        _style("subtitle", size=9, color=TEXT_MUTED),
    ))
    elements.append(Spacer(1, 0.55 * cm))

    # ── Price table ───────────────────────────────────────────────────────────
    name_w  = 7.8 * cm
    price_w = (content_w - name_w) / 3

    s_hdr   = _style("th", size=9,  color=TEXT_LIGHT, bold=True,  align=TA_CENTER)
    s_hdr_l = _style("th_l", size=9, color=TEXT_LIGHT, bold=True, align=TA_LEFT)
    s_name  = _style("td_name", size=10, color=TEXT_DARK)
    s_note  = _style("td_note", size=8,  color=TEXT_MUTED, font="Arial-Italic")
    s_price = _style("td_price", size=10, color=TEXT_DARK, align=TA_CENTER)

    def _name_cell(dev):
        if dev["note"]:
            return [Paragraph(dev["name"], s_name), Paragraph(dev["note"], s_note)]
        return Paragraph(dev["name"], s_name)

    table_data = [[
        Paragraph("Urządzenie", s_hdr_l),
        Paragraph("1 – 99 szt.", s_hdr),
        Paragraph("100 – 999 szt.", s_hdr),
        Paragraph("1000+ szt.", s_hdr),
    ]]

    for dev in DEVICES:
        table_data.append([
            _name_cell(dev),
            Paragraph(_price(dev["lt100"]),  s_price),
            Paragraph(_price(dev["lt1000"]), s_price),
            Paragraph(_price(dev["gt1000"]), s_price),
        ])

    table = Table(
        table_data,
        colWidths=[name_w, price_w, price_w, price_w],
        repeatRows=1,
    )

    row_styles = []
    for i in range(1, len(table_data)):
        bg = ROW_ALT if i % 2 == 1 else ROW_WHITE
        row_styles.append(("BACKGROUND", (0, i), (-1, i), bg))

    table.setStyle(TableStyle([
        # Header row
        ("BACKGROUND",    (0, 0), (-1, 0), YO_BLACK),
        ("LINEBELOW",     (0, 0), (-1, 0), 2.5, YO_GREEN),
        ("TOPPADDING",    (0, 0), (-1, 0), 9),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 9),
        ("LEFTPADDING",   (0, 0), (-1, 0), 10),
        ("RIGHTPADDING",  (0, 0), (-1, 0), 10),
        # Data rows
        ("TOPPADDING",    (0, 1), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 7),
        ("LEFTPADDING",   (0, 1), (-1, -1), 10),
        ("RIGHTPADDING",  (0, 1), (-1, -1), 10),
        # Grid
        ("GRID",          (0, 0), (-1, -1), 0.4, BORDER_COLOR),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        *row_styles,
    ]))

    elements.append(table)

    # ── Footer note ───────────────────────────────────────────────────────────
    elements.append(Spacer(1, 0.5 * cm))
    elements.append(HRFlowable(width="100%", thickness=0.5, color=BORDER_COLOR))
    elements.append(Spacer(1, 0.15 * cm))
    elements.append(Paragraph(
        "Ceny jednostkowe przy zamówieniu w podanym przedziale ilościowym. "
        "Zawierają BOM, montaż oraz obudowę. Ceny netto bez VAT.",
        _style("footer", size=8, color=TEXT_MUTED),
    ))

    doc.build(elements)
    print(f"PDF zapisany: {OUTPUT_PATH}")


if __name__ == "__main__":
    build_pdf()
