"""HINDI KAHANI স্টুডিও — একজন মানুষের জীবনী: একটা বড় ভিডিও + তার থেকে একটা Short।

ব্যবহার:  python -m studio.main --category auto --topic "" --voice male
          python -m studio.main --dry          (ইন্টারনেট ছাড়া নমুনা)
"""
import argparse
import datetime as dt
import json
import random
import re
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

from . import config, music, render, tts, visuals

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
SERIES_FILE = config.ROOT / "state" / "series.json"


def log(msg):
    print(msg, flush=True)


def slugify(s):
    s = re.sub(r"[^\w]+", "-", s, flags=re.ASCII).strip("-")
    return s[:40] or "video"


def write_and_check(person, category, kind, notes, dry=False):
    """স্ক্রিপ্ট লেখা + যাচাই + দৈর্ঘ্য ঠিক করা।"""
    if dry:
        from .testdata import fake_script
        return fake_script(kind), []
    from . import writer
    log(f"✍️ {'বড় ভিডিও' if kind == 'long' else 'Short'}-এর হিন্দি স্ক্রিপ্ট লেখা হচ্ছে...")
    script = writer.write_script(person, category, kind, notes)
    log("🧪 তথ্য যাচাই...")
    script, problems = writer.fact_check(script, notes, category)
    log(f"   সংশোধন: {len(problems)}টা")
    if kind == "long":
        for _ in range(3):
            n = writer.count_words(script)
            if n >= config.LONG_MIN_WORDS:
                break
            log(f"   কথা কম ({n} শব্দ) — আরও তথ্য যোগ হচ্ছে...")
            script2 = writer.expand(script, notes, config.LONG_MIN_WORDS + 150)
            if writer.count_words(script2) > n:
                script, more = writer.fact_check(script2, notes, category)
                problems = list(problems or []) + list(more or [])
    limit = 135 if kind == "short" else config.LONG_MAX_WORDS
    for _ in range(2):
        n = writer.count_words(script)
        if n <= limit:
            break
        log(f"   কথা বেশি লম্বা ({n} শব্দ) — ছোট করা হচ্ছে...")
        script = writer.shorten(script, limit - 10)
    return script, problems


def series_episode(category, bump):
    try:
        counts = json.loads(SERIES_FILE.read_text(encoding="utf-8"))
    except Exception:
        counts = {}
    name = config.SERIES[category]
    ep = counts.get(name, 0) + 1
    if bump:
        counts[name] = ep
        SERIES_FILE.parent.mkdir(exist_ok=True)
        SERIES_FILE.write_text(json.dumps(counts, ensure_ascii=False, indent=1), encoding="utf-8")
    return name, ep


def render_video(kind, person, category, script, problems, notes, sources, voice, series, episode, dry=False):
    f = config.FORMATS[kind]
    stamp = dt.datetime.now(IST).strftime("%Y%m%d-%H%M")
    outdir = config.OUT / f"{stamp}-{kind}-{slugify(person['person_en'])}"
    work = outdir / "work"
    work.mkdir(parents=True, exist_ok=True)
    visuals.CREDITS.clear()
    visuals.set_blocked_names(person.get("person_en", ""), person.get("person_hi", ""))
    visuals.set_anchor(person.get("field_en", ""))

    scenes = [s for s in script.get("scenes", []) if (s.get("narration") or "").strip()]
    if not scenes:
        raise RuntimeError("স্ক্রিপ্টে কোনো দৃশ্য নেই")
    q = (script.get("end_question") or "").strip()
    if kind == "short":
        if q and q not in scenes[-1]["narration"]:
            scenes[-1]["narration"] = scenes[-1]["narration"].rstrip() + " " + q
        scenes[-1]["narration"] = (scenes[-1]["narration"].rstrip() + " पूरी कहानी हमारे चैनल पर है। "
                                   "ऐसी ही सच्ची कहानियों के लिए अभी फ़ॉलो करें — हिंदी कहानी!")
    elif q and q not in " ".join(s["narration"] for s in scenes[-2:]):
        scenes.append({"narration": f"{q} कमेंट में ज़रूर बताइए, और ऐसी ही सच्ची कहानियों के लिए फ़ॉलो कीजिए — हिंदी कहानी!",
                       "on_screen": "कमेंट में बताइए 👇", "visual": "stock_video", "mood": "calm",
                       "search_en": scenes[-1].get("search_en", "sunset city skyline"), "label": ""})

    # কণ্ঠ
    log("🎙️ হিন্দি কণ্ঠ তৈরি...")
    pad = 0.35 if kind == "short" else 0.55
    texts = [s["narration"] for s in scenes]
    if dry:
        from .testdata import fake_voice
        voice_files = [work / f"voice{i:02d}.mp3" for i in range(len(texts))]
        speech = [fake_voice(t, vf) for t, vf in zip(texts, voice_files)]
    else:
        voice_files, speech = tts.speak_all(texts, voice, work, chunk=9 if kind == "short" else 12)
    durs = [sd + pad for sd in speech]
    total = sum(durs)
    if kind == "short" and total > config.SHORT_MAX_SEC:
        factor = min(1.10, sum(speech) / max(1.0, config.SHORT_MAX_SEC - pad * len(speech)))
        log(f"   Short {total:.1f} সেকেন্ড — কণ্ঠ {(factor - 1) * 100:.0f}% দ্রুত করা হচ্ছে (৯০ সেকেন্ডের মধ্যে রাখতে)")
        speech = tts.speed_up(voice_files, factor)
        durs = [sd + pad for sd in speech]
        total = sum(durs)
        if total > 89.5:
            log("   ⚠️ তবুও লম্বা — শেষ দৃশ্যের আগের বিরতি ছোট করা হচ্ছে")
            extra = total - 89.0
            for i in range(len(durs)):
                cut = min(extra, max(0.0, durs[i] - speech[i] - 0.08))
                durs[i] -= cut
                extra -= cut
            total = sum(durs)
    log(f"   মোট দৈর্ঘ্য: {total:.1f} সেকেন্ড ({total / 60:.1f} মিনিট)")

    # দৃশ্য + লেখা + সাবটাইটেল
    log("🎞️ দৃশ্য জোগাড় আর এডিটিং...")
    clips, srt, t0, first_frame_src = [], [], 0.0, None
    badge = f"{series} · भाग {episode}"
    for i, (s, d, sd) in enumerate(zip(scenes, durs, speech)):
        if dry:
            src, sk = visuals.fallback_card(f["w"], f["h"], work / f"v{i:02d}.jpg", i), "image"
        else:
            src, sk = visuals.get_visual(s, i, f["w"], f["h"], work, d)
        if first_frame_src is None and sk == "image":
            first_frame_src = src
        chunks = render.time_subs(render.split_subs(s["narration"], kind), sd)
        ovs = []
        for j, (txt, a, b) in enumerate(chunks):
            png = render.overlay_png(work / f"o{i:02d}_{j:02d}.png", kind, s.get("on_screen", ""), txt, s.get("label", ""))
            ovs.append((png, a, (b if j < len(chunks) - 1 else d) + 0.02))
            srt.append((txt, t0 + a, t0 + b))
        if i == 0:
            ovs.append((render.badge_png(work / "badge_series.png", kind, badge, "top"), 0.0, min(d, 4.0)))
        if i == len(scenes) - 1:
            ovs.append((render.badge_png(work / "badge_follow.png", kind, "फ़ॉलो करें · हर दिन नई सच्ची कहानी", "bottom"),
                        max(0.0, d - 3.5), d + 0.02))
        clips.append(render.scene_clip(src, sk, d, kind, ovs, work / f"c{i:02d}.mp4", i))
        if first_frame_src is None:
            fr = work / "thumb_src.jpg"
            render.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "0.5", "-i", str(src), "-frames:v", "1", str(fr)])
            first_frame_src = fr
        t0 += d
        log(f"   দৃশ্য {i + 1}/{len(scenes)} ✓ ({sk})")

    # মিউজিক — দৃশ্যের মেজাজ অনুযায়ী বাস্তব বাদ্যযন্ত্র
    log("🎵 মিউজিক...")
    starts = [sum(durs[:i]) for i in range(1, len(durs))]
    music_names = []
    mpath = music.pick_user_track()
    if not mpath and not dry:
        from . import music_library
        moods = [music_library.norm_mood(s.get("mood", "wonder")) for s in scenes]
        if moods[0] not in ("mystery", "epic", "emotional"):
            moods[0] = "mystery"
        if kind == "short":
            if "epic" not in moods[1:]:
                moods[len(moods) // 2] = "epic"
            moods[-1] = "epic"
        mpath, music_names = music_library.build(moods, durs, work / "music_real.wav",
                                                 max_segments=3 if kind == "short" else 12)
    if not mpath:
        mpath = music.make(total + 1, starts, work / "music.wav", seed=random.randint(0, 10 ** 6))
    audio = render.build_audio(voice_files, durs, mpath, work / "audio.m4a", work)
    try:
        lst = work / "voice_list.txt"
        lst.write_text("".join(f"file '{Path(f).resolve()}'\n" for f in voice_files), encoding="utf-8")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                        "-ac", "1", "-b:a", "64k", str(outdir / "voice_only.mp3")], check=True)
    except Exception as e:
        log(f"   (শুধু-কণ্ঠের ফাইল রাখা গেল না: {e})")

    log("📦 চূড়ান্ত ভিডিও জোড়া...")
    render.concat_video(clips, audio, outdir / "video.mp4", work)

    log("🖼️ থাম্বনেইল আর বর্ণনা...")
    render.thumbnail(first_frame_src, script.get("thumbnail_text") or script.get("title") or person["person_hi"],
                     outdir / "thumbnail.jpg", vertical=(kind == "short"))
    (outdir / "subtitles_hi.srt").write_text("".join(
        f"{n}\n{render.srt_time(a)} --> {render.srt_time(b)}\n{txt}\n\n" for n, (txt, a, b) in enumerate(srt, 1)),
        encoding="utf-8")
    seo = script.get("seo", {})
    ai_used = any(s.get("label") for s in scenes)
    credits = sorted(set(visuals.CREDITS))
    src_lines = [f"- {t or u}: {u}" for t, u in sources][:15] or ["- (स्रोत अपने-आप नहीं मिले)"]
    disclosure = ("इस वीडियो के कुछ दृश्य AI से बने चित्र हैं (स्क्रीन पर लिखा है)। आवाज़ AI से बनी है।"
                  if ai_used else "इस वीडियो की आवाज़ AI से बनी है। दृश्य स्टॉक फ़ुटेज से लिए गए हैं।")
    from . import music_library
    desc = (seo.get("description", "")
            + "\n\n📚 स्रोत:\n" + "\n".join(src_lines)
            + "\n\n🎥 दृश्य सौजन्य:\n" + ("\n".join(f"- {n}: {u}" for _, n, u in credits[:12]) or "- स्टॉक/AI")
            + (("\n\n" + music_library.credit_line(music_names)) if music_names else "")
            + f"\n\nℹ️ {disclosure}\n\n" + " ".join(seo.get("hashtags", [])))
    md = [f"# {script.get('title', person['person_hi'])}\n"]
    for i, s in enumerate(scenes, 1):
        md.append(f"\n## दृश्य {i} (अंक {s.get('act', '?')}, {durs[i - 1]:.1f} से.)\n**स्क्रीन:** {s.get('on_screen', '')}\n\n{s['narration']}\n")
    (outdir / "script_hi.md").write_text("".join(md), encoding="utf-8")
    (outdir / "sources.txt").write_text("\n".join(src_lines), encoding="utf-8")
    (outdir / "research_notes.md").write_text(notes, encoding="utf-8")
    (outdir / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=1), encoding="utf-8")
    (outdir / "seo.txt").write_text(
        f"🎬 টাইটেল:\n{seo.get('title', '')}\n\n📝 বর্ণনা:\n{desc}\n\n🔑 কিওয়ার্ড:\n{', '.join(seo.get('keywords', []))}\n\n"
        f"🧪 তথ্য যাচাইয়ে যা ঠিক করা হয়েছে:\n" + ("\n".join(f"- {p}" for p in problems) or "- কিছু পাওয়া যায়নি") + "\n",
        encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)

    base_title = (seo.get("title") or script.get("title") or person["person_hi"]).strip()
    tag = f" | {series}"
    full_title = base_title + tag if (series not in base_title and len(base_title + tag) <= 100) else base_title
    info = {"title": full_title, "topic": person["person_hi"], "person_en": person["person_en"], "kind": kind,
            "category": category, "series": series, "episode": episode,
            "end_question": script.get("end_question", ""), "seconds": round(total, 1), "dir": str(outdir),
            "description": desc,
            "tags": list(seo.get("keywords", [])) + [h.lstrip("#") for h in seo.get("hashtags", [])],
            "ai_synthetic": bool(ai_used), "pinned_comment": seo.get("pinned_comment", ""),
            "voice_used": tts.LAST_VOICE, "hook": scenes[0].get("on_screen", ""),
            "voice_warn": [] if dry else list(tts.VOICE_WARN)}
    (outdir / "info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    log(f"\n✅ তৈরি: {info['title']} ({total / 60:.1f} মিনিট)\n   {outdir}")
    return info


def produce(category="auto", topic="", voice="male", dry=False, kinds=("long", "short")):
    from . import people
    if dry:
        person = {"person_en": "Test Person", "person_hi": "परीक्षा व्यक्ति", "angle_hi": "", "category": "rise"}
        notes, sources = "परीक्षा", [("उदाहरण", "https://example.org")]
    else:
        person = people.pick(category, topic)
        from . import writer
        log("🔍 গবেষণা চলছে...")
        notes, sources = writer.research(person, person["category"], person.get("angle_hi", ""))
        log(f"   উৎস: {len(sources)}টা")
    category = person["category"]
    render.check_text_engine()
    series, episode = series_episode(category, bump=False)
    made = []
    for kind in kinds:
        tries = 2 if (kind == "short" and made and not dry) else 1
        for t in range(tries):
            try:
                script, problems = write_and_check(person, category, kind, notes, dry=dry)
                made.append(render_video(kind, person, category, script, problems, notes, sources, voice,
                                         series, episode, dry=dry))
                break
            except Exception:
                if kind == "long" or not made:
                    raise
                traceback.print_exc()
                if t + 1 < tries:
                    log("⚠️ Short তৈরি হয়নি — ৩ মিনিট পরে আরেকবার চেষ্টা (Gemini ব্যস্ত থাকলে সময় লাগে)")
                    time.sleep(180)
                else:
                    log("⚠️ Short তৈরি হয়নি — বড় ভিডিওটা তবুও পোস্ট হবে।")
    if not dry:
        series_episode(category, bump=True)
        people.mark_used(person["person_en"], person.get("person_hi", ""), category)
    return made


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--category", default="auto")
    ap.add_argument("--topic", default="")
    ap.add_argument("--voice", default="male")
    ap.add_argument("--kinds", default="long,short")
    ap.add_argument("--dry", action="store_true", help="ইন্টারনেট ছাড়া পরীক্ষা")
    a = ap.parse_args()
    kinds = tuple(k for k in a.kinds.split(",") if k in ("long", "short")) or ("long", "short")
    try:
        produce(a.category, a.topic, a.voice, a.dry, kinds)
    except Exception:
        traceback.print_exc()
        print("\n❌ ভিডিও তৈরি হয়নি — ওপরের লেখায় কারণ আছে।")
        sys.exit(1)


if __name__ == "__main__":
    main()
