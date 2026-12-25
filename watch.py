"""يقرأ RSS قنوات يوتيوب المختارة ويحفظ الفيديوهات اللي تذكر وجهات «رِحلة».

التشغيل: python watch.py
المدخلات: channels.json و destinations.json
المخرجات: data/youtube-candidates.json (ما يكرر فيديو، ويحافظ على تقييمك status)
"""
import json, os, re, sys, urllib.error, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from datetime import timedelta
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "data" / "youtube-candidates.json"
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "media": "http://search.yahoo.com/mrss/"}
FEED = "https://www.youtube.com/feeds/videos.xml?channel_id={}"


def load(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def parse_feed(xml_text, channel_name):
    root = ET.fromstring(xml_text)
    for e in root.findall("a:entry", NS):
        vid = e.findtext("yt:videoId", default="", namespaces=NS)
        desc = e.find("media:group/media:description", NS)
        yield {
            "video_id": vid,
            "url": f"https://www.youtube.com/watch?v={vid}",
            "title": e.findtext("a:title", default="", namespaces=NS),
            "description": (desc.text or "") if desc is not None else "",
            "published": e.findtext("a:published", default="", namespaces=NS)[:10],
            "channel": channel_name,
        }


L = r"\w\u0600-\u06FF"  # حروف لاتينية وعربية
PREFIX = r"(?:[وبلفك]|ال|وال|بال|لل)?"  # وأنطاليا، بماليزيا، لتايلند


def word_re(w):
    return re.compile(rf"(?<![{L}]){PREFIX}{re.escape(w.lower())}(?![{L}])")


def match(video, dests):
    """يطابق الكلمة كاملة، عشان «غوا» ما تمسك «غواتيمالا»."""
    text = (video["title"] + " " + video["description"]).lower()
    return [k for k, d in dests.items() if any(word_re(w).search(text) for w in d["keywords"])]


# ── بحث يوتيوب (يحتاج YOUTUBE_API_KEY في أسرار GitHub) ──
API = "https://www.googleapis.com/youtube/v3/"
PER_DEST = 5          # أفضل كم مقطع لكل وجهة
MIN_MINUTES = 5       # يستبعد الشورتس
MIN_VIEWS = 5000
YEARS_BACK = 2


def api(path, **params):
    params["key"] = os.environ["YOUTUBE_API_KEY"]
    url = API + path + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)


def minutes(iso):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    h, mi, se = (int(x or 0) for x in m.groups()) if m else (0, 0, 0)
    return h * 60 + mi + se / 60


def fill_durations(store):
    """يكمّل مدة المقاطع (بالدقائق) والمشاهدات للي ناقصها، 50 مقطع في كل طلب."""
    ids = [k for k, v in store["videos"].items() if "minutes" not in v]
    done = 0
    for i in range(0, len(ids), 50):
        info = api("videos", part="contentDetails,statistics", id=",".join(ids[i:i + 50]))
        for v in info.get("items", []):
            rec = store["videos"][v["id"]]
            rec["minutes"] = round(minutes(v["contentDetails"].get("duration")), 1)
            rec.setdefault("views", int(v.get("statistics", {}).get("viewCount", 0)))
            done += 1
    return done


def search_destinations(dests, store):
    after = (datetime.now(timezone.utc) - timedelta(days=365 * YEARS_BACK)).strftime("%Y-%m-%dT%H:%M:%SZ")
    added = 0
    for key, d in dests.items():
        q = d["keywords"][0] + " سفر"
        res = api("search", part="id", q=q, type="video", maxResults=25, relevanceLanguage="ar",
                  publishedAfter=after, order="relevance")
        ids = [i["id"]["videoId"] for i in res.get("items", [])]
        if not ids:
            continue
        info = api("videos", part="snippet,contentDetails,statistics", id=",".join(ids))
        good = []
        for v in info.get("items", []):
            sn, st = v["snippet"], v.get("statistics", {})
            views = int(st.get("viewCount", 0))
            if minutes(v["contentDetails"].get("duration")) < MIN_MINUTES or views < MIN_VIEWS:
                continue
            rec = {"video_id": v["id"], "url": f"https://www.youtube.com/watch?v={v['id']}",
                   "title": sn["title"], "description": sn.get("description", "")[:1500],
                   "published": sn["publishedAt"][:10], "channel": sn["channelTitle"], "views": views,
                   "minutes": round(minutes(v["contentDetails"].get("duration")), 1)}
            if key not in match(rec, dests):  # لازم الوجهة تنذكر فعلًا
                continue
            good.append(rec)
        for rec in sorted(good, key=lambda r: -r["views"])[:PER_DEST]:
            if rec["video_id"] in store["videos"]:
                continue
            rec.update(destinations=match(rec, dests), status="مرشح للمراجعة", source="بحث",
                       found=datetime.now(timezone.utc).strftime("%Y-%m-%d"))
            store["videos"][rec["video_id"]] = rec
            added += 1
    return added


# ── ترجمة وتلخيص عربي عبر GitHub Models (مجاني بحدود يومية، يستخدم GITHUB_TOKEN) ──
ENDPOINTS = [("https://models.github.ai/inference/chat/completions", "openai/gpt-4o-mini"),
             ("https://models.inference.ai.azure.com/chat/completions", "gpt-4o-mini")]
MAX_PER_RUN = 40
PROMPT = ("أنت تساعد مسافر سعودي. من عنوان مقطع يوتيوب ووصفه، أرجع JSON فقط بالمفاتيح: "
          "title_ar (العنوان بالعربي، وإذا هو عربي انسخه)، "
          "summary_ar (سطرين بالعربي: وش المقطع وهل هو تجربة سفر فعلية)، "
          "places (قائمة أسماء أماكن أو فنادق أو مطاعم مذكورة، بالعربي، أو قائمة فاضية)، "
          "is_trip (true إذا المقطع تجربة سفر أو دليل سياحي، false إذا مقلب أو قيادة أو موضوع ثاني). "
          "لا تخترع شي مو موجود في النص.")


def summarize(video):
    errors = []
    for url, model in ENDPOINTS:
        body = json.dumps({"model": model, "temperature": 0.2,
                           "response_format": {"type": "json_object"},
                           "messages": [{"role": "system", "content": PROMPT},
                                        {"role": "user", "content": f"العنوان: {video['title']}\nالوصف: {video['description'][:1200]}"}]}).encode()
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Content-Type": "application/json",
            "Accept": "application/json", "X-GitHub-Api-Version": "2022-11-28"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read().decode("utf-8")
            out = json.loads(raw)["choices"][0]["message"]["content"]
            out = re.sub(r"^```(?:json)?|```$", "", out.strip()).strip()
            return json.loads(out)
        except urllib.error.HTTPError as e:
            errors.append(f"{url} HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:200]}")
        except Exception as e:
            errors.append(f"{url}: {e}")
    raise RuntimeError(" || ".join(errors))


ARABIC = re.compile(r"[\u0600-\u06FF]")
_argos = None


def argos_translate(text):
    """ترجمة إنجليزي إلى عربي بدون إنترنت (Argos Translate). ترجمة حرفية بدون تلخيص."""
    global _argos
    if _argos is None:
        import argostranslate.package as pk, argostranslate.translate as tr
        pk.update_package_index()
        pkg = next(p for p in pk.get_available_packages() if p.from_code == "en" and p.to_code == "ar")
        pk.install_from_path(pkg.download())
        _argos = tr
    return _argos.translate(text, "en", "ar")


def translate_offline(store):
    done = 0
    for v in store["videos"].values():
        if done >= 200:
            break
        if "title_ar" in v or v.get("status") == "ما ينفع":
            continue
        if ARABIC.search(v["title"]):
            v["title_ar"] = v["title"]
            continue
        try:
            v["title_ar"] = argos_translate(v["title"])
            desc = v["description"].split("\n\n")[0][:400]
            v["summary_ar"] = argos_translate(desc) if desc.strip() else ""
            v["translated_by"] = "Argos (حرفية)"
        except Exception as e:
            print("الترجمة المحلية توقفت:", e)
            break
        done += 1
    return done


def translate_new(store):
    done = 0
    for v in store["videos"].values():
        if done >= MAX_PER_RUN:
            break
        if "summary_ar" in v or v.get("status") == "ما ينفع":
            continue
        try:
            r = summarize(v)
        except Exception as e:
            print("الترجمة توقفت:", e)
            break
        v["title_ar"] = r.get("title_ar") or v["title"]
        v["summary_ar"] = r.get("summary_ar", "")
        v["places_ar"] = r.get("places") or []
        if r.get("is_trip") is False and v.get("status") == "مرشح للمراجعة":
            v["status"] = "مستبعد تلقائيًا"
        done += 1
    return done


def main():
    channels = load(HERE / "channels.json", {}).get("channels", [])
    dests = load(HERE / "destinations.json", {})
    store = load(OUT, {"updated": None, "videos": {}})
    initial_count = len(store["videos"])
    added, failed = 0, []
    rss_attempted = rss_ok = 0
    search_ok = False
    for ch in channels:
        cid = ch.get("id", "")
        if not cid.startswith("UC") or "x" * 6 in cid:
            continue
        rss_attempted += 1
        try:
            req = urllib.request.Request(FEED.format(cid), headers={"User-Agent": "rihla-watch/1.0"})
            xml_text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
            entries = list(parse_feed(xml_text, ch.get("name", cid)))
            rss_ok += 1
        except Exception as e:  # قناة وحدة ما توقف الباقي
            failed.append(f"{ch.get('name')}: {e}")
            continue
        for v in entries:
            hits = match(v, dests)
            if not hits or v["video_id"] in store["videos"]:
                continue
            v["destinations"] = hits
            v["description"] = v["description"][:1500]
            v["status"] = "مرشح للمراجعة"  # تغيّرها أنت إلى: ينفع / ما ينفع
            v["found"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            store["videos"][v["video_id"]] = v
            added += 1
    if os.environ.get("YOUTUBE_API_KEY"):
        try:
            n = search_destinations(dests, store)
            search_ok = True
            print(f"من البحث: {n}")
            added += n
        except Exception as e:
            print("البحث فشل:", e)
        try:
            print(f"كمّلت المدة: {fill_durations(store)}")
        except Exception as e:
            print("المدة فشلت:", e)
    else:
        print("ما فيه YOUTUBE_API_KEY، تخطيت البحث")
    added = len(store["videos"]) - initial_count
    if os.environ.get("GITHUB_TOKEN"):
        try:
            print(f"تُرجم ولُخّص: {translate_new(store)}")
        except Exception as e:
            print("تحذير: الترجمة فشلت، سيستمر الحفظ:", e)
    if os.environ.get("ARGOS", "0") == "1":
        try:
            print(f"تُرجم محليًا: {translate_offline(store)}")
        except Exception as e:
            print("تحذير: الترجمة المحلية فشلت، سيستمر الحفظ:", e)
    store["updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"جديد: {added} · المجموع: {len(store['videos'])} · فشل: {len(failed)}")
    for f in failed:
        print("  -", f)
    # فشل RSS وحده لا يلغي نتائج البحث أو أي مقاطع اكتُشفت.
    if not rss_ok and not search_ok and not added and (rss_attempted or os.environ.get("YOUTUBE_API_KEY")):
        print("فشل كل مصادر اكتشاف المقاطع ولم يُضف أي مقطع.")
        sys.exit(1)
    if failed:
        print("تحذير: بعض القنوات تعذرت؛ ستُحفظ النتائج المتاحة.")


if __name__ == "__main__":
    main()
