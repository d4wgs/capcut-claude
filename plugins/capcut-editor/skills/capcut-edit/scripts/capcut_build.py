"""Build a CapCut project from an edit plan (JSON). See references/plan-example.md for the plan format.

  python -I capcut_build.py build   PLAN.json          build JSON + audio into the plan's build folder, run every check (no CapCut write)
  python -I capcut_build.py diff    PLAN.json          did anyone edit the project in CapCut since the last install?
  python -I capcut_build.py install PLAN.json [--force] write the last build into the project (CapCut must be closed)

Reads original media only; every new file goes to the build folder next to the plan. A new project must first be copied
from the base project (copy_draft.ps1). install overwrites only files that already exist in the project, backs up first,
refuses while CapCut is open, and refuses if the project was edited by hand since the last install (unless --force)."""
import json, copy, uuid, subprocess, os, sys, hashlib, wave, re, glob, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capcut_env import capcut_dir, drafts_root, ffmpeg, ffprobe, capcut_running, get as setting

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(HERE, "..", "assets", "templates_capcut.json")
SR = 48000
HSL_TYPES = {"red": (1, "#FFE64444"), "orange": (2, "#FFE69444"), "yellow": (3, "#FFF2F224")}   # only these are verified
ADJUST_OK = {"contrast", "saturation", "sharpen", "highlight", "shadow", "temperature", "tone"}  # seen working in drafts

# ---------------------------------------------------------------- spec
class Spec:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.s = json.load(open(path, encoding="utf-8-sig"))
        s = self.s
        self.fps = s.get("fps", 60); self.cw, self.ch = s.get("canvas", [1080, 1920])
        self.dir = os.path.dirname(self.path)
        self.media = s.get("media_dir") or self.dir
        self.work = s.get("work_dir") or os.path.join(self.dir, "build")
        self.draft = s["draft"]; self.draft_dir = os.path.join(drafts_root(), self.draft)
        self.new_project = not os.path.exists(os.path.join(self.draft_dir, "draft_content.json"))
        self.base_dir = os.path.join(drafts_root(), setting("base_project", "")) if self.new_project else self.draft_dir
        self.clips = s.get("clips", {})
        self.segs = self._place(s["segments"])
        self.total = self.segs[-1]["t"] + self.segs[-1]["dur"]
    def abspath(self, p):
        """Relative names are looked up in: clip folder, cleared-sounds folder, fonts folder, Windows fonts, plan folder."""
        if not p or os.path.isabs(p): return p
        for d in (self.media, setting("sounds_dir"), setting("fonts_dir"), os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"), self.dir):
            if d and os.path.exists(os.path.join(d, p)): return os.path.join(d, p)
        return os.path.join(self.media, p)
    def us(self, t): return int(round(round(t * self.fps) * 1_000_000 / self.fps))
    def _place(self, segs):
        t, out = 0.0, []
        for i, sg in enumerate(segs):
            sg = dict(sg); sg["n"] = i + 1; sg["t"] = t
            if "freeze" in sg or "image" in sg:
                sg["dur"] = sg["dur"]
            else:
                sg["speed"] = sg.get("speed", 1.0); sg["dur"] = (sg["out"] - sg["in"]) / sg["speed"]
            out.append(sg); t += sg["dur"]
        return out

def inside(p, d): return bool(d) and os.path.normcase(os.path.abspath(p)).startswith(os.path.normcase(os.path.abspath(d)) + os.sep)

def probe(path):
    r = subprocess.run([ffprobe(), "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                        "-of", "json", path], capture_output=True, text=True, check=True)
    j = json.loads(r.stdout); st = j["streams"][0]
    return st["width"], st["height"], float(j["format"]["duration"])

# ---------------------------------------------------------------- framing
def interp(samples, t):
    samples = sorted(samples, key=lambda x: x[0])
    if t <= samples[0][0]: return list(samples[0][1:])
    for a, b in zip(samples, samples[1:]):
        if a[0] <= t <= b[0]:
            f = 0 if b[0] == a[0] else (t - a[0]) / (b[0] - a[0])
            return [a[k] + (b[k] - a[k]) * f for k in range(1, len(a))]
    return list(samples[-1][1:])

def punch_mult(punches, t, rise=0.05, back=0.30):
    m = 1.0
    for p in punches:
        t0, g = p[0], p[1]; r = p[2] if len(p) > 2 else rise; bk = p[3] if len(p) > 3 else back
        m *= 1 + g * float(np.interp(t, [t0, t0 + r, t0 + r + bk / 3, t0 + r + 2 * bk / 3, t0 + r + bk], [0, 1, 0.45, 0.15, 0], left=0, right=0))
    return m

def frame_times(sg):
    ts = {0.0, sg["dur"]} | {x[0] for x in sg.get("scale", [])} | {x[0] for x in sg.get("center", [])}
    for p in sg.get("punch", []):
        r = p[2] if len(p) > 2 else 0.05; bk = p[3] if len(p) > 3 else 0.30
        ts |= {p[0], p[0] + r, p[0] + r + bk / 3, p[0] + r + 2 * bk / 3, p[0] + r + bk}
    return sorted(t for t in ts if 0 <= t <= sg["dur"] + 1e-9)

def framing(spec, sg, t, sw, sh):
    """-> (scale, cx, cy, posX, posY). cx/cy = source point (0..1) to centre; clamped so no black edges show."""
    base = interp(sg.get("scale", [[0, 1.0]]), t)[0] * (1 + sg.get("push", 0.0) * t / max(sg["dur"], 1e-9))
    s = base * punch_mult(sg.get("punch", []), t)
    cx, cy = interp(sg.get("center", [[0, 0.5, 0.5]]), t)
    fit = min(spec.cw / sw, spec.ch / sh); dw, dh = s * fit * sw, s * fit * sh     # displayed size in canvas px
    lo_x, lo_y = min(0.5, 0.5 * spec.cw / dw), min(0.5, 0.5 * spec.ch / dh)
    cx, cy = min(max(cx, lo_x), 1 - lo_x), min(max(cy, lo_y), 1 - lo_y)
    return s, cx, cy, -(cx - 0.5) * dw / (spec.cw / 2), (cy - 0.5) * dh / (spec.ch / 2)

# ---------------------------------------------------------------- audio
_DEC = {}
def decode(p, a=0.0, d=None):
    if p not in _DEC:
        r = subprocess.run([ffmpeg(), "-v", "error", "-i", p, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True)
        _DEC[p] = np.frombuffer(r.stdout, np.float32).reshape(-1, 2).astype(np.float64)
    x = _DEC[p]; i = int(round(a * SR)); return x[i:] if d is None else x[i:i + int(round(d * SR))]
def db(x): return 20 * np.log10(max(float(x), 1e-12))
def fade(x, ms):
    k = min(int(ms / 1000 * SR), len(x) // 2); x = x.copy()
    if k > 0: x[:k] *= np.linspace(0, 1, k)[:, None]; x[-k:] *= np.linspace(1, 0, k)[:, None]
    return x
def first_beat(p):
    x = decode(p, 0, 5.0).mean(1); return max(0.0, int(np.argmax(np.abs(x) > 10 ** (-40 / 20))) / SR - 0.002)
def write_wav(p, x):
    with wave.open(p, "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR); wf.writeframes((np.clip(x, -1, 1) * 32767).round().astype("<i2").tobytes())
def read_wav(p):
    with wave.open(p) as wf: return np.frombuffer(wf.readframes(wf.getnframes()), "<i2").reshape(-1, 2) / 32767
def lufs(path):
    r = subprocess.run([ffmpeg(), "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    t = r.stderr[r.stderr.rfind("Summary:"):]
    return float(re.search(r"I:\s+(-?[\d.]+) LUFS", t).group(1)), float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", t).group(1))
def oversampled_peak(y):
    out = np.zeros(len(y))
    for c in range(2):
        u = np.fft.irfft(np.fft.rfft(y[:, c]), n=len(y) * 4) * 4; out = np.maximum(out, np.abs(u).reshape(-1, 4).max(1))
    return out
def limiter_gain(y, ceil_db, la_ms=5, rel_ms=120):
    r = np.minimum(1.0, 10 ** (ceil_db / 20) / np.maximum(oversampled_peak(y), 1e-12))
    L = int(la_ms / 1000 * SR); n = len(r)
    m = np.min(np.lib.stride_tricks.sliding_window_view(np.concatenate([r, np.ones(L)]), L)[:n], axis=1)
    k = 1 - np.exp(-1 / (rel_ms / 1000 * SR)); g = np.empty(n); s = 1.0
    for i in range(n):
        s = m[i] if m[i] < s else s + (1 - s) * k; g[i] = s
    cs = np.concatenate([[0], np.cumsum(np.concatenate([np.full(L - 1, g[0]), g]))])
    return (cs[L:] - cs[:-L])[:n] / L

def pieces(spec):
    """Everything audible, at nominal level, on the output timeline."""
    A = spec.s.get("audio", {}); P = []; warn = []; H = 0.1
    def cleared(f):
        if not os.path.exists(f): sys.exit(f"ABORT: sound file not found: {f}")
        if not (inside(f, setting("sounds_dir")) or inside(f, spec.media)):
            warn.append(f"{os.path.basename(f)} is not from your cleared sounds folder or the clip folder: confirm you may use it")
    gp = A.get("gameplay", {}); peak_db = gp.get("peak_db", -3)
    for sg in spec.segs:
        c = spec.clips.get(sg.get("clip"), {})
        if "freeze" in sg or "image" in sg or not c.get("audio") or sg.get("audio") is False: continue
        if sg["speed"] != 1.0: warn.append(f"#{sg['n']}: speed {sg['speed']} -> gameplay audio left out"); continue
        d = sg["dur"]; x = decode(spec.abspath(c["audio"]), sg["in"] + c.get("offset", 0.0), d + H)
        g = min(1.0, 10 ** ((peak_db - db(np.abs(x[: int(d * SR)]).max())) / 20)) * 10 ** (sg.get("audio_gain_db", 0) / 20)
        P.append(dict(track=gp.get("track", "Gameplay (synced)"), name=f"game_{sg['n']:02d}_{sg['clip']}", t=sg["t"], d=d, x=x * g))
    for i, L in enumerate(A.get("layers", []) + A.get("sfx", [])):
        is_sfx = i >= len(A.get("layers", []))
        f = spec.abspath(L["file"]); cleared(f); full = decode(f, L.get("in", 0.0)); d = L.get("dur", len(full) / SR)
        if len(full) < int(d * SR): warn.append(f"{os.path.basename(f)}: shorter than dur {d}"); d = len(full) / SR
        x = full[: int(d * SR)] if not is_sfx else full
        if not is_sfx: x = np.concatenate([fade(x, L.get("fade_ms", 12)), np.zeros((int(H * SR), 2))])
        nm = re.sub(r"^(sfx|amb)_", "", re.sub(r"[^A-Za-z0-9]+", "_", os.path.splitext(os.path.basename(f))[0]))[:20]
        P.append(dict(track=L.get("track", "SFX" if is_sfx else "Ambience"), name=f"{'sfx' if is_sfx else 'bed'}_{nm}_{L['at']:.2f}",
                      t=L["at"], d=d, x=x * 10 ** (L.get("gain_db", 0) / 20)))
    M = A.get("music")
    if M:
        f = spec.abspath(M["file"]); cleared(f); ms = first_beat(f) if M.get("start", "first_beat") == "first_beat" else float(M["start"])
        x = decode(f, ms, spec.total + H) * 10 ** (M.get("gain_db", -20) / 20); tt = np.arange(len(x)) / SR; env = np.ones(len(x))
        for a, b in M.get("ducks", []):
            dn = 10 ** (M.get("duck_db", -10) / 20)
            env = np.minimum(env, np.interp(tt, [a - 0.06, a, b, b + 0.35], [1, dn, dn, 1], left=1, right=1))
        fo = M.get("fade_out", 0.35); env *= np.interp(tt, [spec.total - fo, spec.total], [1, 0], left=1) if fo else 1
        P.append(dict(track=M.get("track", "Music"), name="music_bed", t=0.0, d=spec.total, x=x * env[:, None], note=f"music from {ms:.3f}s"))
    return P, warn

def place(spec, P, key="x", vol=False):
    n = int(round(spec.total * SR)); y = np.zeros((n, 2))
    for p in P:
        i = int(round(p["t"] * SR)); x = p[key][: min(int(round(p["d"] * SR)), max(0, n - i))]
        y[i:i + len(x)] += x * (p["vol"] if vol else 1)
    return y

def master(spec):
    """Loudness make-up + one limiter envelope shared by every piece (so the pieces still add up to the mastered mix).
    Each derived file is normalised to -1 dBFS peak; its share of the mix goes into the CapCut volume slider."""
    P, warn = pieces(spec); der = os.path.join(spec.work, "audio"); os.makedirs(der, exist_ok=True)
    for f in glob.glob(os.path.join(der, "*.wav")): os.remove(f)
    if not P: return P, ["no audio"], warn
    M = spec.s.get("audio", {}).get("master", {}); target, ceil = M.get("lufs", -14.0), M.get("true_peak", -1.5)
    raw = place(spec, P); tmp = os.path.join(spec.work, "mix_check.wav"); pk = max(1.0, np.abs(raw).max())
    write_wav(tmp, raw / pk); L0 = lufs(tmp)[0] + db(pk); G = 10 ** ((target - L0) / 20)
    for _ in range(5):
        g = limiter_gain(raw * G, ceil - 0.3); write_wav(tmp, raw * G * g[:, None]); L, tp = lufs(tmp)
        if abs(L - target) < 0.15: break
        G *= 10 ** ((target - L) / 20)
    REF = 10 ** (-1 / 20)
    for p in P:
        i = int(round(p["t"] * SR)); x = p["x"] * G
        y = x * np.concatenate([g, np.ones(len(x) + i)])[i:i + len(x)][:, None]
        pk = np.abs(y).max() if len(y) else 0
        p["vol"] = min(1.0, max(pk / REF, 10 ** (-30 / 20))) if pk > 1e-6 else 1.0   # slider floor -30 dB: never blow up a near-silent file
        p["y"] = y / p["vol"]; p["file"] = os.path.join(der, p["name"] + ".wav"); write_wav(p["file"], p["y"])
        p["y"] = read_wav(p["file"])                      # what CapCut will actually play (16-bit)
    mix = place(spec, P, "y", vol=True); write_wav(os.path.join(spec.work, "mix_final.wav"), mix)
    L, tp = lufs(os.path.join(spec.work, "mix_final.wav"))
    win = int(0.1 * SR); quiet = min(db(np.sqrt((mix[k:k + win] ** 2).mean())) for k in range(0, max(1, len(mix) - win), win))
    rep = [f"make-up {db(G):+.1f} dB, limiter max {db(g.min()):.1f} dB",
           f"FINAL MIX {L:.1f} LUFS, true peak {tp:.1f} dBTP (target {target}, ceiling {ceil}); quietest 100 ms {quiet:.1f} dBFS"]
    if tp > ceil + 0.05: warn.append(f"true peak {tp:.1f} above ceiling {ceil}")
    if abs(L - target) > 0.5: warn.append(f"loudness {L:.1f} misses target {target}")
    if quiet < -60: warn.append("a silent gap (quietest 100 ms window below -60 dBFS)")
    for ev in spec.s.get("check_events", []):           # sync: gameplay level jump near a picture event
        a = ev["at"]; gm = place(spec, [p for p in P if p["track"] == spec.s.get("audio", {}).get("gameplay", {}).get("track", "Gameplay (synced)")], "y", vol=True)
        i0, i1 = int(max(0, a - 0.12) * SR), int(min(spec.total, a + 0.3) * SR); seg = gm[i0:i1].mean(1)
        e = [db(np.sqrt((seg[k:k + 480] ** 2).mean() + 1e-20)) for k in range(0, len(seg) - 480, 240)]
        j = [e[k] - e[k - 6] for k in range(6, len(e))]          # level rise over 30 ms
        k = int(np.argmax(j)) + 6 if j else None
        rep.append(f"  sync {ev['name']}: picture {a:.2f}s, biggest gameplay level rise nearby at " +
                   (f"{i0 / SR + k * 240 / SR:.2f}s (+{max(j):.0f} dB)" if k is not None and max(j) > 6 else "?? (no clear onset - check by ear)"))
    return P, rep, warn

# ---------------------------------------------------------------- draft JSON
def nid(): return str(uuid.uuid4()).upper()
def rgb(h): h = h.lstrip("#"); return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]

def load_templates():
    raw = open(TEMPLATES, encoding="utf-8").read().replace("{CAPCUT_DIR}", capcut_dir().replace("\\", "/"))
    return json.loads(raw)

def build(spec):
    T = load_templates(); warn = []
    if not os.path.exists(os.path.join(spec.base_dir, "draft_content.json")):
        sys.exit(f"ABORT: base project '{setting('base_project')}' not found. Make an empty CapCut project with that name, "
                 "or set another: capcut_env.py set base_project NAME")
    d = json.load(open(os.path.join(spec.base_dir, "draft_content.json"), encoding="utf-8"))
    if spec.new_project:
        if any(tr["segments"] for tr in d["tracks"]): sys.exit("ABORT: the base project is not empty")
        warn.append(f"new project: before install, copy '{setting('base_project')}' to '{spec.draft}' (copy_draft.ps1)")
    elif any(tr["segments"] for tr in d["tracks"]) and not os.path.exists(os.path.join(spec.work, "last_install.json")):
        warn.append("this project already has clips that were not put there by this tool: install will REPLACE them")
    known = {(x.get("new_version"), x.get("app_version")) for x in T["source_drafts"]}
    mine = (d.get("new_version"), (d.get("platform") or {}).get("app_version"))
    if mine[0] not in {k[0] for k in known} or (all(k[1] for k in known) and mine[1] not in {k[1] for k in known}):
        warn.append(f"CapCut format {mine} differs from the templates {sorted(known, key=str)}: CapCut was updated, "
                    "run the template updater (extract_templates.py) and re-check before installing")
    m = {k: ([] if isinstance(v, list) else v) for k, v in d["materials"].items()}
    def add(kind, x): m.setdefault(kind, []).append(x); return x["id"]
    def aux(seg_kind, extra=()):
        refs = []; kinds = T["ref_kinds"][seg_kind]
        for k in kinds[:2]: x = copy.deepcopy(T["aux"][k]); x["id"] = nid(); refs.append(add(k, x))
        refs += list(extra)
        for k in kinds[2:]: x = copy.deepcopy(T["aux"][k]); x["id"] = nid(); refs.append(add(k, x))
        return refs
    mats = {}
    def media(path, kind):
        if path in mats: return mats[path]
        x = copy.deepcopy(T["materials"]["audio" if kind == "audio" else kind]); x.update(id=nid(), local_material_id="")
        if kind == "audio":
            with wave.open(path) as wf: dur = wf.getnframes() / wf.getframerate()
            x.update(unique_id=uuid.uuid4().hex, name=os.path.basename(path), path=path, music_id=str(uuid.uuid4()), duration=int(dur * 1e6))
            add("audios", x)
        else:
            if kind == "video": w, h, dur = probe(path); x.update(duration=int(dur * 1e6), has_audio=False)
            else:
                from PIL import Image
                w, h = Image.open(path).size
            x.update(unique_id=uuid.uuid4().hex, path=path, material_name=os.path.basename(path), width=w, height=h, origin_material_id="")
            add("videos", x)
        mats[path] = x; return x
    def kf(prop, pts):
        k = copy.deepcopy(T["keyframe"]); k.update(id=nid(), property_type=prop); base = k["keyframe_list"][0]; k["keyframe_list"] = []
        for tt, v in pts:
            e = copy.deepcopy(base); e.update(id=nid(), time_offset=spec.us(tt), values=[float(v)], curveType="Line"); k["keyframe_list"].append(e)
        return k
    def segment(kind, mat, src_in, src_dur, tgt, dur, refs, track_idx, render_idx, speed=1.0):
        s = copy.deepcopy(T["segments"][kind])
        s.update(id=nid(), material_id=mat["id"], extra_material_refs=refs, source_timerange={"start": src_in, "duration": src_dur},
                 target_timerange={"start": tgt, "duration": dur}, speed=speed, volume=1.0, last_nonzero_volume=1.0,
                 common_keyframes=[], keyframe_refs=[], track_render_index=track_idx, render_index=render_idx)
        return s
    def clip_xform(scale, x, y, alpha=1.0):
        return {"scale": {"x": scale, "y": scale}, "rotation": 0.0, "transform": {"x": x, "y": y}, "flip": {"vertical": False, "horizontal": False}, "alpha": alpha}
    def look_refs(name):
        refs = []
        if not name: return refs
        L = spec.s.get("looks", {})[name]
        for typ, val in L.get("adjust", {}).items():
            if typ not in T["effects"]: sys.exit(f"ABORT: no template for Adjust '{typ}' (re-run extract_templates on a draft that uses it)")
            if typ not in ADJUST_OK: warn.append(f"Adjust '{typ}' is untested")
            e = copy.deepcopy(T["effects"][typ]); e.update(id=nid(), value=float(val)); refs.append(add("effects", e))
        for col, v in L.get("hsl", {}).items():
            if col not in HSL_TYPES or not T.get("hsl"): sys.exit(f"ABORT: HSL '{col}' unverified/no template")
            h = copy.deepcopy(T["hsl"]); h.update(id=nid(), hsl_color_type=HSL_TYPES[col][0], custom_color=HSL_TYPES[col][1],
                                                  hue=int(v.get("hue", 0)), saturation=int(v.get("saturation", 0)), lightness=int(v.get("lightness", 0)), interacting=False)
            refs.append(add("hsl", h))
        return refs
    os.makedirs(spec.work, exist_ok=True)
    # ---- V1 main (gapless, in spec order)
    vsegs, frames = [], {}
    for sg in spec.segs:
        dur = spec.us(sg["t"] + sg["dur"]) - spec.us(sg["t"])
        if "freeze" in sg or "image" in sg:
            if "freeze" in sg:
                fz = sg["freeze"]; c = spec.clips[fz["clip"]]; png = os.path.join(spec.work, f"freeze_{fz['clip']}_{fz['at']:.2f}.png")
                subprocess.run([ffmpeg(), "-v", "error", "-y", "-ss", f"{fz['at']:.4f}", "-i", spec.abspath(c["video"]), "-frames:v", "1", png], check=True)
            else: png = spec.abspath(sg["image"])
            mat = media(png, "photo"); kind, src_in, src_dur, sp = "photo", 0, dur, 1.0
        else:
            mat = media(spec.abspath(spec.clips[sg["clip"]]["video"]), "video"); kind, sp = "video", sg["speed"]
            src_in = spec.us(sg["in"]); src_dur = spec.us(sg["in"] + (sg["out"] - sg["in"])) - src_in
            if src_in + src_dur > mat["duration"] + 1: sys.exit(f"ABORT: #{sg['n']} runs past the end of {os.path.basename(mat['path'])}")
        s = segment(kind, mat, src_in, src_dur, spec.us(sg["t"]), dur, aux(kind, look_refs(sg.get("look"))), 0, 0, sp)
        s.update(enable_adjust=True, enable_lut=True, visible=True)
        if sp != 1.0:
            for r in s["extra_material_refs"]:
                for x in m.get("speeds", []):
                    if x["id"] == r: x["speed"] = sp
        fr = [(tt, framing(spec, sg, tt, mat["width"], mat["height"])) for tt in frame_times(sg)]
        frames[sg["n"]] = fr
        s["common_keyframes"] = [kf("KFTypeScaleX", [(t, f[0]) for t, f in fr]), kf("KFTypeScaleY", [(t, f[0]) for t, f in fr]),
                                 kf("KFTypePositionX", [(t, f[3]) for t, f in fr]), kf("KFTypePositionY", [(t, f[4]) for t, f in fr])]
        s["clip"] = clip_xform(fr[0][1][0], fr[0][1][3], fr[0][1][4]); s["uniform_scale"] = {"on": True, "value": 1.0}
        vsegs.append(s)
    # ---- V2 flashes (white still with opacity keyframes)
    fsegs = []
    if spec.s.get("flashes"):
        from PIL import Image
        wpng = os.path.join(spec.work, "white_flash.png"); Image.new("RGB", (spec.cw, spec.ch), "white").save(wpng)
        for f in spec.s["flashes"]:
            a, b = f["at"] - f.get("before", 0.05), f["at"] + f.get("after", 0.067); fd = spec.us(b) - spec.us(a)
            fl = segment("photo", media(wpng, "photo"), 0, fd, spec.us(a), fd, aux("photo"), 1, 1)
            fl["clip"] = clip_xform(1.0, 0.0, 0.0, 0.0)
            fl["common_keyframes"] = [kf("KFTypeAlpha", [(0, 0.0), ((spec.us(f["at"]) - spec.us(a)) / 1e6, f.get("alpha", 0.9)), (fd / 1e6, 0.0)])]
            fsegs.append(fl)
    # ---- captions (multi-style ranges = character indices incl. newlines, as CapCut saves them)
    C = spec.s.get("captions", {}); tsegs = []
    base_style = json.loads(T["materials"]["text"]["content"])["styles"][0]
    for it in C.get("items", []):
        text = it["text"]; size = it.get("size", C.get("size", 15)); font = spec.abspath(it.get("font", C.get("font", "")))
        if font and not os.path.exists(font): sys.exit(f"ABORT: caption font not found: {font}")
        font = font.replace("\\", "/")
        colours = it.get("colors", {}); cuts = {0, len(text)}
        for w in colours: i = text.index(w); cuts |= {i, i + len(w)}
        cuts = sorted(cuts); styles = []
        for i, j in zip(cuts, cuts[1:]):
            st = copy.deepcopy(base_style); st.update(range=[i, j], size=size); st["font"]["path"] = font
            col = next((c for w, c in colours.items() if text.index(w) == i), it.get("color", C.get("color", "#FFFFFF")))
            st["fill"]["content"]["solid"]["color"] = rgb(col)
            for sk in st.get("strokes", []):
                sk["width"] = C.get("stroke", 0.08); sk["content"]["solid"]["color"] = rgb(C.get("stroke_color", "#000000"))
            styles.append(st)
        x = copy.deepcopy(T["materials"]["text"]); x["id"] = nid()
        x.update(content=json.dumps({"text": text, "styles": styles}, ensure_ascii=False), font_size=float(size), font_path=font)
        add("texts", x)
        s = segment("text", x, 0, spec.us(it["end"]) - spec.us(it["start"]), spec.us(it["start"]), spec.us(it["end"]) - spec.us(it["start"]), aux("text"), 2, 14000)
        s["clip"] = clip_xform(1.0, it.get("x", 0.0), round(1 - it.get("y_px", C.get("y_px", 400)) / (spec.ch / 2), 4))
        s.update(enable_adjust=False, enable_lut=False); tsegs.append(s)
    # ---- audio
    P, rep, awarn = master(spec); warn += awarn
    order = []
    for p in P:
        if p["track"] not in order: order.append(p["track"])
    tracks = [{"id": nid(), "type": "video", "flag": 0, "attribute": 0, "name": "V1 Main", "is_default_name": False, "segments": vsegs}]
    if fsegs: tracks.append({"id": nid(), "type": "video", "flag": 2, "attribute": 0, "name": "V2 Flash", "is_default_name": False, "segments": fsegs})
    if tsegs: tracks.append({"id": nid(), "type": "text", "flag": 0, "attribute": 0, "name": "T1 Captions", "is_default_name": False, "segments": tsegs})
    for ti, name in enumerate(order):
        segs = []
        for p in [p for p in P if p["track"] == name]:
            dur = min(spec.us(p["t"] + p["d"]), spec.us(spec.total)) - spec.us(p["t"])
            s = segment("audio", media(p["file"], "audio"), 0, dur, spec.us(p["t"]), dur, aux("audio"), len(tracks), 0)
            s["volume"] = s["last_nonzero_volume"] = round(float(p["vol"]), 4); segs.append(s)
        tracks.append({"id": nid(), "type": "audio", "flag": 0, "attribute": 0, "name": name, "is_default_name": False, "segments": segs})
    for i, tr in enumerate(tracks):
        for s in tr["segments"]: s["track_render_index"] = i
    d["tracks"] = tracks; d["materials"] = m; d["duration"] = spec.us(spec.total); d["fps"] = float(spec.fps)
    ratio = {(1080, 1920): "9:16", (1920, 1080): "16:9", (1080, 1080): "1:1"}.get((spec.cw, spec.ch), "original")
    d["canvas_config"] = {"ratio": ratio, "width": spec.cw, "height": spec.ch, "background": None}
    json.dump(d, open(os.path.join(spec.work, "draft_content.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    return d, P, rep, warn, frames

def check(d):
    errs = []; m = d["materials"]
    allm = {x["id"]: x for v in m.values() if isinstance(v, list) for x in v if isinstance(x, dict) and "id" in x}
    ids = list(allm) + [s["id"] for tr in d["tracks"] for s in tr["segments"]] + [tr["id"] for tr in d["tracks"]]
    if len(ids) != len(set(ids)): errs.append("duplicate ids")
    for tr in d["tracks"]:
        end = 0
        for s in sorted(tr["segments"], key=lambda s: s["target_timerange"]["start"]):
            for r in [s["material_id"]] + s["extra_material_refs"]:
                if r not in allm: errs.append(f"dangling ref {r}")
            st = s["target_timerange"]["start"]
            if st < end: errs.append(f"overlap in {tr['name']} at {st / 1e6:.3f}s")
            if tr["name"] == "V1 Main" and st != end: errs.append(f"gap in main track at {st / 1e6:.3f}s")
            end = st + s["target_timerange"]["duration"]
            mat = allm[s["material_id"]]; p = mat.get("path")
            if p and not os.path.exists(p): errs.append(f"missing media {p}")
            if p and re.search(r"[/\\](Temp|tmp)[/\\]", p): errs.append(f"temp path {p}")
            if p and mat.get("type") != "photo" and s["source_timerange"]["start"] + s["source_timerange"]["duration"] > mat["duration"] + 1:
                errs.append(f"source overrun {os.path.basename(p)}")
        if tr["name"] == "V1 Main" and end != d["duration"]: errs.append("main track does not end at the draft duration")
        if end > d["duration"]: errs.append(f"{tr['name']} runs past the end")
    return errs

def timeline_files(draft_dir):
    fs = [os.path.join(draft_dir, "draft_content.json"), os.path.join(draft_dir, "template-2.tmp")]
    tl = [p for p in glob.glob(os.path.join(draft_dir, "Timelines", "*")) if os.path.isdir(p)]
    if len(tl) > 1: sys.exit("ABORT: draft has more than one timeline (not supported)")
    for t in tl: fs += [os.path.join(t, "draft_content.json"), os.path.join(t, "template-2.tmp")]
    return [p for p in fs if os.path.exists(p)]

def md5(p):
    with open(p, "rb") as f: return hashlib.md5(f.read()).hexdigest()

def summary(d, fps):
    """What a person would notice, per segment id: times in frames, source, speed, volume, framing, keyframes, caption text.
    CapCut re-saves a project when it opens it (rounding times etc.), so compare this instead of file hashes."""
    allm = {x["id"]: x for v in d["materials"].values() if isinstance(v, list) for x in v if isinstance(x, dict) and "id" in x}
    fr = lambda us: int(round((us or 0) * fps / 1e6)); out = {}
    for tr in d["tracks"]:
        for s in tr["segments"]:
            mat = allm.get(s["material_id"], {}); what = os.path.basename(mat.get("path") or "")
            if mat.get("content"):
                try: what = json.loads(mat["content"]).get("text", "")
                except ValueError: pass
            c = s.get("clip") or {}; src = s.get("source_timerange") or {}
            out[s["id"]] = dict(track=tr.get("name") or tr["type"], what=what[:40], start=fr(s["target_timerange"]["start"]),
                                dur=fr(s["target_timerange"]["duration"]), src=fr(src.get("start")), speed=s.get("speed", 1.0),
                                volume=s.get("volume", 1.0), framing=[c.get("scale", {}).get("x", 1.0), c.get("transform", {}).get("x", 0.0),
                                c.get("transform", {}).get("y", 0.0), c.get("alpha", 1.0)] if c else [],
                                keyframes=sorted([k.get("property_type", ""), [[fr(e.get("time_offset")), (e.get("values") or [0])[0]]
                                                  for e in k.get("keyframe_list", [])]] for k in s.get("common_keyframes", [])),
                                refs=len(s.get("extra_material_refs", [])))
    return json.loads(json.dumps(out))

def near(a, b):
    if isinstance(a, list) and isinstance(b, list): return len(a) == len(b) and all(near(x, y) for x, y in zip(a, b))
    if isinstance(a, bool) or isinstance(b, bool) or not isinstance(a, (int, float)) or not isinstance(b, (int, float)): return a == b
    return abs(a - b) <= (1 if isinstance(a, int) and isinstance(b, int) else 0.002)

def compare(old, new, fps):
    where = lambda x: f"{x['track']} '{x['what']}' at {x['start'] / fps:.2f}s"
    ch = [f"removed: {where(old[k])}" for k in old if k not in new] + [f"added: {where(new[k])}" for k in new if k not in old]
    def show(f, a, b):
        if f in ("start", "dur", "src"): return f"{ {'dur': 'length'}.get(f, f)} {a / fps:.2f}s -> {b / fps:.2f}s"
        if f == "volume": return f"volume {db(a):+.1f} dB -> {db(b):+.1f} dB"
        if f == "speed": return f"speed {a:g} -> {b:g}"
        if f == "what": return f"text '{a}' -> '{b}'"
        return f
    for k in old:
        if k in new:
            diff = [show(f, old[k][f], new[k].get(f)) for f in old[k] if f != "track" and not near(old[k][f], new[k].get(f))]
            if diff: ch.append(f"changed {where(old[k])}: {', '.join(diff)}")
    return ch

if __name__ == "__main__":
    if len(sys.argv) < 3: sys.exit(__doc__)
    cmd, spec = sys.argv[1], Spec(sys.argv[2])
    state = os.path.join(spec.work, "last_install.json")
    if cmd == "build":
        d, P, rep, warn, frames = build(spec); e = check(d)
        print(f"draft {spec.draft} | {spec.total:.3f}s @ {spec.fps} fps | canvas {spec.cw}x{spec.ch}")
        for sg in spec.segs:
            f0, f1 = frames[sg["n"]][0][1], frames[sg["n"]][-1][1]
            src = f"{sg['clip']} {sg['in']:.2f}-{sg['out']:.2f}" if "in" in sg else ("freeze" if "freeze" in sg else "image")
            print(f"  #{sg['n']:<2} {sg['t']:6.2f}-{sg['t'] + sg['dur']:6.2f}  {src:24s} scale {f0[0]:.2f}->{f1[0]:.2f}  look {sg.get('look', '-')}")
        for p in P: print(f"  {p['track'][:22]:22s} {p['name'][:28]:28s} @{p['t']:6.2f} len {p['d']:5.2f}  vol {p['vol']:.3f} ({db(p['vol']):+.1f} dB) {p.get('note', '')}")
        print("\n".join(rep))
        for w in warn: print("WARNING:", w)
        print("CHECK:", "OK" if not e else e)
        print("built md5", md5(os.path.join(spec.work, "draft_content.json"))[:8])
    elif cmd in ("install", "diff"):
        live = os.path.join(spec.draft_dir, "draft_content.json")
        if not os.path.exists(live):
            sys.exit(f"ABORT: project '{spec.draft}' does not exist yet. Copy the base project first (copy_draft.ps1 "
                     f"-Source \"{setting('base_project')}\" -Dest \"{spec.draft}\"), in the real terminal with CapCut closed.")
        last = json.load(open(state)) if os.path.exists(state) else None
        cur = json.load(open(live, encoding="utf-8"))
        changes = compare(last["summary"], summary(cur, spec.fps), spec.fps) if last else None
        if cmd == "diff":
            if last is None: print("never installed by this tool;", "project is EMPTY" if not any(t["segments"] for t in cur["tracks"]) else "project HAS CLIPS")
            elif not changes: print("NO EDITS since the last install", f"({last['time']})", "(CapCut may have re-saved: that is fine)" if md5(live) != last["md5"] else "")
            else: print(f"EDITED since the last install ({last['time']}): {len(changes)} change(s)"); print("\n".join("  " + c for c in changes[:25]))
            sys.exit()
        if setting("base_project") and spec.draft == setting("base_project"): sys.exit("ABORT: never install into the base project")
        if capcut_running(): sys.exit("ABORT: CapCut is running. Close it first.")
        force = "--force" in sys.argv
        if last is None and any(t["segments"] for t in cur["tracks"]) and not force:
            sys.exit("ABORT: this project has clips this tool did not put there. Ask before replacing them (then --force).")
        if changes and not force:
            sys.exit(f"ABORT: the project was EDITED in CapCut since the last install ({len(changes)} change(s)):\n" +
                     "\n".join("  " + c for c in changes[:25]) + "\nAsk whether to copy these edits into the plan, then rebuild and install --force.")
        new = open(os.path.join(spec.work, "draft_content.json"), "rb").read(); d = json.loads(new)
        if check(d): sys.exit(f"ABORT: check failed {check(d)}")
        bk = os.path.join(spec.work, "backups", time.strftime("%Y%m%d-%H%M%S")); os.makedirs(bk, exist_ok=True)
        for f in ("draft_content.json", "draft_meta_info.json"):
            with open(os.path.join(bk, f), "wb") as o, open(os.path.join(spec.draft_dir, f), "rb") as i: o.write(i.read())
        targets = timeline_files(spec.draft_dir)
        for p in targets:
            with open(p, "wb") as o: o.write(new)
        mp = os.path.join(spec.draft_dir, "draft_meta_info.json"); mi = json.load(open(mp, encoding="utf-8"))
        if mi.get("draft_name") != spec.draft: mi["draft_id"] = nid()
        mi.update(draft_name=spec.draft, draft_fold_path=spec.draft_dir.replace("\\", "/"), tm_duration=d["duration"])
        with open(mp, "w", encoding="utf-8") as o: json.dump(mi, o, ensure_ascii=False, separators=(",", ":"))
        h = md5(targets[0])
        with open(state, "w") as o: json.dump({"md5": h, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "summary": summary(d, spec.fps)}, o)
        print(f"INSTALLED {spec.draft}: {len(targets)} timeline files {h[:8]}, backup in {bk}")
        print(f'VERIFY: powershell -NoProfile -ExecutionPolicy Bypass -File "{os.path.join(HERE, "verify_draft.ps1")}" -Draft "{spec.draft}" -Expect {h[:8]}')
    else:
        sys.exit(__doc__)
