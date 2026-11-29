"""يجمع بيانات المدن والأكل في ملف واحد للموقع: site/lib/food.json

المصادر:
- data/food/cities.json و data/food/<ISO>.json  (من food.py عبر Gemini API)
- data/food/import/<ISO>.json                    (من برومت Gemini اللي يلصقه يوسف)
ملفات import لها الأولوية لأنها أحدث وأكمل.
"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).parent
SRC = HERE / "data" / "food"
OUT = HERE / "site" / "lib" / "food.json"
LEVELS = {"certified", "muslim_owned", "halal_options", "needs_check", "unverified"}
MEALS = {"breakfast", "lunch", "dinner"}


def clean_place(p):
    if not isinstance(p, dict) or not p.get("name"):
        return None
    halal = p.get("halal") if p.get("halal") in LEVELS else "unverified"
    num = lambda v: v if isinstance(v, (int, float)) else None
    lst = lambda v: [str(x)[:160] for x in v][:3] if isinstance(v, list) else []
    url = p.get("maps_url") if isinstance(p.get("maps_url"), str) and p["maps_url"].startswith("http") else None
    site = p.get("website") if isinstance(p.get("website"), str) and p["website"].startswith("http") else None
    return {"name": str(p["name"])[:120], "type": "cafe" if p.get("type") == "cafe" else "restaurant",
            "cuisine": p.get("cuisine"), "rating": num(p.get("rating")), "reviews": num(p.get("reviews")),
            "price": num(p.get("price")), "area": p.get("area"), "lat": num(p.get("lat")), "lng": num(p.get("lng")),
            "maps_url": url, "halal": halal, "halal_note": p.get("halal_note"),
            "pros": lst(p.get("pros")), "cons": lst(p.get("cons")), "must_try": p.get("must_try"),
            "meal": p.get("meal") if p.get("meal") in MEALS else None, "price_pp_sar": num(p.get("price_pp_sar")),
            "price_pp_local": num(p.get("price_pp_local")), "currency": p.get("currency"),
            "phone": str(p["phone"])[:40] if p.get("phone") else None, "website": site,
            "verified": p.get("verified") if p.get("verified") in ("confirmed", "contacted") else None}


def clean_city(c, places, checked, source):
    return {"ar": c.get("ar") or c.get("en"), "en": c.get("en") or c.get("ar"), "lat": c.get("lat"), "lng": c.get("lng"),
            "why": c.get("why"), "days": c.get("days"), "checked": checked, "source": source,
            "places": [x for x in (clean_place(p) for p in places or []) if x]}


def main():
    out = {}
    cities_file = SRC / "cities.json"
    if cities_file.exists():
        for iso, entry in json.loads(cities_file.read_text(encoding="utf-8")).items():
            food_file = SRC / f"{iso}.json"
            food = json.loads(food_file.read_text(encoding="utf-8")) if food_file.exists() else {}
            out[iso] = {"name": entry.get("name"), "checked": entry.get("checked"),
                        "cities": [clean_city(c, (food.get(c.get("en")) or {}).get("places"),
                                              (food.get(c.get("en")) or {}).get("checked"), "gemini-api")
                                   for c in entry.get("cities", [])]}
    for f in sorted((SRC / "import").glob("*.json")) if (SRC / "import").exists() else []:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            print("ملف غير صالح:", f.name, e, file=sys.stderr)
            continue
        iso = (data.get("country") or f.stem).upper()
        checked = data.get("checked")
        cities = [clean_city(c, c.get("places"), checked, "gemini-app") for c in data.get("cities", []) if isinstance(c, dict)]
        old = {c["en"]: c for c in out.get(iso, {}).get("cities", [])}
        for c in cities:
            old[c["en"]] = c
        out[iso] = {"name": data.get("name") or out.get(iso, {}).get("name"), "checked": checked, "cities": list(old.values())}
    OUT.write_text(json.dumps({"updated": None, "countries": out}, ensure_ascii=False), encoding="utf-8")
    print(f"دول: {len(out)} · مدن: {sum(len(v['cities']) for v in out.values())} · أماكن: "
          f"{sum(len(c['places']) for v in out.values() for c in v['cities'])}")


if __name__ == "__main__":
    main()
