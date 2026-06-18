"""
The extractor: messy email in, structured Garment objects out.

This is where the LLM earns its keep. We hand it the raw email text and a
strict instruction to return JSON matching our schema. We then parse that JSON
through Pydantic, which validates it and throws if the model returned junk.

Key technique: we tell the model to return ONLY JSON, no prose, no markdown
fences. Then we defensively strip any fences it adds anyway before parsing.
"""

from __future__ import annotations

import json

from ..llm.base import LLMProvider
from ..emailsrc.base import RawEmail
from .schema import ExtractionResult

SYSTEM_PROMPT = """You are a precise data-extraction engine for a wardrobe app.
You read a single email and decide whether it is a clothing/apparel purchase
(order confirmation, receipt, shipping notice for clothes, shoes, or
accessories). If it is, you extract every distinct garment as a structured
record.

Rules:
- Return ONLY a JSON object. No prose, no explanation, no markdown code fences.
- If the email is NOT a clothing purchase, return: {"is_clothing_order": false, "garments": []}
- color_family must be one of: white, black, gray, blue, green, red, pink,
  purple, yellow, orange, brown, multi, unknown.
  (Treat cream/ivory/off-white as "white"; tan/beige/khaki as "brown".)
- category must be one of: top, bottom, outerwear, footwear, accessory,
  underwear, other.
- season must be one of: spring, summer, fall, winter, all (your best guess
  from the item type and material, e.g. wool coat -> winter, linen shirt -> summer).
- purchase_date format: YYYY-MM-DD. Infer from the email date if not stated
  in the body. If you truly cannot tell, use null.
- ship_to: the delivery destination as "City, Region/Country" if the email
  shows a shipping address (e.g. "Nairobi, Kenya"). null if not shown.
- ship_country: the destination country name only (e.g. "Kenya", "USA"). The
  SAME ship_to and ship_country apply to every garment in one order.
- target_gender: who the garment is made for - "men", "women", or "unisex".
  Use "women" for clearly women's items (bras, lingerie, women's dresses,
  women's-cut tops/pants, items described with women's sizing like a women's
  bootcut). Use "men" for clearly men's items. Use "unisex" ONLY when it's
  genuinely ambiguous (a plain tee, basic joggers, sneakers with no gendered
  cut). Do not guess "unisex" to avoid deciding - if it reads as women's or
  men's, say so.
- Use null for any field you cannot determine. Never invent brands or prices.
- price must be a number (no currency symbol). currency as ISO code if shown.

The JSON object shape:
{
  "is_clothing_order": boolean,
  "garments": [
    {
      "item_type": string,
      "category": string,
      "color": string,
      "color_family": string,
      "material": string|null,
      "brand": string|null,
      "retailer": string|null,
      "size": string|null,
      "fit_notes": string|null,
      "price": number|null,
      "currency": string|null,
      "purchase_date": "YYYY-MM-DD"|null,
      "season": string|null,
      "target_gender": "men"|"women"|"unisex",
      "ship_to": string|null,
      "ship_country": string|null
    }
  ]
}
"""


def _strip_fences(text: str) -> str:
    """Remove ```json ... ``` fences if the model added them despite instructions."""
    t = text.strip()
    if t.startswith("```"):
        # Drop the first line (``` or ```json) and any trailing fence.
        t = t.split("\n", 1)[1] if "\n" in t else t
        if t.rstrip().endswith("```"):
            t = t.rstrip()[:-3]
    return t.strip()


class Extractor:
    def __init__(self, llm: LLMProvider):
        self.llm = llm

    def extract(self, email: RawEmail) -> ExtractionResult:
        user_msg = (
            f"From: {email.sender}\n"
            f"Date: {email.date}\n"
            f"Subject: {email.subject}\n\n"
            f"--- EMAIL BODY ---\n{email.body[:12000]}"  # cap to control token cost
        )

        raw = self.llm.complete(SYSTEM_PROMPT, user_msg, max_tokens=2000)
        cleaned = _strip_fences(raw)

        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError:
            # Model didn't return valid JSON. Treat as "not a clothing order"
            # rather than crashing the whole run on one bad email.
            return ExtractionResult(is_clothing_order=False, garments=[])

        # Stamp each garment with where it came from, for dedupe/traceability.
        for g in data.get("garments", []):
            g["source_email_id"] = email.id

        try:
            return ExtractionResult.model_validate(data)
        except Exception:
            # Schema mismatch (e.g. an invalid enum value). Skip gracefully.
            return ExtractionResult(is_clothing_order=False, garments=[])
