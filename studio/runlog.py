"""প্রতিটা ভিডিও-রানের ফলাফল state/videos.json-এ লিখে রাখে (নিয়ন্ত্রণ কেন্দ্রের জন্য)।

ব্যবহার (workflow-এর শেষ ধাপে, সবসময় চলে):
  python -m studio.runlog --status success|failure --log run.log
"""
import argparse
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

STATE = Path("state/videos.json")
IST = timezone(timedelta(hours=5, minutes=30))

# ব্যর্থতার কারণ সহজ বাংলায়
REASONS = [
    ("exceeded your current quota", "Gemini-এর আজকের বিনামূল্যের সীমা শেষ"),
    ("RESOURCE_EXHAUSTED", "Gemini-এর আজকের বিনামূল্যের সীমা শেষ"),
    ("quotaExceeded", "YouTube-এর আজকের আপলোড সীমা শেষ"),
    ("uploadLimitExceeded", "YouTube-এর আজকের আপলোড সীমা শেষ"),
    ("invalid_grant", "YouTube-এর অনুমতি বাতিল হয়ে গেছে — নতুন চাবি লাগবে"),
    ("টোকেন পাওয়া যায়নি", "YouTube-এর অনুমতি সমস্যা — নতুন চাবি লাগতে পারে"),
    ("আপলোড", "YouTube-এ আপলোড ব্যর্থ"),
    ("high demand", "Gemini সার্ভারে খুব ভিড় ছিল"),
    ("GEMINI_API_KEY", "Gemini চাবি পাওয়া যায়নি"),
    ("ffmpeg", "ভিডিও জোড়া লাগাতে সমস্যা (ffmpeg)"),
    ("Timeout", "ইন্টারনেট/সার্ভার সাড়া দেয়নি"),
]


def load():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return []


def save(items):
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(items[-500:], ensure_ascii=False, indent=1), encoding="utf-8")


def reason_from(log_text):
    tail = log_text[-6000:]
    # কোডের ভুলে থামলে (Traceback) সেটাই আসল কারণ — আগের কোনো সাময়িক Gemini সতর্কবার্তা নয়
    if "Traceback (most recent call last)" in tail:
        last = [l.strip() for l in tail.split("Traceback (most recent call last)")[-1].splitlines() if l.strip()]
        err = next((l for l in reversed(last) if "Error" in l or "Exception" in l), last[-1] if last else "")
        if "RESOURCE_EXHAUSTED" in err or "সব মডেল ব্যর্থ" in err:
            return "Gemini-এর আজকের বিনামূল্যের সীমা শেষ"
        return "কোডে সমস্যা: " + err[:160]
    for needle, bn in REASONS:
        if needle in tail:
            return bn
    lines = [l.strip() for l in tail.splitlines() if l.strip()]
    return ("অজানা সমস্যা: " + lines[-1][:160]) if lines else "অজানা সমস্যা"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", default="failure")
    ap.add_argument("--log", default="run.log")
    a = ap.parse_args()

    outs = sorted(Path("out").glob("*/info.json")) if Path("out").exists() else []
    log_text = Path(a.log).read_text(encoding="utf-8", errors="ignore") if Path(a.log).exists() else ""
    trig = "নিজে থেকে" if os.environ.get("IN_TRIGGER") == "auto" else "হাতে চালানো"
    run_url = (f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{os.environ.get('GITHUB_REPOSITORY', '')}"
               f"/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}")
    items = load()
    if not outs:
        rec = {"time": datetime.now(IST).strftime("%Y-%m-%d %H:%M"), "trigger": trig, "kind": "long",
               "stage": "তৈরি ব্যর্থ", "error": reason_from(log_text), "run_url": run_url}
        items.append(rec)
        print(json.dumps(rec, ensure_ascii=False, indent=1))
    for f in outs:
        info = json.loads(f.read_text(encoding="utf-8"))
        d = f.parent
        yt = json.loads((d / "youtube.json").read_text(encoding="utf-8")) if (d / "youtube.json").exists() else {}
        rec = {
            "time": datetime.now(IST).strftime("%Y-%m-%d %H:%M"),
            "trigger": trig,
            "kind": info.get("kind"),
            "title": info.get("title", ""),
            "person": info.get("person_en", ""),
            "series": info.get("series", ""),
            "episode": info.get("episode"),
            "seconds": info.get("seconds"),
            "release": ((d / "release.txt").read_text().strip() if (d / "release.txt").exists()
                        else os.environ.get("RELEASE_TAG", "")),
            "run_url": run_url,
            "video_id": yt.get("video_id", ""),
            "asked_privacy": yt.get("asked_privacy", ""),
            "privacy": yt.get("actual_privacy", ""),
            "upload_paused": os.environ.get("UPLOAD_PAUSED") == "1",
            "voice": info.get("voice_used", ""),
            "hook": info.get("hook", ""),
        }
        if info.get("voice_warn"):
            rec["voice_warn"] = "; ".join(info["voice_warn"])[:300]
        if yt.get("video_id"):
            rec["stage"] = "আপলোড হয়েছে"
        elif rec["upload_paused"]:
            rec["stage"] = "তৈরি হয়েছে (অটো পোস্ট বন্ধ ছিল)"
        else:
            rec["stage"] = "আপলোড ব্যর্থ"
            rec["error"] = reason_from(log_text)
        items.append(rec)
        print(json.dumps(rec, ensure_ascii=False, indent=1))
    save(items)


if __name__ == "__main__":
    main()
