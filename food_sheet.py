"""يسحب قوقل شيت المنشور (Publish to web) ويحوّله لملفات data/food/import/<ISO>.json

الرابط في data/food/sheet.txt (رابط pubhtml أو رابط CSV). يقبل كذلك ملف CSV محلي للتجربة.
كل صف = مطعم، والأعمدة حسب برومت Gemini. الصفوف بحالة «مرفوض» تنحذف.
"""
import csv
import io
import json
import pathlib
import re
import sys
import urllib.request

HERE = pathlib.Path(__file__).parent
OUT = HERE / "data" / "food" / "import"
URL_FILE = HERE / "data" / "food" / "sheet.txt"

HALAL = {"certified": "certified", "حلال بشهادة": "certified", "شهادة": "certified",
         "muslim_owned": "muslim_owned", "ملاك مسلمين": "muslim_owned",
         "halal_options": "halal_options", "needs_check": "needs_check", "يحتاج تحقق": "needs_check", "يحتاج للتحقق": "needs_check"}
MEALS = {"breakfast": "breakfast", "فطور": "breakfast", "lunch": "lunch", "غداء": "lunch", "dinner": "dinner", "عشاء": "dinner"}
VERIFY = {"مؤكد": "confirmed", "confirmed": "confirmed", "تم التواصل": "contacted", "contacted": "contacted"}
REJECT = {"مرفوض", "rejected"}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "rihla-food-sync"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8-sig")


def csv_urls(url):
    if "output=csv" in url:
        return [url]
    html = fetch(url)
    gids = list(dict.fromkeys(re.findall(r"sheet-button-(\d+)", html) + re.findall(r"[?&#]gid=(\d+)", html))) or ["0"]
    base = url.split("?")[0].replace("/pubhtml", "/pub")
    return [f"{base}?gid={g}&single=true&output=csv" for g in gids]


def num(value):
    try:
        text = re.sub(r"[^\d.\-]", "", str(value).translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")))
        return float(text) if text not in ("", ".", "-") else None
    except ValueError:
        return None


def rows_to_countries(rows):
    countries = {}
    for row in rows:
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        iso = row.get("country", "").upper()
        name = row.get("name")
        if not re.fullmatch(r"[A-Z]{2}", iso) or not name or row.get("verify_status") in REJECT:
            continue
        country = countries.setdefault(iso, {"country": iso, "name": row.get("country_ar") or None, "checked": None, "cities": {}})
        city_en = row.get("city_en") or row.get("city_ar")
        city = country["cities"].setdefault(city_en, {"en": city_en, "ar": row.get("city_ar") or city_en,
                                                      "why": row.get("city_why") or None, "days": num(row.get("city_days")), "places": []})
        if row.get("checked"):
            country["checked"] = max(country["checked"] or "", row["checked"][:10])
        cuisine = row.get("cuisine") or None
        country["cities"][city_en]["places"].append({
            "name": name, "cuisine": cuisine,
            "type": "cafe" if cuisine and re.search(r"caf|coffee|قهو|كافي|مقهى", cuisine, re.I) else "restaurant",
            "meal": MEALS.get(row.get("meal", "").lower()), "rating": num(row.get("rating")), "reviews": num(row.get("reviews")),
            "price_pp_local": num(row.get("price_pp_local")), "currency": row.get("currency") or None,
            "price_pp_sar": num(row.get("price_pp_sar")), "area": row.get("area") or None,
            "lat": num(row.get("lat")), "lng": num(row.get("lng")), "maps_url": row.get("maps_url") or None,
            "phone": row.get("phone") or None, "website": row.get("website") or None,
            "halal": HALAL.get(row.get("halal", "").lower(), HALAL.get(row.get("halal", ""), "needs_check")),
            "halal_note": row.get("halal_note") or None,
            "pros": [row[k] for k in ("pro1", "pro2", "pro3") if row.get(k)],
            "cons": [row[k] for k in ("con1", "con2", "con3") if row.get(k)],
            "must_try": row.get("must_try") or None, "verified": VERIFY.get(row.get("verify_status", "")),
        })
    return countries


def main():
    source = sys.argv[1] if len(sys.argv) > 1 else (URL_FILE.read_text().strip() if URL_FILE.exists() else "")
    if not source:
        print("ما فيه رابط شيت بعد (data/food/sheet.txt) — تخطيت")
        return
    texts = [pathlib.Path(source).read_text(encoding="utf-8-sig")] if pathlib.Path(source).exists() else [fetch(u) for u in csv_urls(source)]
    rows = [row for text in texts for row in csv.DictReader(io.StringIO(text))]
    countries = rows_to_countries(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    for iso, data in countries.items():
        data["cities"] = list(data["cities"].values())
        (OUT / f"{iso}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"صفوف: {len(rows)} · دول: {', '.join(countries) or '—'}")


if __name__ == "__main__":
    main()
