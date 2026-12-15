"""Simulated frames of a plan (my own crop/zoom/caption drawing, NOT CapCut's render). One small sheet per build.
  python -I preview.py PLAN.json                       auto: just after each cut + one per caption (max 12) -> build/preview.jpg
  python -I preview.py PLAN.json t1 t2 ...             chosen output times in seconds
Each tile shows segment number, time and the caption's bottom edge in canvas px. Magenta guides: top 10% (platform UI)
and the top-third line. Grades are rough stand-ins: judge brightness in CapCut, not here."""
import sys, io, os, subprocess, json
import numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import capcut_build as B
from capcut_env import ffmpeg

def src_frame(spec, sg, t_out):
    if "image" in sg: return Image.open(spec.abspath(sg["image"])).convert("RGB")
    clip, t = (sg["freeze"]["clip"], sg["freeze"]["at"]) if "freeze" in sg else (sg["clip"], sg["in"] + (t_out - sg["t"]) * sg["speed"])
    r = subprocess.run([ffmpeg(), "-v", "error", "-ss", f"{t:.4f}", "-i", spec.abspath(spec.clips[clip]["video"]), "-frames:v", "1",
                        "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
    return Image.open(io.BytesIO(r.stdout)).convert("RGB")

def look(im, L):
    a = np.asarray(im).astype(np.float32) / 255; adj = L.get("adjust", {})
    sh = adj.get("shadow", 0)
    if sh > 0:
        l = a.mean(2, keepdims=True); g = np.where(l < 0.5, (np.maximum(l, 1e-4) ** (1 - 0.6 * sh)) / np.maximum(l, 1e-4), 1.0); a = a * np.minimum(g, 4.0)
    a = (a - 0.5) * (1 + adj.get("contrast", 0)) + 0.5
    m = a.mean(2, keepdims=True); a = m + (a - m) * (1 + adj.get("saturation", 0))
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))

def font_px(font, size):   # calibration from one measured export: CapCut size 15 Minecraft-style caption "Their poison." ~564 px wide
    for px in range(20, 300):
        if ImageFont.truetype(font, px).getlength("Their poison.") >= 564: break
    return px * size / 15

def caption(d, spec, it):
    C = spec.s.get("captions", {}); font = spec.abspath(it.get("font", C.get("font", ""))) or "arial.ttf"; size = it.get("size", C.get("size", 15))
    fp = font_px(font, size) * spec.cw / 1080; f = ImageFont.truetype(font, int(fp)); text = it["text"]; colours = it.get("colors", {})
    py = it.get("y_px", C.get("y_px", 400)); lines = text.split("\n"); pitch = fp * 1.05; top = py - pitch * len(lines) / 2; k = 0; bottom = 0
    sw = max(3, int(fp * C.get("stroke", 0.08) * 0.9))
    for i, ln in enumerate(lines):
        x = spec.cw / 2 - f.getlength(ln) / 2; y = top + pitch * (i + 0.5)
        for j, ch in enumerate(ln):
            col = it.get("color", C.get("color", "#FFFFFF"))
            for w, c in colours.items():
                if text.index(w) <= k + j < text.index(w) + len(w): col = c
            d.text((x, y), ch, font=f, fill=col, anchor="lm", stroke_width=sw, stroke_fill=C.get("stroke_color", "#000000")); x += f.getlength(ch)
        k += len(ln) + 1; bottom = max(bottom, d.textbbox((spec.cw / 2, y), ln, font=f, anchor="mm", stroke_width=sw)[3])
    return bottom

def render(spec, t):
    sg = [s for s in spec.segs if s["t"] <= t < s["t"] + s["dur"] - 1e-9 or s is spec.segs[-1]][0]
    im = src_frame(spec, sg, t); w, h = im.size
    s, cx, cy, _, _ = B.framing(spec, sg, t - sg["t"], w, h)
    fit = min(spec.cw / w, spec.ch / h); vw, vh = spec.cw / (s * fit), spec.ch / (s * fit)
    im = im.crop((round(cx * w - vw / 2), round(cy * h - vh / 2), round(cx * w + vw / 2), round(cy * h + vh / 2))).resize((spec.cw, spec.ch), Image.BILINEAR)
    if sg.get("look"): im = look(im, spec.s["looks"][sg["look"]])
    for fl in spec.s.get("flashes", []):
        a, b, pk = fl["at"] - fl.get("before", 0.05), fl["at"] + fl.get("after", 0.067), fl["at"]
        if a <= t < b: im = Image.blend(im, Image.new("RGB", im.size, "white"), fl.get("alpha", 0.9) * (1 - abs(t - pk) / ((pk - a) if t < pk else (b - pk))))
    d = ImageDraw.Draw(im); bottom = None
    for it in spec.s.get("captions", {}).get("items", []):
        if it["start"] <= t < it["end"]: bottom = caption(d, spec, it)
    for yy in (0.10, 1 / 3): d.line([(0, yy * spec.ch), (spec.cw, yy * spec.ch)], fill=(255, 0, 255), width=3)
    return sg["n"], im, bottom

def auto_times(spec, most=12):
    ts = [sg["t"] + min(0.15, sg["dur"] / 2) for sg in spec.segs]
    for it in spec.s.get("captions", {}).get("items", []):
        m = (it["start"] + it["end"]) / 2
        if not any(it["start"] <= t < it["end"] for t in ts): ts.append(m)
    ts = sorted(ts)
    if len(ts) > most: ts = [ts[round(i * (len(ts) - 1) / (most - 1))] for i in range(most)]
    return ts

if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    spec = B.Spec(sys.argv[1]); tiles = []; W = 240
    times = [float(x) for x in sys.argv[2:]] or auto_times(spec)
    out = os.path.join(spec.work, "preview.jpg"); os.makedirs(spec.work, exist_ok=True)
    for t in times:
        n, im, bot = render(spec, t); im = im.resize((W, int(W * spec.ch / spec.cw))); dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, W, 14], fill="black"); dr.text((2, 1), f"#{n} {t:.2f}s cap-bottom {int(bot) if bot else '-'}", fill="yellow"); tiles.append(im)
    th = tiles[0].size[1]; cols = min(6, len(tiles)); rows = (len(tiles) + cols - 1) // cols
    S = Image.new("RGB", (W * cols, th * rows)); [S.paste(t, ((i % cols) * W, (i // cols) * th)) for i, t in enumerate(tiles)]
    S.save(out, quality=85); print(out, "| times", " ".join(f"{t:.2f}" for t in times))
