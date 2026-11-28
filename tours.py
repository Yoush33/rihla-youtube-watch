"""يسحب أفضل الرحلات والنشاطات لكل مدينة في خطط رحلة من Viator Partner API (Affiliate - Basic).

يكتب site/lib/tours.json اللي يقرأه الموقع. يحتاج VIATOR_API_KEY.
المدن تنطابق مع وجهات Viator بالإحداثيات (موقع الفندق في الخطة) ثم بالاسم الإنجليزي.
"""
import datetime
import json
import math
import os
import pathlib
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).parent
PLANS = HERE / "site" / "lib" / "plans.json"
NAMES = HERE / "site" / "lib" / "city-names-en.json"
OUT = HERE / "site" / "lib" / "tours.json"
BASE = os.environ.get("VIATOR_BASE", "https://api.viator.com/partner")
KEY = os.environ.get("VIATOR_API_KEY", "")
PER_CITY = 8
USD_TO_SAR = 3.75  # الريال مربوط بالدولار


def call(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"exp-api-key": KEY, "Accept": "application/json;version=2.0",
                                          "Accept-Language": "en-US", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def plan_cities():
    data = json.loads(PLANS.read_text(encoding="utf-8"))
    plans = data["list"] if isinstance(data, dict) and "list" in data else data
    names = json.loads(NAMES.read_text(encoding="utf-8"))
    seen = {}
    for plan in plans:
        for stop in plan["stops"]:
            country = (stop.get("country") or plan["country"]).upper()
            key = f"{country}:{stop['city']}"
            hotel = stop.get("hotel") or {}
            if key not in seen:
                seen[key] = {"city": stop["city"], "en": names.get(stop["city"], stop["city"]),
                             "lat": hotel.get("latitude"), "lng": hotel.get("longitude")}
    return seen


def pick_destination(city, destinations):
    by_name = [d for d in destinations if d.get("name", "").lower() == city["en"].lower()]
    if city["lat"] is not None:
        # اسم مطابق قريب (لين 150 كم) أولى من وجهة ثانية أقرب، مثل غوا
        close_named = [(km((city["lat"], city["lng"]), (d["center"]["latitude"], d["center"]["longitude"])), d)
                       for d in by_name if (d.get("center") or {}).get("latitude") is not None]
        close_named = [n for n in close_named if n[0] <= 150]
        if close_named:
            return sorted(close_named, key=lambda n: n[0])[0][1]
        near = []
        for d in destinations:
            c = d.get("center") or {}
            if c.get("latitude") is None or d.get("type") not in ("CITY", "TOWN", "VILLAGE", "REGION", "AREA"):
                continue
            dist = km((city["lat"], city["lng"]), (c["latitude"], c["longitude"]))
            if dist <= 60:
                rank = {"CITY": 0, "TOWN": 1, "VILLAGE": 2, "AREA": 3, "REGION": 4}[d["type"]]
                near.append((rank, dist, d))
        named = [n for n in near if n[2] in by_name]
        if named:
            return named[0][2]
        if near:
            return sorted(near, key=lambda n: (n[0], n[1]))[0][2]
    return by_name[0] if by_name else None


def belongs(product, dest_id, parents):
    """الرحلة لازم تكون في الوجهة نفسها أو وحدة تحتها، مو مدينة بعيدة في نفس الدولة."""
    for ref in product.get("destinations") or []:
        raw = str(ref.get("ref", "")).lstrip("d")
        if not raw.isdigit():
            continue
        node, hops = int(raw), 0
        while node and hops < 8:
            if node == int(dest_id):
                return True
            node, hops = parents.get(node), hops + 1
    return False


def minutes(duration):
    if not duration:
        return None
    for k in ("fixedDurationInMinutes", "variableDurationFromMinutes", "unstructuredDurationInMinutes"):
        if duration.get(k):
            return int(duration[k])
    return None


def image(images):
    for img in images or []:
        variants = sorted(img.get("variants") or [], key=lambda v: abs((v.get("width") or 0) - 480))
        if variants and variants[0].get("url"):
            return variants[0]["url"]
    return None


def to_tour(p):
    price = (p.get("pricing") or {}).get("summary", {}).get("fromPrice")
    cur = (p.get("pricing") or {}).get("currency", "USD")
    sar = round(price * USD_TO_SAR) if price is not None and cur == "USD" else (round(price) if price is not None and cur == "SAR" else None)
    rev = p.get("reviews") or {}
    return {"code": p.get("productCode"), "title": p.get("title", "")[:300], "url": p.get("productUrl"),
            "image": image(p.get("images")), "price_sar": sar, "minutes": minutes(p.get("duration")),
            "rating": round(rev["combinedAverageRating"], 1) if rev.get("combinedAverageRating") else None,
            "reviews": int(rev.get("totalReviews") or 0),
            "free_cancel": "FREE_CANCELLATION" in (p.get("flags") or [])}


def main():
    if not KEY:
        print("ما فيه VIATOR_API_KEY، تخطيت")
        return False
    dest = call("GET", "/destinations")
    destinations = dest.get("destinations", dest if isinstance(dest, list) else [])
    print("وجهات Viator:", len(destinations))
    parents = {int(d["destinationId"]): d.get("parentDestinationId") for d in destinations if d.get("destinationId")}
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"cities": {}}
    out = {"updated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "source": "Viator Partner API", "cities": {}}
    found = missing = 0
    for key, city in plan_cities().items():
        d = pick_destination(city, destinations)
        if not d:
            print("ما لقيت وجهة:", key, city["en"])
            missing += 1
            continue
        try:
            res = call("POST", "/products/search", {
                "filtering": {"destination": str(d["destinationId"])},
                "sorting": {"sort": "TRAVELER_RATING", "order": "DESCENDING"},
                "pagination": {"start": 1, "count": 20},
                "currency": "USD"})
        except urllib.error.HTTPError as e:
            print(key, e.code, e.read().decode(errors="ignore")[:200])
            if key in old.get("cities", {}):
                out["cities"][key] = old["cities"][key]
            continue
        products = res.get("products", [])
        local = [p for p in products if belongs(p, d["destinationId"], parents)]
        print(f"{key}: {d.get('name')} ({d.get('type')} #{d['destinationId']}) · نتائج {len(products)} · داخل الوجهة {len(local)}")
        tours = [to_tour(p) for p in local if p.get("productUrl")]
        # الأعلى تقييمًا مع عدد مراجعات معقول
        tours = sorted([t for t in tours if t["reviews"] >= 20] or tours, key=lambda t: (-(t["rating"] or 0), -t["reviews"]))[:PER_CITY]
        out["cities"][key] = {"destination": d.get("name"), "tours": tours}
        found += 1
        time.sleep(1)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"مدن فيها رحلات: {found} · بدون وجهة: {missing}")
    return True


if __name__ == "__main__":
    main()
