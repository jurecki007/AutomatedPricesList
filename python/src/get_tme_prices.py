import os
import hmac
import hashlib
import base64
import urllib.parse
import requests
from dotenv import load_dotenv
from src.http_utils import with_hard_timeout

load_dotenv()

TME_TOKEN = os.getenv("TME_TOKEN")
TME_APP_SECRET = os.getenv("TME_APP_SECRET")
TME_BASE_URL = "https://api.tme.eu"


# Characters left unencoded in TME's server-side implementation (matches PHP rawurlencode
# and most non-Python HTTP stacks). Keeping * literal avoids HMAC mismatches for part
# numbers like DS1025-01-1*40P8BV1-B and ensures the wildcard character is passed through
# without being mangled to %2A on one side and * on the other.
_TME_SAFE = "-_.~*"


def _tme_urlencode(params: dict) -> str:
    """URL-encode params sorted alphabetically, keeping TME-safe chars as literals."""
    return urllib.parse.urlencode(sorted(params.items()), safe=_TME_SAFE)


def _sign(method: str, endpoint_url: str, params: dict) -> str:
    """Generate HMAC-SHA1 signature for TME API."""
    encoded_params = _tme_urlencode(params)
    base_string = (
        f"{method.upper()}&"
        f"{urllib.parse.quote(endpoint_url, safe='')}&"
        f"{urllib.parse.quote(encoded_params, safe='')}"
    )
    sig = hmac.new(
        TME_APP_SECRET.encode("utf-8"),
        base_string.encode("utf-8"),
        hashlib.sha1,
    )
    return base64.b64encode(sig.digest()).decode("utf-8")


def _tme_post(endpoint: str, extra_params: dict) -> dict:
    """Make a signed POST request to the TME API."""
    url = f"{TME_BASE_URL}/{endpoint}"
    params = {
        "Token": TME_TOKEN,
        "Country": "PL",
        "Language": "EN",
        **extra_params,
    }
    params["ApiSignature"] = _sign("POST", url, params)
    # Build the body with the same encoding used for the signature so that TME's
    # server-side signature verification produces an identical base string.
    body = _tme_urlencode(params)
    resp = with_hard_timeout(
        requests.post,
        url,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=(10, 20),
    )
    resp.raise_for_status()
    return resp.json()


def _price_for_qty(price_list: list, qty: int) -> float:
    """Return unit price from TME PriceList for the requested qty.

    If qty is below the minimum break (e.g. qty=1 but minimum is 2+),
    use the lowest available break (minimum order price), not the cheapest.
    """
    applicable = [p for p in price_list if int(p.get("Amount", 0)) <= qty]
    if not applicable:
        # qty is below minimum break — use the lowest break (minimum order tier)
        applicable = [min(price_list, key=lambda p: int(p.get("Amount", 0)))]
    best = max(applicable, key=lambda p: int(p.get("Amount", 0)))
    return float(best["PriceValue"])


def get_tme_price(part_number: str, required_qty: int = 1, currency: str = "PLN") -> tuple:
    """
    Fetch price and stock for a part from TME.
    Makes two calls: GetPrices + GetStocks.

    Returns:
        (result_dict, None) on success — dict keys: Price_1, Price_10, Price_100, Price_1000, Stock, URL
        (None, reason_str) on failure or insufficient stock
    """
    if not TME_TOKEN or not TME_APP_SECRET:
        return None, "TME: credentials not configured"

    # --- Prices ---
    try:
        price_resp = _tme_post(
            "Products/GetPrices.json",
            {"SymbolList[0]": part_number, "Currency": currency},
        )
    except requests.HTTPError as e:
        code = e.response.status_code if e.response is not None else "?"
        if code == 406:
            return None, f"TME: not in catalog (406)"
        return None, f"TME: HTTP {code} error ({e})"
    except (requests.RequestException, TimeoutError) as e:
        return None, f"TME: prices request error ({e})"

    status = price_resp.get("Status", "")
    if status != "OK":
        return None, f"TME: API error ({price_resp.get('Message', status)})"

    resp_data = price_resp.get("Data") or {}
    product_list = resp_data.get("ProductList") or []
    if not product_list:
        return None, "TME: not found"

    # PriceType is at Data level; VatRate is per-product
    price_type = (resp_data.get("PriceType") or "").upper()

    product = product_list[0]
    price_list = product.get("PriceList") or []
    product_url = product.get("ProductInformationPage", "").strip().replace("tme.eu/en/", "tme.eu/pl/en/", 1)

    if price_type == "GROSS":
        try:
            vat_rate = float(product.get("VatRate") or 23)
        except (TypeError, ValueError):
            vat_rate = 23.0
        divisor = 1 + vat_rate / 100
        for p in price_list:
            try:
                p["PriceValue"] = round(float(p["PriceValue"]) / divisor, 4)
            except (TypeError, ValueError, KeyError):
                pass

    # --- Stock ---
    stock = 0
    try:
        stock_resp = _tme_post("Products/GetStocks.json", {"SymbolList[0]": part_number})
        stock_list = (stock_resp.get("Data") or {}).get("ProductList") or []
        if stock_list:
            stock = int(stock_list[0].get("Amount", 0))
    except (requests.RequestException, TimeoutError):
        pass  # Stock unknown; continue with 0

    if not price_list:
        note = f"TME: no price list (stock={stock})"
        if product_url:
            note += f" | URL: {product_url}"
        return None, note

    try:
        result = {
            "Price_1": _price_for_qty(price_list, 1),
            "Price_10": _price_for_qty(price_list, 10),
            "Price_100": _price_for_qty(price_list, 100),
            "Price_1000": _price_for_qty(price_list, 1000),
            "Stock": stock,
            "URL": product_url,
        }
    except (ValueError, KeyError) as e:
        return None, f"TME: price parse error ({e})"

    if stock < required_qty:
        return None, f"TME: insufficient stock ({stock} < {required_qty}) | URL: {product_url}"

    return result, None
