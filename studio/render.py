"""এডিটিং — দৃশ্য, লেখা, সাবটাইটেল, কণ্ঠ আর মিউজিক জুড়ে MP4 তৈরি।"""
import os
import re
import subprocess
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

from . import config

YELLOW = (255, 206, 92)
WHITE = (255, 255, 255)
CYAN = (51, 225, 255)


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError("ffmpeg ব্যর্থ:\n" + " ".join(map(str, cmd))[:600] + "\n" + p.stderr[-1500:])
    return p


@lru_cache(None)
def font_path(bold=True):
    for name in (["Noto Sans Devanagari:bold", "Noto Sans Devanagari UI:bold"] if bold else
                 ["Noto Sans Devanagari", "Noto Sans Devanagari UI"]):
        try:
            f = subprocess.run(["fc-match", "-f", "%{file}", name], capture_output=True, text=True).stdout
            if f and "Devanagari" in f:
                return f
        except FileNotFoundError:
            pass
    for f in ["/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
              "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf", "/usr/share/fonts/truetype/freefont/FreeSans.ttf"]:
        if os.path.exists(f):
            return f
    raise RuntimeError("হিন্দি (দেবনাগরী) ফন্ট পাওয়া যায়নি")


@lru_cache(None)
def latin_font_path(bold=True):
    names = ["Noto Sans:bold", "DejaVu Sans:bold"] if bold else ["Noto Sans", "DejaVu Sans"]
    for name in names:
        try:
            f = subprocess.run(["fc-match", "-f", "%{file}", name], capture_output=True, text=True).stdout
            if f and os.path.exists(f) and "Devanagari" not in f:
                return f
        except FileNotFoundError:
            pass
    return font_path(bold)


EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200d]+")


def clean(text):
    """ইমোজি বাদ (ফন্টে নেই), অতিরিক্ত ফাঁকা জায়গা বাদ।"""
    return re.sub(r"\s+", " ", EMOJI_RE.sub("", text or "")).strip()


def is_bn(ch):
    """দেবনাগরী (হিন্দি) অক্ষর কি না — নাম পুরোনো রাখা হয়েছে"""
    o = ord(ch)
    return 0x0900 <= o <= 0x097F or 0xA8E0 <= o <= 0xA8FF or o in (0x200c, 0x200d)


def runs(text):
    """লেখাকে বাংলা আর ইংরেজি টুকরোয় ভাগ করে: [(টুকরো, বাংলা?), ...]"""
    out = []
    for ch in text:
        if ch in " ,.!?;:-'\"()" and out:
            out[-1][0] += ch
            continue
        b = is_bn(ch)
        if out and out[-1][1] == b:
            out[-1][0] += ch
        else:
            out.append([ch, b])
    return [(t, b) for t, b in out]


def mixed_len(d, text, fnt):
    lf = font_latin(fnt.size)
    return sum(d.textlength(t, font=fnt if b else lf) for t, b in runs(text))


def draw_mixed(d, xy, text, fnt, fill, stroke, align="center"):
    """বাংলা আর ইংরেজি মেশানো লেখা — দুই ফন্টে, একই লাইনে।"""
    lf = font_latin(fnt.size)
    x, y = xy
    if align == "center":
        x -= mixed_len(d, text, fnt) / 2
    base = y + fnt.getmetrics()[0]
    for t, b in runs(text):
        f = fnt if b else lf
        d.text((x, base), t, font=f, fill=fill, anchor="ls", stroke_width=stroke, stroke_fill=(0, 0, 0))
        x += d.textlength(t, font=f)


def check_text_engine():
    ok = features.check("raqm")
    print(f"  [লেখা] হিন্দি যুক্তাক্ষর ইঞ্জিন (raqm): {'চালু ✓' if ok else 'নেই ✗ — যুক্তাক্ষর ভাঙতে পারে'}")
    print(f"  [লেখা] ফন্ট: {font_path(True)}")
    return ok


@lru_cache(None)
def font(size, bold=True):
    kw = {"layout_engine": ImageFont.Layout.RAQM} if features.check("raqm") else {}
    return ImageFont.truetype(font_path(bold), size, **kw)


@lru_cache(None)
def font_latin(size, bold=True):
    return ImageFont.truetype(latin_font_path(bold), size)


def wrap(draw, text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if mixed_len(draw, t, fnt) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def soft_text(img, lines_xy, fnt, fill, align="center"):
    """বাক্স/দাগ ছাড়া লেখা: পেছনে শুধু নরম ঝাপসা ছায়া, যাতে যেকোনো ছবিতে পড়া যায়।"""
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    r = max(2, fnt.size // 9)
    for (x, y), t in lines_xy:
        draw_mixed(sd, (x, y), t, fnt, (0, 0, 0, 255), r, align=align)
    sh = sh.filter(ImageFilter.GaussianBlur(max(3, fnt.size // 7)))
    img.alpha_composite(sh)
    img.alpha_composite(sh)
    d = ImageDraw.Draw(img)
    for (x, y), t in lines_xy:
        draw_mixed(d, (x, y), t, fnt, fill, 0, align=align)


def draw_block_soft(img, text, fnt, center_x, top, max_w, fill, line_gap=1.22):
    d = ImageDraw.Draw(img)
    lines = wrap(d, clean(text), fnt, max_w)
    lh = int(fnt.size * line_gap)
    soft_text(img, [((center_x, top + i * lh), l) for i, l in enumerate(lines)], fnt, fill)
    return top + lh * len(lines)


def draw_block(img, text, fnt, center_x, top, max_w, fill, stroke=6, box=None, line_gap=1.22):
    d = ImageDraw.Draw(img)
    lines = wrap(d, clean(text), fnt, max_w)
    lh = int(fnt.size * line_gap)
    if box:
        wmax = max(mixed_len(d, l, fnt) for l in lines) if lines else 0
        pad = int(fnt.size * 0.35)
        d.rounded_rectangle([center_x - wmax / 2 - pad, top - pad * 0.6,
                             center_x + wmax / 2 + pad, top + lh * len(lines) + pad * 0.4],
                            radius=pad, fill=box)
    y = top
    for l in lines:
        draw_mixed(d, (center_x, y), l, fnt, fill, stroke)
        y += lh
    return y


@lru_cache(None)
def logo(size):
    p = config.ASSETS / "logo.png"
    im = Image.open(p).convert("RGBA").resize((size, size))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size, size], fill=255)
    im.putalpha(mask)
    return im


def gradient_layer(w, h, kind):
    g = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(g)
    if kind == "short":
        for y in range(0, 620):
            d.line([(0, y), (w, y)], fill=(0, 0, 0, int(150 * (1 - y / 620))))
        for y in range(1250, h):
            d.line([(0, y), (w, y)], fill=(0, 0, 0, int(120 * (y - 1250) / (h - 1250))))
    else:
        for y in range(0, 260):
            d.line([(0, y), (w, y)], fill=(0, 0, 0, int(140 * (1 - y / 260))))
        for y in range(760, h):
            d.line([(0, y), (w, y)], fill=(0, 0, 0, int(170 * (y - 760) / (h - 760))))
    return g


def overlay_png(path, kind, on_screen, sub, label):
    """পর্দার লেখা — YouTube Shorts আর Facebook Reels দুটোর 'নিরাপদ এলাকা' মেনে, বাক্স/দাগ ছাড়া।"""
    f = config.FORMATS[kind]
    w, h = f["w"], f["h"]
    img = gradient_layer(w, h, kind)
    d = ImageDraw.Draw(img)
    if kind == "short":
        # ওপরের ১৭৬px-এ প্ল্যাটফর্মের চিহ্ন; ডানদিকে ~১৮০px-এ বোতামের সারি; নিচের ~৩৫%-এ নাম/লেখা
        lg = logo(64)
        img.alpha_composite(lg, (44, 214))
        soft_text(img, [((122, 222), config.CHANNEL_HANDLE)], font(36), WHITE, align="left")
        if label:
            fl = font(38)
            label = clean(label)
            soft_text(img, [((w - 60 - mixed_len(d, label, fl), 222), label)], fl, CYAN, align="left")
        if on_screen:
            draw_block_soft(img, on_screen, font(90), w // 2, 320, w - 170, YELLOW)
        if sub:
            draw_block_soft(img, sub, font(66), 500, 850, 680, WHITE)
    else:
        if on_screen:
            draw_block_soft(img, on_screen, font(68), w // 2, 60, w - 400, YELLOW)
        if sub:
            draw_block_soft(img, sub, font(50), w // 2, 900, w - 360, WHITE)
        img.alpha_composite(logo(70), (40, 30))
        if label:
            fl = font(34)
            label = clean(label)
            soft_text(img, [((w - 60 - mixed_len(d, label, fl), 44), label)], fl, CYAN, align="left")
    img.save(path)
    return path


def badge_png(path, kind, text, where="top"):
    """সিরিজ-পর্বের নাম (সাবটাইটেলের ওপরে) বা ফলো করার আহ্বান (সাবটাইটেলের নিচে) — বাক্স ছাড়া।"""
    f = config.FORMATS[kind]
    w, h = f["w"], f["h"]
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    text = clean(text)
    if where == "top":
        fs = font(44 if kind == "short" else 36)
        y = 772 if kind == "short" else 150
        color = YELLOW
    else:
        fs = font(48 if kind == "short" else 44)
        y = 1050 if kind == "short" else 820
        color = (255, 214, 64)
    soft_text(img, [((500 if kind == "short" else w / 2, y), text)], fs, color)
    img.save(path)
    return path


def split_subs(text, kind):
    """কথাকে ছোট ছোট সাবটাইটেল টুকরোয় ভাগ করে।"""
    max_words = 5 if kind == "short" else 8
    parts = [p.strip() for p in re.split(r"(?<=[।!?,;:])\s+", text) if p.strip()]
    chunks = []
    for p in parts:
        ws = p.split()
        n = max(1, -(-len(ws) // max_words))
        size = -(-len(ws) // n)
        for i in range(0, len(ws), size):
            chunks.append(" ".join(ws[i:i + size]))
    return chunks or [text]


def time_subs(chunks, speech_dur, start_pad=0.05):
    total = sum(max(1, len(c)) for c in chunks)
    t, out = start_pad, []
    for c in chunks:
        dur = speech_dur * max(1, len(c)) / total
        out.append((c, t, t + dur))
        t += dur
    return out


def scene_clip(src, src_kind, dur, kind, overlays, out_path, idx):
    """একটা দৃশ্যের ভিডিও (শব্দ ছাড়া)। overlays = [(png, start, end), ...]"""
    f = config.FORMATS[kind]
    w, h, fps = f["w"], f["h"], config.FPS
    frames = int(round(dur * fps))
    if src_kind == "video":
        base = (f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps={fps},"
                f"trim=duration={dur:.3f},setpts=PTS-STARTPTS,eq=saturation=1.08:contrast=1.04")
        inputs = ["-stream_loop", "-1", "-i", str(src)]
    else:
        zin = idx % 2 == 0  # পালা করে জুম-ইন / জুম-আউট
        z = f"'min(1.0+0.12*on/{frames},1.12)'" if zin else f"'max(1.12-0.12*on/{frames},1.0)'"
        base = (f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,crop={w * 2}:{h * 2},"
                f"zoompan=z={z}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps={fps},"
                f"setsar=1,trim=duration={dur:.3f},setpts=PTS-STARTPTS")
        inputs = ["-i", str(src)]
    chain = f"[0:v]{base},fade=t=in:st=0:d=0.18[b0]"
    last = "b0"
    for i, (png, a, b) in enumerate(overlays, start=1):
        inputs += ["-i", str(png)]
        chain += f";[{last}][{i}:v]overlay=0:0:enable='between(t,{a:.3f},{b:.3f})'[b{i}]"
        last = f"b{i}"
    tmp = str(out_path) + ".tmp.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", chain, "-map", f"[{last}]",
         "-t", f"{dur:.3f}", "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", "-an", tmp])
    os.replace(tmp, out_path)
    return out_path


def build_audio(voice_files, durations, music_path, out_path, workdir):
    padded = []
    for i, (vf, d) in enumerate(zip(voice_files, durations)):
        p = workdir / f"a{i:02d}.wav"
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(vf), "-af", f"apad=whole_dur={d:.3f}",
             "-t", f"{d:.3f}", "-ar", "44100", "-ac", "2", str(p)])
        padded.append(p)
    lst = workdir / "voice_list.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in padded))
    voice = workdir / "voice.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(voice)])
    # মিউজিক কণ্ঠের নিচে নিচু থাকবে (ducking), শেষে জোর সমান করা
    # মিউজিক জোরালো কিন্তু কথার নিচে: কথা চলার সময় আরও নেমে যায়
    fc = ("[0:a]asplit=2[v][sc];[1:a]volume=0.45[m];"
          "[m][sc]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=380:makeup=1[md];"
          "[v][md]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[out]")
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(voice), "-stream_loop", "-1", "-i", str(music_path),
         "-filter_complex", fc, "-map", "[out]", "-ar", "44100", "-c:a", "aac", "-b:a", "192k", str(out_path)])
    return out_path


def concat_video(clips, audio, out_path, workdir):
    lst = workdir / "clips.txt"
    lst.write_text("".join(f"file '{c.name}'\n" for c in clips))
    silent = workdir / "video_silent.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(silent)])
    tmp = str(out_path) + ".tmp.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(audio), "-map", "0:v", "-map", "1:a",
         "-c:v", "copy", "-c:a", "copy", "-shortest", "-movflags", "+faststart", tmp])
    os.replace(tmp, out_path)
    return out_path


def srt_time(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def thumbnail_vertical(src_frame, text, out_path):
    """Shorts-এর জন্য খাড়া থাম্বনেইল (1080x1920): ছবি + মাঝখানে বড় শিরোনাম, পুরোটা পড়া যায়।"""
    W, H = 1080, 1920
    im = Image.open(src_frame).convert("RGB")
    r = max(W / im.width, H / im.height)
    im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1))
    left, top = (im.width - W) // 2, (im.height - H) // 2
    im = im.crop((left, top, left + W, top + H)).convert("RGBA")
    d0 = ImageDraw.Draw(im)
    size = 150
    fnt = font(size)
    text = clean(text)
    lines = wrap(d0, text, fnt, 900)
    while len(lines) > 4 and size > 90:
        size -= 10
        fnt = font(size)
        lines = wrap(d0, text, fnt, 900)
    block = len(lines) * size * 1.25
    y0 = int((H - block) / 2)
    # লেখার পিছনে গাঢ় নরম পটি, যাতে যেকোনো ছবিতে স্পষ্ট পড়া যায়
    band = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    pad = 70
    for yy in range(max(0, y0 - pad * 2), min(H, int(y0 + block + pad * 2))):
        dist = min(yy - (y0 - pad * 2), (y0 + block + pad * 2) - yy)
        a = int(185 * min(1, dist / (pad * 1.5)))
        bd.line([(0, yy), (W, yy)], fill=(20, 12, 6, a))
    im.alpha_composite(band)
    d = ImageDraw.Draw(im)
    y = y0
    for i, l in enumerate(lines):
        draw_mixed(d, (W / 2, y), l, fnt, YELLOW if i % 2 == 0 else WHITE, 12)
        y += size * 1.25
    im.alpha_composite(logo(170), ((W - 170) // 2, 150))
    hfnt = font(52)
    tag = f"{config.CHANNEL_NAME} · {config.CHANNEL_HANDLE}"
    draw_mixed(d, (W / 2, H - 260), tag, hfnt, WHITE, 6)
    im.convert("RGB").save(out_path, quality=92)
    return out_path


def thumbnail(src_frame, text, out_path, vertical=False):
    if vertical:
        return thumbnail_vertical(src_frame, text, out_path)
    W, H = 1280, 720
    im = Image.open(src_frame).convert("RGB")
    r = max(W / im.width, H / im.height)
    im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1))
    left, top = (im.width - W) // 2, (im.height - H) // 2
    im = im.crop((left, top, left + W, top + H)).convert("RGBA")
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for x in range(W):
        sd.line([(x, 0), (x, H)], fill=(18, 10, 4, int(210 * max(0, 1 - x / (W * 0.75)))))
    im.alpha_composite(shade)
    d = ImageDraw.Draw(im)
    size = 120
    fnt = font(size)
    text = clean(text)
    lines = wrap(d, text, fnt, 760)
    while len(lines) > 3 and size > 70:
        size -= 10
        fnt = font(size)
        lines = wrap(d, text, fnt, 760)
    y = (H - len(lines) * size * 1.2) / 2
    for i, l in enumerate(lines):
        draw_mixed(d, (60, y), l, fnt, YELLOW if i % 2 == 0 else WHITE, 10, align="left")
        y += size * 1.2
    im.alpha_composite(logo(130), (W - 160, 30))
    im.convert("RGB").save(out_path, quality=92)
    return out_path
