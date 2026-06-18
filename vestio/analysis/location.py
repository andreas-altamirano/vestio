"""
Location reasoning from delivery addresses.

The receipts already say where things were shipped. That's a strong signal for
where the person actually is - which matters because suggesting a store that
won't ship to them is useless. But multiple addresses are genuinely ambiguous
(a move? gifts sent elsewhere? a work address?), so when we see more than one we
DON'T guess - we hand the caller a flag to confirm with the user.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LocationPicture:
    locations: list[dict]      # [{ship_to, ship_country, items, latest}, ...]
    needs_confirmation: bool   # True when there's real ambiguity to resolve
    primary_guess: dict | None # most-shipped-to location, as a starting guess

    def summary_line(self) -> str:
        if not self.locations:
            return "No delivery addresses found in your receipts."
        bits = [f"{l['ship_to']} ({l['items']} items)" for l in self.locations]
        return "Deliveries seen to: " + "; ".join(bits)


def assess_locations(shipping_locations: list[dict]) -> LocationPicture:
    """
    Turn the raw distinct-destination list from the store into a decision:
    do we know where they are, or do we need to ask?
    """
    if not shipping_locations:
        return LocationPicture(locations=[], needs_confirmation=False, primary_guess=None)

    primary = shipping_locations[0]  # store returns them ordered by item count

    # One destination -> confident. Multiple distinct countries, OR multiple
    # cities with no single clear majority -> ambiguous, ask.
    countries = {l.get("ship_country") for l in shipping_locations if l.get("ship_country")}
    multiple_places = len(shipping_locations) > 1

    needs_confirmation = False
    if multiple_places:
        if len(countries) > 1:
            needs_confirmation = True  # different countries is always worth confirming
        else:
            # same country, multiple cities: confirm unless the top one clearly
            # dominates (>=70% of items).
            total = sum(l["items"] for l in shipping_locations)
            if primary["items"] / total < 0.7:
                needs_confirmation = True

    return LocationPicture(
        locations=shipping_locations,
        needs_confirmation=needs_confirmation,
        primary_guess=primary,
    )
