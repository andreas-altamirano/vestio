"""
The wardrobe store: where your closet lives between runs.

SQLite is perfect here: a single file, no server, built into Python. Your whole
wardrobe is one `wardrobe.db` file you can back up or delete. Nothing leaves
your machine.

This layer does three jobs:
  1. Save garments (with light dedupe so re-running ingest doesn't double-count).
  2. Hand back the full wardrobe for analysis.
  3. Answer simple structured lookups (by color family, by category) without
     needing the LLM - cheap and instant.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from ..extract.schema import Garment


class Wardrobe:
    def __init__(self, db_path: str = "wardrobe.db"):
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row  # so rows behave like dicts
        return conn

    def _init_db(self):
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS garments (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_type     TEXT NOT NULL,
                    category      TEXT NOT NULL,
                    color         TEXT,
                    color_family  TEXT,
                    material      TEXT,
                    brand         TEXT,
                    retailer      TEXT,
                    size          TEXT,
                    fit_notes     TEXT,
                    price         REAL,
                    currency      TEXT,
                    purchase_date TEXT,
                    season        TEXT,
                    ship_to       TEXT,
                    ship_country  TEXT,
                    source_email_id TEXT,
                    -- dedupe key: same item from same email shouldn't be stored twice
                    dedupe_key    TEXT UNIQUE
                )
                """
            )

    @staticmethod
    def _dedupe_key(g: Garment) -> str:
        """A rough fingerprint so re-ingesting the same email is idempotent."""
        return "|".join(
            str(x) for x in
            [g.source_email_id, g.item_type, g.color, g.brand, g.size]
        )

    def add(self, g: Garment) -> bool:
        """Insert a garment. Returns True if newly added, False if duplicate."""
        with self._connect() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO garments (
                        item_type, category, color, color_family, material,
                        brand, retailer, size, fit_notes, price, currency,
                        purchase_date, season, ship_to, ship_country,
                        source_email_id, dedupe_key
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        g.item_type, g.category.value, g.color,
                        g.color_family.value, g.material, g.brand, g.retailer,
                        g.size, g.fit_notes, g.price, g.currency,
                        g.purchase_date.isoformat() if g.purchase_date else None,
                        g.season, g.ship_to, g.ship_country,
                        g.source_email_id, self._dedupe_key(g),
                    ),
                )
                return True
            except sqlite3.IntegrityError:
                return False  # dedupe_key collision = already have it

    def all(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM garments ORDER BY category, color_family").fetchall()
            return [dict(r) for r in rows]

    def by_color_family(self, family: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM garments WHERE color_family = ?", (family,)
            ).fetchall()
            return [dict(r) for r in rows]

    def by_category(self, category: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM garments WHERE category = ?", (category,)
            ).fetchall()
            return [dict(r) for r in rows]

    def brand_affinity(self) -> list[dict]:
        """
        Brands you've bought, with how many items and total spend - a proxy for
        how much you like each brand. Powers the `discover` query (lean toward
        brands you actually buy). Ignores rows with no brand.
        """
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT brand, COUNT(*) AS items, COALESCE(SUM(price), 0) AS spend
                FROM garments
                WHERE brand IS NOT NULL AND brand != ''
                GROUP BY brand
                ORDER BY items DESC, spend DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def shipping_locations(self) -> list[dict]:
        """
        Distinct delivery destinations seen across orders, with how many items
        went to each and the most recent date. Used to figure out where the
        person actually is - and to flag when there are several (which needs
        confirming, since multiple addresses are ambiguous: a move? gifts? work?).
        """
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT ship_to, ship_country,
                       COUNT(*) AS items,
                       MAX(purchase_date) AS latest
                FROM garments
                WHERE ship_to IS NOT NULL AND ship_to != ''
                GROUP BY ship_to, ship_country
                ORDER BY items DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def summary(self) -> dict:
        """Counts by category and color family - the raw material for gap analysis."""
        with self._connect() as conn:
            by_cat = {
                r["category"]: r["n"]
                for r in conn.execute(
                    "SELECT category, COUNT(*) n FROM garments GROUP BY category"
                ).fetchall()
            }
            by_color = {
                r["color_family"]: r["n"]
                for r in conn.execute(
                    "SELECT color_family, COUNT(*) n FROM garments GROUP BY color_family"
                ).fetchall()
            }
            total = conn.execute("SELECT COUNT(*) n FROM garments").fetchone()["n"]
        return {"total": total, "by_category": by_cat, "by_color_family": by_color}
