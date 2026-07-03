import os
import time
import requests
from dotenv import load_dotenv
from src.http_utils import with_hard_timeout

load_dotenv()

FARNELL_API_KEY = os.getenv("FARNELL_API_KEY")
FARNELL_STORE_ID = os.getenv("FARNELL_STORE_ID", "pl.farnell.com")
FARNELL_SEARCH_URL = "https://api.element14.com/catalog/products"

_RETRY_STATUSES = {429, 503}
_RETRY_COUNT = 2
_RETRY_DELAY = 3.0


def _price_for_qty(prices: list, qty: int) -> float:
    """Return unit price from Farnell price breaks for the requested qty."""
    applicable = [p for p in prices if int(p.get("from", 0)) <= qty]
    if not applicable:
        applicable = prices
    best = max(applicable, key=lambda p: int(p.get("from", 0)))
    return float(best["cost"])


def _farnell_search(term: str) -> tuple[list, str | None]:
    """
    Execute one Farnell API search. Returns (products_list, error_reason).
    products_list is empty on no results; error_reason is set on HTTP/network failure.
    """
    params = {
        "callInfo.omitXmlSchema": "false",
        "callInfo.responseDataFormat": "JSON",
        "callInfo.apiKey": FARNELL_API_KEY,
        "storeInfo.id": FARNELL_STORE_ID,
        "resultsSettings.offset": "0",
        "resultsSettings.numberOfResults": "5",
        "resultsSettings.responseGroup": "large",
        "term": term,
    }
    last_error = None
    for attempt in range(_RETRY_COUNT + 1):
        try:
            resp = with_hard_timeout(requests.get, FARNELL_SEARCH_URL, params=params, timeout=30)
            if resp.status_code in _RETRY_STATUSES:
                last_error = resp.status_code
                if attempt < _RETRY_COUNT:
                    wait = _RETRY_DELAY * (2 ** attempt)
                    print(f"(Farnell {resp.status_code} — waiting {wait:.0f}s, retry {attempt + 1}/{_RETRY_COUNT})", end=" ", flush=True)
                    time.sleep(wait)
                    continue
                return [], f"Farnell: {resp.status_code} error after {_RETRY_COUNT} retries"
            resp.raise_for_status()
            data = resp.json()
            search_return = data.get("keywordSearchReturn") or data
            return search_return.get("products") or [], None
        except (requests.RequestException, TimeoutError) as e:
            return [], f"Farnell: request error ({e})"
    return [], f"Farnell: {last_error} error after {_RETRY_COUNT} retries"


def get_farnell_price(part_number: str, required_qty: int = 1) -> tuple:
    """
    Fetch price and stock for a part from Farnell Element14.
    Tries manuPartNum: first, then falls back to any: if no results.

    Returns:
        (result_dict, None) on success — dict keys: Price_1, Price_10, Price_100, Price_1000, Stock, URL
        (None, reason_str) on failure or insufficient stock
    """
    if not FARNELL_API_KEY:
        return None, "Farnell: API key not configured"

    products, err = _farnell_search(f"manuPartNum:{part_number}")
    if err:
        return None, err
    if not products:
        candidates, err = _farnell_search(f"any:{part_number}")
        if err:
            return None, err
        # Only accept results whose manufacturer part number is an exact match
        pn_upper = part_number.upper()
        products = [
            p for p in candidates
            if (p.get("translatedManufacturerPartNumber") or "").upper() == pn_upper
        ]
    if not products:
        return None, "Farnell: no results"

    product = products[0]
    prices = product.get("prices") or []
    stock = (product.get("stock") or {}).get("level", 0)
    product_url = product.get("productURL", "")

    if not prices:
        note = f"Farnell: no price list (stock={stock})"
        if product_url:
            note += f" | URL: {product_url}"
        return None, note

    try:
        result = {
            "Price_1": _price_for_qty(prices, 1),
            "Price_10": _price_for_qty(prices, 10),
            "Price_100": _price_for_qty(prices, 100),
            "Price_1000": _price_for_qty(prices, 1000),
            "Stock": stock,
            "URL": product_url,
        }
    except (ValueError, KeyError) as e:
        return None, f"Farnell: price parse error ({e})"

    if stock < required_qty:
        return None, f"Farnell: insufficient stock ({stock} < {required_qty}) | URL: {product_url}"

    return result, None
