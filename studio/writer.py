"""গবেষণা → হিন্দি স্ক্রিপ্ট (৪ ধাপের গল্প) → তথ্য যাচাই।
প্রম্পট ইংরেজিতে, লেখা আসে হিন্দিতে (দেবনাগরী)।"""
import json

from . import config
from .gemini import generate, parse_json


def gen_json(prompt, temperature=0.7, ok=lambda d: True, tries=3):
    """JSON চাওয়া; ভাঙা JSON এলে আবার চাওয়া (মডেল মাঝে মাঝে লম্বা উত্তরে উদ্ধৃতি-চিহ্ন ভুল করে)।"""
    last = None
    for i in range(tries):
        text, _ = generate(prompt if i == 0 else prompt + "\n\nIMPORTANT: return strictly valid JSON (escape quotes inside strings).",
                           json_mode=True, temperature=max(0.2, temperature - 0.2 * i))
        try:
            d = parse_json(text)
            if d and ok(d):
                return d
            last = "খালি/অসম্পূর্ণ JSON"
        except Exception as e:
            last = e
        print(f"  [লেখা] JSON ঠিক আসেনি ({str(last)[:80]}) — আবার চাওয়া হচ্ছে")
    raise RuntimeError(f"Gemini থেকে ঠিকঠাক JSON পাওয়া গেল না: {last}")

WIKI_UA = {"User-Agent": "hindi-kahani-studio/1.0 (https://github.com/abirkusum1920-cell/hindi-kahani)"}


def wikipedia(terms, lang="en", per_term=2, chars=9000):
    """Wikipedia থেকে প্রাসঙ্গিক লেখা আর লিংক — বিনা চাবিতে, নির্ভরযোগ্য সূত্র।"""
    import requests
    api = f"https://{lang}.wikipedia.org/w/api.php"
    texts, sources, seen = [], [], set()
    for term in terms:
        try:
            r = requests.get(api, headers=WIKI_UA, timeout=30, params={
                "action": "query", "list": "search", "srsearch": term, "srlimit": per_term, "format": "json"})
            titles = [x["title"] for x in r.json().get("query", {}).get("search", []) if x["title"] not in seen]
            if not titles:
                continue
            r = requests.get(api, headers=WIKI_UA, timeout=30, params={
                "action": "query", "prop": "extracts", "explaintext": 1, "exchars": chars,
                "titles": "|".join(titles), "format": "json"})
            for pg in r.json().get("query", {}).get("pages", {}).values():
                t, ex = pg.get("title"), (pg.get("extract") or "").strip()
                if t and ex and t not in seen:
                    seen.add(t)
                    texts.append(f"### {t}\n{ex}")
                    sources.append((f"Wikipedia — {t}", f"https://{lang}.wikipedia.org/wiki/" + t.replace(" ", "_")))
        except Exception as e:
            print(f"  [Wikipedia] '{term}' ব্যর্থ: {e}")
    return "\n\n".join(texts), sources


SENSITIVE = {
    "leader": ("This is a political/public leader. Be strictly neutral and balanced: report what they actually said "
               "and did, achievements AND criticisms that are documented by major outlets, with both sides. No "
               "personal opinion, no praise or attack, no unproven allegations, no election advice."),
    "fall": ("This is a downfall story. State only documented facts about the losses, decisions and any legal "
             "outcomes (with year and source). Never call anyone a criminal unless a court convicted them; say "
             "'आरोप' (allegation) for unproven claims and mention the person's side if known."),
}


def wiki_titles(person, category):
    """Wikipedia-য় খোঁজার জন্য মূল তথ্যওয়ালা ৩–৪টা ইংরেজি প্রবন্ধের সঠিক নাম (সাধারণ শব্দ নয়)।"""
    name = person["person_en"]
    prompt = f"""List the exact English Wikipedia article titles (3 or 4) that hold the core facts for a biography of
"{name}" ({config.CATEGORIES.get(category, category)}): the person's own article first, then their main company /
team / organisation / film, and their most famous event, scandal, case or achievement if it has its own article.
Exact article titles only — never generic words like "Business", "Success", "Cricket", "India".
Return ONLY JSON: {{"titles": ["...", "..."]}}"""
    try:
        d = gen_json(prompt, 0.2, ok=lambda d: bool(d.get("titles")), tries=2)
        titles = [t.strip() for t in d["titles"] if isinstance(t, str) and len(t.strip()) > 2][:4]
    except Exception as e:
        print(f"  [গবেষণা] প্রবন্ধের নাম পাওয়া গেল না ({str(e)[:80]}) — শুধু নাম দিয়ে খোঁজ")
        titles = []
    if name not in titles:
        titles.insert(0, name)
    print(f"  [গবেষণা] Wikipedia প্রবন্ধ: {', '.join(titles[:4])}")
    return titles[:4]


def research(person, category, angle=""):
    """person = people.pick()-এর dict। ফেরত (notes, sources)।"""
    name = person["person_en"]
    prompt = f"""You are a careful biography researcher. Person: "{name}" ({person.get('person_hi', '')}).
Category: {config.CATEGORIES.get(category, category)}.
Preferred sources: {config.TRUSTED_SOURCES}.
{SENSITIVE.get(category, '')}
{('Story angle to check: ' + angle) if angle else ''}

Write research notes in English, as bullet points, grouped as:
1. Timeline: birth, family background, childhood, education — with years and places.
2. Struggles and turning points (8–15 bullets) with exact years, amounts, names.
3. Biggest achievements / or the fall (what exactly happened, when, why) with numbers.
4. 3 lesser-known, surprising but VERIFIED facts.
5. Common myths or popular stories about this person that are false or unverified — and the truth.
6. Key decisions that worked and mistakes that didn't (documented, not opinion).
7. Where they are now / how life ended (if documented).
Never invent. If unsure, write "UNCERTAIN"."""
    sources = []
    try:
        notes, sources = generate(prompt, search=True, temperature=0.3)
        if sources:
            print(f"  [গবেষণা] Google Search থেকে {len(sources)}টা উৎস")
    except Exception:
        notes = ""
        print("  [গবেষণা] Google Search এখন পাওয়া গেল না — Wikipedia ব্যবহার করছি")
    wtext, wsrc = wikipedia(wiki_titles(person, category), per_term=1)
    print(f"  [গবেষণা] Wikipedia থেকে {len(wsrc)}টা প্রবন্ধ")
    if wtext:
        base = notes or "(Google Search not available)"
        notes2, _ = generate(prompt + f"""

Below are earlier research notes and the Wikipedia article. Merge them into one final set of notes.
If a claim conflicts with Wikipedia and has no strong source, mark it "UNCERTAIN".
--- earlier notes ---
{base}
--- Wikipedia ---
{wtext[:16000]}""", temperature=0.3)
        notes = notes2 or notes
        sources += wsrc
    if not notes:
        notes, _ = generate(prompt, temperature=0.3)
    seen, uniq = set(), []
    for t, u in sources:
        if u not in seen:
            seen.add(u)
            uniq.append((t, u))
    return notes, uniq


MOODS_HELP = ("mystery (suspense, a question hanging), emotional (struggle, loss, poverty, failure — sad/touching), "
              "epic (big success, turning point, triumph), wonder (awe, inspiring scale), fun (light moment), "
              "calm (reflection, ending lesson)")

SCRIPT_SCHEMA = """{
  "title": "short Hindi title inside the video",
  "scenes": [
    {
      "narration": "what the narrator says in this scene — natural spoken Hindi (Devanagari), 1–3 short sentences",
      "on_screen": "2–5 big words shown on screen (Hindi)",
      "visual": "stock_video | stock_photo | ai_image",
      "search_en": "2–4 simple English words naming the LITERAL, visible thing being talked about in this scene — NEVER a person's name (e.g. 'old factory workers', 'stock market screen', 'small shop owner counting money', 'cricket bowler running')",
      "image_prompt_en": "only for ai_image: photorealistic scene, cinematic lighting, no text. A person may appear ONLY as an anonymous silhouette, from behind, or hands — never a recognizable face or likeness of any real person",
      "label": "'AI चित्र' if ai_image, else empty",
      "mood": "one of: mystery, emotional, epic, wonder, fun, calm",
      "act": 1
    }
  ],
  "end_question": "a question for viewers to answer in comments (Hindi)",
  "title_options": ["3 different honest titles: (a) question, (b) shocking true number/fact, (c) 'the untold story' style"],
  "thumbnail_text": "2–4 huge Hindi words for the thumbnail — the most curious",
  "seo": {
    "title": "YouTube title (Hindi, max 70 chars, true, gripping)",
    "description": "SEO description (Hindi, 3–6 lines)",
    "hashtags": ["#HindiKahani", "#Biography", "..."],
    "keywords": ["...", "..."],
    "pinned_comment": "a comment to pin (Hindi)"
  },
  "facts_used": ["every fact used, one per line"]
}"""


def acts(kind):
    if kind == "short":
        return ("10–15 seconds (2 scenes)", "25–35 seconds (3–4 scenes)", "8–12 seconds (1 scene)",
                "5–8 seconds (last scene)")
    return ("about 1.5–2 minutes (6–8 scenes)", "about 6–8 minutes (22–30 scenes) — THE BIGGEST PART",
            "about 1.5–2 minutes (6–8 scenes)", "about 1 minute (3–4 scenes)")


def story_rules(category, kind):
    t = acts(kind)
    if category == "fall":
        compare = ("Compare: what people think happened vs. what really happened; and the key mistakes vs. the "
                   "decisions that could have saved them — where an ordinary person can make the same mistake.")
    elif category == "leader":
        compare = ("Compare: popular image vs. documented record — achievements AND documented criticisms, side by "
                   "side, without taking sides.")
    else:
        compare = ("Compare: what people think about this person vs. the real truth (myth vs fact); and where this "
                   "life is similar to and different from an ordinary person's life — what we can copy.")
    follow = ("" if kind == "short" else
              " Then ask the end_question and, once, naturally invite viewers to follow the channel 'हिंदी कहानी' "
              "for more true life stories.")
    return f"""
STORY RULES (most important — a gripping story, not a list of facts). Exactly 4 acts, in order; set each scene's "act":
 1) Story opening [{t[0]}]: start inside one dramatic real moment of this life (without revealing everything).
    The very FIRST sentence must hook — a shocking true number, a moment of crisis, or a question.
 2) Verified life story [{t[1]}]: the real, proven journey — childhood, struggle, turning points, decisions,
    numbers and years — chronological and detailed. This is the largest part.
 3) Comparison [{t[2]}]: {compare}
 4) Final message [{t[3]}]: a clear lesson from this life in complete sentences.{follow}
- Tone: dramatic, warm, cinematic storytelling like a top Hindi documentary narrator; address the viewer as "आप";
  short-to-medium sentences; small pauses before reveals ("और फिर…", "लेकिन असली मोड़ अभी बाकी था…").
  Never "आज हम जानेंगे". Every scene must add something new.
- Only facts from the research notes. No invented years, names, numbers, quotes or dialogues. Anything marked
  UNCERTAIN must be said as uncertain ("कहा जाता है…", "कुछ रिपोर्ट्स के मुताबिक…") or left out.
{('- SPECIAL CARE: ' + SENSITIVE[category]) if category in SENSITIVE else ''}
"""


def write_script(person, category, kind, notes):
    f = config.FORMATS[kind]
    style = ("YouTube Shorts (vertical): hook in the first 2 seconds, fast scene changes, each scene 4–8 seconds."
             if kind == "short" else
             "Cinematic Hindi documentary: strong 20-second hook, then the story act by act, a pull every few minutes "
             "('लेकिन कहानी का सबसे बड़ा मोड़ अभी आना बाकी था…'), each scene 10–20 seconds.")
    short_end = ("\n- Do NOT write 'follow' or 'full story on the channel' in the narration — the system adds that line. "
                 "End with the lesson and the end_question in one line." if kind == "short" else "")
    prompt = f"""You are the head writer and director of "HINDI KAHANI" (हिंदी कहानी), a Hindi YouTube channel of true life stories.
Person: {person['person_en']} ({person.get('person_hi', '')})
Series: {config.SERIES[category]}
Angle: {person.get('angle_hi', '')}
Format: {style}
Total scenes: {f['scenes']}. Total narration: {f['words']} Hindi words (video {f['min_sec']}–{f['max_sec']} seconds).

Use ONLY the research notes below.
--- research notes ---
{notes}
--- end ---
{story_rules(category, kind)}
LANGUAGE: simple, spoken Hindustani Hindi in Devanagari (the way a popular Hindi YouTuber speaks), not heavy Sanskrit.
English words common in India (business, company, film, match, startup) are fine — write them in Devanagari.
Write numbers as digits (1991, 50 करोड़). Write the person's name in Devanagari in narration.{short_end}
VISUALS: real footage wherever possible (visual = stock_video). Every search_en must clearly match THIS story and the
person's world ({person.get('field_en', '')}) — e.g. for a cricketer: 'cricket bowler', 'cricket stadium night',
'cricket ball close up', 'indian village kids cricket'; never random unrelated things (no castles, animals, fashion
models) unless the story is about them.
search_en RULE: describe the literal, camera-visible thing that THIS scene's narration talks about — objects, places,
people doing an action (e.g. 'old factory workers', 'stock market screen', 'small shop owner counting money',
'hospital bed patient', 'cricket bowler running'). NEVER abstract words (fate, success, destiny, future, concept,
mystery, dream, journey, struggle) and NEVER poetic stand-ins (lighthouse, sunset, silhouette, stormy sea, road to
horizon). Real famous people's photos and film clips remain forbidden. Use ai_image only for scenes that cannot be filmed, with label "AI चित्र".
Never request a photo or likeness of the real person: search_en must NEVER contain any person's name.
MUSIC: set each scene's mood from the story's emotion: {MOODS_HELP}. Usually opening mystery/epic, struggle
emotional, success epic, ending calm or epic.
SEO: seo.title = the strongest of title_options; honest, not clickbait lies. Put the person's name in the title.

Return ONLY this JSON:
{SCRIPT_SCHEMA}"""
    return gen_json(prompt, 0.9, ok=lambda d: bool(d.get("scenes")))


def fact_check(script, notes, category=""):
    """শুধু ভুল দৃশ্যগুলোর সংশোধন ফেরত আনে (পুরো স্ক্রিপ্ট নয়) — ছোট উত্তর, JSON ভাঙার ঝুঁকি কম।"""
    numbered = [{"i": i, "narration": s.get("narration", ""), "on_screen": s.get("on_screen", ""),
                 "search_en": s.get("search_en", "")} for i, s in enumerate(script.get("scenes", []))]
    prompt = f"""You are a strict fact-checking editor for a Hindi biography channel. Check every scene's claims
against the research notes.
--- research notes ---
{notes}
--- scenes ---
{json.dumps(numbered, ensure_ascii=False)}
--- title/SEO ---
{json.dumps({k: script.get(k) for k in ("title", "thumbnail_text", "seo", "end_question")}, ensure_ascii=False)}
---
Fix any scene that is not supported by the notes, wrong, exaggerated, or states an uncertain claim as fact (soften
it, e.g. "कहा जाता है…", or rewrite it). Remove invented quotes/dialogues. A search_en must never contain a person's
name. {SENSITIVE.get(category, '')}
Return ONLY JSON with the scenes that need changes (unchanged scenes are left out):
{{"problems": ["what you fixed, short, in Bengali"],
  "fixes": [{{"i": <scene number>, "narration": "corrected Hindi narration", "on_screen": "...", "search_en": "..."}}],
  "seo_title": "corrected title if the current one is wrong or misleading, else empty"}}"""
    try:
        out = gen_json(prompt, 0.3, ok=lambda d: "fixes" in d or "problems" in d)
    except Exception as e:
        print(f"  [যাচাই] এবার যাচাই করা গেল না ({str(e)[:100]}) — স্ক্রিপ্ট যেমন ছিল")
        return script, ["(এবার স্বয়ংক্রিয় যাচাই সম্পূর্ণ হয়নি)"]
    scenes = script.get("scenes", [])
    for f in out.get("fixes", []) or []:
        try:
            i = int(f.get("i"))
        except (TypeError, ValueError):
            continue
        if 0 <= i < len(scenes):
            for k in ("narration", "on_screen", "search_en"):
                if (f.get(k) or "").strip():
                    scenes[i][k] = f[k].strip()
    if (out.get("seo_title") or "").strip():
        script.setdefault("seo", {})["title"] = out["seo_title"].strip()
    return script, out.get("problems", [])


def count_words(script):
    return sum(len((sc.get("narration") or "").split()) for sc in script.get("scenes", []))


def expand(script, notes, min_words):
    """বড় ভিডিওর স্ক্রিপ্ট ছোট হলে গবেষণা থেকে আরও দৃশ্য যোগ করে লম্বা করা।"""
    prompt = f"""The narration of this long Hindi biography video script is only {count_words(script)} words.
Make it at least {min_words} words by adding new scenes ONLY from verified facts in the research notes — mostly in
act 2 (the verified life story): more detail on childhood, struggles, decisions, turning points, numbers.
Keep the 4-act structure, the first and last scenes, the tone, and every JSON field. New scenes need on_screen,
visual, search_en (no person names), mood and act. No invented facts, no repeating the same point.
--- research notes ---
{notes[:12000]}
--- script ---
{json.dumps(script, ensure_ascii=False)}
Return ONLY the full new JSON."""
    try:
        out = gen_json(prompt, 0.6, ok=lambda d: bool(d.get("scenes")))
    except Exception:
        return script
    return out if count_words(out) > count_words(script) else script


def shorten(script, max_words):
    prompt = f"""This Hindi video script's narration is {count_words(script)} words. Cut it to at most {max_words}
words. Keep the 4-act structure, the hook, accuracy, every JSON field, and the storytelling tone — only shorten
narration (you may drop a less important scene).
Return ONLY the full corrected JSON:
{json.dumps(script, ensure_ascii=False)}"""
    try:
        return gen_json(prompt, 0.4, ok=lambda d: bool(d.get("scenes")))
    except Exception:
        return script
