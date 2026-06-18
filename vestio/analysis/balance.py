"""
The analysis layer: cheap, exact, deterministic reasoning over your wardrobe.

Two jobs, both done in plain Python (no LLM, no cost, instant):

  1. gap_report(): map what you own onto the baseline slot model and report
     which roles are under-filled, scaled by your lifestyle and climate.
  2. color_saturation(): measure how your colors are distributed, so the
     suggestion layer can DOWN-WEIGHT colors you already own a lot of. (Six
     red tops means red is the last thing to suggest.)

The pattern across Vestio: do the structural counting here, deterministically,
then hand the structured result to the LLM only for the nuanced "what should I
buy and why" judgment. That keeps cost down and reasoning grounded.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..knowledge.baseline import FORMALITY_WEIGHTS, Slot, get_baseline


@dataclass
class SlotStatus:
    slot: Slot
    owned: int
    effective_target_min: int
    effective_target_max: int

    @property
    def is_gap(self) -> bool:
        return self.owned < self.effective_target_min

    @property
    def shortfall(self) -> int:
        return max(0, self.effective_target_min - self.owned)


def _matches_slot(item_type: str, category: str, slot: Slot) -> bool:
    """Does an owned garment count toward this slot?"""
    if slot.category.value != category:
        return False
    it = (item_type or "").lower()
    return any(m in it for m in slot.matchers)


def _scale(target: int, slot: Slot, lifestyle_mix: str, cold_climate: bool) -> int:
    """Adjust a slot's target for the user's formality mix and climate."""
    weights = FORMALITY_WEIGHTS.get(lifestyle_mix, FORMALITY_WEIGHTS["balanced"])
    scaled = target * weights.get(slot.formality, 1.0)
    # Climate-sensitive slots shrink in warm climates.
    if slot.climate_sensitive and not cold_climate:
        scaled *= 0.5
    return max(0, round(scaled))


def gap_report(
    owned: list[dict],
    profile_gender: str,
    lifestyle_mix: str = "balanced",
    cold_climate: bool = True,
) -> list[SlotStatus]:
    """
    Compare the owned wardrobe against the baseline.

    Args:
        owned: list of garment rows (dicts) from the wardrobe store.
        profile_gender: picks which baseline to use.
        lifestyle_mix: 'mostly_casual' | 'balanced' | 'mostly_formal'.
        cold_climate: whether the user's location has real cold seasons.

    Returns one SlotStatus per slot, so callers can show full coverage or
    filter to just the gaps.
    """
    baseline = get_baseline(profile_gender)
    statuses: list[SlotStatus] = []

    for slot in baseline:
        count = sum(
            1 for g in owned
            if _matches_slot(g.get("item_type", ""), g.get("category", ""), slot)
        )
        statuses.append(
            SlotStatus(
                slot=slot,
                owned=count,
                effective_target_min=_scale(slot.target_min, slot, lifestyle_mix, cold_climate),
                effective_target_max=_scale(slot.target_max, slot, lifestyle_mix, cold_climate),
            )
        )
    return statuses


def color_saturation(owned: list[dict]) -> dict:
    """
    How concentrated is the wardrobe by color family?

    Returns a dict with each color family's share (0-1) and a list of
    'oversaturated' families (well above an even spread), which the suggestion
    layer uses to avoid piling on a color you already lean on heavily.
    """
    if not owned:
        return {"shares": {}, "oversaturated": [], "underrepresented": []}

    counts: dict[str, int] = {}
    for g in owned:
        fam = g.get("color_family", "unknown")
        counts[fam] = counts.get(fam, 0) + 1

    total = sum(counts.values())
    shares = {fam: round(n / total, 3) for fam, n in counts.items()}

    # "Even" would be 1/number-of-families. Flag anything notably above that.
    n_families = max(1, len(counts))
    even = 1 / n_families
    oversaturated = sorted(
        [fam for fam, s in shares.items() if s > even * 1.6 and fam != "unknown"],
        key=lambda f: shares[f], reverse=True,
    )
    underrepresented = sorted(
        [fam for fam, s in shares.items() if s < even * 0.5 and fam != "unknown"],
        key=lambda f: shares[f],
    )
    return {
        "shares": shares,
        "oversaturated": oversaturated,
        "underrepresented": underrepresented,
    }
