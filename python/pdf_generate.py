"""
pdf_generate.py — Generate a PDF cost summary from data/Prices/ CSV files.

For each device:
  - Reads {device}_prices_only.csv for unit prices at 4 quantity tiers
  - Reads the matching parts list for per-PCB quantities
  - Computes total device cost = sum(unit_price × qty_per_pcb) over all parts
  - STATIC and CoMod assembly rows are already per-device costs (qty multiplier = 1)

Currency note: prices are in the currency returned by each supplier API
(PLN from Mouser PL, EUR from TME, USD from DigiKey).  The totals are
approximate mixed-currency sums — suitable for internal cost tracking.
"""

import csv
import datetime
import json
import os
import tempfile
import urllib.request
from pathlib import Path

from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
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

# ── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR   = Path(__file__).parent.parent
PRICES_DIR = BASE_DIR / "data" / "Prices"
PARTS_DIR  = BASE_DIR / "data" / "Parts_Lists"
OUTPUT_PATH = str(BASE_DIR / "data" / "Final" / "device_price_summary.pdf")
LOGO_URL    = "https://yosensi.io/images/yosensi_logo.svg"

# ── Fonts ─────────────────────────────────────────────────────────────────────
_FONTS_DIR = "C:/Windows/Fonts"
pdfmetrics.registerFont(TTFont("Arial",           f"{_FONTS_DIR}/arial.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Bold",      f"{_FONTS_DIR}/arialbd.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Italic",    f"{_FONTS_DIR}/ariali.ttf"))
pdfmetrics.registerFont(TTFont("Arial-BoldItalic",f"{_FONTS_DIR}/arialbi.ttf"))
pdfmetrics.registerFontFamily(
    "Arial",
    normal="Arial", bold="Arial-Bold",
    italic="Arial-Italic", boldItalic="Arial-BoldItalic",
)

# ── Brand colours ─────────────────────────────────────────────────────────────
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
COLOR_WARN    = colors.HexColor("#CC4400")

# ── Device configuration ───────────────────────────────────────────────────────
# prices_key: stem of the _prices_only.csv file (without suffix)
# parts_file: filename in data/Parts_Lists/
DEVICES_CONFIG = [
    {
        "name":       "YO Agri Pro",
        "prices_key": "YO_Agri_Pro",
        "parts_file": "YO_Agri_Pro_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Air Pressure Monitor",
        "prices_key": "YO_Air_Pressure_Monitor",
        "parts_file": "YO_Air_Pressure_Monitor_parts_list.csv",
        "note":       "",
    },

    {
        "name":       "YO People Counter",
        "prices_key": "YO_Radar",
        "parts_file": "YO_Radar_parts_list.csv",
        "note":       "",
    },

    {
        "name":       "YO Relay Switch",
        "prices_key": "YO_Relay_Switch",
        "parts_file": "YO_Relay_Switch_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Distance",
        "prices_key": "YO_Distance",
        "parts_file": "YO_Distance_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Ambience",
        "prices_key": "YO_Ambience",
        "parts_file": "YO_Ambience_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Analog",
        "prices_key": "YO_Analog",
        "parts_file": "YO_Analog_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Meter Reader 2.0",
        "prices_key": "YO_Meter_Reader_v2.0",
        "parts_file": "YO_Meter_Reader_v2.0_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Modbus",
        "prices_key": "YO_RS485",
        "parts_file": "YO_RS485_parts_list.csv",
        "note":       "",
    },
    
    {
        "name":       "YO LoRadio",
        "prices_key": "YO_LoRadio",
        "parts_file": "YO_LoRadio_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO 360",
        "prices_key": "YO_360",
        "parts_file": "YO_360_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO H2O",
        "prices_key": "YO_H2O",
        "parts_file": "YO_H2O_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Pure Pro v3.1",
        "prices_key": "YO_Pure_Pro_v3.1",
        "parts_file": "YO_Pure_Pro_v3.1_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Pure Pro v3.1 PMX",
        "prices_key": "YO_Pure_Pro_v3.1_PMX",
        "parts_file": "YO_Pure_Pro_v3.1_PMX_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Pulse",
        "prices_key": "YO_Pulse",
        "parts_file": "YO_Pulse_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Airflow Pro Dual",
        "prices_key": "YO_Airflow_Pro_Dual",
        "parts_file": "YO_Airflow_Pro_Dual_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Agri Box",
        "prices_key": "YO_Agri_Box",
        "parts_file": "YO_Agri_Box_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Refrigerant Monitor",
        "prices_key": "YO_Refrigerant_Monitor",
        "parts_file": "YO_Refrigerant_Monitor_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Meter Pulse",
        "prices_key": "YO_Meter_Pulse",
        "parts_file": "YO_Meter_Pulse_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Airflow Pro",
        "prices_key": "YO_Airflow_Pro",
        "parts_file": "YO_Airflow_Pro_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO PMx",
        "prices_key": "YO_PMx",
        "parts_file": "YO_PMx_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Power",
        "prices_key": "YO_Power",
        "parts_file": "YO_Power_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Atmos",
        "prices_key": "YO_Atmos_v1.0",
        "parts_file": "YO_Atmos_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Vibration Monitor",
        "prices_key": "YO_Vibration_Monitor",
        "parts_file": "YO_Vibration_Monitor_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Temp",
        "prices_key": "YO_Temp",
        "parts_file": "YO_Temp_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO CoMod v2.0",
        "prices_key": "YO_CoMod_v2.0",
        "parts_file": "YO_CoMod_v2.0_parts_list.csv",
        "note":       "Communication module",
    },
    {
        "name":       "YO Everlink Pro",
        "prices_key": "YO_Everlink_Pro",
        "parts_file": "YO_Everlink_Pro_parts_list.csv",
        "note":       "",
    },
    {
        "name":       "YO Everlink Pro (with supercap)",
        "prices_key": "YO_Everlink_Pro_Supercap",
        "parts_file": "YO_Everlink_Pro_Supercap_parts_list.csv",
        "note":       "",
    },
]

PRICE_TIERS = ("Price_1", "Price_10", "Price_100", "Price_1000")
# Shops whose CSV rows already represent a complete per-device cost (no qty multiply)
_PER_DEVICE_SHOPS = {"STATIC", "YO_CoMod_v2.0"}


# ── Data loading ──────────────────────────────────────────────────────────────

def _load_quantities(parts_file: Path) -> dict:
    """Return {part_number: int(quantity)} from a parts list CSV."""
    quantities = {}
    if not parts_file.exists():
        return quantities
    with open(parts_file, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            pn = (row.get("Part Number") or "").strip()
            if not pn:
                continue
            try:
                qty = max(1, int(float(row.get("Quantity") or 1)))
            except (TypeError, ValueError):
                qty = 1
            quantities[pn] = qty
    return quantities


def compute_device_totals(prices_key: str, parts_file: str) -> dict:
    """
    Compute per-device cost totals at each price tier.

    Returns:
        {
          "Price_1":   float,
          "Price_10":  float,
          "Price_100": float,
          "Price_1000": float,
          "missing":   [part_number, ...],   # NOT FOUND parts
          "loaded":    bool,                  # False if prices file missing
        }
    """
    prices_path = PRICES_DIR / f"{prices_key}_prices_only.csv"
    parts_path  = PARTS_DIR  / parts_file

    result = {t: 0.0 for t in PRICE_TIERS}
    result["missing"] = []
    result["loaded"]  = False

    if not prices_path.exists():
        print(f"  [WARN] prices file not found: {prices_path.name}")
        return result

    quantities = _load_quantities(parts_path)
    result["loaded"] = True

    with open(prices_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            pn   = (row.get("Part_Number") or "").strip()
            shop = (row.get("Shop") or "").strip()

            if shop == "NOT FOUND":
                result["missing"].append(pn)
                continue

            # Per-device shops are already the full cost for 1 device
            if shop in _PER_DEVICE_SHOPS:
                qty = 1
            else:
                qty = quantities.get(pn, 1)

            # CoMod is always ordered at 100-unit pricing regardless of device tier
            if shop == "YO_CoMod_v2.0":
                comod_price = float(row.get("Price_100") or 0)
                for tier in PRICE_TIERS:
                    result[tier] += comod_price
            else:
                for tier in PRICE_TIERS:
                    try:
                        result[tier] += float(row.get(tier) or 0) * qty
                    except (TypeError, ValueError):
                        pass

    return result


def load_all_devices() -> list:
    """Load and compute totals for every device in DEVICES_CONFIG."""
    devices = []
    for cfg in DEVICES_CONFIG:
        print(f"  Loading {cfg['prices_key']} ...", end=" ")
        totals = compute_device_totals(cfg["prices_key"], cfg["parts_file"])
        missing_count = len(totals["missing"])
        status = f"OK  (missing: {missing_count})" if missing_count else "OK"
        print(status)
        devices.append({**cfg, **totals})
    return devices


# ── PDF helpers ───────────────────────────────────────────────────────────────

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
    """Format as a number with dot-thousands and comma-decimal."""
    return f"{value:,.2f}".replace(",", " ").replace(".", ",") + " zł"


def _fetch_logo(target_width_cm: float) -> Drawing | None:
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


# ── EUR rate ──────────────────────────────────────────────────────────────────

def fetch_eur_rate() -> float | None:
    """Fetch current EUR/PLN mid rate from NBP API. Returns None on failure."""
    try:
        url = "https://api.nbp.pl/api/exchangerates/rates/a/eur/?format=json"
        with urllib.request.urlopen(url, timeout=10) as resp:
            data = json.loads(resp.read())
        rate = data["rates"][0]["mid"]
        print(f"  EUR/PLN rate: {rate} (NBP)")
        return float(rate)
    except Exception as e:
        print(f"  Warning: could not fetch EUR rate – {e}")
        return None


# ── PDF builder ───────────────────────────────────────────────────────────────

def build_pdf(devices: list, eur_rate: float | None = None) -> None:
    page_w, page_h = landscape(A4)   # 29.7 × 21 cm
    margin    = 1.8 * cm
    content_w = page_w - 2 * margin  # ≈ 26.1 cm

    doc = SimpleDocTemplate(
        OUTPUT_PATH,
        pagesize=landscape(A4),
        leftMargin=margin, rightMargin=margin,
        topMargin=margin,  bottomMargin=margin,
    )
    elements = []

    # ── Header bar ────────────────────────────────────────────────────────────
    logo_drawing = _fetch_logo(target_width_cm=4.6)

    title_para = Paragraph(
        "Zestawienie kosztów produkcji",
        _style("hdr_title", size=18, color=TEXT_LIGHT, bold=True, leading=22),
    )
    logo_col_w  = 5.2 * cm
    title_col_w = content_w - logo_col_w
    logo_cell = (
        logo_drawing
        if logo_drawing
        else Paragraph("YOSENSI", _style("logo_fb", size=16, color=YO_GREEN,
                                         bold=True, align=TA_RIGHT))
    )
    header_table = Table([[title_para, logo_cell]],
                         colWidths=[title_col_w, logo_col_w])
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
    elements.append(HRFlowable(width="100%", thickness=3, color=YO_GREEN, spaceAfter=8))

    # ── Subtitle ──────────────────────────────────────────────────────────────
    today = datetime.date.today().strftime("%d.%m.%Y")
    eur_note = f"  ·  1 EUR = {eur_rate:.4f} zł (NBP)" if eur_rate else ""
    elements.append(Paragraph(
        f"Wygenerowano: {today}  ·  Ceny netto (PLN + EUR, bez VAT){eur_note}  ·  Źródło: data/Prices/",
        _style("subtitle", size=9, color=TEXT_MUTED),
    ))
    elements.append(Spacer(1, 0.45 * cm))

    # ── Price table (2-row header, PLN+EUR per tier) ───────────────────────────
    # Columns: name | PLN | EUR | PLN | EUR | PLN | EUR | PLN | EUR  (9 total)
    name_w   = 6.0 * cm
    pair_w   = (content_w - name_w) / 4   # width for one PLN+EUR pair
    col_w    = pair_w / 2                  # single currency column

    s_hdr    = _style("th",       size=8,  color=TEXT_LIGHT, bold=True, align=TA_CENTER)
    s_hdr_l  = _style("th_l",     size=8,  color=TEXT_LIGHT, bold=True, align=TA_LEFT)
    s_hdr_sm = _style("th_sm",    size=7,  color=TEXT_LIGHT, bold=True, align=TA_CENTER)
    s_name   = _style("td_name",  size=9,  color=TEXT_DARK)
    s_note   = _style("td_note",  size=7,  color=TEXT_MUTED, font="Arial-Italic")
    s_warn   = _style("td_warn",  size=6,  color=COLOR_WARN, font="Arial-Italic")
    s_price  = _style("td_price", size=9,  color=TEXT_DARK,  align=TA_RIGHT)
    s_na     = _style("td_na",    size=8,  color=TEXT_MUTED, align=TA_RIGHT, font="Arial-Italic")

    def _name_cell(dev):
        parts = [Paragraph(dev["name"], s_name)]
        if dev["note"]:
            parts.append(Paragraph(dev["note"], s_note))
        if dev["missing"]:
            label = "brak wyceny: " + ", ".join(dev["missing"][:3])
            if len(dev["missing"]) > 3:
                label += f" (+{len(dev['missing']) - 3} więcej)"
            parts.append(Paragraph(label, s_warn))
        return parts if len(parts) > 1 else parts[0]

    def _pln_cell(value: float) -> Paragraph:
        return Paragraph(_price(value), s_price) if value else Paragraph("—", s_na)

    def _eur_cell(value: float) -> Paragraph:
        if not value or not eur_rate:
            return Paragraph("—", s_na)
        eur = value / eur_rate
        return Paragraph(f"{eur:,.2f}".replace(",", " ").replace(".", ",") + " €", s_price)

    # Header row 0: tier group labels (span 2 each)
    # Header row 1: PLN / EUR sub-labels
    hdr0 = [
        Paragraph("Urządzenie", s_hdr_l),
        Paragraph("1 szt.",     s_hdr), "",
        Paragraph("10 szt.",    s_hdr), "",
        Paragraph("100 szt.",   s_hdr), "",
        Paragraph("1 000 szt.", s_hdr), "",
    ]
    hdr1 = [
        "",
        Paragraph("PLN", s_hdr_sm), Paragraph("EUR", s_hdr_sm),
        Paragraph("PLN", s_hdr_sm), Paragraph("EUR", s_hdr_sm),
        Paragraph("PLN", s_hdr_sm), Paragraph("EUR", s_hdr_sm),
        Paragraph("PLN", s_hdr_sm), Paragraph("EUR", s_hdr_sm),
    ]
    table_data = [hdr0, hdr1]

    for dev in devices:
        if not dev["loaded"]:
            row_prices = [Paragraph("brak danych", s_na), ""] * 4
        else:
            row_prices = []
            for t in PRICE_TIERS:
                v = dev[t]
                row_prices += [_pln_cell(v), _eur_cell(v)]
        table_data.append([_name_cell(dev)] + row_prices)

    col_widths = [name_w] + [col_w] * 8

    row_styles = []
    for i in range(2, len(table_data)):
        bg = ROW_ALT if i % 2 == 0 else ROW_WHITE
        row_styles.append(("BACKGROUND", (0, i), (-1, i), bg))
        if devices[i - 2]["missing"]:
            row_styles.append(("LINERIGHT", (0, i), (0, i), 3, COLOR_WARN))

    table = Table(table_data, colWidths=col_widths, repeatRows=2)
    table.setStyle(TableStyle([
        # Header rows background
        ("BACKGROUND",    (0, 0), (-1, 1), YO_BLACK),
        ("LINEBELOW",     (0, 1), (-1, 1), 2.5, YO_GREEN),
        # Span tier labels across PLN+EUR pairs
        ("SPAN",          (1, 0), (2, 0)),
        ("SPAN",          (3, 0), (4, 0)),
        ("SPAN",          (5, 0), (6, 0)),
        ("SPAN",          (7, 0), (8, 0)),
        # Light separator between tier pairs (data rows)
        ("LINEAFTER",     (2, 2), (2, -1), 0.8, BORDER_COLOR),
        ("LINEAFTER",     (4, 2), (4, -1), 0.8, BORDER_COLOR),
        ("LINEAFTER",     (6, 2), (6, -1), 0.8, BORDER_COLOR),
        # Padding
        ("TOPPADDING",    (0, 0), (-1, 1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, 1), 6),
        ("LEFTPADDING",   (0, 0), (-1, -1), 6),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 6),
        ("TOPPADDING",    (0, 2), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 2), (-1, -1), 6),
        # Grid
        ("GRID",          (0, 0), (-1, -1), 0.4, BORDER_COLOR),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        *row_styles,
    ]))
    elements.append(table)

    # ── Missing-parts legend ──────────────────────────────────────────────────
    all_missing = [
        f"{dev['name']}: {', '.join(dev['missing'])}"
        for dev in devices if dev["missing"]
    ]
    if all_missing:
        elements.append(Spacer(1, 0.35 * cm))
        elements.append(Paragraph(
            "Brakujące wyceny (NOT FOUND — nie uwzględnione w sumie):",
            _style("miss_hdr", size=8, color=COLOR_WARN, bold=True),
        ))
        for line in all_missing:
            elements.append(Paragraph(
                f"• {line}",
                _style("miss_line", size=7, color=COLOR_WARN),
            ))

    # ── Footer ────────────────────────────────────────────────────────────────
    elements.append(Spacer(1, 0.5 * cm))
    elements.append(HRFlowable(width="100%", thickness=0.5, color=BORDER_COLOR))
    elements.append(Spacer(1, 0.15 * cm))
    elements.append(Paragraph(
        "Ceny jednostkowe przy zamówieniu komponentów w ilości odpowiadającej "
        "podanej liczbie urządzeń. Zawierają BOM, montaż oraz PCB. "
        "Ceny netto.",
        _style("footer", size=8, color=TEXT_MUTED),
    ))

    doc.build(elements)
    print(f"\nPDF zapisany: {OUTPUT_PATH}")


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    print("Fetching EUR/PLN rate...")
    eur_rate = fetch_eur_rate()
    print("Loading device prices...")
    devices = load_all_devices()
    print("\nBuilding PDF...")
    build_pdf(devices, eur_rate=eur_rate)


if __name__ == "__main__":
    main()
