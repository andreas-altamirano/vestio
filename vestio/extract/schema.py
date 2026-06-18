"""
The data shape every clothing purchase gets turned into.

This is the heart of the whole system. An email receipt is messy, unstructured
text. The extractor's job is to read it and produce one or more `Garment`
objects that match this schema. Everything downstream (storage, gap analysis,
"find me whites" queries) relies on these fields being consistent.

We use Pydantic so the data is validated automatically. If the LLM returns
something that doesn't fit (e.g. a price as "twenty dollars" instead of a
number), Pydantic raises an error instead of silently storing garbage.
"""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Category(str, Enum):
    """High-level bucket. Used for wardrobe gap analysis."""
    TOP = "top"
    BOTTOM = "bottom"
    OUTERWEAR = "outerwear"
    FOOTWEAR = "footwear"
    ACCESSORY = "accessory"
    UNDERWEAR = "underwear"
    OTHER = "other"


class ColorFamily(str, Enum):
    """
    Coarse color grouping. This is what powers queries like
    "find me whites and off-whites I'm missing." The exact shade lives in
    `color`; this field lets us group across shades.
    """
    WHITE = "white"        # includes off-white, cream, ivory
    BLACK = "black"
    GRAY = "gray"
    BLUE = "blue"
    GREEN = "green"
    RED = "red"
    PINK = "pink"
    PURPLE = "purple"
    YELLOW = "yellow"
    ORANGE = "orange"
    BROWN = "brown"        # includes tan, beige, khaki
    MULTI = "multi"
    UNKNOWN = "unknown"


class Garment(BaseModel):
    """One clothing item. The atomic unit of a wardrobe."""

    # --- What it is ---
    item_type: str = Field(description="Specific item, e.g. 'oxford shirt', 'chino', 'sneaker'")
    category: Category = Field(description="High-level bucket for gap analysis")

    # --- How it looks ---
    color: str = Field(description="Human color name as written, e.g. 'off-white', 'navy'")
    color_family: ColorFamily = Field(description="Coarse group for color-line queries")
    material: Optional[str] = Field(default=None, description="e.g. 'cotton', 'merino wool', 'leather'")

    # --- Who made it / where it came from ---
    brand: Optional[str] = Field(default=None, description="Brand name if identifiable")
    retailer: Optional[str] = Field(default=None, description="Store it was bought from")

    # --- Fit ---
    size: Optional[str] = Field(default=None, description="As written, e.g. 'M', '32x32', 'US 10'")
    fit_notes: Optional[str] = Field(
        default=None,
        description="Anything about fit, e.g. 'runs small', 'slim fit'. Often empty.",
    )

    # --- Money & time ---
    price: Optional[float] = Field(default=None, description="Numeric price paid")
    currency: Optional[str] = Field(default=None, description="ISO code if known, e.g. 'USD'")
    purchase_date: Optional[date] = Field(default=None, description="Date of the order")

    # --- Context (helps recommendations) ---
    season: Optional[str] = Field(
        default=None,
        description="Inferred season suitability: 'spring', 'summer', 'fall', 'winter', or 'all'",
    )

    # --- Who it's for (so a shared inbox doesn't mix wardrobes) ---
    target_gender: Optional[str] = Field(
        default="unisex",
        description="Who the garment is made for: 'men', 'women', or 'unisex'",
    )

    # --- Where it shipped (signals where the user actually is) ---
    ship_to: Optional[str] = Field(
        default=None,
        description="Delivery location as city + region/country, e.g. 'Nairobi, Kenya'",
    )
    ship_country: Optional[str] = Field(
        default=None, description="Destination country name, e.g. 'Kenya', 'USA'"
    )

    # --- Provenance (so we can trace back / dedupe) ---
    source_email_id: Optional[str] = Field(
        default=None, description="ID of the email this was extracted from"
    )

    def short(self) -> str:
        """One-line human summary, handy for printing."""
        bits = [self.color, self.brand or "", self.item_type]
        return " ".join(b for b in bits if b).strip()


class ExtractionResult(BaseModel):
    """
    What the extractor returns for a single email. An order confirmation can
    contain several garments, so it's a list. `is_clothing_order` lets the
    extractor cheaply say "this email isn't a clothing receipt at all" so we
    can skip it.
    """
    is_clothing_order: bool
    garments: list[Garment] = Field(default_factory=list)


def _norm_gender(g: str | None) -> str:
    g = (g or "").strip().lower()
    if g in {"women", "woman", "female", "f", "w"}:
        return "women"
    return "men"


def keep_for_gender(target_gender: str | None, user_gender: str) -> bool:
    """
    True if a garment belongs in the user's wardrobe: it's for their gender, or
    it's unisex/unknown. False only when it's clearly the OTHER gender (so a
    bra never lands in a man's wardrobe from a shared inbox).
    """
    tg = (target_gender or "unisex").strip().lower()
    if tg in {"men", "women"}:
        return tg == _norm_gender(user_gender)
    return True  # unisex or unknown -> keep
