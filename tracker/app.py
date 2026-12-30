"""FastAPI app: JSON API under /api and the dashboard at /."""
import logging
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from datetime import date

from . import config, db, importer, india, scraper, service

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="Price & Sentiment Tracker", version="1.0")
STATIC = config.ROOT / "static"


class TrackIn(BaseModel):
    url: str


class ReviewIn(BaseModel):
    body: str = Field(..., min_length=1, max_length=8000)
    author: Optional[str] = None
    rating: Optional[float] = Field(None, ge=0, le=5)
    title: Optional[str] = None


class ReviewsIn(BaseModel):
    reviews: List[ReviewIn]


class ImportIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=5_000_000)


class SentimentIn(BaseModel):
    engine: str = Field("auto", pattern="^(auto|claude|lexicon)$")


@app.on_event("startup")
def _startup() -> None:
    with db.tx():
        pass  # create schema
    service.start_scheduler()


@app.on_event("shutdown")
def _shutdown() -> None:
    service.stop_scheduler()


def _not_found(pid: int):
    raise HTTPException(404, f"Product {pid} not found")


@app.get("/api/products")
def list_products():
    return db.list_products()


@app.post("/api/products", status_code=201)
def track_product(body: TrackIn):
    try:
        return service.track(body.url.strip())
    except scraper.ScrapeError as exc:
        raise HTTPException(422, str(exc))


@app.get("/api/products/{pid}")
def product_detail(pid: int):
    try:
        return service.detail(pid)
    except KeyError:
        _not_found(pid)


@app.delete("/api/products/{pid}", status_code=204)
def delete_product(pid: int):
    if not db.delete_product(pid):
        _not_found(pid)


@app.post("/api/products/{pid}/refresh")
def refresh_product(pid: int):
    try:
        return service.refresh(pid)
    except KeyError:
        _not_found(pid)
    except service.NotScrapable as exc:
        raise HTTPException(409, str(exc))
    except scraper.ScrapeError as exc:
        raise HTTPException(422, str(exc))


@app.post("/api/products/{pid}/reviews")
def add_reviews(pid: int, body: ReviewsIn):
    try:
        return service.add_reviews(pid, [r.dict() for r in body.reviews])
    except KeyError:
        _not_found(pid)


@app.post("/api/products/{pid}/sentiment")
def rerun_sentiment(pid: int, body: SentimentIn):
    if db.get_product(pid) is None:
        _not_found(pid)
    try:
        result = service.run_sentiment(pid, engine=body.engine)
    except Exception as exc:
        raise HTTPException(502, f"Sentiment engine failed: {exc}")
    if result is None:
        raise HTTPException(409, "No reviews to analyze yet")
    return result


@app.post("/api/import")
def import_feed(body: ImportIn):
    try:
        rows = importer.parse(body.text)
    except (ValueError, KeyError) as exc:
        raise HTTPException(422, f"Could not parse import: {exc}")
    return importer.import_rows(rows)


@app.get("/api/events")
def sale_events():
    """Ongoing and upcoming Indian sale events (approximate dates)."""
    today = date.today()
    return [
        {"name": n, "start": s.isoformat(), "end": e.isoformat(),
         "ongoing": s <= today <= e, "days_until": (s - today).days}
        for n, s, e in india.SALE_EVENTS
        if e >= today
    ]


@app.post("/api/refresh-all")
def refresh_all():
    return service.refresh_all()


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")
