"""হিন্দি কণ্ঠ।
প্রথম পছন্দ: Gemini-TTS (মানুষের মতো স্বাভাবিক, ঢং নির্দেশ দেওয়া যায়) — একই Gemini চাবিতে চলে।
বিকল্প: Microsoft Edge নিউরাল কণ্ঠ (edge-tts)।"""
import asyncio
import base64
import os
import subprocess
import time

import requests

from . import config, quota

LAST_VOICE = ""  # শেষ ভিডিওতে কোন কণ্ঠ ব্যবহার হল (নিয়ন্ত্রণ কেন্দ্রে দেখানোর জন্য)
VOICE_WARN = []  # কণ্ঠে যা সন্দেহজনক পাওয়া গেল (লগ আর info.json-এ যায়)
TTS_DEAD = set()  # এই রানে যে কণ্ঠ-মডেলের দৈনিক সীমা শেষ — আর অনুরোধ নয়

TTS_MODELS = [m.strip() for m in os.environ.get(
    "GEMINI_TTS_MODELS", "gemini-3.1-flash-tts-preview,gemini-2.5-flash-preview-tts").split(",")
    if m.strip()]

STYLE = ("Read the following Hindi text aloud in natural, clear Hindi (Indian accent), as a deep, warm, cinematic "
         "male documentary storyteller narrating a true life story — engaging and emotional, serious in hard moments, "
         "rising with energy at triumphs, a short dramatic pause just before each big reveal, perfect Hindi "
         "pronunciation, never robotic or flat, steady pace:\n\n")


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip()
    return float(out or 0)


# Gemini মাঝে মাঝে কথার মাঝখানে ১০–১৫ সেকেন্ড চুপ থাকে — ০.৮ সেকেন্ডের বেশি নীরবতা ছেঁটে প্রায় আধ সেকেন্ড রাখা হয়
# (স্বাভাবিক বিরতিতে হাত পড়ে না, আর দৃশ্যের ফাঁক ধরার জন্য ০.৪৫ সেকেন্ড থেকে যায়)
GAP_FILTER = "silenceremove=stop_periods=-1:stop_duration=0.8:stop_threshold=-45dB:stop_silence=0.45"


def trim_gaps(path, max_gap=0.9, keep=0.45, drop_db=24.0):
    """Gemini কখনো কথার মাঝে লম্বা 'প্রায়-নীরব' অংশ রাখে (হালকা গুঞ্জন/শ্বাস) — -45dB ফিল্টারে তা ধরা পড়ে না,
    আর মিউজিকের নিচে ভিডিওতে শুধু লেখা চলে, কথা থাকে না। এখানে কণ্ঠের নিজের জোরের তুলনায় অনেক মৃদু অংশ খোঁজা হয়:
    ০.৯ সেকেন্ডের বেশি হলে ছেঁটে ০.৪৫ সেকেন্ড রাখা হয়, আর রাখা বিরতিগুলো পুরো চুপ করা হয় (দৃশ্য ভাগের সুবিধা)।
    ফেরত: কত সেকেন্ড ছাঁটা হল।"""
    import numpy as np
    sr, step = 24000, 0.05
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(sr), "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    hop = int(sr * step)
    n = len(a) // hop
    if n < 20:
        return 0.0
    db = 20 * np.log10(np.sqrt((a[:n * hop].reshape(n, hop) ** 2).mean(axis=1)) + 1e-6)
    low = db < np.percentile(db, 90) - drop_db
    keep_mask = np.ones(len(a), bool)
    out = a.copy()
    cut, i = 0.0, 0
    min_run, keep_f, quiet_f = int(max_gap / step), int(keep / step), int(0.25 / step)
    while i < n:
        if not low[i]:
            i += 1
            continue
        j = i
        while j < n and low[j]:
            j += 1
        if j - i >= quiet_f:
            out[i * hop:j * hop] = 0  # মৃদু গুঞ্জন → পুরো চুপ
        if j - i > min_run:
            s, e = (i + keep_f // 2) * hop, (j - (keep_f - keep_f // 2)) * hop
            keep_mask[s:e] = False
            cut += (e - s) / sr
        i = j
    if cut < 0.05 and not (out != a).any():
        return 0.0
    tmp = path.with_name(path.stem + "_trim.mp3")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", str(sr), "-ac", "1", "-i", "-",
                    "-ar", "44100", "-b:a", "192k", str(tmp)],
                   input=out[keep_mask].astype(np.int16).tobytes(), check=True)
    tmp.replace(path)
    return cut


def scene_fit(durs, texts):
    """প্রতিটা দৃশ্যের কণ্ঠের দৈর্ঘ্য তার লেখার দৈর্ঘ্যের সঙ্গে মিলছে কি না (এই টুকরোর গড় গতি ধরে)।
    ফেরত: সবচেয়ে বেমানান দৃশ্যের অনুপাত-বিচ্যুতি (১ = নিখুঁত; ১.৬৫-এর বেশি / ০.৫৫-এর কম = সন্দেহজনক) আর তার ক্রম।"""
    chars = [max(1, len(t.strip())) for t in texts]
    total = sum(durs)
    if total <= 0 or len(texts) < 2:
        return 1.0, -1
    cps = sum(chars) / total
    worst, idx = 1.0, -1
    for k, (d, c) in enumerate(zip(durs, chars)):
        r = d / max(0.3, c / cps)
        dev = r if r >= 1 else 1 / r
        if dev > worst:
            worst, idx = dev, k
    return worst, idx


def gemini_speak(text, voice_name, path):
    if not config.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY নেই")
    body = {
        "contents": [{"role": "user", "parts": [{"text": STYLE + text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}},
        },
    }
    last = None
    for model in TTS_MODELS:
        if model in TTS_DEAD:
            continue
        for attempt in range(4):
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              headers={"x-goog-api-key": config.GEMINI_API_KEY}, json=body, timeout=180)
            quota.record(model, r.status_code, r.text[:2000] if r.status_code != 200 else "")
            if r.status_code == 200:
                cand = (r.json().get("candidates") or [{}])[0]
                parts = (cand.get("content") or {}).get("parts") or []
                if not parts:  # কখনো কখনো শব্দ ছাড়াই ফেরত দেয় (finishReason OTHER/SAFETY) — এই অংশটা আবার চেষ্টা
                    last = f"{model}: খালি উত্তর ({cand.get('finishReason', '?')})"
                    if attempt >= 1:
                        # দু'বার খালি — অন্য মডেলে বাড়তি অনুরোধ নয়; এই টুকরো ব্যর্থ, ছোট ভাগে চেষ্টা হবে
                        raise RuntimeError(f"Gemini কণ্ঠ খালি এল (দু'বার): {last}")
                    print(f"  [কণ্ঠ] {last} — আবার চেষ্টা")
                    time.sleep(10)
                    continue
                data = next((p["inlineData"] for p in parts if "inlineData" in p), None)
                if not data:
                    last = f"{model}: শব্দ আসেনি"
                    break
                pcm = path.with_suffix(".pcm")
                pcm.write_bytes(base64.b64decode(data["data"]))
                rate = 24000
                mime = data.get("mimeType", "")
                if "rate=" in mime:
                    rate = int(mime.split("rate=")[1].split(";")[0])
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(rate), "-ac", "1",
                                "-i", str(pcm), "-af", GAP_FILTER + ","
                                "silenceremove=start_periods=1:start_threshold=-50dB,"
                                "areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse",
                                "-ar", "44100", "-b:a", "192k", str(path)], check=True)
                pcm.unlink(missing_ok=True)
                cut = trim_gaps(path)
                if cut >= 1.5:
                    print(f"  [কণ্ঠ] কথার মাঝের {cut:.1f} সেকেন্ড ফাঁকা অংশ ছেঁটে দেওয়া হলো")
                return duration(path)
            last = f"{model}: HTTP {r.status_code} {r.text[:300]}"
            ids, wait = "", 0
            if r.status_code == 429:
                from .gemini import explain
                _, ids, wait = explain(r.text)
            daily = r.status_code == 429 and ("PerDay" in ids or "PerDay" in r.text or "per day" in r.text.lower()
                                              or "limit 0)" in ids)
            if daily:
                TTS_DEAD.add(model)
                print(f"  [কণ্ঠ] {model}: আজকের ফ্রি সীমা শেষ — পরের মডেল")
                break
            if r.status_code == 429 or r.status_code >= 500:
                wait = min(70, max(wait, 25 * (attempt + 1)))
                print(f"  [কণ্ঠ] সীমা/ব্যস্ত — {wait} সেকেন্ড পরে আবার ({model})")
                time.sleep(wait)
                continue
            break  # মডেল নেই/অনুমতি নেই — পরের মডেল
    raise RuntimeError(f"Gemini কণ্ঠ ব্যর্থ: {last}")


async def _edge(text, voice, path, rate):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate).save(str(path))


def edge_speak(text, voice, path, rate="+2%"):
    last = None
    for i in range(5):
        try:
            asyncio.run(_edge(text, voice, path, rate))
            if duration(path) > 0.3:
                return duration(path)
        except Exception as e:
            last = e
        wait = 5 * (i + 1) * (i + 1)  # ৫, ২০, ৪৫, ৮০ সেকেন্ড — সংযোগ বন্ধ হলে সার্ভারকে একটু সময় দেওয়া
        if i < 4:
            print(f"  [কণ্ঠ] Microsoft কণ্ঠ ব্যর্থ ({str(last)[:80]}) — {wait} সেকেন্ড পরে আবার")
            time.sleep(wait)
    raise RuntimeError(f"Edge কণ্ঠ ব্যর্থ: {last}")


def speak(text, voice, path):
    """voice: 'male' / 'female' / 'gemini:<নাম>' / 'edge:<নাম>'"""
    plan = config.VOICES.get(voice) or [tuple(voice.split(":", 1))]
    last = None
    for engine, name in plan:
        try:
            d = gemini_speak(text, name, path) if engine == "gemini" else edge_speak(text, name, path)
            if d > 0.3:
                return d
        except Exception as e:
            last = e
            print(f"  [কণ্ঠ] {engine}:{name} ব্যর্থ — বিকল্প চেষ্টা করছি ({str(e)[:150]})")
    raise RuntimeError(f"কণ্ঠ তৈরি হলো না: {last}")


def split_by_silence(audio, texts, workdir):
    """একটানা পুরো কণ্ঠকে দৃশ্য অনুযায়ী টুকরো করে (চুপ থাকার জায়গা খুঁজে)।
    ফেরত: প্রতিটা দৃশ্যের mp3 আর দৈর্ঘ্য।"""
    import re
    total = duration(audio)
    p = subprocess.run(["ffmpeg", "-i", str(audio), "-af", "silencedetect=noise=-38dB:d=0.25", "-f", "null", "-"],
                       capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", p.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", p.stderr)]
    gaps = [((a + b) / 2, b - a) for a, b in zip(starts, ends) if 0.3 < a < total - 0.3]
    weights = [max(1, len(t)) for t in texts]
    cum, acc = [], 0
    for w in weights[:-1]:
        acc += w
        cum.append(total * acc / sum(weights))
    cuts, used = [], set()
    for target in cum:  # প্রত্যাশিত জায়গার কাছের সবচেয়ে লম্বা নীরবতা
        best = None
        for i, (mid, length) in enumerate(gaps):
            if i in used or (cuts and mid <= cuts[-1] + 0.5):
                continue
            score = abs(mid - target) - length * 3
            if abs(mid - target) < total * 0.12 and (best is None or score < best[0]):
                best = (score, i, mid)
        if best:
            used.add(best[1])
            cuts.append(best[2])
        else:
            cuts.append(max(target, (cuts[-1] + 0.5) if cuts else target))
    bounds = [0.0] + cuts + [total]
    files, durs = [], []
    for i in range(len(texts)):
        a, b = bounds[i], bounds[i + 1]
        out = workdir / f"voice{i:02d}.mp3"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", str(audio),
                        "-c:a", "libmp3lame", "-b:a", "192k", str(out)], check=True)
        files.append(out)
        durs.append(duration(out))
    return files, durs


def speed_up(files, factor):
    """কণ্ঠ একটু দ্রুত করা (Short ৯০ সেকেন্ডের মধ্যে রাখতে) — উচ্চারণ বদলায় না।"""
    out = []
    for f in files:
        tmp = f.with_name(f.stem + "_fast.mp3")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(f), "-af", f"atempo={factor:.4f}",
                        "-b:a", "192k", str(tmp)], check=True)
        tmp.replace(f)
        out.append(duration(f))
    return out


def speak_all(texts, voice, workdir, chunk=9):
    global LAST_VOICE
    """পুরো স্ক্রিপ্ট কম অনুরোধে (Shorts-এ ১টা) — Gemini-র দৈনিক ফ্রি সীমা বাঁচাতে।
    না পারলে দৃশ্য ধরে ধরে বিকল্প কণ্ঠে।"""
    plan = config.VOICES.get(voice) or [tuple(voice.split(":", 1))]
    engine, name = plan[0]
    if engine == "gemini":
        try:
            files, durs = [], []
            def make(c, part, depth, tag=""):
                """একটা টুকরো তৈরি + দৃশ্য অনুযায়ী ভাগ; ফেরত (ফাইল, দৈর্ঘ্য, বেমানান-মাপ, বেমানান দৃশ্য)"""
                joined = "\n\n...\n\n".join(t.strip() for t in part)
                full = workdir / f"voice_full{c:02d}_{depth}{tag}.mp3"
                gemini_speak(joined, name, full)
                chars = sum(len(t.strip()) for t in part)
                cps = chars / max(0.1, duration(full))
                if cps > 30:  # লেখার তুলনায় কণ্ঠ অনেক ছোট — অংশ বাদ পড়েছে
                    raise RuntimeError(f"কণ্ঠ লেখার তুলনায় অনেক ছোট ({cps:.0f} অক্ষর/সেকেন্ড) — কিছু অংশ পড়া হয়নি")
                sub = workdir / f"split{c:02d}_{depth}{tag}"
                sub.mkdir(exist_ok=True)
                f, d = split_by_silence(full, part, sub)
                worst, k = scene_fit(d, part)
                return f, d, worst, k

            def do(c, part, depth=0):
                try:
                    f, d, worst, k = make(c, part, depth)
                    if worst > 1.65:
                        print(f"  [কণ্ঠ] দৃশ্য {c + k + 1}-এর কণ্ঠ লেখার সঙ্গে মিলছে না (×{worst:.1f}) — "
                              "এই টুকরো একবার নতুন করে")
                        try:
                            f2, d2, w2, k2 = make(c, part, depth, "b")
                            if w2 < worst:
                                f, d, worst, k = f2, d2, w2, k2
                        except Exception as e2:
                            print(f"  [কণ্ঠ] নতুন করে হলো না ({str(e2)[:100]}) — আগেরটাই থাকছে")
                        if worst > 1.65:
                            VOICE_WARN.append(f"দৃশ্য {c + k + 1}: কণ্ঠ আর লেখার দৈর্ঘ্য বেমানান (×{worst:.1f})")
                except Exception as e:
                    if len(part) > 1 and depth < 2:  # টুকরো না চললে ছোট দুই ভাগে (সর্বোচ্চ ২ স্তর)
                        print(f"  [কণ্ঠ] {len(part)}টা দৃশ্য একসাথে হলো না ({str(e)[:120]}) — ছোট ভাগে চেষ্টা")
                        h = len(part) // 2
                        do(c, part[:h], depth + 1)
                        do(c + h, part[h:], depth + 1)
                        return
                    raise
                for j, (ff, dd) in enumerate(zip(f, d)):
                    target = workdir / f"voice{c + j:02d}.mp3"
                    ff.replace(target)
                    files.append(target)
                    durs.append(dd)

            VOICE_WARN.clear()
            for c in range(0, len(texts), chunk):
                do(c, texts[c:c + chunk])
            for w in VOICE_WARN:
                print(f"  [কণ্ঠ] ⚠️ {w}")
            print(f"  [কণ্ঠ] Gemini {name} ✓ ({len(texts)}টা দৃশ্য, {-(-len(texts) // chunk)}টা অনুরোধে)")
            LAST_VOICE = f"Gemini {name}"
            return files, durs
        except Exception as e:
            print(f"  [কণ্ঠ] Gemini কণ্ঠ এখন পাওয়া গেল না — বিকল্প কণ্ঠ ব্যবহার হচ্ছে ({str(e)[:200]})")
    files, durs = [], []
    for i, t in enumerate(texts):
        p = workdir / f"voice{i:02d}.mp3"
        fb = [x for x in plan if x[0] == "edge"] or [("edge", "hi-IN-MadhurNeural")]
        durs.append(edge_speak(t, fb[0][1], p))
        files.append(p)
    LAST_VOICE = f"ব্যাকআপ: Microsoft {fb[0][1].split('-')[-1].replace('Neural', '')}"
    return files, durs
