"""
The query engine: the programmable, agentic layer.

This is what makes Vestio more than a closet spreadsheet. The pattern, used by
every query here: do the structural counting deterministically (in the analysis
layer - cheap, exact, no API cost), then hand the structured result to the LLM
only for the nuanced "what should I buy and why" judgment. Grounded reasoning,
minimal token spend.

Four built-in queries:
  1. gaps()        -> what's missing vs the research baseline, tuned to your
                      climate + lifestyle, with color-balance awareness.
  2. color_line()  -> coverage and gaps within one color family.
  3. discover()    -> NEW. New pieces from brands you like, deliberately NOT
                      similar to what you already own, avoiding oversaturated colors.
  4. find_similar()-> find a piece you like elsewhere, ideally cheaper (web).
"""

from __future__ import annotations

import json

from ..llm.base import LLMProvider
from ..store.wardrobe import Wardrobe
from ..store.suggestions import Suggestions
from ..analysis.balance import gap_report, color_saturation


class QueryEngine:
    def __init__(self, llm: LLMProvider, wardrobe: Wardrobe,
                 suggestions: Suggestions | None = None):
        self.llm = llm
        self.wardrobe = wardrobe
        self.suggestions = suggestions

    def _taste_hint(self) -> str:
        return self.suggestions.taste_hint() if self.suggestions else ""

    # ---------- Query 1: wardrobe gap analysis ----------
    def gaps(self, gender: str, lifestyle_mix: str = "balanced",
             cold_climate: bool = True, lifestyle_notes: str = "") -> str:
        """
        What's missing, measured against the research baseline and tuned by
        climate + formality. The deterministic gap_report does the counting;
        the LLM turns under-filled slots into concrete, prioritized advice that
        also respects color balance.
        """
        owned = self.wardrobe.all()
        statuses = gap_report(owned, gender, lifestyle_mix, cold_climate)
        gaps = [s for s in statuses if s.is_gap]
        saturation = color_saturation(owned)

        gap_data = [
            {
                "role": s.slot.label,
                "you_own": s.owned,
                "target": f"{s.effective_target_min}-{s.effective_target_max}",
                "shortfall": s.shortfall,
                "suggested_colors": [c.value for c in s.slot.default_colors],
            }
            for s in gaps
        ]

        system = (
            "You are a practical stylist turning a wardrobe gap analysis into "
            "advice. The structural gaps are already computed for you. Your job: "
            "prioritize them, explain why each matters for this person's climate "
            "and lifestyle, and pick a fill color that respects their existing "
            "color balance. Be specific and honest. Don't pad. Don't restate "
            "every gap mechanically - lead with what matters most."
        )
        user = (
            f"Lifestyle notes: {lifestyle_notes or 'not specified'}\n"
            f"Cold climate: {cold_climate}\n\n"
            f"Computed gaps (roles below target):\n{json.dumps(gap_data, indent=2)}\n\n"
            f"Color balance - they already lean heavily on: "
            f"{saturation['oversaturated'] or 'nothing in particular'}; "
            f"thin on: {saturation['underrepresented'] or 'nothing in particular'}.\n\n"
            f"{self._taste_hint()}\n\n"
            "Give a prioritized fill plan: the few most important pieces to add, "
            "each with why and a recommended color that avoids over-saturating "
            "what they already own a lot of."
        )
        return self.llm.complete(system, user, max_tokens=1500)

    # ---------- Query 2: color-line analysis ----------
    def color_line(self, family: str) -> str:
        """Coverage and gaps within one color family (e.g. 'white')."""
        owned = self.wardrobe.by_color_family(family)
        owned_brief = [
            {k: row[k] for k in ("item_type", "color", "category", "brand")}
            for row in owned
        ]
        system = (
            "You are a stylist helping build out one color line. Be concrete "
            "about current coverage and what specific pieces (item type + shade) "
            "would round it out. Don't pad."
        )
        user = (
            f"Color family: {family}\n\n"
            f"Owned in this family:\n{json.dumps(owned_brief, indent=2)}\n\n"
            f"{self._taste_hint()}\n\n"
            "Summarize their coverage in this line and name the specific pieces "
            "that would complete it."
        )
        return self.llm.complete(system, user, max_tokens=1200)

    # ---------- Query 3: discover (brand affinity + anti-redundancy) ----------
    def discover(self, gender: str, lifestyle_mix: str = "balanced",
                 cold_climate: bool = True, location: str | None = None) -> str:
        """
        Suggest NEW pieces from brands the user already buys, deliberately
        avoiding things too similar to what they own, and avoiding colors they're
        already oversaturated in. The inverse of find_similar: maximize useful
        novelty within proven brand affinity.
        """
        owned = self.wardrobe.all()
        affinity = self.wardrobe.brand_affinity()
        saturation = color_saturation(owned)
        # Where are they already well-covered vs short? Reuse the gap report so
        # discovery points at genuinely useful additions, not random novelty.
        statuses = gap_report(owned, gender, lifestyle_mix, cold_climate)
        open_roles = [s.slot.label for s in statuses if s.is_gap]
        full_roles = [s.slot.label for s in statuses if not s.is_gap]

        owned_brief = [
            {k: g.get(k) for k in ("item_type", "color_family", "brand", "category")}
            for g in owned
        ]

        system = (
            "You are a shopping scout. Recommend NEW clothing the person would "
            "likely buy, from brands they already favor, that ADD variety rather "
            "than duplicate what they own. Rules: prefer their high-affinity "
            "brands; do NOT suggest near-duplicates of items they already have; "
            "avoid colors they're already oversaturated in; prioritize roles "
            "where their wardrobe is thin; and only suggest retailers that "
            "actually ship to the user's location. Be specific (brand + item + "
            "color) and honest about why each pick adds something."
        )
        loc_line = (f"User location (only suggest stores that ship here): {location}.\n"
                    if location else "")
        user = (
            f"{loc_line}"
            f"Brands they buy (by affinity):\n{json.dumps(affinity, indent=2)}\n\n"
            f"What they already own:\n{json.dumps(owned_brief, indent=2)}\n\n"
            f"Oversaturated colors to avoid piling onto: "
            f"{saturation['oversaturated'] or 'none'}.\n"
            f"Wardrobe roles still thin (good targets): {open_roles or 'none'}.\n"
            f"Roles already well-covered (avoid adding more here): {full_roles}.\n\n"
            f"{self._taste_hint()}\n\n"
            "Suggest a handful of specific new pieces that fit their taste, fill "
            "real gaps, and don't repeat what they have."
        )
        return self.llm.complete(system, user, max_tokens=1500)

    # ---------- Query 4: find similar, cheaper, elsewhere ----------
    def find_similar(self, description: str, max_price: float | None = None,
                     reference_size: str | None = None,
                     location: str | None = None) -> str:
        """
        Find comparable items at other retailers, ideally cheaper. Needs a
        provider with web search for live listings (staged - see README roadmap).
        """
        if not self.llm.supports_web_search():
            return (
                "This query needs a provider with web search to pull live "
                "listings and prices. The current provider reports none, so "
                "results would be from model memory only. Wire web_search into "
                "the provider (README roadmap) to enable live find-similar."
            )
        budget = f" Keep it under {max_price:.0f}." if max_price else ""
        size_note = (f" The user typically wears size {reference_size}; flag if a "
                     f"brand's sizing is known to run notably small or large."
                     if reference_size else "")
        loc_note = (f" Only suggest retailers that ship to {location}."
                    if location else "")
        system = (
            "You are a savvy shopping assistant. Find genuinely similar items at "
            "OTHER retailers, prioritizing lower price for comparable quality. "
            "Be honest about tradeoffs (cheaper but thinner fabric, etc.). Only "
            "suggest items you can actually find; never invent listings."
        )
        user = (f"Item I like: {description}.{budget}{size_note}{loc_note} "
                "Find similar options elsewhere.")
        return self.llm.complete(system, user, max_tokens=1500)
