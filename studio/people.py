"""কার জীবনী হবে — বিভাগ পালা করে, খেলা/সিনেমায় এখনকার ট্রেন্ড দেখে, আগে হয়ে যাওয়া মানুষ বাদ দিয়ে।"""
import datetime as dt
import json
import os

from . import config
from .gemini import generate, parse_json

USED = config.ROOT / "state" / "used_people.json"
ROT = config.ROOT / "state" / "rotation.json"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def load_used():
    try:
        return json.loads(USED.read_text(encoding="utf-8"))
    except Exception:
        return []


def mark_used(person_en, person_hi, category):
    used = load_used()
    used.append({"en": person_en, "hi": person_hi, "category": category,
                 "date": dt.datetime.now(IST).strftime("%Y-%m-%d %H:%M")})
    USED.parent.mkdir(exist_ok=True)
    USED.write_text(json.dumps(used, ensure_ascii=False, indent=1), encoding="utf-8")


def next_category(advance=True):
    try:
        i = json.loads(ROT.read_text(encoding="utf-8")).get("i", 0)
    except Exception:
        i = 0
    cat = config.ROTATION[i % len(config.ROTATION)]
    if advance:
        ROT.parent.mkdir(exist_ok=True)
        ROT.write_text(json.dumps({"i": i + 1}), encoding="utf-8")
    return cat


TREND_CATS = ("sports", "film")


def pick(category="auto", topic=""):
    """ফেরত: dict(person_en, person_hi, title_hi, angle_hi, category, why_now)"""
    if category in ("", "auto", None):
        category = next_category()
    if category not in config.CATEGORIES:
        category = "rise"
    used = load_used()
    used_names = [u["en"] for u in used][-300:]
    now = dt.datetime.now(IST)
    if topic:
        ask = f'The owner asked for this person/topic: "{topic}". Identify the exact real person.'
    else:
        ask = (f"Pick ONE real person for the category below. Do NOT pick anyone from the already-used list. "
               f"Mix Indian and international people over time.")
    trend = ""
    if category in TREND_CATS and not topic:
        trend = (f"\nToday is {now:%d %B %Y}. Use Google Search to see which {('athletes' if category == 'sports' else 'film actors/actresses')} "
                 "are in the news right now in India (an ongoing tournament, a big match, a new film release, an award). "
                 "Prefer such a person if their life story is well documented; otherwise pick a famous person with a "
                 "dramatic, well-documented life.")
    extra = ""
    if category == "leader":
        extra = ("\nPrefer historical or retired leaders, or world statesmen, whose lives are thoroughly documented. "
                 "Avoid anyone who is a candidate in an ongoing election campaign.")
    if category == "fall":
        extra = ("\nOnly pick someone whose loss of wealth/success is documented by major news outlets or court/company "
                 "records — no rumours. The story must be about verifiable decisions and events.")
    prompt = f"""You plan videos for "HINDI KAHANI", a Hindi YouTube channel of true, well-researched life stories.
Category: {config.CATEGORIES[category]}
{ask}{trend}{extra}
Already used (never repeat): {json.dumps(used_names, ensure_ascii=False)}

The person must be real, notable, and have enough reliable public information for a 10–15 minute biography.
Return ONLY JSON:
{{"person_en": "full name in English (as on English Wikipedia)",
  "person_hi": "name in Hindi (Devanagari)",
  "title_hi": "a gripping, honest Hindi video title idea (max 70 chars)",
  "angle_hi": "one line in Hindi: the most dramatic true angle of this life story",
  "why_now": "one short line: why this person now (news/trend), or empty",
  "field_en": "1–2 simple English words for stock footage of this person's world (e.g. 'cricket', 'football', 'film shooting', 'stock market', 'factory', 'laboratory', 'parliament')"}}"""
    def ask_json(pr, search=False, temp=0.8):
        try:
            t, _ = generate(pr, json_mode=True, search=search, temperature=temp)
            return parse_json(t)
        except Exception as e:
            print(f"  [বিষয়] {'খোঁজসহ ' if search else ''}চাওয়া হলো না: {str(e)[:120]}")
            return {}

    p = ask_json(prompt, search=(category in TREND_CATS and not topic))
    if not p.get("person_en"):
        p = ask_json(prompt)
    if not p.get("person_en"):
        raise RuntimeError("কার জীবনী হবে, ঠিক করা গেল না")
    if p["person_en"].strip().lower() in {u.lower() for u in used_names} and not topic:
        # আবার একই মানুষ এলে আরেকবার চাওয়া
        p2 = ask_json(prompt + f'\n"{p["person_en"]}" is already used — pick someone else.', temp=1.0)
        if p2.get("person_en"):
            p = p2
    p["category"] = category
    print(f"  [বিষয়] {config.SERIES[category]} → {p.get('person_en')} / {p.get('person_hi')}"
          + (f"  (কারণ: {p['why_now']})" if p.get("why_now") else ""))
    return p
