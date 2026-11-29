"""مدن كل دولة + مطاعم ومقاهي حلال بتقييماتها وأهم الآراء، عبر Gemini API.

المرحلة 1 (مدن): لكل دولة في countries/list.json، أهم المدن السياحية للمسافر السعودي.
المرحلة 2 (أكل): لكل مدينة، مطاعم ومقاهي حلال مع: التقييم وعدد المراجعات وفئة السعر
وحالة الحلال (بدليلها) و3 آراء إيجابية و3 سلبية ملخّصة من المراجعات.

يستخدم أداة Google Maps في Gemini إذا متاحة لمفتاحك، وإلا بحث Google.
النتائج في data/food/cities.json و data/food/<ISO>.json. يكمل من وين وقف كل تشغيل.
"""
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).parent
COUNTRIES = HERE / "countries" / "list.json"
OUT = HERE / "data" / "food"
BASE = "https://generativelanguage.googleapis.com/v1beta/"
KEY = os.environ.get("GEMINI_API_KEY", "")
CALLS_PER_RUN = int(os.environ.get("FOOD_CALLS", "60"))
CITIES_PER_COUNTRY = 6

CITY_PROMPT = """أنت باحث سفر. أعطني أهم {n} مدن أو جزر سياحية في {country} للمسافر السعودي من الرياض (استجمام، طبيعة، مدن).
لكل مدينة: الاسم بالعربي، والاسم بالإنجليزي كما يكتب في Google Maps، والإحداثيات، وسطر بالعربي ليش يزورها، والمدة المقترحة بالأيام.
رجّع JSON فقط داخل ```json:
{{"cities":[{{"ar":"","en":"","lat":0,"lng":0,"why":"","days":0}}]}}"""

FOOD_PROMPT = """أنت تساعد مسافر سعودي مسلم يبحث عن أكل حلال في {city_en} ({country}).
استخدم بيانات Google Maps ومراجعاتها. أعطني 8 مطاعم و5 مقاهي أو محلات حلا.

الأولوية للأماكن اللي حلالها مؤكد. لكل مكان حدد halal واحد من:
- "certified": عنده شهادة حلال من جهة معروفة أو مذكورة بوضوح.
- "muslim_owned": مطعم يملكه مسلمين ويقدم حلال فقط، بدون كحول ولا خنزير.
- "halal_options": يقدم لحوم حلال بس المطبخ مشترك أو فيه كحول.
- "unverified": ما فيه دليل واضح.
لا تكتب certified إلا إذا فيه دليل، واكتب الدليل في halal_note.
المقاهي غالبًا ما تحتاج شهادة، بس اذكر إذا فيها كحول أو أكل فيه خنزير.

لكل مكان:
- name (كما في Google Maps)، type ("restaurant" أو "cafe")، cuisine بالعربي
- rating (من 5)، reviews (عدد المراجعات)، price (1 إلى 4)
- area (الحي)، lat، lng، maps_url
- halal، halal_note بالعربي
- pros: أهم 3 أشياء إيجابية يكررها الناس في المراجعات (بالعربي، جملة قصيرة لكل وحدة)
- cons: أهم 3 أشياء سلبية يكررها الناس (بالعربي، جملة قصيرة لكل وحدة)
- must_try: طبق أو مشروب ينصحون فيه
لا تخترع شي. إذا ما تعرف قيمة، خلها null.
رجّع JSON فقط داخل ```json:
{{"places":[{{"name":"","type":"","cuisine":"","rating":0,"reviews":0,"price":0,"area":"","lat":0,"lng":0,"maps_url":"","halal":"","halal_note":"","pros":[],"cons":[],"must_try":""}}]}}"""


def post(model, prompt, tool, lat=None, lng=None):
    body = {"contents": [{"parts": [{"text": prompt}]}], "tools": [tool],
            "generationConfig": {"temperature": 0.2}}
    if lat is not None and "googleMaps" in tool:
        body["toolConfig"] = {"retrievalConfig": {"latLng": {"latitude": lat, "longitude": lng}}}
    req = urllib.request.Request(f"{BASE}models/{model}:generateContent?key={KEY}", method="POST",
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=240) as r:
        out = json.load(r)
    cand = out["candidates"][0]
    text = "".join(p.get("text", "") for p in cand["content"]["parts"])
    chunks = (cand.get("groundingMetadata") or {}).get("groundingChunks") or []
    sources = []
    for c in chunks:
        for kind in ("maps", "web"):
            if kind in c and c[kind].get("uri"):
                sources.append({"kind": kind, "title": c[kind].get("title"), "uri": c[kind]["uri"],
                                "placeId": c[kind].get("placeId")})
    return text, sources


def parse_json(text):
    m = re.search(r"```json\s*(\{.*?\})\s*```", text, re.S) or re.search(r"(\{.*\})", text, re.S)
    if not m:
        raise ValueError("ما فيه JSON في الرد")
    return json.loads(m.group(1))


def pick_model():
    want = os.environ.get("GEMINI_MODEL")
    if want:
        return want
    with urllib.request.urlopen(BASE + "models?pageSize=200&key=" + KEY, timeout=30) as r:
        names = [m["name"].split("/")[-1] for m in json.load(r).get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])]
    bad = ("image", "live", "tts", "audio", "omni", "embedding", "lite", "preview", "exp", "robotics", "computer")
    flash = sorted([n for n in names if n.startswith("gemini-") and "flash" in n and not any(b in n for b in bad)], reverse=True)
    return flash[0]


class Budget(Exception):
    pass


def ask(model, prompt, tools, lat=None, lng=None):
    """يجرب أداة الخرائط أول، ولو ما تنفع للمفتاح يرجع لبحث Google."""
    last = None
    for tool in list(tools):
        try:
            text, sources = post(model, prompt, tool, lat, lng)
            return parse_json(text), sources, next(iter(tool))
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="ignore")[:300]
            last = f"{e.code} {msg}"
            if e.code == 429:
                raise Budget(last)
            if e.code in (400, 403) and "googleMaps" in tool:
                print("أداة الخرائط ما تنفع لهالمفتاح، أرجع لبحث Google:", msg[:160])
                tools.remove(tool)
                continue
            raise
    raise RuntimeError(last or "فشل")


def main():
    if not KEY:
        print("ما فيه GEMINI_API_KEY، تخطيت")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    cities_file = OUT / "cities.json"
    cities = json.loads(cities_file.read_text(encoding="utf-8")) if cities_file.exists() else {}
    countries = json.loads(COUNTRIES.read_text(encoding="utf-8"))
    countries = countries if isinstance(countries, list) else countries.get("countries", [])
    model = pick_model()
    tools = [{"googleMaps": {}}, {"googleSearch": {}}]
    print("الموديل:", model)
    calls = 0
    try:
        # المرحلة 1: المدن
        for c in countries:
            iso = c["iso"]
            if iso in cities or calls >= CALLS_PER_RUN:
                continue
            info = HERE / "countries" / "data" / f"{iso}.json"
            name = json.loads(info.read_text(encoding="utf-8")).get("name_ar") if info.exists() else None
            data, sources, used = ask(model, CITY_PROMPT.format(n=CITIES_PER_COUNTRY, country=name or iso), [{"googleSearch": {}}])
            calls += 1
            cities[iso] = {"name": name or iso, "cities": data.get("cities", [])[:CITIES_PER_COUNTRY], "sources": sources[:8],
                           "checked": time.strftime("%Y-%m-%d")}
            cities_file.write_text(json.dumps(cities, ensure_ascii=False, indent=1), encoding="utf-8")
            print("مدن", iso, len(cities[iso]["cities"]))
            time.sleep(5)
        # المرحلة 2: الأكل
        for iso, entry in cities.items():
            path = OUT / f"{iso}.json"
            food = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            for city in entry["cities"]:
                if calls >= CALLS_PER_RUN:
                    raise Budget("خلص حد هالتشغيل")
                if city["en"] in food:
                    continue
                data, sources, used = ask(model, FOOD_PROMPT.format(city_en=city["en"], country=entry.get("name") or iso), tools,
                                          city.get("lat"), city.get("lng"))
                calls += 1
                places = [p for p in data.get("places", []) if p.get("name")]
                for p in places:  # الأولوية للمصدر الحقيقي: رابط الخرائط من نتائج الأداة إذا تطابق الاسم
                    src = next((s for s in sources if s["kind"] == "maps" and s.get("title") and
                                s["title"].strip().lower() == p["name"].strip().lower()), None)
                    if src:
                        p["maps_url"], p["place_id"] = src["uri"], src.get("placeId")
                food[city["en"]] = {"city_ar": city["ar"], "places": places, "tool": used,
                                    "sources": sources[:20], "checked": time.strftime("%Y-%m-%d")}
                path.write_text(json.dumps(food, ensure_ascii=False, indent=1), encoding="utf-8")
                print("أكل", iso, city["en"], len(places), used)
                time.sleep(6)
    except Budget as e:
        print("وقفت:", e)
    left = sum(len(e["cities"]) for e in cities.values()) - sum(
        len(json.loads((OUT / f"{i}.json").read_text(encoding="utf-8"))) for i in cities if (OUT / f"{i}.json").exists())
    print(f"طلبات: {calls} · دول فيها مدن: {len(cities)} من {len(countries)} · مدن باقي أكلها: {left}")


if __name__ == "__main__":
    sys.exit(main())
