"""তৈরি ভিডিও YouTube-এ পোস্ট করা।

ব্যবহার: python -m studio.publish out/<ফোল্ডার>
Privacy আসে YT_PRIVACY থেকে (ডিফল্ট public)। ফলাফল লেখা হয় <ফোল্ডার>/youtube.json-এ।
Short-এর সঙ্গে একই মানুষের বড় ভিডিও আগে পোস্ট হয়ে থাকলে, তার লিংক বর্ণনা আর কমেন্টে জুড়ে দেওয়া হয়।
"""
import json
import os
import sys
import time
from pathlib import Path

from studio import youtube


def summary(text):
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)


def sibling_long_url(d, info):
    """একই রানের বড় ভিডিওর YouTube লিংক (Short-এ 'পুরো কাহিনি' লিংক দিতে)"""
    for other in sorted(d.parent.glob("*-long-*")):
        try:
            oi = json.loads((other / "info.json").read_text(encoding="utf-8"))
            yt = json.loads((other / "youtube.json").read_text(encoding="utf-8"))
            if oi.get("person_en") == info.get("person_en") and yt.get("video_id"):
                return yt.get("url") or f"https://youtu.be/{yt['video_id']}"
        except Exception:
            continue
    return ""


def main(folder):
    d = Path(folder)
    info = json.loads((d / "info.json").read_text(encoding="utf-8"))
    privacy = (os.environ.get("YT_PRIVACY") or "public").strip().lower()
    if privacy not in ("public", "unlisted", "private"):
        privacy = "public"
    title = info["title"]
    desc = info.get("description") or ""
    tags = list(info.get("tags") or [])
    long_url = ""
    if info.get("kind") == "short":
        long_url = sibling_long_url(d, info)
        if long_url:
            desc = f"▶️ पूरी कहानी (पूरा वीडियो): {long_url}\n\n" + desc
        if "#shorts" not in (title + desc).lower():
            desc = desc.rstrip() + " #Shorts"
        tags = ["Shorts"] + tags
    tags = ["HINDI KAHANI", "हिंदी कहानी", "biography in hindi", "जीवनी"] + tags

    v = youtube.upload(d / "video.mp4", title, desc, tags, privacy=privacy,
                       ai_synthetic=info.get("ai_synthetic", False))
    result = {"video_id": v["id"], "url": v["url"], "asked_privacy": privacy}
    (d / "youtube.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        youtube.set_thumbnail(v["id"], d / "thumbnail.jpg")
        result["thumbnail"] = "ok"
    except youtube.YTError as e:
        result["thumbnail"] = f"হয়নি: {e}"[:300]
    pl_url = ""
    if info.get("series"):
        try:
            pid = youtube.series_playlist(info["series"])
            youtube.add_to_playlist(pid, v["id"])
            pl_url = f"https://www.youtube.com/playlist?list={pid}"
            result["playlist"] = pl_url
        except youtube.YTError as e:
            result["playlist"] = f"হয়নি: {e}"[:200]
    first = info.get("pinned_comment") or ""
    if info.get("end_question") and info["end_question"] not in first:
        first = (info["end_question"] + " 👇 कमेंट में बताइए!\n\n" + first).strip()
    if long_url:
        first += f"\n\n▶️ पूरी कहानी यहाँ देखें: {long_url}"
    if pl_url:
        first += f"\n\n📚 \"{info['series']}\" की सभी कहानियाँ: {pl_url}"
    first += "\n\n🔔 ऐसी ही सच्ची कहानियों के लिए HINDI KAHANI को फ़ॉलो करें!"
    try:
        youtube.post_comment(v["id"], first.strip())
        result["first_comment"] = "ok"
    except youtube.YTError as e:
        result["first_comment"] = f"হয়নি: {e}"[:300]

    time.sleep(20)
    st = (youtube.video_status(v["id"]) or {}).get("status", {})
    result["actual_privacy"] = st.get("privacyStatus")
    result["upload_status"] = st.get("uploadStatus")
    result["reject_reason"] = st.get("rejectionReason") or st.get("failureReason")
    (d / "youtube.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    kind_bn = "Short" if info.get("kind") == "short" else "বড় ভিডিও"
    lines = [f"### 📺 YouTube-এ আপলোড হয়েছে ({kind_bn}): {title}", f"লিংক: {v['url']}",
             f"অবস্থা: চাওয়া হয়েছিল **{privacy}**, এখন আছে **{result['actual_privacy']}**"]
    if privacy != "private" and result["actual_privacy"] == "private":
        lines.append("⚠️ Google এখনো এই অ্যাপকে যাচাই (Audit) করেনি, তাই ভিডিও Private-এ আটকে রাখা হয়েছে। "
                     "Audit পাস হলে পরের ভিডিওগুলো নিজে থেকেই Public হবে।")
    lines.append(f"থাম্বনেইল: {result['thumbnail']} · প্রথম কমেন্ট: {result.get('first_comment', '—')}"
                 f" · Playlist: {result.get('playlist', '—')}")
    summary("\n\n".join(lines))
    return result


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except youtube.YTError as e:
        summary(f"### ❌ YouTube আপলোড হয়নি\n{e}")
        sys.exit(1)
