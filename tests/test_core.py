from datetime import datetime, timedelta, timezone

import pytest

from tracker import config, db, forecast, scraper, sentiment


@pytest.fixture(autouse=True)
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    db.reset_connection()
    yield
    db.reset_connection()


# ------------------------------------------------------------------ scraper

@pytest.mark.parametrize("raw,expected", [
    ("£51.77", 51.77), ("$1,299.00", 1299.0), ("1.299,50 €", 1299.5),
    ("12,99", 12.99), (42, 42.0), ("free", None), (None, None),
])
def test_parse_price(raw, expected):
    assert scraper.parse_price(raw) == expected


JSONLD_PAGE = """<html><head><script type="application/ld+json">
{"@context":"https://schema.org","@graph":[{"@type":"WebPage"},{"@type":"Product","name":"Widget",
 "image":["/w.png"],"offers":{"@type":"Offer","price":"19.99","priceCurrency":"USD",
 "availability":"https://schema.org/InStock"},
 "aggregateRating":{"ratingValue":"4.2","reviewCount":"2"},
 "review":[{"@type":"Review","author":{"name":"Ann"},"reviewBody":"Love it",
            "reviewRating":{"ratingValue":5}},
           {"@type":"Review","author":"Bob","reviewBody":"Broke fast"}]}]}
</script></head><body></body></html>"""

MICRODATA_PAGE = """<div itemscope itemtype="https://schema.org/Product">
<span itemprop="name">Laptop</span><div itemprop="offers" itemscope itemtype="https://schema.org/Offer">
<span itemprop="price">$295.99</span><meta itemprop="priceCurrency" content="USD"></div>
<div itemprop="aggregateRating" itemscope><span itemprop="reviewCount">14</span></div></div>"""


def test_jsonld_extraction():
    p = scraper.parse_html("https://shop.example/p/1", JSONLD_PAGE)
    assert (p.name, p.price, p.currency, p.availability) == ("Widget", 19.99, "USD", "InStock")
    assert p.image_url == "https://shop.example/w.png"
    assert p.rating == 4.2 and p.review_count == 2
    assert [r["author"] for r in p.reviews] == ["Ann", "Bob"]


def test_microdata_extraction():
    p = scraper.parse_html("https://x.example/p", MICRODATA_PAGE)
    assert (p.name, p.price, p.currency, p.review_count) == ("Laptop", 295.99, "USD", 14)


def test_no_price_raises():
    with pytest.raises(scraper.ScrapeError):
        scraper.parse_html("https://x.example", "<html><h1>Hi</h1></html>")


# ---------------------------------------------------------------- sentiment

def test_lexicon_sentiment_direction():
    reviews = [
        {"id": 1, "body": "Absolutely love it, excellent quality and fast delivery!", "rating": 5},
        {"id": 2, "body": "Terrible. It broke after a day and support was rude.", "rating": 1},
        {"id": 3, "body": "Not bad, not great.", "rating": None},
    ]
    r = sentiment.analyze("Thing", reviews, engine="lexicon")
    scores = {p["id"]: p["score"] for p in r["per_review"]}
    assert scores[1] > 0.25 > scores[3] > -0.25 > scores[2]
    assert r["engine"] == "lexicon" and r["review_count"] == 3
    assert any(a["aspect"] == "delivery" for a in r["aspects"])


def test_negation_flips():
    pos = sentiment._sentence_score("this is good")
    neg = sentiment._sentence_score("this is not good")
    assert pos > 0 > neg


def test_no_reviews_returns_none():
    assert sentiment.analyze("x", [], engine="lexicon") is None


# ----------------------------------------------------------------- forecast

def _series(values):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return [{"price": v, "ts": (start + timedelta(days=i)).isoformat()} for i, v in enumerate(values)]


def test_forecast_follows_downtrend():
    fc = forecast.forecast(_series([100 - i for i in range(30)]), horizon=7)
    assert fc["direction"] == "falling"
    assert fc["points"][-1]["price"] < 71
    assert all(p["lower"] <= p["price"] <= p["upper"] for p in fc["points"])


def test_forecast_naive_with_little_data():
    fc = forecast.forecast(_series([10, 10.5]), horizon=3)
    assert fc["method"] == "naive" and len(fc["points"]) == 3


def test_forecast_fills_gaps():
    hist = _series([10, 11])
    hist[1]["ts"] = (datetime(2026, 1, 10, tzinfo=timezone.utc)).isoformat()
    assert forecast.forecast(hist)["stats"]["days_tracked"] == 10


# ----------------------------------------------------------------------- db

def test_review_dedup():
    pid = db.upsert_product("https://x.example", name="X")
    rv = [{"author": "a", "body": "nice"}]
    assert db.add_reviews(pid, rv) == 1
    assert db.add_reviews(pid, rv) == 0


# ----------------------------------------------------------------- importer

def test_import_csv_creates_real_price_points():
    from tracker import importer

    csv_text = "name,brand,category,mrp,price\nAirdopes 141,boAt,Audio,4490,\"₹1,199\"\nBad row,,,,\n"
    result = importer.import_rows(importer.parse(csv_text))
    assert result["imported"] == 1 and len(result["errors"]) == 1
    p = next(p for p in db.list_products() if p["name"] == "Airdopes 141")
    assert (p["origin"], p["currency"], p["current_price"], p["mrp"]) == ("import", "INR", 1199.0, 4490.0)
    assert db.price_history(p["id"])[0]["synthetic"] == 0


def test_import_json_upserts_by_id():
    from tracker import importer

    importer.import_rows(importer.parse('[{"id": "sku1", "name": "Kettle", "price": 599}]'))
    importer.import_rows(importer.parse('{"products": [{"id": "sku1", "name": "Kettle", "price": 549}]}'))
    (p,) = db.list_products()
    assert p["current_price"] == 549 and p["points"] == 2


def test_catalogue_products_are_not_scraped():
    from tracker import service

    pid = db.upsert_product("catalogue://in/x", name="X", origin="catalogue")
    with pytest.raises(service.NotScrapable):
        service.refresh(pid)
