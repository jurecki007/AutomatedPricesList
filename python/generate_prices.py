"""
generate_prices.py — Fetch component prices for all devices.

Fallback chain per part: Mouser → DigiKey → TME → Farnell → FALLBACK_PRICES.csv
A shop is accepted only if it has a price AND stock >= required quantity per PCB.

STATIC_PRICES.csv items (solder paste, manual assembly, PCBs) are appended to
each device's price file without API calls.

Output per device (written to data/Prices/):
  {device}_prices_only.csv   — ID, Part_Number, Price_1/10/100/1000, Shop, Stock, URL, Note
  {device}_product_urls.csv  — Part_Number, ID, Shop, Stock, URL, Note
  all_devices_product_urls.txt — combined, sectioned by device

STATIC_PRICES column mapping:
  PRICE_1 → Price_1  (1 unit / 1 PCB)
  PRICE_2 → Price_10 (small batch)
  PRICE_3 → Price_100 (medium batch)
  PRICE_5 → Price_1000 (large batch)
"""

import csv
import sys
from pathlib import Path


class _Interrupted(Exception):
    """Raised on Ctrl+C; carries partial rows collected before the interrupt."""
    def __init__(self, rows: list):
        self.rows = rows

from dotenv import load_dotenv

load_dotenv()

# Ensure src/ is importable
sys.path.insert(0, str(Path(__file__).parent / "src"))

from get_mouser_prices import get_mouser_price  # noqa: E402
from get_digikey_prices import get_digikey_price  # noqa: E402
from get_tme_prices import get_tme_price  # noqa: E402
from get_farnell_prices import get_farnell_price  # noqa: E402

BASE_DIR = Path(__file__).parent.parent
PARTS_DIR = BASE_DIR / "data" / "Parts_Lists"
PRICES_DIR = BASE_DIR / "data" / "Prices"
FALLBACK_CSV = BASE_DIR / "FALLBACK_PRICES.csv"
STATIC_CSV = BASE_DIR / "data" / "STATIC_PRICES.csv"

PRICES_DIR.mkdir(parents=True, exist_ok=True)

# Processing order matters: CoMod and LoRadio must go first (needed for HWCM020021/HWLR010000 lookups).
DEVICES = [
    # ("YO_CoMod_v2.0",        "YO_CoMod_v2.0_parts_list.csv"),
    # ("YO_Airflow_Pro",       "YO_Airflow_Pro_parts_list.csv"),
    # ("YO_PMx",               "YO_PMx_parts_list.csv"),
    # ("YO_Power",             "YO_Power_parts_list.csv"),
    # ("YO_Vibration_Monitor", "YO_Vibration_Monitor_parts_list.csv"),
    # ("YO_Atmos_v1.0",        "YO_Atmos_parts_list.csv"),
    # ("YO_Everlink_Pro",      "YO_Everlink_Pro_parts_list.csv"),
    ("YO_Everlink_Pro_Supercap", "YO_Everlink_Pro_Supercap_parts_list.csv"),
    # ("YO_Temp", "YO_Temp_parts_list.csv"),
    
    # ("YO_Airflow_Pro_Dual", "YO_Airflow_Pro_Dual_parts_list.csv"),
    # ("YO_Agri_Box", "YO_Agri_Box_parts_list.csv"),
    # ("YO_Refrigerant_Monitor", "YO_Refrigerant_Monitor_parts_list.csv"),
    # ("YO_Meter_Pulse", "YO_Meter_Pulse_parts_list.csv"),

    # ("YO_LoRadio", "YO_LoRadio_parts_list.csv"),
    # ("YO_360", "YO_360_parts_list.csv"),
    # ("YO_H2O", "YO_H2O_parts_list.csv"),
    # ("YO_Pure_Pro_v3.1_PMX", "YO_Pure_Pro_v3.1_PMX_parts_list.csv"),
    # ("YO_Pure_Pro_v3.1", {"parts_list": "YO_Pure_Pro_v3.1_PMX_parts_list.csv", "exclude": ["1-101638-10"]}),
    # ("YO_Pulse", "YO_Pulse_parts_list.csv"),

    # ("YO_Relay_Switch", "YO_Relay_Switch_parts_list.csv"),
    # ("YO_Distance", "YO_Distance_parts_list.csv"),
    # ("YO_Ambience", "YO_Ambience_parts_list.csv"),
    # ("YO_Analog", "YO_Analog_parts_list.csv"),
    # ("YO_Meter_Reader_v2.0", "YO_Meter_Reader_v2.0_parts_list.csv"),
    # ("YO_RS485", "YO_RS485_parts_list.csv"),

    # ("YO_Radar", "YO_Radar_parts_list.csv"),
    # ("YO_Air_Pressure_Monitor", "YO_Air_Pressure_Monitor_parts_list.csv"),
    # ("YO_Agri_Pro", "YO_Agri_Pro_parts_list.csv"),
]

# Parts list part numbers that map directly to a STATIC_PRICES item.
# These are PCBs ordered from board houses — skip the API chain entirely.
PCB_PART_MAP: dict[str, str] = {
    "REDACTED_PCB_01":                     "PCB_YO_Airflow_Pro",
    "REDACTED_PCB_02":                     "PCB_YO_PMx",
    "REDACTED_PCB_03":                     "PCB_YO_Power",
    "REDACTED_PCB_04":                     "PCB_YO_Vibration_Monitor",
    "REDACTED_PCB_05":                     "PCB_YO_Vibration_Monitor_Sensor",
    "REDACTED_PCB_06":                     "PCB_YO_CoMod_v2.0",
    "REDACTED_PCB_07":                     "PCB_YO_Everlink_Pro",
    "REDACTED_PCB_08":                     "PCB_YO_Atmos_v1.0",
    "REDACTED_PCB_09":                     "PCB_YO_Everlink_Pro_Supercap",
    "REDACTED_PCB_10":                     "PCB_YO_Temp",
    "REDACTED_PCB_11":                     "PCB_YO_Agri_Box",
    "REDACTED_PCB_12":                     "PCB_YO_Airflow_Pro_Dual",
    "REDACTED_PCB_13":                     "PCB_YO_Refrigerant_Monitor",
    "REDACTED_PCB_14":                     "PCB_YO_Meter_Pulse",
    "REDACTED_PCB_15":                     "PCB_YO_Relay_Switch_Base",
    "REDACTED_PCB_16":                     "PCB_YO_Relay_Switch_Led",
    "REDACTED_PCB_17":                     "PCB_YO_Relay_Switch_Module",
    "REDACTED_PCB_18":                     "PCB_YO_Distance",
    "REDACTED_PCB_19":                     "PCB_YO_360",
    "REDACTED_PCB_20":                     "PCB_YO_Ambience",
    "REDACTED_PCB_21":                     "PCB_YO_Analog",
    "REDACTED_PCB_22":                     "PCB_YO_Pulse",
    "REDACTED_PCB_23":                     "PCB_YO_H2O",
    "REDACTED_PCB_24":                     "PCB_YO_Meter_Reader_v2.0",
    "REDACTED_PCB_25":                     "PCB_YO_RS485_2",
    "REDACTED_PCB_26":                     "PCB_YO_RS485_2",
    "REDACTED_PCB_27":                     "PCB_YO_LoRadio",
    "REDACTED_PCB_28":                     "PCB_YO_Pure_Pro_v3.1",
    "REDACTED_PCB_29":                     "PCB_YO_Pure_Pro_v3.1_Connector",
    "REDACTED_PCB_30":                     "PCB_YO_Radar",
    "REDACTED_PCB_31":                     "PCB_YO_Air_Pressure_Monitor",
    "REDACTED_PCB_32":                     "PCB_YO_Agri_Pro",
}

PRICES_COLS = [
    "ID", "Part_Number", "Quantity",
    "Price_1", "Price_10", "Price_100", "Price_1000",
    "Total_1", "Total_10", "Total_100", "Total_1000",
    "Shop", "Stock", "URL", "Note",
]
URLS_COLS = ["Part_Number", "ID", "Shop", "Stock", "URL", "Note"]


# ---------------------------------------------------------------------------
# Loaders
# ---------------------------------------------------------------------------

def load_fallback() -> dict:
    """Load FALLBACK_PRICES.csv keyed by Part_Number (case-sensitive)."""
    fallback = {}
    if not FALLBACK_CSV.exists():
        print(f"  [WARN] FALLBACK_PRICES.csv not found at {FALLBACK_CSV}")
        return fallback
    with open(FALLBACK_CSV, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            pn = (row.get("Part_Number") or "").strip()
            if pn:
                fallback[pn] = row
    return fallback


def load_static() -> list:
    """Load STATIC_PRICES.csv as list of raw dicts."""
    if not STATIC_CSV.exists():
        print(f"  [WARN] STATIC_PRICES.csv not found at {STATIC_CSV}")
        return []
    with open(STATIC_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------------------
# Debug helpers
# ---------------------------------------------------------------------------

def _fmt_prices(result: dict) -> str:
    """Format price tiers as '0.1200 / 0.0950 / 0.0800 / 0.0680'."""
    def _f(v):
        return f"{float(v):.4f}" if v is not None else "   -  "
    return "  |  ".join([
        _f(result.get("Price_1")),
        _f(result.get("Price_10")),
        _f(result.get("Price_100")),
        _f(result.get("Price_1000")),
    ])


def _short_reason(reason: str) -> str:
    """Strip the URL hint from a rejection reason for compact display."""
    return reason.split(" | URL:")[0] if reason else ""


def _extract_url_hint(reason: str) -> str:
    """Pull a URL out of a rejection reason string."""
    if reason and "URL:" in reason:
        return reason.split("URL:")[-1].strip()
    return ""


# ---------------------------------------------------------------------------
# Price fetching
# ---------------------------------------------------------------------------

def fetch_price(part_number: str, required_qty: int, fallback: dict, tme_symbol: str = "") -> dict:
    """
    Try Mouser → DigiKey → TME → FALLBACK for one part.
    Prints a detailed trace of each attempt.
    Returns a dict with Price_1/10/100/1000, Shop, Stock, URL, Note.
    """
    notes = []
    url_hints = []

    # 1. Mouser
    print(f"         ├─ Mouser   ", end="", flush=True)
    result, reason = get_mouser_price(part_number, required_qty)
    if result:
        print(f"✓  stock={result['Stock']:>6}   {_fmt_prices(result)}")
        return {**result, "Shop": "Mouser", "Note": ""}
    short = _short_reason(reason)
    hint = _extract_url_hint(reason)
    url_tag = "  [URL saved]" if hint else ""
    print(f"✗  {short}{url_tag}")
    notes.append(reason)
    if hint:
        url_hints.append(f"Mouser: {hint}")

    # 2. DigiKey
    print(f"         ├─ DigiKey  ", end="", flush=True)
    result, reason = get_digikey_price(part_number, required_qty)
    if result:
        print(f"✓  stock={result['Stock']:>6}   {_fmt_prices(result)}")
        return {**result, "Shop": "DigiKey", "Note": ""}
    short = _short_reason(reason)
    hint = _extract_url_hint(reason)
    url_tag = "  [URL saved]" if hint else ""
    print(f"✗  {short}{url_tag}")
    notes.append(reason)
    if hint:
        url_hints.append(f"DigiKey: {hint}")

    # 3. TME
    print(f"         ├─ TME      ", end="", flush=True)
    result, reason = get_tme_price(tme_symbol or part_number, required_qty)
    if result:
        print(f"✓  stock={result['Stock']:>6}   {_fmt_prices(result)}")
        return {**result, "Shop": "TME", "Note": ""}
    short = _short_reason(reason)
    hint = _extract_url_hint(reason)
    url_tag = "  [URL saved]" if hint else ""
    print(f"✗  {short}{url_tag}")
    notes.append(reason)
    if hint:
        url_hints.append(f"TME: {hint}")

    # 4. Farnell
    print(f"         ├─ Farnell  ", end="", flush=True)
    result, reason = get_farnell_price(part_number, required_qty)
    if result:
        print(f"✓  stock={result['Stock']:>6}   {_fmt_prices(result)}")
        return {**result, "Shop": "Farnell", "Note": ""}
    short = _short_reason(reason)
    hint = _extract_url_hint(reason)
    url_tag = "  [URL saved]" if hint else ""
    print(f"✗  {short}{url_tag}")
    notes.append(reason)
    if hint:
        url_hints.append(f"Farnell: {hint}")

    # 5. FALLBACK_PRICES.csv
    print(f"         └─ Fallback ", end="", flush=True)
    fb = fallback.get(part_number)
    if fb:
        try:
            res = {
                "Price_1":    float(fb.get("Price_1")    or 0),
                "Price_10":   float(fb.get("Price_10")   or 0),
                "Price_100":  float(fb.get("Price_100")  or 0),
                "Price_1000": float(fb.get("Price_1000") or 0),
                "Shop":       fb.get("Shop", "FALLBACK"),
                "Stock":      int(fb.get("Stock", 0) or 0),
                "URL":        fb.get("URL", ""),
                "Note":       "Fallback used. APIs: " + "; ".join(filter(None, notes)),
            }
            print(f"[OK] shop={res['Shop']}  stock={res['Stock']:>6}   {_fmt_prices(res)}")
            return res
        except (ValueError, TypeError) as e:
            notes.append(f"Fallback parse error ({e})")
            print(f"[ERROR] parse error ({e})")
    else:
        print("[ERROR]  not in fallback")

    # All sources failed
    note = "; ".join(filter(None, notes))
    if url_hints:
        note += " | Manual review URLs: " + ", ".join(url_hints)
    print(f"         *** NOT FOUND ***")
    return {
        "Price_1": None, "Price_10": None, "Price_100": None, "Price_1000": None,
        "Shop": "NOT FOUND", "Stock": 0, "URL": "", "Note": note,
    }


# ---------------------------------------------------------------------------
# CoMod assembly price
# ---------------------------------------------------------------------------

def comod_assembly_price(comod_rows: list) -> dict:
    """Sum all component prices × quantity in the CoMod price rows (for HWCM020021)."""
    totals = {"Price_1": 0.0, "Price_10": 0.0, "Price_100": 0.0, "Price_1000": 0.0}
    for row in comod_rows:
        if (row.get("Part_Number") or "").startswith("TOTAL"):
            continue
        try:
            qty = int(float(row.get("Quantity") or 1))
        except (TypeError, ValueError):
            qty = 1
        for tier in totals:
            try:
                totals[tier] += float(row.get(tier) or 0) * qty
            except (TypeError, ValueError):
                pass
    return totals


def load_comod_rows_from_file() -> list | None:
    """
    Load YO_CoMod_v2.0_prices_only.csv from a previous run.
    Returns the rows as a list of dicts (same shape as in-memory comod_rows),
    or None if the file doesn't exist yet.
    """
    path = PRICES_DIR / "YO_CoMod_v2.0_prices_only.csv"
    if not path.exists():
        return None
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_loradio_rows_from_file() -> list | None:
    """
    Load YO_LoRadio_prices_only.csv from a previous run.
    Returns the rows as a list of dicts (same shape as in-memory loradio_rows),
    or None if the file doesn't exist yet.
    """
    path = PRICES_DIR / "YO_LoRadio_prices_only.csv"
    if not path.exists():
        return None
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------------------
# Static prices
# ---------------------------------------------------------------------------

def _static_row_from_item(item: dict, part_number_override: str | None = None) -> dict:
    """Build a price row dict from a STATIC_PRICES item row."""
    item_name = part_number_override or (item.get("ITEM") or "").strip()
    category = (item.get("CATEGORY") or "Other").strip()
    try:
        p1    = float(item.get("PRICE_1") or 0)
        p10   = float(item.get("PRICE_2") or 0)
        p100  = float(item.get("PRICE_3") or 0)
        p1000 = float(item.get("PRICE_5") or 0)
    except (TypeError, ValueError):
        p1 = p10 = p100 = p1000 = 0.0
    return {
        "ID":         category,
        "Part_Number": item_name,
        "Price_1":    p1,
        "Price_10":   p10,
        "Price_100":  p100,
        "Price_1000": p1000,
        "Quantity":   1,
        "Shop":       "STATIC",
        "Stock":      item.get("QUANTITY", 1),
        "URL":        "",
        "Note":       "Static price",
    }


def resolve_static_item(static_item_name: str, static_items: list) -> dict | None:
    """Return the STATIC_PRICES row matching item_name, or None."""
    for item in static_items:
        if (item.get("ITEM") or "").strip() == static_item_name:
            return item
    return None


def get_static_rows(device_name: str, static_items: list, skip: set | None = None) -> list:
    """
    Build price rows for static items (solder paste, assembly, PCB) for a device.
    PCB rows are device-specific (matched by ITEM = 'PCB_{device_name}').
    Solder paste and Manual assembly apply to every device.
    Items whose ITEM name is in `skip` are excluded (already added inline).
    """
    skip = skip or set()
    rows = []
    for item in static_items:
        item_name = (item.get("ITEM") or "").strip()
        category = (item.get("CATEGORY") or "Other").strip()

        if item_name in skip:
            continue

        if item_name.startswith("PCB_"):
            if item_name[4:] != device_name:
                continue  # PCB for a different device

        rows.append(_static_row_from_item(item))
    return rows


# ---------------------------------------------------------------------------
# Per-device processing
# ---------------------------------------------------------------------------

def _load_existing_rows(device_name: str) -> dict:
    """Load an existing prices CSV into a {part_number: row} dict, or {} if absent."""
    path = PRICES_DIR / f"{device_name}_prices_only.csv"
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {
            (r.get("Part_Number") or "").strip(): r
            for r in csv.DictReader(f)
            if (r.get("Part_Number") or "").strip()
        }


def process_device(
    device_name: str,
    parts_csv: Path,
    fallback: dict,
    static_items: list,
    comod_rows: list | None = None,
    loradio_rows: list | None = None,
    exclude: set[str] | None = None,
) -> list:
    """
    Fetch prices for every part in a device's parts list.
    If a prices file already exists, only re-fetches NOT FOUND parts and
    replaces their rows if a price is now found.
    Returns a list of row dicts ready for CSV output.

    exclude: optional set of Part Number strings to skip entirely.
    """
    if not parts_csv.exists():
        print(f"  [SKIP] Parts list not found: {parts_csv.name}")
        return []

    with open(parts_csv, newline="", encoding="utf-8") as f:
        parts = list(csv.DictReader(f))

    if exclude:
        before = len(parts)
        parts = [p for p in parts if (p.get("Part Number") or "").strip() not in exclude]
        skipped = before - len(parts)
        if skipped:
            print(f"  [EXCLUDE] Skipping {skipped} part(s): {', '.join(sorted(exclude))}")

    existing = _load_existing_rows(device_name)
    retry_mode = bool(existing)
    _PRIMARY_SHOPS = {"Mouser", "DigiKey", "TME", "Farnell", "STATIC", "YO_CoMod_v2.0", "YO_LoRadio"}
    retry_targets: set[str] = {
        pn for pn, r in existing.items()
        if (r.get("Shop") or "").strip() not in _PRIMARY_SHOPS
    }

    if retry_mode:
        not_found_count = sum(1 for pn in retry_targets if (existing[pn].get("Shop") or "").strip() == "NOT FOUND")
        fallback_count  = len(retry_targets) - not_found_count
        print(f"  [RETRY MODE] Existing file loaded — re-fetching {not_found_count} NOT FOUND + {fallback_count} Fallback part(s).")

    rows_out = []
    total = len(parts)
    stats = {"Mouser": 0, "DigiKey": 0, "TME": 0, "Farnell": 0, "Fallback": 0,
             "CoMod": 0, "LoRadio": 0, "Static": 0, "NOT FOUND": 0}
    used_static: set[str] = set()  # static items consumed inline (skip at end)

    print(f"  {'#':>4}  {'Part Number':<30}  {'Qty':>4}  Category")
    print(f"  {'-'*4}  {'-'*30}  {'-'*4}  {'-'*20}")

    for i, part in enumerate(parts, 1):
        pn         = (part.get("Part Number") or "").strip()
        tme_symbol = (part.get("TME Symbol") or "").strip()
        category   = (part.get("Category") or "").strip()
        try:
            req_qty = max(1, int(float(part.get("Quantity") or 1)))
        except (TypeError, ValueError):
            req_qty = 1

        if not pn:
            continue

        # In retry mode skip parts that already have a price
        if retry_mode and pn not in retry_targets and pn in existing:
            rows_out.append(dict(existing[pn]))
            shop = (existing[pn].get("Shop") or "").strip()
            if shop == "Mouser":       stats["Mouser"]   += 1
            elif shop == "DigiKey":    stats["DigiKey"]  += 1
            elif shop == "TME":        stats["TME"]      += 1
            elif shop == "Farnell":    stats["Farnell"]  += 1
            elif shop == "STATIC":     stats["Static"]   += 1
            elif shop == "YO_CoMod_v2.0": stats["CoMod"] += 1
            elif shop == "YO_LoRadio":  stats["LoRadio"] += 1
            elif shop != "NOT FOUND":  stats["Fallback"] += 1
            # Track PCB static items so they aren't duplicated at end
            if pn in PCB_PART_MAP:
                used_static.add(PCB_PART_MAP[pn])
            continue

        print(f"\n  [{i:>2}/{total}]  {pn:<30}  qty={req_qty:<3}  {category}")

        # PCB part → resolve directly from STATIC_PRICES (no API call)
        if pn in PCB_PART_MAP:
            static_item_name = PCB_PART_MAP[pn]
            static_item = resolve_static_item(static_item_name, static_items)
            if static_item:
                row = _static_row_from_item(static_item, part_number_override=pn)
                row["Note"] = f"Static price ({static_item_name})"
                used_static.add(static_item_name)
                print(f"         └─ STATIC ({static_item_name})   {_fmt_prices(row)}")
                stats["Static"] += 1
            else:
                print(f"         └─ STATIC ({static_item_name}) ✗  not found in STATIC_PRICES")
                try:
                    result = fetch_price(pn, req_qty, fallback, tme_symbol)
                except KeyboardInterrupt:
                    raise _Interrupted(rows_out)
                row = {"ID": category, "Part_Number": pn, **result}
                stats["NOT FOUND"] += 1

        # HWCM020021 → sum YO_CoMod_v2.0 component prices
        elif pn == "HWCM020021":
            source_rows = comod_rows or load_comod_rows_from_file()
            if source_rows:
                assembly = comod_assembly_price(source_rows)
                origin = "in-memory" if comod_rows else "YO_CoMod_v2.0_prices_only.csv"
                print(f"         └─ CoMod assembly ({origin})   {_fmt_prices(assembly)}")
                row = {
                    "ID":          category,
                    "Part_Number": pn,
                    **assembly,
                    "Shop":  "YO_CoMod_v2.0",
                    "Stock": 9999,
                    "URL":   "",
                    "Note":  f"Price = sum of YO_CoMod_v2.0 components ({origin})",
                }
                stats["CoMod"] += 1
            else:
                print(f"         └─ CoMod ✗  no in-memory rows and no prices file found")
                try:
                    result = fetch_price(pn, req_qty, fallback, tme_symbol)
                except KeyboardInterrupt:
                    raise _Interrupted(rows_out)
                row = {"ID": category, "Part_Number": pn, **result}
                stats["NOT FOUND"] += 1

        # HWLR010000 → sum YO_LoRadio component prices
        elif pn == "HWLR010000":
            source_rows = loradio_rows or load_loradio_rows_from_file()
            if source_rows:
                assembly = comod_assembly_price(source_rows)
                origin = "in-memory" if loradio_rows else "YO_LoRadio_prices_only.csv"
                print(f"         └─ LoRadio assembly ({origin})   {_fmt_prices(assembly)}")
                row = {
                    "ID":          category,
                    "Part_Number": pn,
                    **assembly,
                    "Shop":  "YO_LoRadio",
                    "Stock": 9999,
                    "URL":   "",
                    "Note":  f"Price = sum of YO_LoRadio components ({origin})",
                }
                stats["LoRadio"] += 1
            else:
                print(f"         └─ LoRadio ✗  no in-memory rows and no prices file found")
                try:
                    result = fetch_price(pn, req_qty, fallback, tme_symbol)
                except KeyboardInterrupt:
                    raise _Interrupted(rows_out)
                row = {"ID": category, "Part_Number": pn, **result}
                stats["NOT FOUND"] += 1

        # Direct STATIC_PRICES match by part number
        elif resolve_static_item(pn, static_items):
            static_item = resolve_static_item(pn, static_items)
            row = _static_row_from_item(static_item)
            used_static.add(pn)
            print(f"         └─ STATIC ({pn})   {_fmt_prices(row)}")
            stats["Static"] += 1

        else:
            try:
                result = fetch_price(pn, req_qty, fallback, tme_symbol)
            except KeyboardInterrupt:
                raise _Interrupted(rows_out)
            row = {"ID": category, "Part_Number": pn, **result}
            shop = result.get("Shop", "NOT FOUND")
            if shop == "Mouser":
                stats["Mouser"] += 1
            elif shop == "DigiKey":
                stats["DigiKey"] += 1
            elif shop == "TME":
                stats["TME"] += 1
            elif shop == "Farnell":
                stats["Farnell"] += 1
            elif shop == "NOT FOUND":
                stats["NOT FOUND"] += 1
            else:
                stats["Fallback"] += 1  # named fallback shop (MARITEX, etc.)


        if "Quantity" not in row:
            row["Quantity"] = req_qty
        rows_out.append(row)

    # Append static items (solder paste, assembly, PCB).
    # In retry mode use existing rows for statics not yet in rows_out.
    static_rows = get_static_rows(device_name, static_items, skip=used_static)
    if retry_mode:
        for sr in static_rows:
            pn = sr["Part_Number"]
            rows_out.append(dict(existing[pn]) if pn in existing else sr)
    else:
        if static_rows:
            print(f"\n  --- Static prices ---")
            for sr in static_rows:
                print(f"  [STATIC]  {sr['Part_Number']:<30}  {_fmt_prices(sr)}")
        rows_out.extend(static_rows)

    # Per-device summary
    found = total - stats["NOT FOUND"]
    print(f"\n  {'─'*60}")
    print(
        f"  Summary: {total} parts fetched  |  "
        f"Found: {found}  |  NOT FOUND: {stats['NOT FOUND']}"
    )
    print(
        f"  By source →  Mouser: {stats['Mouser']}  "
        f"DigiKey: {stats['DigiKey']}  "
        f"TME: {stats['TME']}  "
        f"Farnell: {stats['Farnell']}  "
        f"Fallback: {stats['Fallback']}  "
        f"Static: {stats['Static']}  "
        f"CoMod: {stats['CoMod']}  "
        f"LoRadio: {stats['LoRadio']}"
    )
    print(f"  {'─'*60}")

    return rows_out


# ---------------------------------------------------------------------------
# Writers
# ---------------------------------------------------------------------------

def write_prices_csv(device_name: str, rows: list) -> None:
    path = PRICES_DIR / f"{device_name}_prices_only.csv"
    tiers = [1, 10, 100, 1000]
    grand_totals = {t: 0.0 for t in tiers}

    finalized = []
    for row in rows:
        r = dict(row)
        try:
            qty = int(float(r.get("Quantity") or 1))
        except (TypeError, ValueError):
            qty = 1
        for t in tiers:
            try:
                price = float(r.get(f"Price_{t}") or 0)
                total = round(price * qty, 4)
            except (TypeError, ValueError):
                total = ""
            r[f"Total_{t}"] = total
            if isinstance(total, float):
                grand_totals[t] += total
        finalized.append(r)

    total_row = {
        "ID": "TOTAL", "Part_Number": "", "Quantity": "",
        **{f"Price_{t}": "" for t in tiers},
        **{f"Total_{t}": round(grand_totals[t], 4) for t in tiers},
        "Shop": "", "Stock": "", "URL": "", "Note": "",
    }
    finalized.append(total_row)

    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=PRICES_COLS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(finalized)
    print(f"  → {path.name}")


def write_urls_csv(device_name: str, rows: list) -> None:
    path = PRICES_DIR / f"{device_name}_product_urls.csv"
    url_rows = [
        {
            "Part_Number": r["Part_Number"],
            "ID":          r.get("ID", ""),
            "Shop":        r.get("Shop", ""),
            "Stock":       r.get("Stock", 0),
            "URL":         r.get("URL", ""),
            "Note":        r.get("Note", ""),
        }
        for r in rows
        if r.get("URL")
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=URLS_COLS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(url_rows)
    print(f"  → {path.name}")


def write_all_urls_txt(all_device_rows: dict) -> None:
    path = PRICES_DIR / "all_devices_product_urls.txt"
    with open(path, "w", encoding="utf-8") as f:
        for device_name, rows in all_device_rows.items():
            f.write(f"\n{'=' * 60}\n{device_name}\n{'=' * 60}\n")
            for row in rows:
                if row.get("URL"):
                    f.write(
                        f"  {row['Part_Number']} "
                        f"({row.get('Shop', '')}, stock={row.get('Stock', 0)}): "
                        f"{row['URL']}\n"
                    )
    print(f"  → {path.name}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    print("Loading fallback and static price tables...")
    fallback = load_fallback()
    static_items = load_static()
    print(f"  Fallback: {len(fallback)} entries | Static: {len(static_items)} entries")
    print()
    print("  Price columns:  Price_1  |  Price_10  |  Price_100  |  Price_1000")

    all_device_rows: dict = {}
    comod_rows: list | None = None
    loradio_rows: list | None = None

    for device_name, device_conf in DEVICES:
        if isinstance(device_conf, dict):
            parts_filename = device_conf["parts_list"]
            exclude_set = set(device_conf.get("exclude", []))
        else:
            parts_filename = device_conf
            exclude_set = set()

        parts_csv = PARTS_DIR / parts_filename
        print(f"\n{'=' * 60}")
        print(f"  DEVICE: {device_name}")
        if exclude_set:
            print(f"  EXCLUDING: {', '.join(sorted(exclude_set))}")
        print(f"{'=' * 60}")

        interrupted_rows = None
        try:
            rows = process_device(
                device_name,
                parts_csv,
                fallback,
                static_items,
                comod_rows=comod_rows if device_name != "YO_CoMod_v2.0" else None,
                loradio_rows=loradio_rows if device_name != "YO_LoRadio" else None,
                exclude=exclude_set or None,
            )
        except _Interrupted as exc:
            interrupted_rows = exc.rows
            rows = exc.rows

        if not rows:
            if interrupted_rows is not None:
                print(f"\n*** Interrupted with no rows collected for {device_name}. ***")
                break
            continue

        # Save CoMod/LoRadio rows for assembly lookups in subsequent devices
        if device_name == "YO_CoMod_v2.0":
            comod_rows = rows
        if device_name == "YO_LoRadio":
            loradio_rows = rows

        write_prices_csv(device_name, rows)
        write_urls_csv(device_name, rows)
        all_device_rows[device_name] = rows

        if interrupted_rows is not None:
            print(f"\n*** Interrupted after saving {len(rows)} partial rows for {device_name}. ***")
            break

    print(f"\n{'=' * 60}")
    print("  Writing combined URLs file")
    print(f"{'=' * 60}")
    write_all_urls_txt(all_device_rows)

    print("\nAll done.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n*** Interrupted. Run again to resume via retry mode. ***")
        sys.exit(0)
