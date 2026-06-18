"""
The wardrobe baseline: the domain knowledge the agent reasons completeness against.

This is what turns "you own 2 tops" into "you have no mid-weight layer for
shoulder season." It encodes the research consensus on what a functional
wardrobe contains, as a SLOT MODEL rather than a fixed shopping list.

Why a slot model and not a flat list of items:
- Real guidance is a range per role ("4-6 neutral tees"), not one number.
- The right counts flex by lifestyle (a lawyer needs more dress shirts than a
  remote developer) and by climate (heavy coats only matter where it's cold).
So each slot carries target ranges plus weights that the analysis layer tunes
at runtime from the user's supplied context. Nothing here hardcodes a person.

Sources for the consensus encoded below: capsule-wardrobe guidance converges on
~25-50 total pieces with ~30-37 as the practical core, built from neutral bases,
each piece wearable multiple ways, covering tops / bottoms / layers / outerwear
/ footwear / accessories, plus one smart-casual upgrade (a blazer), weighted by
how formal the person's week actually is.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..extract.schema import Category, ColorFamily


@dataclass
class Slot:
    """One role in a wardrobe (e.g. 'neutral tee', 'dress shirt')."""
    key: str
    label: str
    category: Category
    target_min: int
    target_max: int
    # The neutral colors that most naturally fill this slot. Used to suggest a
    # color when the slot is empty, biased toward what mixes easily.
    default_colors: list[ColorFamily]
    # "casual" | "smart_casual" | "formal" — lets the analysis up- or
    # down-weight a slot based on the user's formality mix.
    formality: str
    # If True, the target scales with climate (e.g. coats matter in cold places,
    # not in tropical ones).
    climate_sensitive: bool = False
    # item_type keywords that count an owned garment toward this slot.
    matchers: list[str] = field(default_factory=list)


# --- Men's baseline (core ~30, expands/contracts by lifestyle + climate) ---
MEN_BASELINE: list[Slot] = [
    Slot("m_tee", "Neutral t-shirts", Category.TOP, 4, 6,
         [ColorFamily.WHITE, ColorFamily.BLACK, ColorFamily.GRAY, ColorFamily.BLUE],
         "casual", matchers=["t-shirt", "tee", "crew neck tee"]),
    Slot("m_polo", "Polo shirts", Category.TOP, 1, 2,
         [ColorFamily.BLUE, ColorFamily.WHITE, ColorFamily.GREEN],
         "smart_casual", matchers=["polo"]),
    Slot("m_casual_shirt", "Casual button-downs (oxford/chambray)", Category.TOP, 2, 3,
         [ColorFamily.BLUE, ColorFamily.WHITE],
         "smart_casual", matchers=["oxford", "chambray", "button-down", "flannel", "casual shirt"]),
    Slot("m_dress_shirt", "Dress shirts", Category.TOP, 2, 3,
         [ColorFamily.WHITE, ColorFamily.BLUE],
         "formal", matchers=["dress shirt", "poplin", "formal shirt"]),
    Slot("m_knit", "Knitwear (sweaters/cardigans)", Category.TOP, 2, 3,
         [ColorFamily.GRAY, ColorFamily.BLUE, ColorFamily.BROWN],
         "smart_casual", climate_sensitive=True,
         matchers=["sweater", "cardigan", "knit", "pullover", "jumper", "merino"]),
    Slot("m_jeans", "Jeans", Category.BOTTOM, 2, 3,
         [ColorFamily.BLUE, ColorFamily.BLACK],
         "casual", matchers=["jean", "denim"]),
    Slot("m_chino", "Chinos", Category.BOTTOM, 2, 2,
         [ColorFamily.BROWN, ColorFamily.BLUE, ColorFamily.GREEN],
         "smart_casual", matchers=["chino"]),
    Slot("m_trouser", "Dress trousers", Category.BOTTOM, 1, 2,
         [ColorFamily.GRAY, ColorFamily.BLUE, ColorFamily.BLACK],
         "formal", matchers=["trouser", "dress pant", "slacks"]),
    Slot("m_shorts", "Shorts", Category.BOTTOM, 1, 2,
         [ColorFamily.BROWN, ColorFamily.BLUE],
         "casual", climate_sensitive=True, matchers=["short"]),
    Slot("m_casual_jacket", "Casual jacket", Category.OUTERWEAR, 1, 1,
         [ColorFamily.BLUE, ColorFamily.GREEN, ColorFamily.BROWN],
         "casual", matchers=["jacket", "bomber", "denim jacket", "trucker", "field jacket"]),
    Slot("m_blazer", "Blazer / sportcoat (the smart-casual upgrade)", Category.OUTERWEAR, 1, 1,
         [ColorFamily.BLUE, ColorFamily.GRAY],
         "smart_casual", matchers=["blazer", "sportcoat", "sport coat", "suit jacket"]),
    Slot("m_coat", "Coat (overcoat/peacoat)", Category.OUTERWEAR, 0, 2,
         [ColorFamily.GRAY, ColorFamily.BLACK, ColorFamily.BROWN],
         "smart_casual", climate_sensitive=True,
         matchers=["coat", "overcoat", "peacoat", "parka", "topcoat"]),
    Slot("m_sneaker", "Casual sneakers", Category.FOOTWEAR, 1, 2,
         [ColorFamily.WHITE, ColorFamily.BLACK],
         "casual", matchers=["sneaker", "trainer"]),
    Slot("m_dress_shoe", "Dress shoes", Category.FOOTWEAR, 1, 1,
         [ColorFamily.BROWN, ColorFamily.BLACK],
         "formal", matchers=["dress shoe", "oxford shoe", "derby", "loafer", "brogue"]),
    Slot("m_boot", "Boots", Category.FOOTWEAR, 1, 1,
         [ColorFamily.BROWN, ColorFamily.BLACK],
         "smart_casual", climate_sensitive=True, matchers=["boot", "chelsea"]),
    Slot("m_belt", "Belts", Category.ACCESSORY, 1, 2,
         [ColorFamily.BROWN, ColorFamily.BLACK],
         "smart_casual", matchers=["belt"]),
]

# --- Women's baseline (core ~37, the long-standing benchmark) ---
WOMEN_BASELINE: list[Slot] = [
    Slot("w_tee", "Tees / tanks", Category.TOP, 4, 6,
         [ColorFamily.WHITE, ColorFamily.BLACK, ColorFamily.GRAY],
         "casual", matchers=["t-shirt", "tee", "tank", "camisole"]),
    Slot("w_blouse", "Blouses / shirts", Category.TOP, 3, 4,
         [ColorFamily.WHITE, ColorFamily.BLUE],
         "smart_casual", matchers=["blouse", "shirt", "button-down", "poplin"]),
    Slot("w_knit", "Knitwear", Category.TOP, 2, 3,
         [ColorFamily.GRAY, ColorFamily.BROWN, ColorFamily.BLACK],
         "smart_casual", climate_sensitive=True,
         matchers=["sweater", "cardigan", "knit", "pullover", "turtleneck"]),
    Slot("w_stripe", "Striped top (versatile layering base)", Category.TOP, 1, 1,
         [ColorFamily.MULTI, ColorFamily.WHITE],
         "casual", matchers=["stripe", "breton"]),
    Slot("w_jeans", "Jeans", Category.BOTTOM, 2, 3,
         [ColorFamily.BLUE, ColorFamily.BLACK, ColorFamily.WHITE],
         "casual", matchers=["jean", "denim"]),
    Slot("w_trouser", "Trousers / wide-leg", Category.BOTTOM, 1, 2,
         [ColorFamily.BLACK, ColorFamily.GRAY, ColorFamily.BROWN],
         "smart_casual", matchers=["trouser", "wide-leg", "dress pant", "slacks"]),
    Slot("w_skirt", "Skirts", Category.BOTTOM, 1, 2,
         [ColorFamily.BLACK, ColorFamily.BROWN],
         "smart_casual", matchers=["skirt"]),
    Slot("w_shorts", "Shorts", Category.BOTTOM, 0, 1,
         [ColorFamily.BROWN, ColorFamily.BLUE],
         "casual", climate_sensitive=True, matchers=["short"]),
    Slot("w_day_dress", "Day dresses", Category.OTHER, 1, 2,
         [ColorFamily.BLACK, ColorFamily.BLUE, ColorFamily.MULTI],
         "smart_casual", matchers=["dress", "sundress", "shirtdress"]),
    Slot("w_occasion_dress", "Occasion dress", Category.OTHER, 1, 1,
         [ColorFamily.BLACK],
         "formal", matchers=["cocktail", "maxi dress", "evening", "occasion dress"]),
    Slot("w_blazer", "Blazer (the smart-casual upgrade)", Category.OUTERWEAR, 1, 1,
         [ColorFamily.BLACK, ColorFamily.BLUE, ColorFamily.BROWN],
         "smart_casual", matchers=["blazer", "sportcoat"]),
    Slot("w_casual_jacket", "Leather / casual jacket", Category.OUTERWEAR, 1, 1,
         [ColorFamily.BLACK, ColorFamily.BROWN],
         "casual", matchers=["leather jacket", "denim jacket", "jacket", "bomber"]),
    Slot("w_coat", "Coat", Category.OUTERWEAR, 0, 2,
         [ColorFamily.BROWN, ColorFamily.BLACK, ColorFamily.GRAY],
         "smart_casual", climate_sensitive=True,
         matchers=["coat", "overcoat", "trench", "parka", "wool coat"]),
    Slot("w_sneaker", "White sneakers", Category.FOOTWEAR, 1, 1,
         [ColorFamily.WHITE],
         "casual", matchers=["sneaker", "trainer"]),
    Slot("w_flat", "Flats / loafers", Category.FOOTWEAR, 1, 2,
         [ColorFamily.BLACK, ColorFamily.BROWN],
         "smart_casual", matchers=["flat", "loafer", "ballet", "mule"]),
    Slot("w_boot", "Boots", Category.FOOTWEAR, 1, 1,
         [ColorFamily.BROWN, ColorFamily.BLACK],
         "smart_casual", climate_sensitive=True, matchers=["boot", "bootie"]),
    Slot("w_heel", "Heels / dressy shoe", Category.FOOTWEAR, 1, 1,
         [ColorFamily.BLACK, ColorFamily.BROWN],
         "formal", matchers=["heel", "pump", "dressy"]),
    Slot("w_bag", "Everyday bag", Category.ACCESSORY, 1, 2,
         [ColorFamily.BROWN, ColorFamily.BLACK],
         "smart_casual", matchers=["bag", "tote", "purse", "shoulder bag"]),
]


def get_baseline(profile_gender: str) -> list[Slot]:
    """Return the slot model for a profile. 'men'/'male' vs 'women'/'female'."""
    g = (profile_gender or "").strip().lower()
    if g in {"women", "woman", "female", "f", "w"}:
        return WOMEN_BASELINE
    return MEN_BASELINE  # default


# Formality weighting: how much to scale a slot's target up or down given the
# user's lifestyle mix. The analysis layer reads this. Values are multipliers.
FORMALITY_WEIGHTS = {
    # lifestyle_mix label -> {formality bucket -> multiplier}
    "mostly_casual":  {"casual": 1.15, "smart_casual": 1.0, "formal": 0.4},
    "balanced":       {"casual": 1.0, "smart_casual": 1.0, "formal": 1.0},
    "mostly_formal":  {"casual": 0.7, "smart_casual": 1.0, "formal": 1.3},
}
