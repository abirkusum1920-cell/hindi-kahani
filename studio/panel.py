"""নিয়ন্ত্রণ কেন্দ্রের তথ্য তৈরি: docs/panel/data.json

state/videos.json (প্রতিটা রানের রেকর্ড) + YouTube থেকে এখনকার অবস্থা ও ভিউ।
কোনো গোপন চাবি বা ব্যক্তিগত তথ্য এখানে লেখা হয় না।
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from studio import youtube

IST = timezone(timedelta(hours=5, minutes=30))
OUT = Path("docs/panel/data.json")
SLOTS = (16, 19)  # বিকেল ৪টা আর সন্ধ্যা ৭টা


def load(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def next_run(now):
    for h in SLOTS:
        t = now.replace(hour=h, minute=0, second=0, microsecond=0)
        if t > now:
            return t
    return (now + timedelta(days=1)).replace(hour=SLOTS[0], minute=0, second=0, microsecond=0)


def main():
    now = datetime.now(IST)
    runs = load("state/videos.json", [])
    control = load("state/control.json", {"auto_upload": True})
    data = {"updated": now.strftime("%Y-%m-%d %H:%M"), "auto_upload": control.get("auto_upload", True),
            "next_run": next_run(now).strftime("%Y-%m-%d %H:%M"), "channel": {}, "runs": []}

    ids = [r["video_id"] for r in runs if r.get("video_id")]
    stats = {}
    try:
        data["channel"] = youtube.my_channel()
        for i in range(0, len(ids), 50):
            j = youtube._check(youtube.requests.get(f"{youtube.API}/videos", headers=youtube._h(), timeout=30, params={
                "part": "status,statistics", "id": ",".join(ids[i:i + 50])}), "ভিডিও তথ্য")
            for it in j.get("items") or []:
                stats[it["id"]] = {"privacy": it["status"].get("privacyStatus"),
                                   "views": int(it["statistics"].get("viewCount", 0)),
                                   "likes": int(it["statistics"].get("likeCount", 0)),
                                   "comments": int(it["statistics"].get("commentCount", 0))}
    except youtube.YTError as e:
        data["yt_error"] = str(e)[:200]
        print("⚠️ YouTube থেকে তথ্য আনা গেল না:", e)

    for r in runs:
        r = dict(r)
        e = r.get("error") or ""
        if "JSONDecodeError" in e or "JSON" in e:
            r["error"] = "Gemini-র উত্তরের লেখা ভাঙা এসেছিল (এই সমস্যা পরে ঠিক করা হয়েছে)"
        elif "HTTP 429" in e or "সীমা" in e:
            r["error"] = "Google-এর ফ্রি সীমা সাময়িক শেষ ছিল — পরের রানে নিজে থেকেই চলবে"
        s = stats.get(r.get("video_id"))
        if s:
            r.update(s)
        elif r.get("video_id") and stats:
            r["privacy"] = "removed"  # YouTube-এ আর পাওয়া যাচ্ছে না
        data["runs"].append(r)
    data["runs"].reverse()  # নতুন আগে

    today = now.strftime("%Y-%m-%d")
    t = [r for r in data["runs"] if (r.get("time") or "").startswith(today)]
    data["today"] = {"made": sum(1 for r in t if r.get("title")),
                     "posted": sum(1 for r in t if r.get("video_id")),
                     "failed": sum(1 for r in t if not r.get("video_id") and not r.get("upload_paused"))}
    data["total_views"] = sum(r.get("views", 0) or 0 for r in data["runs"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✅ নিয়ন্ত্রণ কেন্দ্র হালনাগাদ: {len(data['runs'])}টা রেকর্ড, আজ পোস্ট {data['today']['posted']}টা")


if __name__ == "__main__":
    main()
