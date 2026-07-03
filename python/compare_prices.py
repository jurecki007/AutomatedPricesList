"""
compare_prices.py — Query all shops for every part and produce a side-by-side comparison.

Unlike generate_prices.py (which stops at the first successful shop), this script
queries Mouser, DigiKey, TME, and Farnell for every part. Stock=0 counts as
unavailable. Prices are shown at 4 qty tiers (1, 10, 100, 1000 units).
The cheapest available shop per tier is highlighted. Per-device totals are appended
at the bottom of each CSV.

Output (written to data/Comparison/):
  {device}_comparison.csv  — one file per device
"""

import csv
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

sys.path.insert(0, str(Path(__file__).parent / "src"))

from get_mouser_prices import get_mouser_price   # noqa: E402
from get_digikey_prices import get_digikey_price  # noqa: E402
from get_tme_prices import get_tme_price          # noqa: E402
from get_farnell_prices import get_farnell_price  # noqa: E402


class _Interrupted(Exception):
    """Raised on Ctrl+C; carries partial rows collected before the interrupt."""
    def __init__(self, rows: list):
        self.rows = rows


BASE_DIR       = Path(__file__).parent.parent
PARTS_DIR      = BASE_DIR / "data" / "Parts_Lists"
COMPARISON_DIR = BASE_DIR / "data" / "Comparison"
STATIC_CSV     = BASE_DIR / "data" / "STATIC_PRICES.csv"
PRICES_DIR     = BASE_DIR / "data" / "Prices"
FALLBACK_CSV   = BASE_DIR / "FALLBACK_PRICES.csv"

COMPARISON_DIR.mkdir(parents=True, exist_ok=True)

SHOPS = ["Mouser", "DigiKey", "TME", "Farnell"]
TIERS = [1, 10, 100, 1000]

# Build column list: meta | per-shop blocks | cheapest block
COMPARISON_COLS = ["Part_Number", "Category", "Quantity"]
for _shop in SHOPS:
    COMPARISON_COLS += [
        f"{_shop}_Price_1", f"{_shop}_Price_10",
        f"{_shop}_Price_100", f"{_shop}_Price_1000",
        f"{_shop}_Stock", f"{_shop}_URL",
    ]
for _tier in TIERS:
    COMPARISON_COLS += [f"Cheapest_Shop_{_tier}", f"Cheapest_Price_{_tier}"]


# ---------------------------------------------------------------------------
# Same DEVICES list and PCB_PART_MAP as generate_prices.py
# ---------------------------------------------------------------------------

DEVICES = [
    ("YO_CoMod_v2.0",             "YO_CoMod_v2.0_parts_list.csv"),
    # ("YO_Airflow_Pro",            "YO_Airflow_Pro_parts_list.csv"),
    # ("YO_PMx",                    "YO_PMx_parts_list.csv"),
    # ("YO_Power",                  "YO_Power_parts_list.csv"),
    # ("YO_Vibration_Monitor",      "YO_Vibration_Monitor_parts_list.csv"),
    # ("YO_Atmos_v1.0",             "YO_Atmos_parts_list.csv"),
    # ("YO_Temp",                   "YO_Temp_parts_list.csv"),
    # ("YO_Airflow_Pro_Dual",       "YO_Airflow_Pro_Dual_parts_list.csv"),
    # ("YO_Agri_Box",               "YO_Agri_Box_parts_list.csv"),
    # ("YO_Refrigerant_Monitor",    "YO_Refrigerant_Monitor_parts_list.csv"),
    # ("YO_Meter_Pulse",            "YO_Meter_Pulse_parts_list.csv"),
    # ("YO_LoRadio",                "YO_LoRadio_parts_list.csv"),
    # ("YO_360",                    "YO_360_parts_list.csv"),
    # ("YO_H2O",                    "YO_H2O_parts_list.csv"),
    # ("YO_Pure_Pro_v3.1",          "YO_Pure_Pro_v3.1_parts_list.csv"),
    # ("YO_Pure_Pro_v3.1_PMX",      "YO_Pure_Pro_v3.1_PMX_parts_list.csv"),
    # ("YO_Pulse",                  "YO_Pulse_parts_list.csv"),
    # ("YO_Relay_Switch",           "YO_Relay_Switch_parts_list.csv"),
    # ("YO_Distance",               "YO_Distance_parts_list.csv"),
    # ("YO_Ambience",               "YO_Ambience_parts_list.csv"),
    # ("YO_Analog",                 "YO_Analog_parts_list.csv"),
    # ("YO_Meter_Reader_v2.0",      "YO_Meter_Reader_v2.0_parts_list.csv"),
    # ("YO_RS485",                  "YO_RS485_parts_list.csv"),
    # ("YO_Radar",                  "YO_Radar_parts_list.csv"),
    # ("YO_Air_Pressure_Monitor",   "YO_Air_Pressure_Monitor_parts_list.csv"),
    # ("YO_Agri_Pro",               "YO_Agri_Pro_parts_list.csv"),
    # ("YO_Everlink_Pro_Supercap",               "YO_Everlink_Pro_Supercap_parts_list.csv"),
]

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


# ---------------------------------------------------------------------------
# Loaders (shared with generate_prices.py logic)
# ---------------------------------------------------------------------------

def load_fallback() -> dict:
    """Load FALLBACK_PRICES.csv keyed by Part_Number."""
    if not FALLBACK_CSV.exists():
        print(f"  [WARN] FALLBACK_PRICES.csv not found at {FALLBACK_CSV}")
        return {}
    with open(FALLBACK_CSV, newline="", encoding="utf-8") as f:
        return {
            (r.get("Part_Number") or "").strip(): r
            for r in csv.DictReader(f)
            if (r.get("Part_Number") or "").strip()
        }


def load_static() -> list:
    if not STATIC_CSV.exists():
        print(f"  [WARN] STATIC_PRICES.csv not found at {STATIC_CSV}")
        return []
    with open(STATIC_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def resolve_static_item(name: str, static_items: list) -> dict | None:
    for item in static_items:
        if (item.get("ITEM") or "").strip() == name:
            return item
    return None


def _static_prices(item: dict) -> dict:
    """Extract Price_1/10/100/1000 from a STATIC_PRICES row."""
    def _f(key):
        try:
            return float(item.get(key) or 0)
        except (TypeError, ValueError):
            return 0.0
    return {
        "Price_1":    _f("PRICE_1"),
        "Price_10":   _f("PRICE_2"),
        "Price_100":  _f("PRICE_3"),
        "Price_1000": _f("PRICE_5"),
    }


def _load_comparison_rows(device_name: str) -> dict:
    """Load an existing comparison CSV into {part_number: row_dict}, or {} if absent."""
    path = COMPARISON_DIR / f"{device_name}_comparison.csv"
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        rows = {}
        for r in csv.DictReader(f):
            pn = (r.get("Part_Number") or "").strip()
            if pn and not pn.startswith("TOTAL"):
                rows[pn] = r
        return rows


def load_assembly_cheapest(device_name: str) -> dict | None:
    """
    Load cheapest prices for an assembly device from its comparison CSV.
    Used for HWCM020021 (YO_CoMod_v2.0) and HWLR010000 (YO_LoRadio).
    Returns summed cheapest prices across all non-TOTAL rows, or None.
    """
    path = COMPARISON_DIR / f"{device_name}_comparison.csv"
    if not path.exists():
        # Fall back to generate_prices output
        path = PRICES_DIR / f"{device_name}_prices_only.csv"
        if not path.exists():
            return None
        with open(path, newline="", encoding="utf-8") as f:
            totals = {f"Price_{t}": 0.0 for t in TIERS}
            for row in csv.DictReader(f):
                for t in TIERS:
                    try:
                        totals[f"Price_{t}"] += float(row.get(f"Price_{t}") or 0)
                    except (TypeError, ValueError):
                        pass
        return totals

    with open(path, newline="", encoding="utf-8") as f:
        totals = {f"Price_{t}": 0.0 for t in TIERS}
        for row in csv.DictReader(f):
            if (row.get("Part_Number") or "").startswith("TOTAL"):
                continue
            for t in TIERS:
                val = row.get(f"Cheapest_Price_{t}", "")
                try:
                    totals[f"Price_{t}"] += float(val) * int(float(row.get("Quantity") or 1))
                except (TypeError, ValueError):
                    pass
    return totals


# ---------------------------------------------------------------------------
# Row builders
# ---------------------------------------------------------------------------

def _empty_shop_cols() -> dict:
    row = {}
    for shop in SHOPS:
        for t in TIERS:
            row[f"{shop}_Price_{t}"] = ""
        row[f"{shop}_Stock"] = ""
        row[f"{shop}_URL"] = ""
    return row


def _fill_cheapest(row: dict) -> None:
    """Populate Cheapest_Shop_N / Cheapest_Price_N in-place."""
    for t in TIERS:
        prices = {}
        for shop in SHOPS:
            v = row.get(f"{shop}_Price_{t}", "")
            if v != "" and v is not None:
                try:
                    prices[shop] = float(v)
                except (TypeError, ValueError):
                    pass
        if prices:
            best = min(prices, key=prices.__getitem__)
            row[f"Cheapest_Shop_{t}"] = best
            row[f"Cheapest_Price_{t}"] = prices[best]
        else:
            row[f"Cheapest_Shop_{t}"] = "NOT FOUND"
            row[f"Cheapest_Price_{t}"] = ""


def build_shop_row(pn: str, category: str, qty: int, shop_results: dict) -> dict:
    """Build a comparison row from per-shop fetch results."""
    row = {"Part_Number": pn, "Category": category, "Quantity": qty}
    row.update(_empty_shop_cols())
    for shop in SHOPS:
        res = shop_results.get(shop)
        if res:
            for t in TIERS:
                row[f"{shop}_Price_{t}"] = res.get(f"Price_{t}", "")
            row[f"{shop}_Stock"] = res.get("Stock", "")
            row[f"{shop}_URL"]   = res.get("URL", "")
    _fill_cheapest(row)
    return row


def build_static_row(pn: str, category: str, qty: int, prices: dict) -> dict:
    """Build a comparison row for a static-priced item (PCB, assembly, solder paste…)."""
    row = {"Part_Number": pn, "Category": category, "Quantity": qty}
    row.update(_empty_shop_cols())
    for t in TIERS:
        row[f"Cheapest_Shop_{t}"]  = "STATIC"
        row[f"Cheapest_Price_{t}"] = prices.get(f"Price_{t}", "")
    return row


def build_assembly_row(pn: str, category: str, qty: int, prices: dict, source: str) -> dict:
    """Build a comparison row for an assembly item (HWCM020021, HWLR010000)."""
    row = {"Part_Number": pn, "Category": category, "Quantity": qty}
    row.update(_empty_shop_cols())
    for t in TIERS:
        row[f"Cheapest_Shop_{t}"]  = source
        row[f"Cheapest_Price_{t}"] = prices.get(f"Price_{t}", "")
    return row


def build_total_rows(data_rows: list) -> list:
    """
    Build total rows (cheapest + one per shop + coverage summary).

    Each total shows:  sum + "(N/M parts)"  so you know how many parts
    a shop can cover.  The final Coverage row shows per-shop part counts.
    """
    # Only count rows that went through shop fetching (not static/assembly)
    skip_shops = {"STATIC", "YO_CoMod_v2.0", "YO_LoRadio", ""}
    fetchable = [
        r for r in data_rows
        if (r.get("Part_Number") or "").strip()
        and not (r.get("Part_Number") or "").startswith("TOTAL")
        and r.get("Cheapest_Shop_1", "") not in skip_shops
    ]
    total_parts = len(fetchable)

    total_rows = []
    configs = [
        ("TOTAL (cheapest per part)", [(t, f"Cheapest_Price_{t}") for t in TIERS]),
        ("TOTAL if all Mouser",       [(t, f"Mouser_Price_{t}")   for t in TIERS]),
        ("TOTAL if all DigiKey",      [(t, f"DigiKey_Price_{t}")  for t in TIERS]),
        ("TOTAL if all TME",          [(t, f"TME_Price_{t}")      for t in TIERS]),
        ("TOTAL if all Farnell",      [(t, f"Farnell_Price_{t}")  for t in TIERS]),
    ]
    for label, tier_cols in configs:
        trow = {"Part_Number": label, "Category": "", "Quantity": ""}
        trow.update(_empty_shop_cols())
        for t, col in tier_cols:
            trow[f"Cheapest_Shop_{t}"] = ""
            total = 0.0
            found = 0
            for r in data_rows:
                qty = r.get("Quantity", 1)
                try:
                    qty = int(float(qty))
                except (TypeError, ValueError):
                    qty = 1
                val = r.get(col, "")
                if val == "" or val is None:
                    continue
                try:
                    total += float(val) * qty
                    found += 1
                except (TypeError, ValueError):
                    pass
            suffix = f" ({found}/{total_parts} parts)" if found < total_parts else ""
            trow[f"Cheapest_Price_{t}"] = f"{total:.4f}{suffix}"
        total_rows.append(trow)

    # Coverage row: how many parts each shop can supply
    coverage = {shop: 0 for shop in SHOPS}
    for r in fetchable:
        for shop in SHOPS:
            if r.get(f"{shop}_Price_1", "") not in ("", None):
                coverage[shop] += 1

    cov_row = {"Part_Number": "COVERAGE (parts available)", "Category": "", "Quantity": ""}
    cov_row.update(_empty_shop_cols())
    for t in TIERS:
        cov_row[f"Cheapest_Shop_{t}"]  = ""
        cov_row[f"Cheapest_Price_{t}"] = ""
    for shop in SHOPS:
        cov_row[f"{shop}_Stock"] = f"{coverage[shop]}/{total_parts}"
        cov_row[f"{shop}_URL"]   = ""

    total_rows.append(cov_row)
    return total_rows


# ---------------------------------------------------------------------------
# Per-part fetching
# ---------------------------------------------------------------------------

def fetch_all_shops(pn: str, tme_symbol: str) -> dict:
    """Query all 4 shops for a part. required_qty=1 so stock>0 = accepted."""
    results = {}

    print(f"         ├─ Mouser   ", end="", flush=True)
    res, reason = get_mouser_price(pn, required_qty=1)
    results["Mouser"] = res
    if res:
        print(f"✓  stock={res['Stock']:>6}")
    else:
        short = reason.split(" | URL:")[0] if reason else ""
        print(f"✗  {short}")

    print(f"         ├─ DigiKey  ", end="", flush=True)
    res, reason = get_digikey_price(pn, required_qty=1)
    results["DigiKey"] = res
    if res:
        print(f"✓  stock={res['Stock']:>6}")
    else:
        short = reason.split(" | URL:")[0] if reason else ""
        print(f"✗  {short}")

    print(f"         ├─ TME      ", end="", flush=True)
    res, reason = get_tme_price(tme_symbol or pn, required_qty=1)
    results["TME"] = res
    if res:
        print(f"✓  stock={res['Stock']:>6}")
    else:
        short = reason.split(" | URL:")[0] if reason else ""
        print(f"✗  {short}")

    print(f"         └─ Farnell  ", end="", flush=True)
    res, reason = get_farnell_price(pn, required_qty=1)
    results["Farnell"] = res
    if res:
        print(f"✓  stock={res['Stock']:>6}")
    else:
        short = reason.split(" | URL:")[0] if reason else ""
        print(f"✗  {short}")

    return results


# ---------------------------------------------------------------------------
# Device processing
# ---------------------------------------------------------------------------

def process_device(
    device_name: str,
    parts_csv: Path,
    static_items: list,
    fallback: dict,
    comod_rows: list | None = None,
    loradio_rows: list | None = None,
) -> list:
    if not parts_csv.exists():
        print(f"  [SKIP] Parts list not found: {parts_csv.name}")
        return []

    with open(parts_csv, newline="", encoding="utf-8") as f:
        parts = list(csv.DictReader(f))

    existing = _load_comparison_rows(device_name)
    retry_mode = bool(existing)
    if retry_mode:
        retry_targets: set[str] = set()
        for pn, r in existing.items():
            # Re-fetch if ALL shops returned NOT FOUND for this part
            all_missing = all(
                r.get(f"{shop}_Price_1", "") == "" for shop in SHOPS
            ) and r.get("Cheapest_Shop_1", "") in ("NOT FOUND", "")
            if all_missing and r.get("Cheapest_Shop_1", "NOT FOUND") not in ("STATIC", "YO_CoMod_v2.0", "YO_LoRadio"):
                retry_targets.add(pn)
            # Re-fetch if TME URL is a search/catalog URL (not a direct product page)
            elif r.get("TME_Price_1", "") != "" and "katalog" in r.get("TME_URL", ""):
                retry_targets.add(pn)
            # Re-fetch if DigiKey URL still points to digikey.com instead of digikey.pl
            elif "www.digikey.com" in r.get("DigiKey_URL", ""):
                retry_targets.add(pn)
        print(f"  [RETRY MODE] Existing file loaded — re-fetching {len(retry_targets)} part(s) (NOT FOUND + search URLs).")

    rows_out: list = []
    total = len(parts)

    print(f"  {'#':>4}  {'Part Number':<32}  {'Qty':>4}  Category")
    print(f"  {'-'*4}  {'-'*32}  {'-'*4}  {'-'*20}")

    for i, part in enumerate(parts, 1):
        pn         = (part.get("Part Number") or "").strip()
        tme_symbol = (part.get("TME Symbol")  or "").strip()
        category   = (part.get("Category")    or "").strip()
        try:
            qty = max(1, int(float(part.get("Quantity") or 1)))
        except (TypeError, ValueError):
            qty = 1

        if not pn:
            continue

        print(f"\n  [{i:>2}/{total}]  {pn:<32}  qty={qty:<3}  {category}")

        # In retry mode: reuse existing row unless it's a retry target
        if retry_mode and pn not in retry_targets and pn in existing:
            rows_out.append(dict(existing[pn]))
            print(f"         └─ (reusing existing)")
            continue

        # PCB → static price
        if pn in PCB_PART_MAP:
            static_item_name = PCB_PART_MAP[pn]
            item = resolve_static_item(static_item_name, static_items)
            if item:
                prices = _static_prices(item)
                rows_out.append(build_static_row(pn, category, qty, prices))
                print(f"         └─ STATIC ({static_item_name})")
                continue
            # Not in static — fall through to shop fetch

        # HWCM020021 → YO_CoMod_v2.0 assembly
        if pn == "HWCM020021":
            src_prices = None
            if comod_rows:
                totals = {f"Price_{t}": sum(float(r.get(f"Price_{t}") or 0) for r in comod_rows) for t in TIERS}
                src_prices = totals
                origin = "in-memory"
            else:
                src_prices = load_assembly_cheapest("YO_CoMod_v2.0")
                origin = "YO_CoMod_v2.0 file"
            if src_prices:
                rows_out.append(build_assembly_row(pn, category, qty, src_prices, "YO_CoMod_v2.0"))
                print(f"         └─ Assembly ({origin})")
            else:
                rows_out.append(build_shop_row(pn, category, qty, {}))
                print(f"         └─ Assembly NOT FOUND (run YO_CoMod_v2.0 first)")
            continue

        # HWLR010000 → YO_LoRadio assembly
        if pn == "HWLR010000":
            src_prices = None
            if loradio_rows:
                totals = {f"Price_{t}": sum(float(r.get(f"Price_{t}") or 0) for r in loradio_rows) for t in TIERS}
                src_prices = totals
                origin = "in-memory"
            else:
                src_prices = load_assembly_cheapest("YO_LoRadio")
                origin = "YO_LoRadio file"
            if src_prices:
                rows_out.append(build_assembly_row(pn, category, qty, src_prices, "YO_LoRadio"))
                print(f"         └─ Assembly ({origin})")
            else:
                rows_out.append(build_shop_row(pn, category, qty, {}))
                print(f"         └─ Assembly NOT FOUND (run YO_LoRadio first)")
            continue

        # Direct static match by part number
        item = resolve_static_item(pn, static_items)
        if item:
            prices = _static_prices(item)
            rows_out.append(build_static_row(pn, category, qty, prices))
            print(f"         └─ STATIC ({pn})")
            continue

        # Fetch all shops
        try:
            shop_results = fetch_all_shops(pn, tme_symbol)
        except KeyboardInterrupt:
            raise _Interrupted(rows_out)

        row = build_shop_row(pn, category, qty, shop_results)

        # If all shops failed, try fallback
        if all(row.get(f"Cheapest_Shop_{t}") == "NOT FOUND" for t in TIERS):
            fb = fallback.get(pn)
            if fb:
                fb_shop = fb.get("Shop", "FALLBACK")
                print(f"         └─ Fallback  ✓  shop={fb_shop}")
                for t in TIERS:
                    try:
                        row[f"Cheapest_Price_{t}"] = float(fb.get(f"Price_{t}") or 0)
                    except (TypeError, ValueError):
                        pass
                    row[f"Cheapest_Shop_{t}"] = fb_shop
            else:
                print(f"         └─ Fallback  ✗  not in fallback")

        rows_out.append(row)

    # Append static items (solder paste, assembly, PCB) not already added inline
    added_pns = {r["Part_Number"] for r in rows_out}
    for item in static_items:
        item_name = (item.get("ITEM") or "").strip()
        if not item_name or item_name in added_pns:
            continue
        if item_name.startswith("PCB_") and item_name[4:] != device_name:
            continue
        cat = (item.get("CATEGORY") or "Other").strip()
        prices = _static_prices(item)
        rows_out.append(build_static_row(item_name, cat, 1, prices))

    total_rows = build_total_rows(rows_out)
    # Separator blank row + totals
    rows_out.append({col: "" for col in COMPARISON_COLS})
    rows_out.extend(total_rows)

    return rows_out


# ---------------------------------------------------------------------------
# Writer
# ---------------------------------------------------------------------------

def write_comparison_csv(device_name: str, rows: list) -> None:
    path = COMPARISON_DIR / f"{device_name}_comparison.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COMPARISON_COLS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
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
    print("  Price columns:  1 unit  |  10 units  |  100 units  |  1000 units")

    comod_rows:   list | None = None
    loradio_rows: list | None = None

    for device_name, parts_filename in DEVICES:
        parts_csv = PARTS_DIR / parts_filename
        print(f"\n{'=' * 60}")
        print(f"  DEVICE: {device_name}")
        print(f"{'=' * 60}")

        interrupted_rows = None
        try:
            rows = process_device(
                device_name,
                parts_csv,
                static_items,
                fallback,
                comod_rows=comod_rows if device_name != "YO_CoMod_v2.0" else None,
                loradio_rows=loradio_rows if device_name != "YO_LoRadio" else None,
            )
        except _Interrupted as exc:
            interrupted_rows = exc.rows
            rows = exc.rows

        if not rows:
            if interrupted_rows is not None:
                print(f"\n*** Interrupted with no rows collected for {device_name}. ***")
                break
            continue

        if device_name == "YO_CoMod_v2.0":
            comod_rows = rows
        if device_name == "YO_LoRadio":
            loradio_rows = rows

        write_comparison_csv(device_name, rows)

        if interrupted_rows is not None:
            print(f"\n*** Interrupted — saved {len(rows)} partial rows for {device_name}. ***")
            break

    print("\nAll done.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n*** Interrupted. Run again to resume (retry mode skips NOT FOUND parts). ***")
        sys.exit(0)
