"""একটা ভিডিও সরিয়ে দেওয়া: YouTube-এ Private করা (মোছা হয় না, পরে আবার Public করা যায়)।
ব্যবহার: YT_ID=<ভিডিও ID বা লিংক> python -m studio.hide   (YT_PRIVACY=public দিলে আবার দেখানো যায়)"""
import os
import re
import sys

from studio import youtube


def vid_id(s):
    s = (s or "").strip()
    m = re.search(r"(?:youtu\.be/|v=|shorts/)([\w-]{11})", s)
    return m.group(1) if m else s


def summary(text):
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)


def main():
    v = vid_id(os.environ.get("YT_ID"))
    want = (os.environ.get("YT_PRIVACY") or "private").strip().lower()
    if want not in ("private", "public", "unlisted"):
        want = "private"
    if not re.fullmatch(r"[\w-]{11}", v or ""):
        summary("### ❌ ভিডিও ID ঠিক নেই — নিয়ন্ত্রণ কেন্দ্র থেকে ID কপি করে দিন")
        sys.exit(1)
    cur = youtube.video_status(v)
    if not cur:
        summary(f"### ❌ এই চ্যানেলে `{v}` ভিডিওটা পাওয়া যায়নি")
        sys.exit(1)
    st = cur["status"]
    st["privacyStatus"] = want
    body = {"id": v, "status": {k: st[k] for k in ("privacyStatus", "selfDeclaredMadeForKids", "embeddable",
                                                   "license", "publicStatsViewable", "containsSyntheticMedia")
                                if k in st}}
    youtube._check(youtube.requests.put(f"{youtube.API}/videos", headers=youtube._h({"Content-Type": "application/json"}),
                                        params={"part": "status"}, json=body, timeout=30), "ভিডিওর অবস্থা বদল")
    word = {"private": "সরানো হয়েছে (Private)", "public": "আবার দেখানো হচ্ছে (Public)", "unlisted": "Unlisted করা হয়েছে"}[want]
    summary(f"### ✅ {cur['snippet']['title']}\nভিডিওটা {word}। মোছা হয়নি — দরকার হলে আবার বদলানো যাবে।")


if __name__ == "__main__":
    main()
