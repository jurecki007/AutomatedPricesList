"""
pdf_comparison.py — Generate a clean PDF table from data/Comparison/ CSV files.

For each comparison CSV:
  - Groups parts by Category
  - Shows per-shop Price_100 + Stock (the most relevant single tier)
  - Highlights the cheapest shop in green
  - Shows totals row at the bottom

Usage:
    python pdf_comparison.py                  # all configured devices
    python pdf_comparison.py --tier 10        # use Price_10 instead of Price_100
"""

import argparse
import csv
import datetime
import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE_DIR       = Path(__file__).parent.parent
COMPARISON_DIR = BASE_DIR / "data" / "Comparison"
PARTS_DIR      = BASE_DIR / "data" / "Parts_Lists"
OUTPUT_PATH    = str(BASE_DIR / "data" / "Comparison" / "comparison_report.pdf")

# ── Device configuration ───────────────────────────────────────────────────────
# Add one entry per comparison report you want to include in the PDF.
# csv_file:   filename inside data/Comparison/
# parts_file: filename inside data/Parts_Lists/ (optional, shown as reference)
COMPARISON_CONFIG = [
    {
        "name":       "YO Everlink Pro — Supercap variant",
        "csv_file":   "YO_Everlink_Pro_Supercap_comparison.csv",
        "parts_file": "YO_Everlink_Pro_Supercap_parts_list.csv",
    },
    {
        "name":       "YO CoMod v2.0",
        "csv_file":   "YO_CoMod_v2.0_comparison.csv",
        "parts_file": "YO_CoMod_v2.0_parts_list.csv",
    },
]

# ── Fonts ──────────────────────────────────────────────────────────────────────
_FONTS_DIR = "C:/Windows/Fonts"
pdfmetrics.registerFont(TTFont("Arial",            f"{_FONTS_DIR}/arial.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Bold",       f"{_FONTS_DIR}/arialbd.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Italic",     f"{_FONTS_DIR}/ariali.ttf"))
pdfmetrics.registerFont(TTFont("Arial-BoldItalic", f"{_FONTS_DIR}/arialbi.ttf"))
pdfmetrics.registerFontFamily(
    "Arial",
    normal="Arial", bold="Arial-Bold",
    italic="Arial-Italic", boldItalic="Arial-BoldItalic",
)

# ── Colours ────────────────────────────────────────────────────────────────────
YO_GREEN      = colors.HexColor("#46c805")
YO_GREEN_DARK = colors.HexColor("#5eb030")
YO_BLACK      = colors.HexColor("#1A1A1A")
ROW_ALT       = colors.HexColor("#F3F3F3")
ROW_WHITE     = colors.white
BORDER_COLOR  = colors.HexColor("#D0D0D0")
TEXT_DARK     = colors.HexColor("#1A1A1A")
TEXT_LIGHT    = colors.white
TEXT_MUTED    = colors.HexColor("#666666")
COLOR_NO_DATA = colors.HexColor("#EEEEEE")
COLOR_CHEAPEST_BG = colors.HexColor("#D6F5C0")   # light green for cheapest cell
COLOR_CHEAPEST_FG = colors.HexColor("#2A7000")
COLOR_TOTAL_BG    = colors.HexColor("#E8E8E8")

SHOPS = ["Mouser", "DigiKey", "TME", "Farnell"]

# ── Styles ─────────────────────────────────────────────────────────────────────
def _style(name, **kw):
    defaults = dict(fontName="Arial", fontSize=7, leading=9, textColor=TEXT_DARK)
    defaults.update(kw)
    return ParagraphStyle(name, **defaults)

S_TITLE    = _style("title",    fontName="Arial-Bold", fontSize=16, leading=20, textColor=YO_BLACK)
S_SUBTITLE = _style("subtitle", fontName="Arial",      fontSize=9,  leading=12, textColor=TEXT_MUTED)
S_SECTION  = _style("section",  fontName="Arial-Bold", fontSize=10, leading=13, textColor=YO_GREEN_DARK)
S_HEADER   = _style("header",   fontName="Arial-Bold", fontSize=6,  leading=8,  textColor=TEXT_LIGHT,
                    alignment=TA_CENTER)
S_CELL     = _style("cell",     fontSize=6.5, leading=8, alignment=TA_LEFT)
S_CELL_C   = _style("cell_c",   fontSize=6.5, leading=8, alignment=TA_CENTER)
S_CELL_R   = _style("cell_r",   fontSize=6.5, leading=8, alignment=TA_RIGHT)
S_BOLD     = _style("bold",     fontName="Arial-Bold", fontSize=6.5, leading=8)
S_MUTED    = _style("muted",    fontSize=6,   leading=8, textColor=TEXT_MUTED, alignment=TA_CENTER)


# ── Helpers ────────────────────────────────────────────────────────────────────
_SHOP_SEARCH_URLS = {
    "Mouser":  "https://www.mouser.pl/Search/Refine?Keyword={pn}",
    "DigiKey": "https://www.digikey.com/en/products/result?keywords={pn}",
    "TME":     "https://www.tme.eu/pl/en/katalog/?search={pn}",
    "Farnell": "https://pl.farnell.com/search?st={pn}",
}

def _shop_url(shop: str, direct_url: str, part_number: str) -> str:
    """Return direct_url if available, else construct a shop search URL.
    Also normalises TME URLs to their Polish equivalent.
    """
    url = direct_url
    if url:
        url = url.replace("tme.eu/en/", "tme.eu/pl/en/", 1)
        url = url.replace("www.digikey.com", "www.digikey.pl", 1)
        return url
    import urllib.parse
    template = _SHOP_SEARCH_URLS.get(shop, "")
    if template:
        return template.format(pn=urllib.parse.quote(part_number, safe=""))
    return ""


def _fmt_price(val: str) -> str:
    """Format a price string to 4 decimal places, or '-' if empty."""
    if not val:
        return "–"
    try:
        return f"{float(val):.4f}"
    except ValueError:
        return val


def _fmt_stock(val: str) -> str:
    if not val:
        return "–"
    try:
        n = int(float(val))
        if n >= 1_000_000:
            return f"{n/1_000_000:.1f}M"
        if n >= 1_000:
            return f"{n/1_000:.0f}k"
        return str(n)
    except ValueError:
        return val


def _strip_annotation(val: str) -> float | None:
    """Extract numeric part from cheapest price (may have ' (N/M parts)' suffix)."""
    if not val:
        return None
    m = re.match(r"([\d.]+)", val.strip())
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass
    return None


# ── CSV loading ────────────────────────────────────────────────────────────────
def load_comparison(csv_path: Path) -> list[dict]:
    with open(csv_path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ── Table building ─────────────────────────────────────────────────────────────
def build_table(rows: list[dict], tier: int) -> tuple[list, list]:
    """
    Returns (table_data, style_commands) for the given price tier.

    Columns:
      Part Number | Cat | Qty || Mouser Price | Mouser Stock | DK Price | DK Stock |
      TME Price | TME Stock | Farnell Price | Farnell Stock ||
      Cheapest Shop | Cheapest Price | Total (Price×Qty)
    """
    t = str(tier)

    # ── Header rows ────────────────────────────────────────────────────────────
    # Row 0: group headers spanning shop pairs
    # Row 1: individual column headers
    def ph(text):
        return Paragraph(text, S_HEADER)

    header0 = [
        ph(""), ph(""), ph(""),        # Part / Cat / Qty
        ph("Mouser"), ph(""),
        ph("DigiKey"), ph(""),
        ph("TME"), ph(""),
        ph("Farnell"), ph(""),
        ph("Cheapest"), ph(""), ph(""),
    ]
    header1 = [
        ph("Part Number"), ph("Cat"), ph("Qty"),
        ph(f"Price {t}"), ph("Stock"),
        ph(f"Price {t}"), ph("Stock"),
        ph(f"Price {t}"), ph("Stock"),
        ph(f"Price {t}"), ph("Stock"),
        ph("Shop"), ph(f"Price {t}"), ph(f"Total ×Qty"),
    ]

    table_data = [header0, header1]
    style_cmds = [
        # Overall table style
        ("FONTNAME",    (0, 0), (-1, -1), "Arial"),
        ("FONTSIZE",    (0, 0), (-1, -1), 6),
        ("LEADING",     (0, 0), (-1, -1), 8),
        ("BACKGROUND",  (0, 0), (-1, 1), YO_BLACK),
        ("TEXTCOLOR",   (0, 0), (-1, 1), TEXT_LIGHT),
        ("ALIGN",       (0, 0), (-1, 1), "CENTER"),
        ("VALIGN",      (0, 0), (-1, -1), "MIDDLE"),
        ("GRID",        (0, 0), (-1, -1), 0.3, BORDER_COLOR),
        ("TOPPADDING",  (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING",(0,0), (-1, -1), 2),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING",(0, 0), (-1, -1), 3),
        # Header group spans
        ("SPAN",        (0, 0), (2, 0)),   # Part/Cat/Qty merged
        ("SPAN",        (3, 0), (4, 0)),   # Mouser
        ("SPAN",        (5, 0), (6, 0)),   # DigiKey
        ("SPAN",        (7, 0), (8, 0)),   # TME
        ("SPAN",        (9, 0), (10, 0)),  # Farnell
        ("SPAN",        (11, 0), (13, 0)), # Cheapest
        # Separator lines between shop groups
        ("LINEAFTER",   (2, 0), (2, -1), 1.0, YO_GREEN),
        ("LINEAFTER",   (4, 0), (4, -1), 0.5, colors.HexColor("#444444")),
        ("LINEAFTER",   (6, 0), (6, -1), 0.5, colors.HexColor("#444444")),
        ("LINEAFTER",   (8, 0), (8, -1), 0.5, colors.HexColor("#444444")),
        ("LINEAFTER",   (10, 0),(10, -1), 1.0, YO_GREEN),
    ]

    # ── Group rows by Category ─────────────────────────────────────────────────
    # Collect non-TOTAL rows
    data_rows = [r for r in rows if not (r.get("Part_Number") or "").startswith("TOTAL")
                 and not (r.get("Category") or "").startswith("TOTAL")]
    total_rows = [r for r in rows if (r.get("Part_Number") or "").startswith("TOTAL")
                  or (r.get("Category") or "").startswith("TOTAL")]

    # Sort by category then part number
    data_rows.sort(key=lambda r: (r.get("Category", ""), r.get("Part_Number", "")))

    current_category = None
    row_idx = 2  # 0 and 1 are headers

    for row in data_rows:
        cat = row.get("Category") or ""
        part = row.get("Part_Number") or ""
        qty_raw = row.get("Quantity") or "1"
        try:
            qty = int(float(qty_raw))
        except ValueError:
            qty = 1

        # Category separator row
        if cat != current_category:
            current_category = cat
            cat_label = Paragraph(f"<b>{cat}</b>", S_SECTION)
            cat_row = [cat_label] + [""] * 13
            table_data.append(cat_row)
            style_cmds += [
                ("SPAN",       (0, row_idx), (13, row_idx)),
                ("BACKGROUND", (0, row_idx), (13, row_idx), colors.HexColor("#DDEEDD")),
                ("TOPPADDING", (0, row_idx), (13, row_idx), 3),
                ("BOTTOMPADDING", (0, row_idx), (13, row_idx), 3),
            ]
            row_idx += 1

        # Determine which shop is cheapest for this tier
        cheapest_shop = (row.get(f"Cheapest_Shop_{t}") or "").strip()

        # Build price/stock cells per shop, highlight cheapest
        shop_cells = []
        for shop in SHOPS:
            price_key = f"{shop}_Price_{t}"
            stock_key = f"{shop}_Stock"
            price_val = row.get(price_key, "")
            stock_val = row.get(stock_key, "")
            shop_cells.append(_fmt_price(price_val))
            shop_cells.append(_fmt_stock(stock_val))

        # Cheapest
        cheapest_price_raw = row.get(f"Cheapest_Price_{t}", "")
        cheapest_price_num = _strip_annotation(cheapest_price_raw)
        cheapest_price_fmt = f"{cheapest_price_num:.4f}" if cheapest_price_num is not None else "–"

        # Total = cheapest_price × qty
        if cheapest_price_num is not None:
            total_fmt = f"{cheapest_price_num * qty:.4f}"
        else:
            total_fmt = "–"

        # Cheapest shop cell: clickable link (direct URL or fallback search URL)
        cheapest_url = _shop_url(
            cheapest_shop,
            row.get(f"{cheapest_shop}_URL", "").strip() if cheapest_shop else "",
            part,
        )
        if cheapest_url:
            shop_cell = Paragraph(f'<a href="{cheapest_url}" color="#2A7000"><u>{cheapest_shop}</u></a>', S_CELL_C)
        else:
            shop_cell = Paragraph(cheapest_shop, S_CELL_C)

        def pc(text, style=S_CELL_R):
            return Paragraph(text, style)

        table_row = [
            Paragraph(part, S_CELL),
            Paragraph(cat[:3].upper(), S_CELL_C),
            Paragraph(str(qty), S_CELL_C),
        ] + [pc(c) for c in shop_cells] + [
            shop_cell,
            Paragraph(cheapest_price_fmt, S_CELL_R),
            Paragraph(total_fmt, S_BOLD if cheapest_price_num else S_MUTED),
        ]

        table_data.append(table_row)

        # Alternating row colour
        bg = ROW_WHITE if (row_idx % 2 == 0) else ROW_ALT
        style_cmds.append(("BACKGROUND", (0, row_idx), (-1, row_idx), bg))

        # Highlight cheapest shop column in green
        if cheapest_shop:
            try:
                shop_col_start = 3 + SHOPS.index(cheapest_shop) * 2
                style_cmds += [
                    ("BACKGROUND", (shop_col_start, row_idx), (shop_col_start + 1, row_idx), COLOR_CHEAPEST_BG),
                    ("TEXTCOLOR",  (shop_col_start, row_idx), (shop_col_start + 1, row_idx), COLOR_CHEAPEST_FG),
                    ("FONTNAME",   (shop_col_start, row_idx), (shop_col_start + 1, row_idx), "Arial-Bold"),
                ]
            except ValueError:
                pass

        row_idx += 1

    # ── TOTAL rows from CSV ────────────────────────────────────────────────────
    # These are the aggregated totals computed by compare_prices.py
    for row in total_rows:
        part = row.get("Part_Number") or row.get("Category") or "TOTAL"
        cheapest_price_raw = row.get(f"Cheapest_Price_{t}", "")

        total_row_cells = [
            Paragraph(f"<b>{part}</b>", S_BOLD),
            Paragraph("", S_CELL_C),
            Paragraph("", S_CELL_C),
        ]
        for shop in SHOPS:
            price_val = row.get(f"{shop}_Price_{t}", "")
            stock_val = row.get(f"{shop}_Stock", "")
            total_row_cells.append(Paragraph(_fmt_price(price_val), S_BOLD))
            total_row_cells.append(Paragraph(_fmt_stock(stock_val), S_CELL_C))

        total_row_cells += [
            Paragraph(row.get(f"Cheapest_Shop_{t}", ""), S_CELL_C),
            Paragraph(cheapest_price_raw or "–", S_BOLD),
            Paragraph("", S_CELL),
        ]
        table_data.append(total_row_cells)
        style_cmds += [
            ("BACKGROUND",   (0, row_idx), (-1, row_idx), COLOR_TOTAL_BG),
            ("LINEABOVE",    (0, row_idx), (-1, row_idx), 1.0, YO_BLACK),
            ("FONTNAME",     (0, row_idx), (-1, row_idx), "Arial-Bold"),
        ]
        row_idx += 1

    return table_data, style_cmds


# ── Column widths ──────────────────────────────────────────────────────────────
# Landscape A4 usable width ≈ 257mm
COL_WIDTHS = [
    50*mm,   # Part Number
    14*mm,   # Category
    8*mm,    # Qty
    # Mouser
    17*mm,   # Price
    13*mm,   # Stock
    # DigiKey
    17*mm,
    13*mm,
    # TME
    17*mm,
    13*mm,
    # Farnell
    17*mm,
    13*mm,
    # Cheapest
    16*mm,   # Shop
    17*mm,   # Price
    17*mm,   # Total
]  # sum = 50+14+8 + 4*(17+13) + 16+17+17 = 242mm ✓


# ── Document builder ───────────────────────────────────────────────────────────
def build_pdf(tier: int = 100):
    entries = []
    for cfg in COMPARISON_CONFIG:
        csv_path = COMPARISON_DIR / cfg["csv_file"]
        if not csv_path.exists():
            print(f"WARNING: {csv_path} not found — skipping")
            continue
        entries.append((cfg["name"], csv_path, cfg.get("parts_file", "")))

    if not entries:
        print("No comparison files found. Check COMPARISON_CONFIG.")
        return

    doc = SimpleDocTemplate(
        OUTPUT_PATH,
        pagesize=landscape(A4),
        leftMargin=1.8*cm,
        rightMargin=1.8*cm,
        topMargin=1.5*cm,
        bottomMargin=1.5*cm,
    )

    story = []
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    # ── Cover / global header ─────────────────────────────────────────────────
    story.append(Paragraph("Parts Price Comparison Report", S_TITLE))
    story.append(Spacer(1, 3*mm))
    story.append(Paragraph(
        f"Generated: {now} &nbsp;|&nbsp; Price tier shown: x{tier} units &nbsp;|&nbsp; "
        f"Prices in PLN (net) &nbsp;|&nbsp; Green = cheapest supplier for that part",
        S_SUBTITLE,
    ))
    story.append(Spacer(1, 4*mm))
    story.append(HRFlowable(width="100%", thickness=1.5, color=YO_GREEN))
    story.append(Spacer(1, 6*mm))

    for i, (title, csv_path, parts_file) in enumerate(entries):
        rows = load_comparison(csv_path)

        if not rows:
            continue

        # Section title + parts list reference
        subtitle_parts = []
        if parts_file:
            subtitle_parts.append(f"Parts list: {parts_file}")
        subtitle_text = " &nbsp;|&nbsp; ".join(subtitle_parts) if subtitle_parts else ""

        story.append(Paragraph(title, S_SECTION))
        if subtitle_text:
            story.append(Spacer(1, 1*mm))
            story.append(Paragraph(subtitle_text, S_SUBTITLE))
        story.append(Spacer(1, 2*mm))

        table_data, style_cmds = build_table(rows, tier)

        tbl = Table(table_data, colWidths=COL_WIDTHS, repeatRows=2)
        tbl.setStyle(TableStyle(style_cmds))
        story.append(tbl)
        story.append(Spacer(1, 6*mm))

        # Page break between files (not after last)
        if i < len(entries) - 1:
            story.append(PageBreak())

    doc.build(story)
    print(f"Saved: {OUTPUT_PATH}")


# ── Entry point ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate comparison PDF from data/Comparison/")
    parser.add_argument(
        "--tier", type=int, choices=[1, 10, 100, 1000], default=100,
        help="Price tier to display (default: 100)",
    )
    args = parser.parse_args()
    build_pdf(tier=args.tier)
