# Automated Prices List

A pipeline I built at Yosensi to answer one question: **exactly how much does each device cost to build**, given a bill of materials (BOM) that can run to hundreds of components sourced across multiple electronics distributors.

## Why

Yosensi's device catalog spans dozens of products, each with a large, frequently-changing BOM. Checking prices manually — per distributor, per part, per device — didn't scale and went stale the moment stock or pricing changed. This project was a proof of concept for automating that end to end. It later became the basis for a similar feature in our internal warehouse system, where prices are now fetched live.

## About the data in this repo

This is a portfolio extract of a project that otherwise handles company-confidential sourcing data. The full catalog covers dozens of devices; here I've kept one worked example (`YO_REDACTED`, name anonymized) so the data shape is visible end to end, and removed the rest.

Within the kept files, `REDACTED` / `X` mark data I'm not able to share. The policy is the inverse of "redact a few sensitive fields": everything is redacted by default — part numbers, URLs, stock, and all unit/total costs — except for a short list of generic commodity categories (resistors, capacitors, diodes, inductors, transistors, screws), which are left visible since they're standard components, not specific to any one product.

## Pipeline

1. **`data/Default_Files/{device}.csv`** — per-device pricing template, exported from our internal warehouse tool.
2. **`data/Parts_Lists/{device}_parts_list.csv`** — the device's full BOM. Produced by pasting a warehouse export into a temp file (`data/t`) and running `python/src/convert_t_to_csv.py`.
3. **`python/generate_prices.py`** — for every part, queries Mouser → DigiKey → TME → Farnell in order and takes the first shop that has both a price and enough stock. Falls back to `FALLBACK_PRICES.csv` for parts that are out of stock everywhere or discontinued. PCB/assembly/solder costs come from `data/STATIC_PRICES.csv`.
   → writes `data/Prices/{device}_prices_only.csv` and `{device}_product_urls.csv`.
4. **`python/compare_prices.py`** — queries *every* shop for every part (rather than stopping at the first hit) to build a side-by-side comparison, highlighting the cheapest option at each quantity tier.
   → writes `data/Comparison/{device}_comparison.csv`.
5. **`python/pdf_generate.py`**, **`pdf_comparison.py`**, **`xlsx_generate.py`** — turn the CSVs above into shareable PDF/XLSX cost reports.

## Tech stack

Python, `pandas`, `requests`, `reportlab` (PDF), `openpyxl` (XLSX) — and REST APIs for Mouser, DigiKey, TME, and Farnell.

## Running it

```
pip install -r requirements.txt
cp .env.example .env   # fill in your own Mouser / DigiKey / TME / Farnell credentials
python python/generate_prices.py
python python/compare_prices.py
python python/pdf_generate.py       # or pdf_comparison.py / xlsx_generate.py
```

Please keep in mind, this project won't run, you don't have data, API keys, ...

## Adding a new device (internal workflow, kept for reference)

1. Export the device's pricing sheet from the internal device spec and save it as `{device}.csv` in `data/Default_Files/`.
2. Copy the device's BOM from the warehouse UI into `data/t`, then run `python/src/convert_t_to_csv.py`.
3. Rename the output to `{device}_parts_list.csv` and place it in `data/Parts_Lists/`.
4. Add an entry for the device's PCB in `data/STATIC_PRICES.csv` and in the `PCB_PART_MAP` in `generate_prices.py`.
5. Run `generate_prices.py` and check the output for `NOT FOUND` parts.
6. Add any `NOT FOUND` parts to `FALLBACK_PRICES.csv` with a manually-sourced price.
