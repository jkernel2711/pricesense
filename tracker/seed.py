"""Seed the dashboard with live products from scraping-practice sites.

    python -m tracker.seed            # scrape live pages only
    python -m tracker.seed --demo     # also backfill SIMULATED history + DEMO reviews
    python -m tracker.seed --india    # load the India demo catalogue (38 products, simulated)

Real price history only builds up as the scheduler re-scrapes over days, so
--demo backfills 60 days of simulated prices (stored with synthetic=1 and shown
as "simulated" in the UI) and a handful of sample reviews (source='demo') so the
forecast and sentiment panels have something to show right away. Never mix
--demo data into anything you report as real.
"""
import argparse
import random
import sys
from datetime import datetime, timedelta, timezone

import re
from datetime import date

from . import db, india, scraper, service

LIVE_URLS = [
    # books.toscrape.com and webscraper.io test sites exist for scraping practice.
    "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html",
    "https://books.toscrape.com/catalogue/sapiens-a-brief-history-of-humankind_996/index.html",
    "https://books.toscrape.com/catalogue/the-requiem-red_995/index.html",
    "https://webscraper.io/test-sites/e-commerce/allinone/product/60",
    "https://webscraper.io/test-sites/e-commerce/allinone/product/76",
]

DEMO_REVIEWS = {
    "book": [
        (5, "Couldn't put it down", "Absolutely loved it. The writing is beautiful and the pacing is perfect. Highly recommend."),
        (4, "Great read", "Really enjoyed the story, though the middle chapters drag a little. Worth the price."),
        (2, "Disappointing", "The plot was predictable and the characters felt flat. Not worth the hype."),
        (5, None, "A wonderful gift, arrived fast and in perfect condition."),
        (3, "Okay", "Some brilliant ideas but the ending was rushed and confusing."),
        (1, "Damaged copy", "Book arrived damaged and the seller was rude when I asked for a refund."),
    ],
    "laptop": [
        (5, "Great value", "Excellent value for money. Fast enough for browsing and the battery easily lasts a day."),
        (2, "Slow", "Very slow with more than a few tabs open. The plastic build feels flimsy."),
        (4, None, "Light, quiet and easy to set up. The screen is not very bright but fine indoors."),
        (1, "Stopped working", "Stopped charging after two weeks. Support was not helpful at all. Returned it."),
        (4, "Solid budget pick", "Sturdy keyboard, decent performance for school work. Battery life is great."),
        (3, "Mixed feelings", "Good price, but storage is tiny and the trackpad is annoying."),
    ],
}


def backfill(pid: int, current: float, days: int = 60, seed: int = 0) -> None:
    rng = random.Random(seed or pid)
    drift = rng.uniform(-0.004, 0.004)
    price = current * rng.uniform(0.9, 1.15)
    start = datetime.now(timezone.utc) - timedelta(days=days)
    for d in range(days):
        price *= 1 + drift + rng.gauss(0, 0.012)
        if rng.random() < 0.05:  # occasional sale
            price *= rng.uniform(0.85, 0.95)
        # Pull toward the real current price so the series ends where reality is.
        w = d / days
        p = (1 - w ** 3) * price + (w ** 3) * current
        ts = (start + timedelta(days=d, hours=rng.randint(0, 23))).replace(microsecond=0)
        db.add_price_point(pid, round(p, 2), ts.isoformat(), synthetic=True)


def _sale_depth(d: date, max_cut: float, rng: random.Random) -> float:
    for _, start, end in india.SALE_EVENTS:
        if start <= d <= end:
            return max_cut * rng.uniform(0.6, 1.0)
    return 0.0


def _rupee(x: float, mrp: float) -> float:
    """Round like Indian stores do: ...99 above 1,000 and ...9 below, never above MRP."""
    v = round(x / 100) * 100 - 1 if x >= 1000 else round(x / 10) * 10 - 1
    return float(min(max(v, 9), mrp))


def seed_india(days: int = 120) -> None:
    today = date.today()
    for idx, (name, brand, category, mrp, typical) in enumerate(india.CATALOGUE):
        rng = random.Random(idx * 7919 + 17)
        slug = re.sub(r"[^a-z0-9]+", "-", f"{brand} {name}".lower()).strip("-")
        pid = db.upsert_product(
            f"catalogue://in/{slug}",
            name=f"{brand} {name}", brand=brand, category=category, currency="INR",
            mrp=float(mrp), origin="catalogue", source="india-catalogue",
            availability="Demo catalogue (approx. prices)",
            description="Approximate Indian selling price with simulated history. "
                        "Not live data: import an official price feed for real tracking.",
        )
        max_cut, nudge = india.CATEGORY_DYNAMICS[category]
        if not db.price_history(pid):
            # Simulate a regular price that drifts in steps, then scale the path so
            # today's (non-sale) price lands on the typical price.
            trend = rng.uniform(-0.0012, 0.0008)
            regular, path = 1.0, []
            for k in range(days, -1, -1):
                d = today - timedelta(days=k)
                regular *= 1 + trend
                if rng.random() < nudge:
                    regular *= rng.uniform(0.95, 1.05)
                path.append((d, regular, _sale_depth(d, max_cut, rng)))
            scale = typical / (path[-1][1] * (1 - path[-1][2]))
            price = None
            for d, reg, cut in path:
                new = _rupee(reg * scale * (1 - cut), mrp)
                if d == today:
                    new = float(typical)
                if new != price:  # stores only change prices occasionally
                    ts = datetime(d.year, d.month, d.day, rng.randint(6, 22), tzinfo=timezone.utc)
                    db.add_price_point(pid, new, ts.isoformat(), synthetic=True)
                    price = new
            db.update_product(pid, current_price=float(typical), last_scraped_at=db.now_iso())

        pool = india.REVIEW_POOLS[category]
        rng = random.Random(idx * 104729 + 3)  # own stream: review picks stay stable across reseeds
        quality = rng.random()  # skews which reviews this product gets
        weights = [(r / 5) ** 2 if quality > 0.5 else ((6 - r) / 5) ** 1.2 + 0.3 for r, _, _ in pool]
        picks = {pool.index(x) for x in rng.choices(pool, weights=weights, k=rng.randint(6, 9))}
        reviewers = rng.sample(india.REVIEWERS, len(picks))
        reviews = [{"rating": pool[i][0], "title": pool[i][1], "body": pool[i][2], "author": who}
                   for i, who in zip(sorted(picks), reviewers)]
        avg = sum(r["rating"] for r in reviews) / len(reviews)
        db.update_product(pid, rating=round(avg, 1), review_count=len(reviews))
        if db.add_reviews(pid, reviews, source="demo"):
            service.run_sentiment(pid)
        print(f"  ✓ {brand} {name} - ₹{typical:,}  [{category}]")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):  # Windows consoles default to cp1252
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", action="store_true", help="add simulated history and demo reviews")
    ap.add_argument("--india", action="store_true", help="load the India demo catalogue only")
    ap.add_argument("urls", nargs="*", help="product URLs (defaults to practice-site products)")
    args = ap.parse_args()

    if args.india:
        seed_india()
        print("Done. India catalogue loaded (approximate prices, simulated history, demo reviews).")
        return

    for url in args.urls or LIVE_URLS:
        try:
            info = service.track(url)
        except scraper.ScrapeError as exc:
            print(f"  ✗ {url}: {exc}")
            continue
        p = info["product"]
        if "books.toscrape" in url:
            db.update_product(p["id"], category="Books", brand="Books to Scrape")
        elif "webscraper.io" in url:
            db.update_product(p["id"], category="Laptops & Tablets", brand="Web Scraper test shop")
        print(f"  ✓ {p['name']} - {p['currency'] or ''} {p['current_price']}")
        if args.demo:
            if not any(h["synthetic"] for h in db.price_history(p["id"])):
                backfill(p["id"], p["current_price"])
            kind = "book" if "books.toscrape" in url else "laptop"
            reviews = [{"rating": r, "title": t, "body": b, "author": f"demo-user-{i}"}
                       for i, (r, t, b) in enumerate(DEMO_REVIEWS[kind], 1)]
            if db.add_reviews(p["id"], reviews, source="demo"):
                service.run_sentiment(p["id"])
    print("Done. Start the dashboard with:  uvicorn tracker.app:app --reload")


if __name__ == "__main__":
    main()
