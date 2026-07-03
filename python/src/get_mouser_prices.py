import os
import re
import time
import requests
from dotenv import load_dotenv
from src.http_utils import with_hard_timeout

load_dotenv()

MOUSER_API_KEY = os.getenv("MOUSER_API_KEY")
MOUSER_SEARCH_URL = "https://api.mouser.com/api/v1/search/partnumber"


def _parse_price(price_str: str) -> float:
    """Parse price string like '$1.00', '1,23 EUR', '0.36' into a float."""
    clean = re.sub(r"[^\d.,]", "", price_str).strip()
    if not clean:
        raise ValueError(f"Cannot parse price: {price_str!r}")
    if "," in clean and "." in clean:
        # Determine which is the decimal separator
        if clean.rindex(",") > clean.rindex("."):
            # European: 1.234,56 → 1234.56
            clean = clean.replace(".", "").replace(",", ".")
        else:
            # US: 1,234.56 → 1234.56
            clean = clean.replace(",", "")
    elif "," in clean:
        parts = clean.split(",")
        if len(parts) == 2:
            int_part, frac_part = parts
            # Treat as decimal separator when:
            #   - integer part is "0"         → "0,464"  = 0.464  (unambiguous)
            #   - fractional part is 1-2 digits → "1,23"   = 1.23   (unambiguous)
            #   - fractional part is 3 digits  → "0,464"  = 0.464  (component prices
            #     are virtually never in the thousands, so prefer decimal over thousands)
            if len(frac_part) <= 3:
                clean = int_part + "." + frac_part
            else:
                # 4+ digits after comma → thousands run-on, strip comma
                clean = clean.replace(",", "")
        else:
            # Multiple commas → thousands separators (e.g. "1,234,567")
            clean = clean.replace(",", "")
    return float(clean)


def _price_for_qty(price_breaks: list, qty: int) -> float:
    """Return unit price from Mouser price breaks for the requested qty."""
    applicable = [pb for pb in price_breaks if int(pb.get("Quantity", 0)) <= qty]
    if not applicable:
        applicable = price_breaks
    best = max(applicable, key=lambda pb: int(pb.get("Quantity", 0)))
    return _parse_price(best["Price"])


def get_mouser_price(part_number: str, required_qty: int = 1) -> tuple:
    """
    Fetch price and stock for a part from Mouser.

    Returns:
        (result_dict, None) on success — dict keys: Price_1, Price_10, Price_100, Price_1000, Stock, URL
        (None, reason_str) on failure or insufficient stock
    """
    if not MOUSER_API_KEY:
        return None, "Mouser: API key not configured"

    params = {"apiKey": MOUSER_API_KEY, "currencyCode": "PLN"}
    body = {"SearchByPartRequest": {"mouserPartNumber": part_number, "partSearchOptions": ""}}
    headers = {"Content-Type": "application/json", "Accept": "application/json"}

    _RETRY_STATUSES = {403, 503}
    _RETRY_COUNT = 2
    _RETRY_DELAY = 3.0

    last_error = None
    for attempt in range(_RETRY_COUNT + 1):
        try:
            resp = with_hard_timeout(requests.post, MOUSER_SEARCH_URL, params=params, json=body, headers=headers, timeout=60)
            if resp.status_code in _RETRY_STATUSES:
                last_error = resp.status_code
                if attempt < _RETRY_COUNT:
                    wait = _RETRY_DELAY * (2 ** attempt)
                    print(f"(Mouser {resp.status_code} — waiting {wait:.0f}s, retry {attempt + 1}/{_RETRY_COUNT})", end=" ", flush=True)
                    time.sleep(wait)
                    continue
                if resp.status_code == 403:
                    return None, "Mouser: 403 Forbidden — check API key permissions at mouser.com/api"
                return None, f"Mouser: {resp.status_code} error after {_RETRY_COUNT} retries"
            resp.raise_for_status()
            data = resp.json()
            break
        except (requests.RequestException, TimeoutError) as e:
            return None, f"Mouser: request error ({e})"
    else:
        return None, f"Mouser: {last_error} error after {_RETRY_COUNT} retries"

    errors = data.get("Errors") or []
    if errors:
        msg = errors[0].get("Message", str(errors)) if isinstance(errors[0], dict) else str(errors)
        return None, f"Mouser: API error ({msg})"

    parts = (data.get("SearchResults") or {}).get("Parts") or []
    if not parts:
        return None, "Mouser: no results"

    part = parts[0]
    price_breaks = part.get("PriceBreaks") or []

    # Parse stock: "1,234 In Stock" or "0"
    avail_str = part.get("Availability", "0")
    stock_match = re.search(r"[\d,]+", avail_str)
    stock = int(stock_match.group().replace(",", "")) if stock_match else 0
    url = part.get("ProductDetailUrl", "")

    if not price_breaks:
        note = f"Mouser: no price breaks (stock={stock})"
        if url:
            note += f" | URL: {url}"
        return None, note

    try:
        result = {
            "Price_1": _price_for_qty(price_breaks, 1),
            "Price_10": _price_for_qty(price_breaks, 10),
            "Price_100": _price_for_qty(price_breaks, 100),
            "Price_1000": _price_for_qty(price_breaks, 1000),
            "Stock": stock,
            "URL": url,
        }
    except (ValueError, KeyError) as e:
        return None, f"Mouser: price parse error ({e})"

    if stock < required_qty:
        return None, f"Mouser: insufficient stock ({stock} < {required_qty}) | URL: {url}"

    return result, None
