"""HINDI KAHANI — সাধারণ সেটিংস।
চ্যানেলের সব কন্টেন্ট হিন্দিতে; মালিকের জন্য লগ/বার্তা বাংলায়।"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
OUT = ROOT / "out"

CHANNEL_NAME = "HINDI KAHANI"
CHANNEL_HANDLE = "@LifeKahaniHindi"
CHANNEL_TAGLINE = "हर ज़िंदगी, एक कहानी"
LANG = "hi"

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY", "").strip()
PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "").strip()

# Gemini মডেল — প্রথমটা না চললে পরেরটা চেষ্টা করবে
GEMINI_MODELS = [m.strip() for m in os.environ.get(
    "GEMINI_MODELS", "gemini-flash-latest,gemini-3.5-flash,gemini-flash-lite-latest,gemini-3.5-flash-lite").split(",") if m.strip()]

# হিন্দি কণ্ঠ: আগে Gemini-TTS (Charon), না চললে Microsoft Edge-এর ফ্রি হিন্দি কণ্ঠ
MALE_VOICE = os.environ.get("MALE_VOICE", "Charon").strip() or "Charon"
VOICES = {
    "male": [("gemini", MALE_VOICE), ("edge", "hi-IN-MadhurNeural")],
    "female": [("gemini", "Kore"), ("edge", "hi-IN-SwaraNeural")],
}

FPS = 30
FORMATS = {
    # Short: খাড়া, বড় ভিডিওর গল্পের ছোট রূপ
    "short": {"w": 1080, "h": 1920, "min_sec": 50, "max_sec": 75, "scenes": "6 से 9",
              "words": "105 से 130 (अंत की फ़ॉलो वाली लाइन अलग से जुड़ेगी)"},
    # বড় ভিডিও: চওড়া, ১০–১২ মিনিট দিয়ে শুরু (পরে LONG_MINUTES বাড়িয়ে ২০ পর্যন্ত)
    "long": {"w": 1920, "h": 1080, "min_sec": 600, "max_sec": 780, "scenes": "40 से 55",
             "words": "1450 से 1800"},
}
SHORT_MAX_SEC = 88  # Short কখনো ৯০ সেকেন্ড ছাড়াবে না (Facebook Reel/Shorts সীমা)
LONG_MIN_WORDS = int(os.environ.get("LONG_MIN_WORDS", "1400"))
LONG_MAX_WORDS = int(os.environ.get("LONG_MAX_WORDS", "1900"))

# জীবনীর ধরন (বিভাগ) — প্রতিটার নিজের সিরিজ/প্লেলিস্ট
CATEGORIES = {
    "rise": "बिज़नेस — ज़ीरो से अरबपति: बहुत साधारण या गरीब शुरुआत से बड़ा बिज़नेस खड़ा करने वाले उद्यमी (दुनिया भर से)",
    "fall": "बिज़नेस — अमीरी से गरीबी: जो बहुत अमीर या सफल थे, फिर सब कुछ खो बैठे — कौन-सी गलतियाँ हुईं (सिर्फ़ प्रमाणित तथ्य)",
    "sports": "खेल के सितारे: क्रिकेट, फ़ुटबॉल, ओलंपिक आदि के खिलाड़ी — संघर्ष से शिखर तक",
    "film": "फ़िल्मी सितारे: अभिनेता/अभिनेत्रियाँ (भारत और दुनिया) — संघर्ष, सफलता, उतार-चढ़ाव",
    "science": "महान वैज्ञानिक: खोजें, संघर्ष, असफलताएँ और दुनिया पर असर",
    "leader": "नेता और ऐतिहासिक व्यक्तित्व: राजनीतिक/सामाजिक नेता — पूरी जीवन-यात्रा, निष्पक्ष और संतुलित",
}
SERIES = {
    "rise": "ज़ीरो से अरबपति",
    "fall": "अमीरी से गरीबी",
    "sports": "खेल के सितारे",
    "film": "फ़िल्मी सितारे",
    "science": "महान वैज्ञानिक",
    "leader": "महान नेता",
}
# রোজ দুটো ভিডিও; এই ক্রমে পালা করে বিভাগ বদলায় (ব্যবসা সবচেয়ে বেশি — বেশি আয়ের বিষয়)
ROTATION = ["rise", "sports", "fall", "film", "rise", "science", "fall", "sports", "rise", "leader",
            "fall", "film", "rise", "science"]

TRUSTED_SOURCES = ("Britannica, Forbes, Bloomberg, Reuters, BBC, The Hindu, Indian Express, Economic Times, "
                   "Nobel Prize (nobelprize.org), company annual reports/official sites, official biographies, "
                   "ESPN/ICC/Olympics.com (for sports), IMDb (only for film credits), Wikipedia (cross-checked)")
