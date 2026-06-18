"""
Sizing intelligence: order the right size, and catch when a brand re-grades.

Two things, per the design:

  1. default_size(): when you're buying a known item type, default to the size
     you already own of that type — preferably from the same brand, since fit
     is brand-specific.

  2. check_drift(): the smart part. Brands DO re-grade their size charts over
     time (a "medium" creeping toward what used to be a "small"). Before
     trusting your usual size on a new purchase, compare the brand's CURRENT
     published measurements against what you actually own. If they've drifted,
     flag it instead of ordering blind.

Honest scope note: pulling a brand's *live* size chart needs web access. The
comparison LOGIC lives here and is real; the live fetch is provided through the
SizeChartSource interface, which has a documented stub. Wiring a real fetch
(via the LLM's web search or a scraper) is a roadmap item, mirroring how
find_similar's live search is staged.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class SizeDriftFinding:
    item_type: str
    brand: str
    your_size: str
    note: str
    drift_detected: bool


def default_size(owned: list[dict], item_type: str, brand: str | None = None) -> str | None:
    """
    Best guess at what size to order for `item_type`. Prefers a match on the
    same brand (fit is brand-specific); falls back to the same item type from
    any brand; returns None if we've never bought anything comparable.
    """
    it = item_type.lower()

    def comparable(g: dict) -> bool:
        return it in (g.get("item_type", "") or "").lower()

    # 1. same brand + comparable type
    if brand:
        for g in owned:
            if comparable(g) and (g.get("brand", "") or "").lower() == brand.lower() and g.get("size"):
                return g["size"]
    # 2. any brand, comparable type (most recent-ish: just take first hit)
    for g in owned:
        if comparable(g) and g.get("size"):
            return g["size"]
    return None


# --- Live size-chart access (interface + stub) ---

class SizeChartSource(ABC):
    @abstractmethod
    def get_chart(self, brand: str, item_type: str) -> dict | None:
        """
        Return the brand's current size chart as {size_label: measurements},
        e.g. {"M": {"chest_in": 40, "length_in": 28}}. None if unavailable.
        """
        raise NotImplementedError


class StubSizeChartSource(SizeChartSource):
    """Placeholder. Always returns None. Replace with a real fetch later."""
    def get_chart(self, brand: str, item_type: str) -> dict | None:
        return None


def check_drift(
    brand: str,
    item_type: str,
    your_size: str,
    your_measurements: dict | None,
    chart_source: SizeChartSource,
) -> SizeDriftFinding:
    """
    Compare what you own against the brand's current chart for your size.

    your_measurements: the measurements of the garment you actually own, if you
    have them (e.g. {"chest_in": 40}). Without them we can't detect drift and
    say so honestly rather than guessing.
    """
    chart = chart_source.get_chart(brand, item_type)

    if chart is None:
        return SizeDriftFinding(
            item_type, brand, your_size,
            note=("Could not retrieve the brand's current size chart, so size "
                  "drift can't be verified. Defaulting to your usual size; "
                  "double-check measurements before ordering."),
            drift_detected=False,
        )

    current = chart.get(your_size)
    if not current or not your_measurements:
        return SizeDriftFinding(
            item_type, brand, your_size,
            note=("Have the current chart but not enough of your own "
                  "measurements to compare. Defaulting to your usual size."),
            drift_detected=False,
        )

    # Compare overlapping measurement keys; flag if any differ beyond a small
    # tolerance (half an inch).
    drifted_keys = []
    for key, mine in your_measurements.items():
        theirs = current.get(key)
        if theirs is not None and abs(float(theirs) - float(mine)) > 0.5:
            drifted_keys.append(f"{key}: yours {mine} vs current {theirs}")

    if drifted_keys:
        return SizeDriftFinding(
            item_type, brand, your_size,
            note=("Size chart appears to have changed for your usual size "
                  f"({your_size}): " + "; ".join(drifted_keys) +
                  ". Consider sizing up/down or checking the new chart."),
            drift_detected=True,
        )

    return SizeDriftFinding(
        item_type, brand, your_size,
        note=f"Current {your_size} matches what you own. Safe to reorder your usual size.",
        drift_detected=False,
    )
