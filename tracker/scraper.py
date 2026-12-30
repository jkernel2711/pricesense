"""Polite product-page scraper.

Extraction order:
  1. Site adapters for known pages without structured data (books.toscrape.com).
  2. schema.org JSON-LD  (<script type="application/ld+json">) - used by most modern stores.
  3. schema.org microdata (itemprop="price" ...) - e.g. webscraper.io test sites.
  4. OpenGraph / product meta tags as a last resort for price.

Every request checks robots.txt, sends an honest User-Agent, and waits
config.HOST_DELAY_SEC between hits on the same host.
"""
import json
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from . import config


class ScrapeError(Exception):
    pass


@dataclass
class ScrapedProduct:
    url: str
    name: Optional[str] = None
    price: Optional[float] = None
    currency: Optional[str] = None
    image_url: Optional[str] = None
    description: Optional[str] = None
    rating: Optional[float] = None
    review_count: Optional[int] = None
    availability: Optional[str] = None
    reviews: List[Dict[str, Any]] = field(default_factory=list)
    source: str = "generic"


# ------------------------------------------------------------------ fetching

_session = requests.Session()
_robots: Dict[str, Optional[robotparser.RobotFileParser]] = {}
_last_hit: Dict[str, float] = {}
_fetch_lock = threading.Lock()


def _robots_allows(url: str) -> bool:
    parts = urlparse(url)
    base = f"{parts.scheme}://{parts.netloc}"
    if base not in _robots:
        rp = robotparser.RobotFileParser()
        try:
            resp = _session.get(base + "/robots.txt", timeout=10,
                                headers={"User-Agent": config.USER_AGENT})
            # Missing robots.txt (4xx) means everything is allowed.
            rp.parse(resp.text.splitlines() if resp.status_code < 400 else [])
            _robots[base] = rp
        except requests.RequestException:
            _robots[base] = None  # unreachable robots.txt: treat as allowed
    rp = _robots[base]
    return rp is None or rp.can_fetch(config.USER_AGENT, url)


def fetch(url: str) -> str:
    if urlparse(url).scheme not in ("http", "https"):
        raise ScrapeError("Only http(s) URLs are supported")
    if not _robots_allows(url):
        raise ScrapeError("robots.txt disallows fetching this URL")
    host = urlparse(url).netloc
    with _fetch_lock:
        wait = config.HOST_DELAY_SEC - (time.time() - _last_hit.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        _last_hit[host] = time.time()
    try:
        resp = _session.get(
            url,
            timeout=20,
            headers={
                "User-Agent": config.USER_AGENT,
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "en-US,en;q=0.8",
            },
        )
    except requests.RequestException as exc:
        raise ScrapeError(f"Request failed: {exc}") from exc
    if resp.status_code >= 400:
        raise ScrapeError(f"HTTP {resp.status_code} from {host}")
    resp.encoding = resp.encoding or resp.apparent_encoding
    return resp.text


# ------------------------------------------------------------------ helpers

_CURRENCY_SYMBOLS = {"$": "USD", "£": "GBP", "€": "EUR", "₹": "INR", "¥": "JPY"}


def parse_price(value: Any) -> Optional[float]:
    """'£1,299.50' -> 1299.5 ; '1.299,50 €' -> 1299.5 ; 42 -> 42.0"""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = re.sub(r"[^\d.,]", "", str(value))
    if not s:
        return None
    if "," in s and "." in s:
        # Whichever separator comes last is the decimal separator.
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        s = f"{head.replace(',', '')}.{tail}" if len(tail) == 2 else s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def guess_currency(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    for sym, code in _CURRENCY_SYMBOLS.items():
        if sym in text:
            return code
    return None


def _num(v: Any) -> Optional[float]:
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _text(el) -> Optional[str]:
    return el.get_text(" ", strip=True) if el is not None else None


def _first(v: Any) -> Any:
    return v[0] if isinstance(v, list) and v else v


# ------------------------------------------------------------------ JSON-LD

def _iter_jsonld(soup: BeautifulSoup):
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or tag.get_text() or "")
        except (json.JSONDecodeError, TypeError):
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                yield node
                if "@graph" in node:
                    stack.append(node["@graph"])


def _is_type(node: Dict[str, Any], name: str) -> bool:
    t = node.get("@type")
    types = t if isinstance(t, list) else [t]
    return any(isinstance(x, str) and x.split("/")[-1] == name for x in types)


def _from_jsonld(soup: BeautifulSoup, out: ScrapedProduct) -> bool:
    product = next((n for n in _iter_jsonld(soup) if _is_type(n, "Product")), None)
    if product is None:
        return False
    out.source = "json-ld"
    out.name = out.name or product.get("name")
    out.description = out.description or product.get("description")
    img = _first(product.get("image"))
    out.image_url = out.image_url or (img.get("url") if isinstance(img, dict) else img)

    offers = product.get("offers")
    offer = _first(offers) if not isinstance(offers, dict) else offers
    if isinstance(offer, dict):
        price = offer.get("price") or offer.get("lowPrice")
        if price is None and isinstance(offer.get("priceSpecification"), dict):
            price = offer["priceSpecification"].get("price")
        out.price = out.price if out.price is not None else parse_price(price)
        out.currency = out.currency or offer.get("priceCurrency")
        avail = offer.get("availability")
        if avail:
            out.availability = str(avail).split("/")[-1]

    agg = product.get("aggregateRating")
    if isinstance(agg, dict):
        out.rating = _num(agg.get("ratingValue"))
        rc = _num(agg.get("reviewCount") or agg.get("ratingCount"))
        out.review_count = int(rc) if rc is not None else None

    reviews = product.get("review") or product.get("reviews") or []
    for rv in reviews if isinstance(reviews, list) else [reviews]:
        if not isinstance(rv, dict):
            continue
        author = rv.get("author")
        if isinstance(author, list):
            author = _first(author)
        if isinstance(author, dict):
            author = author.get("name")
        rating = rv.get("reviewRating")
        out.reviews.append({
            "author": author,
            "rating": _num(rating.get("ratingValue")) if isinstance(rating, dict) else None,
            "title": rv.get("name") or rv.get("headline"),
            "body": rv.get("reviewBody") or rv.get("description") or "",
            "published": rv.get("datePublished"),
        })
    return True


# ---------------------------------------------------------------- microdata

def _itemprop(scope, prop: str):
    el = scope.find(attrs={"itemprop": prop})
    if el is None:
        return None
    return el.get("content") or el.get("src") or el.get("href") or _text(el)


def _from_microdata(soup: BeautifulSoup, out: ScrapedProduct) -> bool:
    scope = soup.find(attrs={"itemtype": re.compile(r"schema\.org/Product$", re.I)})
    if scope is None:
        return False
    out.source = out.source if out.source != "generic" else "microdata"
    out.name = out.name or _itemprop(scope, "name")
    out.description = out.description or _itemprop(scope, "description")
    out.image_url = out.image_url or _itemprop(scope, "image")
    if out.price is None:
        raw = _itemprop(scope, "price") or _itemprop(scope, "lowPrice")
        out.price = parse_price(raw)
        out.currency = out.currency or _itemprop(scope, "priceCurrency") or guess_currency(raw)
    if out.rating is None:
        out.rating = _num(_itemprop(scope, "ratingValue"))
    if out.review_count is None:
        rc = _num(_itemprop(scope, "reviewCount"))
        out.review_count = int(rc) if rc is not None else None
    if not out.reviews:
        for rv in scope.find_all(attrs={"itemtype": re.compile(r"schema\.org/Review$", re.I)}):
            out.reviews.append({
                "author": _itemprop(rv, "author"),
                "rating": _num(_itemprop(rv, "ratingValue")),
                "title": _itemprop(rv, "name"),
                "body": _itemprop(rv, "reviewBody") or _itemprop(rv, "description") or "",
                "published": _itemprop(rv, "datePublished"),
            })
    return True


# ---------------------------------------------------------------- meta tags

def _from_meta(soup: BeautifulSoup, out: ScrapedProduct) -> None:
    def meta(*names: str) -> Optional[str]:
        for n in names:
            el = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
            if el and el.get("content"):
                return el["content"]
        return None

    out.name = out.name or meta("og:title", "twitter:title") or _text(soup.find("h1"))
    out.image_url = out.image_url or meta("og:image")
    out.description = out.description or meta("og:description", "description")
    if out.price is None:
        out.price = parse_price(meta("product:price:amount", "og:price:amount"))
        out.currency = out.currency or meta("product:price:currency", "og:price:currency")


# ----------------------------------------------------------- site adapters

_STAR_WORDS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}


def _books_toscrape(soup: BeautifulSoup, out: ScrapedProduct) -> None:
    main = soup.select_one(".product_main")
    if main is None:
        raise ScrapeError("Not a books.toscrape.com product page")
    out.source = "books.toscrape"
    out.name = _text(main.find("h1"))
    raw = _text(main.select_one(".price_color"))
    out.price, out.currency = parse_price(raw), guess_currency(raw)
    star = main.select_one(".star-rating")
    if star:
        out.rating = next((_STAR_WORDS[c] for c in star.get("class", []) if c in _STAR_WORDS), None)
    out.availability = _text(main.select_one(".availability"))
    img = soup.select_one("#product_gallery img")
    if img:
        out.image_url = img.get("src")
    desc = soup.select_one("#product_description + p")
    out.description = _text(desc)


SITE_ADAPTERS = {"books.toscrape.com": _books_toscrape}


# --------------------------------------------------------------- public API

def parse_html(url: str, html: str) -> ScrapedProduct:
    soup = BeautifulSoup(html, "lxml")
    out = ScrapedProduct(url=url)
    host = urlparse(url).netloc.lower().removeprefix("www.")
    adapter = SITE_ADAPTERS.get(host)
    if adapter:
        adapter(soup, out)
    else:
        _from_jsonld(soup, out)
        _from_microdata(soup, out)
        _from_meta(soup, out)
    if out.image_url:
        out.image_url = urljoin(url, out.image_url)
    if out.description and len(out.description) > 1200:
        out.description = out.description[:1200].rsplit(" ", 1)[0] + "…"
    if out.price is None:
        raise ScrapeError("Could not find a price on the page (no JSON-LD, microdata or meta price)")
    return out


def scrape(url: str) -> ScrapedProduct:
    return parse_html(url, fetch(url))
