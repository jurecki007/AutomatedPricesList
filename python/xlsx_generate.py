"""
xlsx_generate.py — Generate an XLSX cost summary from data/Prices/ CSV files.

Mirrors the layout of pdf_generate.py (device rows × 4 price tiers, PLN + EUR).
Imports device config and data-loading logic directly from pdf_generate.py
so any changes there are automatically reflected here.
"""

import datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from pdf_generate import PRICE_TIERS, fetch_eur_rate, load_all_devices

BASE_DIR    = Path(__file__).parent.parent
OUTPUT_PATH = BASE_DIR / "data" / "Final" / "device_price_summary.xlsx"

# ── Brand colours (openpyxl ARGB, no leading #) ───────────────────────────────
_C_BLACK   = "FF1A1A1A"
_C_GREEN   = "FF46C805"
_C_ALT_ROW = "FFF3F3F3"
_C_WHITE   = "FFFFFFFF"
_C_WARN    = "FFCC4400"
_C_MUTED   = "FF666666"

# Column layout: A=name, then (PLN, EUR, RRP) per tier → 1 + 4×3 = 13 cols total
_TIER_LABELS  = ["1 szt.", "10 szt.", "100 szt.", "1 000 szt."]
_LAST_COL     = 13
_LAST_COL_LTR = get_column_letter(_LAST_COL)


# ── Style helpers ─────────────────────────────────────────────────────────────

def _fill(argb: str) -> PatternFill:
    return PatternFill("solid", fgColor=argb)


def _font(bold=False, italic=False, color=_C_BLACK, size=10) -> Font:
    return Font(name="Arial", bold=bold, italic=italic, color=color, size=size)


def _align(horizontal="left", wrap=False) -> Alignment:
    return Alignment(horizontal=horizontal, vertical="center", wrap_text=wrap)


def _bottom_border(color: str) -> Border:
    return Border(bottom=Side(border_style="medium", color=color))


def _right_border(color: str) -> Border:
    return Border(right=Side(border_style="thin", color=color))


# ── XLSX builder ──────────────────────────────────────────────────────────────

def build_xlsx(devices: list, eur_rate: float | None = None) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Zestawienie kosztów"

    # Column widths: name wide, PLN/EUR narrower, RRP wider for manual entry
    ws.column_dimensions["A"].width = 30
    for tier_idx in range(4):
        pln_col = 2 + tier_idx * 3
        ws.column_dimensions[get_column_letter(pln_col)].width     = 13  # PLN
        ws.column_dimensions[get_column_letter(pln_col + 1)].width = 13  # EUR
        ws.column_dimensions[get_column_letter(pln_col + 2)].width = 14  # RRP

    # ── Row 1: tier group headers (span PLN+EUR+RRP) ───────────────────────────
    ws.cell(row=1, column=1, value="Urządzenie").fill = _fill(_C_BLACK)
    ws.cell(row=1, column=1).font      = _font(bold=True, color=_C_WHITE)
    ws.cell(row=1, column=1).alignment = _align("left")
    ws.cell(row=1, column=1).border    = _bottom_border(_C_GREEN)

    for tier_idx, label in enumerate(_TIER_LABELS):
        pln_col = 2 + tier_idx * 3
        rrp_col = pln_col + 2
        c = ws.cell(row=1, column=pln_col, value=label)
        c.fill      = _fill(_C_BLACK)
        c.font      = _font(bold=True, color=_C_WHITE)
        c.alignment = _align("center")
        c.border    = _bottom_border(_C_GREEN)
        ws.merge_cells(start_row=1, start_column=pln_col, end_row=1, end_column=rrp_col)

    ws.row_dimensions[1].height = 20

    # ── Row 2: PLN / EUR / RRP sub-headers ────────────────────────────────────
    ws.cell(row=2, column=1, value="").fill = _fill(_C_BLACK)
    for tier_idx in range(4):
        pln_col = 2 + tier_idx * 3
        for col, label in ((pln_col, "PLN"), (pln_col + 1, "EUR"), (pln_col + 2, "RRP")):
            c = ws.cell(row=2, column=col, value=label)
            c.fill      = _fill(_C_BLACK)
            c.font      = _font(bold=True, color=_C_WHITE, size=8)
            c.alignment = _align("center")
            c.border    = _bottom_border(_C_GREEN)

    ws.row_dimensions[2].height = 16

    # ── Row 3: subtitle ────────────────────────────────────────────────────────
    today    = datetime.date.today().strftime("%d.%m.%Y")
    eur_note = f"  ·  1 EUR = {eur_rate:.4f} zł (NBP)" if eur_rate else ""
    c = ws.cell(
        row=3, column=1,
        value=f"Wygenerowano: {today}  ·  Ceny netto (PLN bez VAT){eur_note}  ·  Źródło: data/Prices/",
    )
    c.font      = _font(italic=True, color=_C_MUTED, size=8)
    c.alignment = _align("left")
    ws.merge_cells(f"A3:{_LAST_COL_LTR}3")
    ws.row_dimensions[3].height = 13

    # ── Rows 4+: device data ───────────────────────────────────────────────────
    for i, dev in enumerate(devices):
        row        = i + 4
        row_fill   = _fill(_C_ALT_ROW if i % 2 == 0 else _C_WHITE)
        missing    = dev.get("missing") or []
        name_color = _C_WARN if missing else _C_BLACK

        # Device name cell
        name_text = dev["name"]
        if dev.get("note"):
            name_text += f"  ({dev['note']})"
        if missing:
            name_text += f"  ⚠ brak: {', '.join(missing[:3])}"
            if len(missing) > 3:
                name_text += f" (+{len(missing) - 3})"

        c = ws.cell(row=row, column=1, value=name_text)
        c.fill      = row_fill
        c.font      = _font(bold=True, color=name_color)
        c.alignment = _align("left")

        # PLN + EUR + RRP columns for each tier
        for tier_idx, tier in enumerate(PRICE_TIERS):
            pln_col = 2 + tier_idx * 3
            eur_col = pln_col + 1
            rrp_col = pln_col + 2
            val     = dev.get(tier, 0.0) if dev.get("loaded", False) else 0.0

            # PLN
            pln_cell = ws.cell(row=row, column=pln_col)
            pln_cell.fill      = row_fill
            pln_cell.alignment = _align("right")
            if val:
                pln_cell.value         = round(val, 2)
                pln_cell.number_format = '#,##0.00 "zł"'
                pln_cell.font          = _font(color=name_color)
            else:
                pln_cell.font = _font(italic=True, color=_C_MUTED)

            # EUR
            eur_cell = ws.cell(row=row, column=eur_col)
            eur_cell.fill      = row_fill
            eur_cell.alignment = _align("right")
            if val and eur_rate:
                eur_cell.value         = round(val / eur_rate, 2)
                eur_cell.number_format = '#,##0.00 "€"'
                eur_cell.font          = _font(color=name_color)
            else:
                eur_cell.font = _font(italic=True, color=_C_MUTED)

            # RRP — empty, for manual entry
            rrp_cell = ws.cell(row=row, column=rrp_col)
            rrp_cell.fill      = row_fill
            rrp_cell.alignment = _align("right")
            rrp_cell.number_format = '#,##0.00 "€"'

            # Border after RRP to separate tier groups
            if tier_idx < 3:
                rrp_cell.border = _right_border("FFD0D0D0")

        ws.row_dimensions[row].height = 18

    # ── Missing-parts legend ───────────────────────────────────────────────────
    all_missing = [
        f"{dev['name']}: {', '.join(dev['missing'])}"
        for dev in devices if dev.get("missing")
    ]
    next_row = len(devices) + 5

    if all_missing:
        c = ws.cell(
            row=next_row, column=1,
            value="Brakujące wyceny (NOT FOUND — nie uwzględnione w sumie):",
        )
        c.font = _font(bold=True, color=_C_WARN, size=8)
        ws.merge_cells(f"A{next_row}:{_LAST_COL_LTR}{next_row}")
        next_row += 1

        for line in all_missing:
            c = ws.cell(row=next_row, column=1, value=f"• {line}")
            c.font = _font(color=_C_WARN, size=8)
            ws.merge_cells(f"A{next_row}:{_LAST_COL_LTR}{next_row}")
            next_row += 1

        next_row += 1

    # ── Footer ─────────────────────────────────────────────────────────────────
    c = ws.cell(
        row=next_row, column=1,
        value=(
            "Ceny jednostkowe przy zamówieniu komponentów w ilości odpowiadającej "
            "podanej liczbie urządzeń. Zawierają BOM, montaż oraz PCB. "
            "Ceny netto, mieszane waluty (EUR/PLN)."
        ),
    )
    c.font      = _font(italic=True, color=_C_MUTED, size=8)
    c.alignment = _align("left", wrap=True)
    ws.merge_cells(f"A{next_row}:{_LAST_COL_LTR}{next_row}")
    ws.row_dimensions[next_row].height = 32

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUTPUT_PATH)
    print(f"\nXLSX zapisany: {OUTPUT_PATH}")


# ── Entry point ────────────────────────────────────────────────────────────────

def main() -> None:
    print("Fetching EUR/PLN rate...")
    eur_rate = fetch_eur_rate()
    print("Loading device prices...")
    devices = load_all_devices()
    print("\nBuilding XLSX...")
    build_xlsx(devices, eur_rate=eur_rate)


if __name__ == "__main__":
    main()
