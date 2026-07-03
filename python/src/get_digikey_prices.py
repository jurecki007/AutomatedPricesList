import os
import time
import requests
from dotenv import load_dotenv
from src.http_utils import with_hard_timeout

DIGIKEY_RETRY_COUNT = 3       # max retries
DIGIKEY_RETRY_DELAY = 3.0     # seconds to wait before first retry (doubles each attempt)

load_dotenv()

DIGIKEY_CLIENT_ID = os.getenv("DIGIKEY_CLIENT_ID")
DIGIKEY_CLIENT_SECRET = os.getenv("DIGIKEY_CLIENT_SECRET")
TOKEN_URL = "https://api.digikey.com/v1/oauth2/token"
KEYWORD_SEARCH_URL = "https://api.digikey.com/products/v4/search/keyword"

# Module-level token cache
_token: str | None = None
_token_expires: float = 0.0


def _get_token() -> str:
    global _token, _token_expires
    if _token and time.time() < _token_expires - 60:
        return _token
    resp = with_hard_timeout(
        requests.post,
        TOKEN_URL,
        data={
            "client_id": DIGIKEY_CLIENT_ID,
            "client_secret": DIGIKEY_CLIENT_SECRET,
            "grant_type": "client_credentials",
        },
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    _token = data["access_token"]
    _token_expires = time.time() + data.get("expires_in", 1800)
    return _token


def _price_for_qty(pricing: list, qty: int) -> float:
    """Return unit price from DigiKey StandardPricing for the requested qty."""
    applicable = [p for p in pricing if p.get("BreakQuantity", 0) <= qty]
    if not applicable:
        applicable = pricing
    best = max(applicable, key=lambda p: p.get("BreakQuantity", 0))
    return float(best["UnitPrice"])


def get_digikey_price(part_number: str, required_qty: int = 1) -> tuple:
    """
    Returns:
        (result_dict, None) on success — dict keys: Price_1, Price_10, Price_100, Price_1000, Stock, URL
        (None, reason_str) on failure or insufficient stock
    """
    if not DIGIKEY_CLIENT_ID or not DIGIKEY_CLIENT_SECRET:
        return None, "DigiKey: credentials not configured"

    try:
        token = _get_token()
    except (requests.RequestException, TimeoutError) as e:
        return None, f"DigiKey: auth error ({e})"

    headers = {
        "Authorization": f"Bearer {token}",
        "X-DIGIKEY-Client-Id": DIGIKEY_CLIENT_ID,
        "X-DIGIKEY-Locale-Site": "PL",
        "X-DIGIKEY-Locale-Language": "en",
        "X-DIGIKEY-Locale-Currency": "PLN",
        "Content-Type": "application/json",
    }
    body = {"Keywords": part_number, "Limit": 5, "Offset": 0}

    data = None
    for attempt in range(DIGIKEY_RETRY_COUNT):
        try:
            resp = with_hard_timeout(requests.post, KEYWORD_SEARCH_URL, headers=headers, json=body, timeout=20)
            if resp.status_code == 404:
                return None, "DigiKey: not found"
            if resp.status_code == 429:
                if attempt < DIGIKEY_RETRY_COUNT - 1:
                    wait = DIGIKEY_RETRY_DELAY * (2 ** attempt)
                    print(f"(DigiKey 429 — waiting {wait:.0f}s, retry {attempt+1}/{DIGIKEY_RETRY_COUNT-1})", end=" ", flush=True)
                    time.sleep(wait)
                    continue
                return None, f"DigiKey: rate limited (429) after {DIGIKEY_RETRY_COUNT} attempts"
            resp.raise_for_status()
            data = resp.json()
            break
        except (requests.RequestException, TimeoutError) as e:
            if attempt < DIGIKEY_RETRY_COUNT - 1:
                time.sleep(DIGIKEY_RETRY_DELAY)
                continue
            return None, f"DigiKey: request error ({e})"

    if data is None:
        return None, "DigiKey: no response"

    # ExactMatches preferred; fall back to Products
    products = data.get("ExactMatches") or data.get("Products") or []
    if not products:
        return None, "DigiKey: no results"

    def _normalize(s: str) -> str:
        return "".join(c.lower() for c in s if c.isalnum())

    pn_norm = _normalize(part_number)
    product = next(
        (p for p in products if _normalize(p.get("ManufacturerProductNumber", "")) == pn_norm),
        None,
    )
    if product is None:
        matched_mpns = [p.get("ManufacturerProductNumber", "") for p in products[:3]]
        return None, f"DigiKey: no exact MPN match (got: {', '.join(matched_mpns)})"
    stock = product.get("QuantityAvailable", 0)
    product_url = product.get("ProductUrl", "").replace("www.digikey.com", "www.digikey.pl", 1)

    # Cut Tape variation for small-quantity pricing
    best_pricing = None
    for variation in product.get("ProductVariations", []):
        pkg_name = variation.get("PackageType", {}).get("Name", "")
        pricing = variation.get("StandardPricing") or []
        if pricing and ("Cut Tape" in pkg_name or pkg_name.endswith("CT")):
            best_pricing = pricing
            break

    if not best_pricing:
        for variation in product.get("ProductVariations", []):
            pricing = variation.get("StandardPricing") or []
            if pricing:
                best_pricing = pricing
                break

    if not best_pricing:
        note = f"DigiKey: no pricing data (stock={stock})"
        if product_url:
            note += f" | URL: {product_url}"
        return None, note

    try:
        result = {
            "Price_1": _price_for_qty(best_pricing, 1),
            "Price_10": _price_for_qty(best_pricing, 10),
            "Price_100": _price_for_qty(best_pricing, 100),
            "Price_1000": _price_for_qty(best_pricing, 1000),
            "Stock": stock,
            "URL": product_url,
        }
    except (ValueError, KeyError) as e:
        return None, f"DigiKey: price parse error ({e})"

    if stock < required_qty:
        return None, f"DigiKey: insufficient stock ({stock} < {required_qty}) | URL: {product_url}"

    return result, None
