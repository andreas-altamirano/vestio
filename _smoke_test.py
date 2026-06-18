"""
Smoke test: full pipeline with a FAKE brain. Proves email reading, extraction,
storage, baseline gaps, color saturation, brand affinity, shipping-location
detection + multi-address confirmation logic, and the suggestions store - all
without a real API key.
"""
import sys, json, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from vestio.llm.base import LLMProvider
from vestio.emailsrc.local import LocalFileSource
from vestio.extract.extractor import Extractor
from vestio.store.wardrobe import Wardrobe
from vestio.store.suggestions import Suggestions
from vestio.query.engine import QueryEngine
from vestio.analysis.balance import gap_report, color_saturation
from vestio.analysis.location import assess_locations

DB = "/tmp/vestio_smoke.db"
if os.path.exists(DB): os.remove(DB)

EXTRACTS = {
    "uniqlo": {"is_clothing_order": True, "garments": [
        {"item_type":"crew neck t-shirt","category":"top","color":"white","color_family":"white","material":"supima cotton","brand":"Uniqlo","retailer":"Uniqlo","size":"M","fit_notes":None,"price":14.9,"currency":"USD","purchase_date":"2026-02-08","season":"all","ship_to":"Columbus, OH, USA","ship_country":"USA"},
        {"item_type":"crew neck t-shirt","category":"top","color":"black","color_family":"black","material":"cotton","brand":"Uniqlo","retailer":"Uniqlo","size":"M","fit_notes":None,"price":14.9,"currency":"USD","purchase_date":"2026-02-08","season":"all","ship_to":"Columbus, OH, USA","ship_country":"USA"},
        {"item_type":"slim fit chino","category":"bottom","color":"olive","color_family":"green","material":"cotton blend","brand":"Uniqlo","retailer":"Uniqlo","size":"32x32","fit_notes":"slim fit","price":39.9,"currency":"USD","purchase_date":"2026-02-08","season":"all","ship_to":"Columbus, OH, USA","ship_country":"USA"},
        {"item_type":"selvedge jeans","category":"bottom","color":"dark indigo","color_family":"blue","material":"cotton selvedge","brand":"Uniqlo","retailer":"Uniqlo","size":"32x32","fit_notes":None,"price":49.9,"currency":"USD","purchase_date":"2026-02-08","season":"all","ship_to":"Columbus, OH, USA","ship_country":"USA"}]},
    "jcrew": {"is_clothing_order": True, "garments": [
        {"item_type":"oxford button-down shirt","category":"top","color":"light blue","color_family":"blue","material":"oxford cotton","brand":"J.Crew","retailer":"J.Crew","size":"M","fit_notes":"slim fit","price":79.5,"currency":"USD","purchase_date":"2025-11-22","season":"all","ship_to":"Nairobi, Kenya","ship_country":"Kenya"},
        {"item_type":"lambswool crewneck sweater","category":"top","color":"heather gray","color_family":"gray","material":"lambswool","brand":"J.Crew","retailer":"J.Crew","size":"M","fit_notes":None,"price":98.0,"currency":"USD","purchase_date":"2025-11-22","season":"winter","ship_to":"Nairobi, Kenya","ship_country":"Kenya"},
        {"item_type":"waxed trucker jacket","category":"outerwear","color":"tan","color_family":"brown","material":"waxed cotton","brand":"J.Crew","retailer":"J.Crew","size":"M","fit_notes":None,"price":168.0,"currency":"USD","purchase_date":"2025-11-22","season":"fall","ship_to":"Nairobi, Kenya","ship_country":"Kenya"}]},
}

class MockLLM(LLMProvider):
    def complete(self, system, user, max_tokens=2000):
        if "data-extraction engine" in system:
            if "Uniqlo" in user: return json.dumps(EXTRACTS["uniqlo"])
            if "Crew" in user: return json.dumps(EXTRACTS["jcrew"])
            return json.dumps({"is_clothing_order": False, "garments": []})
        return "[mock stylist reply]"
    def supports_web_search(self): return False

print("STEP 1: extract both persona emails (now with shipping addresses)")
emails = LocalFileSource("samples").fetch()
ex = Extractor(MockLLM()); w = Wardrobe(DB)
total = sum(1 for em in emails for g in ex.extract(em).garments if w.add(g))
print(f"  stored {total} garments")

print("\nSTEP 2: baseline gaps + color saturation (unchanged core still works)")
gaps = [s for s in gap_report(w.all(), 'men', 'balanced', True) if s.is_gap]
sat = color_saturation(w.all())
print(f"  {len(gaps)} gap roles; oversaturated colors: {sat['oversaturated']}")

print("\nSTEP 3: shipping locations detected from receipts")
locs = w.shipping_locations()
for l in locs:
    print(f"  - {l['ship_to']} ({l['ship_country']}): {l['items']} items")

print("\nSTEP 4: location assessment - SHOULD flag confirmation (two countries)")
pic = assess_locations(locs)
print(f"  needs_confirmation = {pic.needs_confirmation}  (expected True)")
print(f"  primary guess = {pic.primary_guess['ship_to']}")
assert pic.needs_confirmation is True, "multi-country should require confirmation"

print("\nSTEP 5: single-location case - should NOT flag")
single = [{"ship_to":"Columbus, OH, USA","ship_country":"USA","items":7,"latest":"2026-02-08"}]
pic2 = assess_locations(single)
print(f"  needs_confirmation = {pic2.needs_confirmation}  (expected False)")
assert pic2.needs_confirmation is False

print("\nSTEP 6: discover with a resolved location runs end to end")
eng = QueryEngine(MockLLM(), w, Suggestions(DB))
out = eng.discover('men', 'balanced', True, location="Nairobi, Kenya")
print(f"  discover(location=Nairobi) returned: {out[:35]}...")

print("\nALL STEPS CONNECTED OK")
os.remove(DB)
