"""Contact sheet of RAW source frames with a 10% grid (find where things are before choosing zoom and caption spots).
  python -I sheet.py VIDEO OUT.jpg t1 t2 ...       chosen source times in seconds
  python -I sheet.py VIDEO OUT.jpg auto [N]        N evenly spaced frames (default 12); also prints length, size, fps
Grid lines every 0.1 of width/height; magenta = centre lines. Write OUT only to a temporary folder."""
import sys, io, os, subprocess, json
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capcut_env import ffmpeg, ffprobe
if len(sys.argv) < 4: sys.exit(__doc__)
video, out = sys.argv[1], sys.argv[2]
if sys.argv[3] == "auto":
    n = int(sys.argv[4]) if len(sys.argv) > 4 else 12
    j = json.loads(subprocess.run([ffprobe(), "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate:format=duration",
                                   "-of", "json", video], capture_output=True, text=True, check=True).stdout)
    dur = float(j["format"]["duration"]); st = j["streams"][0]; a, b = st["r_frame_rate"].split("/")
    print(f"length {dur:.2f}s | {st['width']}x{st['height']} | {float(a) / float(b):.2f} fps")
    ts = [round(dur * (i + 0.5) / n, 2) for i in range(n)]
else:
    ts = [float(x) for x in sys.argv[3:]]
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
tiles = []
for t in ts:
    r = subprocess.run([ffmpeg(), "-v", "error", "-ss", f"{t:.4f}", "-i", video, "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
    im = Image.open(io.BytesIO(r.stdout)).convert("RGB"); W = 270; H = int(W * im.size[1] / im.size[0]); im = im.resize((W, H)); d = ImageDraw.Draw(im)
    for k in range(1, 10):
        c = (255, 0, 255) if k == 5 else (90, 90, 90); d.line([(W * k / 10, 0), (W * k / 10, H)], fill=c); d.line([(0, H * k / 10), (W, H * k / 10)], fill=c)
    d.rectangle([0, 0, 60, 12], fill="black"); d.text((2, 1), f"{t:.2f}", fill="yellow"); tiles.append(im)
W, H = tiles[0].size; cols = min(6, len(tiles)); rows = (len(tiles) + cols - 1) // cols
S = Image.new("RGB", (W * cols, H * rows)); [S.paste(t, ((i % cols) * W, (i // cols) * H)) for i, t in enumerate(tiles)]
S.save(out, quality=85); print(out)
