"""Orchestration: scrape -> store -> analyze, plus the background re-scrape loop."""
import logging
import threading
from typing import Any, Dict, List, Optional

from datetime import date, timedelta

from . import config, db, forecast, india, scraper, sentiment

log = logging.getLogger(__name__)


def track(url: str) -> Dict[str, Any]:
    """Scrape a URL, create/update its product, record the price, ingest reviews."""
    data = scraper.scrape(url)
    pid = db.upsert_product(
        url,
        name=data.name or url,
        source=data.source,
        currency=data.currency,
        image_url=data.image_url,
        description=data.description,
        current_price=data.price,
        rating=data.rating,
        review_count=data.review_count,
        availability=data.availability,
        last_scraped_at=db.now_iso(),
        last_error=None,
        origin="live",
    )
    db.add_price_point(pid, data.price)
    new_reviews = db.add_reviews(pid, data.reviews, source="scraped")
    if new_reviews or db.get_sentiment(pid) is None:
        run_sentiment(pid)
    return detail(pid)


class NotScrapable(Exception):
    pass


def refresh(pid: int) -> Dict[str, Any]:
    product = db.get_product(pid)
    if product is None:
        raise KeyError(pid)
    if product["origin"] != "live":
        raise NotScrapable(
            f"This product comes from the {product['origin']} feed, not a scrapable page. "
            "Update it by re-importing prices."
        )
    try:
        return track(product["url"])
    except scraper.ScrapeError as exc:
        db.update_product(pid, last_error=str(exc), last_scraped_at=db.now_iso())
        raise


def refresh_all() -> Dict[str, int]:
    ok = failed = 0
    for p in db.list_products():
        if p["origin"] != "live":
            continue
        try:
            refresh(p["id"])
            ok += 1
        except Exception as exc:  # keep going; error is stored on the product
            log.warning("Refresh of %s failed: %s", p["url"], exc)
            failed += 1
    return {"refreshed": ok, "failed": failed}


def run_sentiment(pid: int, engine: str = "auto") -> Optional[Dict[str, Any]]:
    product = db.get_product(pid)
    reviews = db.get_reviews(pid)
    result = sentiment.analyze(product["name"] or "", reviews, engine=engine)
    if result:
        db.save_sentiment(pid, result)
    return result


def add_reviews(pid: int, reviews: List[Dict[str, Any]]) -> Dict[str, Any]:
    if db.get_product(pid) is None:
        raise KeyError(pid)
    added = db.add_reviews(pid, reviews, source="manual")
    if added:
        run_sentiment(pid)
    return {"added": added}


def detail(pid: int) -> Dict[str, Any]:
    product = db.get_product(pid)
    if product is None:
        raise KeyError(pid)
    history = db.price_history(pid)
    fc = forecast.forecast(history, config.FORECAST_HORIZON_DAYS)
    events = _sale_events(history, product)
    upcoming = [e for e in events if e["upcoming"]]
    if upcoming and fc.get("advice"):
        ev = date.fromisoformat(upcoming[0]["start"])
        fc["advice"] += f". {upcoming[0]['name']} starts {ev.day} {ev:%b}, and prices usually dip then"
    return {
        "product": product,
        "history": history,
        "has_synthetic_history": any(h["synthetic"] for h in history),
        "forecast": fc,
        "events": events,
        "sentiment": db.get_sentiment(pid),
        "reviews": db.get_reviews(pid),
        "sentiment_engine_available": "claude" if sentiment.claude_available() else "lexicon",
    }


def _sale_events(history, product) -> List[Dict[str, Any]]:
    """Indian sale events overlapping the chart window (INR products only)."""
    if product.get("currency") != "INR" or not history:
        return []
    first = date.fromisoformat(history[0]["ts"][:10])
    today = date.today()
    horizon = today + timedelta(days=config.FORECAST_HORIZON_DAYS)
    return [
        {"name": n, "start": s.isoformat(), "end": e.isoformat(), "upcoming": s > today}
        for n, s, e in india.SALE_EVENTS
        if e >= first and s <= horizon
    ]


# ------------------------------------------------------------------ scheduler

_stop = threading.Event()


def start_scheduler() -> Optional[threading.Thread]:
    if config.SCRAPE_INTERVAL_MIN <= 0:
        return None

    def loop():
        while not _stop.wait(config.SCRAPE_INTERVAL_MIN * 60):
            log.info("Scheduled refresh: %s", refresh_all())

    t = threading.Thread(target=loop, name="scrape-scheduler", daemon=True)
    t.start()
    return t


def stop_scheduler() -> None:
    _stop.set()
