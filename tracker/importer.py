"""Import prices (and optional reviews) from an official feed instead of scraping.

Use this for marketplaces that forbid scraping but offer an API, e.g. the
Amazon Product Advertising API or Flipkart Affiliate API: export their response
to JSON or CSV and import it on a schedule. Every import row becomes a REAL
price point (synthetic=0).

    python -m tracker.importer prices.json
    python -m tracker.importer prices.csv

Row fields (JSON objects or CSV columns):
    name*, price*, currency (default INR), id or url (stable key), brand, category,
    mrp, image_url, ts (ISO time of the price, default now),
    reviews (JSON only: [{"body", "rating", "author", "title"}])
"""
import csv
import io
import json
import re
import sys
from typing import Any, Dict, List

from . import db, scraper, service


class ImportError_(ValueError):
    pass


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def parse(text: str) -> List[Dict[str, Any]]:
    text = text.strip()
    if not text:
        raise ImportError_("Empty import")
    if text[0] in "[{":
        data = json.loads(text)
        rows = data.get("products", data) if isinstance(data, dict) else data
        if not isinstance(rows, list):
            raise ImportError_("JSON must be a list of products or {\"products\": [...]}")
        return rows
    return list(csv.DictReader(io.StringIO(text)))


def import_rows(rows: List[Dict[str, Any]], origin: str = "import") -> Dict[str, Any]:
    imported, errors, touched = 0, [], set()
    for i, row in enumerate(rows, 1):
        name = (row.get("name") or "").strip()
        price = scraper.parse_price(row.get("price"))
        if not name or price is None:
            errors.append(f"row {i}: needs name and price")
            continue
        ident = str(row.get("id") or "{}-{}".format(row.get("brand") or "", name))
        key = (row.get("url") or "").strip() or f"{origin}://{_slug(ident)}"
        fields = {
            "name": name,
            "brand": row.get("brand") or None,
            "category": row.get("category") or None,
            "currency": row.get("currency") or "INR",
            "mrp": scraper.parse_price(row.get("mrp")),
            "image_url": row.get("image_url") or None,
            "description": row.get("description") or None,
            "current_price": price,
            "origin": origin,
            "source": row.get("source") or origin,
            "last_scraped_at": db.now_iso(),
        }
        pid = db.upsert_product(key, **{k: v for k, v in fields.items() if v is not None})
        db.add_price_point(pid, price, row.get("ts") or None)
        reviews = row.get("reviews")
        if isinstance(reviews, list) and db.add_reviews(pid, reviews, source=origin):
            touched.add(pid)
        imported += 1
    for pid in touched:
        service.run_sentiment(pid)
    return {"imported": imported, "errors": errors}


def main() -> None:
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    with open(sys.argv[1], encoding="utf-8") as f:
        result = import_rows(parse(f.read()))
    print(f"Imported {result['imported']} rows")
    for e in result["errors"]:
        print("  !", e)


if __name__ == "__main__":
    main()
