# -*- coding: utf-8 -*-
"""Static release gate for the customer-facing FotoMag mug catalog."""
import json, re, subprocess
from pathlib import Path
R=Path(__file__).resolve().parents[1]
d=json.loads((R/"assets/mug-catalog.json").read_text(encoding="utf-8"))
items=d["items"]; problems=[]
if len(items)!=139:problems.append(f"139 catalogue entries required, got {len(items)}")
skus=[x["sku"] for x in items if x["sku"]]
if len(skus)!=138 or len(set(skus))!=138:problems.append("Supplier SKU count or uniqueness incorrect")
if len({x["series"] for x in items})!=31:problems.append("31 supplier/shop series expected")
# SKU list from the approved FotoMag retail price sheet of 17 November 2026.
# Its 97 standard-price entries match the store's 20 November SKU reconciliation.
standard_skus=set("""
1996 2245 2253 2254 2255 2256 2257 2258 2438 2439 2461 2561 2569 2570
2571 2949 2952 3052 3249 3991 4184 4185 4873 5945 6598 9029 9031 9032
9033 9038 9039 9043 9044 9046 9087 9895 9896 9897 10334 10336 10337 10338
10371 10373 10379 10731 10744 10745 10746 11035 11040 11061 11068 11069 11070 11071
11156 11749 11755 11758 13275 14000 14001 14178 14179 15029 15030 15031 15032 15033
15370 16598 16599 16601 16602 16603 16604 16605 16606 18656 18658 18660 19108 21370
21371 21374 21376 22115 22116 22117 22118 22119 22120 22121 22122 22309 22310
""".split())
if not standard_skus <= set(skus):problems.append("Approved retail SKU missing from catalog")
for x in items:
 if not x.get("name") or not x.get("series"):problems.append(f"Incomplete title for {x.get('sku')}")
 if x["sku"]:
  p=R/x["image"] if x.get("image") else None
  if not p or not p.is_file():problems.append(f"Missing source photo for {x['sku']}")
  approved_price = 850 if x["sku"] in standard_skus else (1250 if x["sku"]=="10335" else None)
  if x["price"] != approved_price:problems.append(f"Unverified retail price {x['sku']}")
  if x["sku"] in standard_skus and (x.get("price_as_of")!="2026-11-17" or not x.get("price_source")):
   problems.append(f"Missing retail price provenance {x['sku']}")
 else:
  if x["price"]!=650:problems.append("White classic FotoMag price must be 650")
html=(R/"mugs.html").read_text(encoding="utf-8")
js=(R/"assets/mugs.js").read_text(encoding="utf-8")
css=(R/"assets/mugs.css").read_text(encoding="utf-8")
souvenirs=(R/"souvenirs.html").read_text(encoding="utf-8")
if "content-security-policy" not in html.lower():problems.append("Missing content security policy")
for s in ("id=\"photoDialog\"","id=\"forwardBtn\"","id=\"backBtn\"","assets/mugs.js","assets/mug-catalog.json"):
 if s not in html+js:problems.append(f"Missing stage: {s}")
if "object-fit:contain" not in css:problems.append("Mug images may be stretched")
if "mailto:kodakprint@yandex.ru" not in js:problems.append("Missing personal mail destination")
if "mugs.html" not in souvenirs:problems.append("Catalogue not linked from souvenirs")
if souvenirs.count('name="gift"')!=28:problems.append("Approved souvenir list changed")
if any(f'id="gift-group-{i}" open' in souvenirs for i in range(1,5)):problems.append("Souvenir groups should start collapsed")
if "закупочная" in html.lower() or "price_from_supplier" in js:problems.append("Wholesale pricing exposed")
if problems:raise SystemExit("FAIL FotoMag mugs:\n - "+"\n - ".join(problems))
subprocess.run(["node", str(R/"scripts/test_mug_order.cjs")], check=True)
print("PASS 139 mugs, 31 original series, 138 local supplier photos, no wholesale prices, mug ordering links")
