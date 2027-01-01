"""SQLite persistence. Plain sqlite3 keeps the dependency surface small."""
import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from . import config

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL UNIQUE,
    name TEXT,
    source TEXT,
    currency TEXT,
    image_url TEXT,
    description TEXT,
    current_price REAL,
    rating REAL,
    review_count INTEGER,
    availability TEXT,
    created_at TEXT NOT NULL,
    last_scraped_at TEXT,
    last_error TEXT,
    category TEXT,
    brand TEXT,
    origin TEXT NOT NULL DEFAULT 'live',
    mrp REAL
);
CREATE TABLE IF NOT EXISTS price_points (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    price REAL NOT NULL,
    ts TEXT NOT NULL,
    synthetic INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_price_product_ts ON price_points(product_id, ts);
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    fingerprint TEXT NOT NULL,
    author TEXT,
    rating REAL,
    title TEXT,
    body TEXT NOT NULL,
    published TEXT,
    source TEXT NOT NULL DEFAULT 'scraped',
    UNIQUE(product_id, fingerprint)
);
CREATE TABLE IF NOT EXISTS sentiment (
    product_id INTEGER PRIMARY KEY REFERENCES products(id) ON DELETE CASCADE,
    score REAL,
    label TEXT,
    summary TEXT,
    pros TEXT,
    cons TEXT,
    aspects TEXT,
    per_review TEXT,
    engine TEXT,
    review_count INTEGER,
    analyzed_at TEXT
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _connect() -> sqlite3.Connection:
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


_conn: Optional[sqlite3.Connection] = None


@contextmanager
def tx():
    """Serialised transaction on a shared connection (SQLite + one writer)."""
    global _conn
    with _lock:
        if _conn is None:
            _conn = _connect()
            _conn.executescript(SCHEMA)
            _migrate(_conn)
        try:
            yield _conn
            _conn.commit()
        except Exception:
            _conn.rollback()
            raise


# Columns added after the first release; ALTER them into older databases.
_ADDED_COLUMNS = {
    "category": "TEXT",
    "brand": "TEXT",
    "origin": "TEXT NOT NULL DEFAULT 'live'",
    "mrp": "REAL",
}


def _migrate(conn: sqlite3.Connection) -> None:
    have = {r["name"] for r in conn.execute("PRAGMA table_info(products)")}
    for col, decl in _ADDED_COLUMNS.items():
        if col not in have:
            conn.execute(f"ALTER TABLE products ADD COLUMN {col} {decl}")
    conn.commit()


def reset_connection() -> None:
    """Used by tests after pointing config.DB_PATH somewhere else."""
    global _conn
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn = None


def _row(r: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    return dict(r) if r is not None else None


# ---------------------------------------------------------------- products

def upsert_product(url: str, **fields: Any) -> int:
    with tx() as c:
        row = c.execute("SELECT id FROM products WHERE url = ?", (url,)).fetchone()
        if row is None:
            cur = c.execute(
                "INSERT INTO products (url, created_at) VALUES (?, ?)", (url, now_iso())
            )
            pid = cur.lastrowid
        else:
            pid = row["id"]
        if fields:
            cols = ", ".join(f"{k} = ?" for k in fields)
            c.execute(f"UPDATE products SET {cols} WHERE id = ?", (*fields.values(), pid))
        return pid


def update_product(pid: int, **fields: Any) -> None:
    if not fields:
        return
    with tx() as c:
        cols = ", ".join(f"{k} = ?" for k in fields)
        c.execute(f"UPDATE products SET {cols} WHERE id = ?", (*fields.values(), pid))


def get_product(pid: int) -> Optional[Dict[str, Any]]:
    with tx() as c:
        return _row(c.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone())


def list_products() -> List[Dict[str, Any]]:
    with tx() as c:
        rows = c.execute(
            """
            SELECT p.*, s.score AS sentiment_score, s.label AS sentiment_label,
                   (SELECT COUNT(*) FROM reviews r WHERE r.product_id = p.id) AS stored_reviews,
                   (SELECT COUNT(*) FROM price_points pp WHERE pp.product_id = p.id) AS points,
                   (SELECT MIN(price) FROM price_points pp WHERE pp.product_id = p.id) AS min_price,
                   (SELECT price FROM price_points pp WHERE pp.product_id = p.id
                      AND pp.ts <= strftime('%Y-%m-%dT%H:%M:%S', 'now', '-7 days')
                    ORDER BY pp.ts DESC LIMIT 1) AS price_7d_ago
            FROM products p LEFT JOIN sentiment s ON s.product_id = p.id
            ORDER BY p.created_at DESC, p.id DESC
            """
        ).fetchall()
        out = [dict(r) for r in rows]
        spark: Dict[int, List[float]] = {}
        for r in c.execute(
            """SELECT product_id, price FROM (
                   SELECT product_id, price, ts,
                          ROW_NUMBER() OVER (PARTITION BY product_id ORDER BY ts DESC) AS rn
                   FROM price_points)
               WHERE rn <= 30 ORDER BY product_id, ts"""
        ):
            spark.setdefault(r["product_id"], []).append(r["price"])
        for p in out:
            p["spark"] = spark.get(p["id"], [])
        return out


def delete_product(pid: int) -> bool:
    with tx() as c:
        return c.execute("DELETE FROM products WHERE id = ?", (pid,)).rowcount > 0


# ------------------------------------------------------------ price points

def add_price_point(pid: int, price: float, ts: Optional[str] = None, synthetic: bool = False) -> None:
    with tx() as c:
        c.execute(
            "INSERT INTO price_points (product_id, price, ts, synthetic) VALUES (?, ?, ?, ?)",
            (pid, price, ts or now_iso(), int(synthetic)),
        )


def price_history(pid: int) -> List[Dict[str, Any]]:
    with tx() as c:
        rows = c.execute(
            "SELECT price, ts, synthetic FROM price_points WHERE product_id = ? ORDER BY ts",
            (pid,),
        ).fetchall()
        return [dict(r) for r in rows]


# ----------------------------------------------------------------- reviews

def add_reviews(pid: int, reviews: Iterable[Dict[str, Any]], source: str = "scraped") -> int:
    """Insert reviews, skipping duplicates. Returns number of new rows."""
    import hashlib

    added = 0
    with tx() as c:
        for rv in reviews:
            body = (rv.get("body") or "").strip()
            if not body:
                continue
            fp = hashlib.sha1(f"{rv.get('author')}|{body}".encode("utf-8")).hexdigest()
            cur = c.execute(
                """INSERT OR IGNORE INTO reviews
                   (product_id, fingerprint, author, rating, title, body, published, source)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (pid, fp, rv.get("author"), rv.get("rating"), rv.get("title"), body,
                 rv.get("published"), source),
            )
            added += cur.rowcount
    return added


def get_reviews(pid: int) -> List[Dict[str, Any]]:
    with tx() as c:
        rows = c.execute(
            "SELECT id, author, rating, title, body, published, source FROM reviews "
            "WHERE product_id = ? ORDER BY id",
            (pid,),
        ).fetchall()
        return [dict(r) for r in rows]


# --------------------------------------------------------------- sentiment

_JSON_COLS = ("pros", "cons", "aspects", "per_review")


def save_sentiment(pid: int, result: Dict[str, Any]) -> None:
    with tx() as c:
        c.execute(
            """INSERT OR REPLACE INTO sentiment
               (product_id, score, label, summary, pros, cons, aspects, per_review,
                engine, review_count, analyzed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                pid, result["score"], result["label"], result.get("summary"),
                *(json.dumps(result.get(k, [])) for k in _JSON_COLS),
                result.get("engine"), result.get("review_count"), now_iso(),
            ),
        )


def get_sentiment(pid: int) -> Optional[Dict[str, Any]]:
    with tx() as c:
        r = _row(c.execute("SELECT * FROM sentiment WHERE product_id = ?", (pid,)).fetchone())
    if r:
        for k in _JSON_COLS:
            r[k] = json.loads(r[k] or "[]")
        engine = r.get("engine") or ""
        if ":" in engine:
            # Older saved analyses used a different prefix for the same engine.
            r["engine"] = "llm:" + engine.split(":", 1)[1]
    return r
