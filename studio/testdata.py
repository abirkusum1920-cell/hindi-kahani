"""ইন্টারনেট ছাড়া পরীক্ষার জন্য নমুনা হিন্দি স্ক্রিপ্ট আর শব্দ (কোনো আসল মানুষের গল্প নয়)।"""
import subprocess


def fake_script(kind):
    scenes = [
        {"narration": "जेब में सिर्फ़ पचास रुपये, और आँखों में एक बहुत बड़ा सपना।", "on_screen": "सिर्फ़ ₹50!",
         "label": "", "mood": "mystery", "act": 1},
        {"narration": "छोटे से गाँव का एक लड़का, जिसने हार मानना कभी सीखा ही नहीं।", "on_screen": "संघर्ष की शुरुआत",
         "label": "AI चित्र", "mood": "emotional", "act": 2},
        {"narration": "और फिर एक फ़ैसले ने उसकी पूरी ज़िंदगी बदल दी।", "on_screen": "एक बड़ा मोड़",
         "label": "", "mood": "epic", "act": 4},
    ]
    if kind == "long":
        scenes = scenes * 2
    return {"title": "₹50 से करोड़ों तक", "scenes": scenes, "end_question": "आपकी ज़िंदगी का सबसे बड़ा फ़ैसला क्या था?",
            "thumbnail_text": "₹50 से करोड़ों तक!",
            "seo": {"title": "₹50 से करोड़ों तक — एक सच्ची कहानी (नमूना)", "description": "परीक्षा का विवरण।",
                    "hashtags": ["#HindiKahani"], "keywords": ["जीवनी"], "pinned_comment": "आपको यह कहानी कैसी लगी?"}}


def fake_voice(text, path):
    dur = max(1.5, len(text) / 14)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"sine=frequency=220:duration={dur:.2f}", "-af", "volume=0.2", str(path)], check=True)
    return dur
