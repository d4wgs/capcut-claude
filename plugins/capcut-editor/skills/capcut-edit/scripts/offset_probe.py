"""Help find the audio offset of a clip whose sound is a separate file (audio time = video time + offset).
  python -I offset_probe.py VIDEO AUDIO --event VIDEO_TIME [--guess OFFSET] [--window 1.5]
Prints the picture's motion energy per frame around VIDEO_TIME and the audio level around VIDEO_TIME + guess.
Match a sharp visual event (hit, spit, landing, burst) to the matching sharp sound; do it for 2 events if you can.
Whole-clip cross-correlation was tried and was noisy: match events instead."""
import sys, os, subprocess, argparse
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capcut_env import ffmpeg
ap = argparse.ArgumentParser(); ap.add_argument("video"); ap.add_argument("audio"); ap.add_argument("--event", type=float, required=True)
ap.add_argument("--guess", type=float, default=0.0); ap.add_argument("--window", type=float, default=1.5); a = ap.parse_args()
t0 = max(0, a.event - a.window / 2)
r = subprocess.run([ffmpeg(), "-v", "error", "-ss", f"{t0:.3f}", "-t", f"{a.window:.3f}", "-i", a.video, "-vf", "scale=96:-2,format=gray", "-f", "rawvideo", "-"], capture_output=True)
pr = subprocess.run([ffmpeg(), "-v", "error", "-ss", f"{t0:.3f}", "-i", a.video, "-frames:v", "1", "-vf", "scale=96:-2", "-f", "image2pipe", "-vcodec", "ppm", "-"], capture_output=True).stdout
h = int(pr.split(b"\n")[1].split()[1]); fr = np.frombuffer(r.stdout, np.uint8).reshape(-1, h, 96).astype(np.float32)
mot = np.abs(np.diff(fr, axis=0)).mean((1, 2)); fps = len(fr) / a.window
print("VIDEO motion (frame, time, energy):")
for i in range(len(mot)): print(f"  {t0 + (i + 1) / fps:7.3f}  {'#' * int(min(60, mot[i]))}")
SR = 48000; x = np.frombuffer(subprocess.run([ffmpeg(), "-v", "error", "-i", a.audio, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout, np.float32)
s0 = t0 + a.guess; seg = x[int(s0 * SR): int((s0 + a.window) * SR)]
print(f"AUDIO level (audio time, video time if offset={a.guess}):")
for k in range(0, len(seg) - 480, 480):
    lv = 20 * np.log10(np.sqrt((seg[k:k + 480] ** 2).mean()) + 1e-9)
    print(f"  {s0 + k / SR:7.3f} {t0 + k / SR:7.3f} {lv:6.1f} {'#' * int(max(0, lv + 60))}")
