"""Where things live on this PC. Settings come from %USERPROFILE%\\.capcut-edit\\settings.json (never in the repo).
Environment variables still win if set: CAPCUT_DIR, CAPCUT_FFMPEG, CAPCUT_EDIT_SETTINGS (another settings file).

  python -I capcut_env.py                      check everything (settings, ffmpeg, CapCut, base project, CapCut open?)
  python -I capcut_env.py set KEY VALUE ...    save settings, e.g. set ffmpeg "C:\\...\\ffmpeg.exe" work_root "D:\\CapCut Work"

Keys: ffmpeg, work_root, sounds_dir, fonts_dir, base_project, capcut_dir (optional)."""
import os, sys, json, shutil, subprocess

KEYS = ("ffmpeg", "work_root", "sounds_dir", "fonts_dir", "base_project", "capcut_dir")
SETTINGS = os.environ.get("CAPCUT_EDIT_SETTINGS") or os.path.join(os.path.expanduser("~"), ".capcut-edit", "settings.json")

def settings():
    try: return json.load(open(SETTINGS, encoding="utf-8-sig"))     # -sig: files saved by Notepad/PowerShell start with a BOM
    except FileNotFoundError: return {}

def get(key, default=None):
    v = settings().get(key)
    return v if v else default

def need(key):
    v = get(key)
    if not v: raise SystemExit(f"SETUP: '{key}' is not set. Run: python -I capcut_env.py set {key} VALUE")
    return v

def capcut_dir():
    return os.environ.get("CAPCUT_DIR") or get("capcut_dir") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "CapCut")

def drafts_root():
    return os.path.join(capcut_dir(), "User Data", "Projects", "com.lveditor.draft")

def ffmpeg():
    p = os.environ.get("CAPCUT_FFMPEG") or get("ffmpeg") or shutil.which("ffmpeg")
    if not p or not os.path.exists(p): raise SystemExit("SETUP: ffmpeg not found. Run: python -I capcut_env.py set ffmpeg PATH_TO_ffmpeg.exe")
    return p

def ffprobe():
    f = ffmpeg(); d, b = os.path.split(f)
    return os.path.join(d, b.replace("ffmpeg", "ffprobe"))

def capcut_running():
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "if (Get-Process | Where-Object { $_.ProcessName -match 'capcut' }) { exit 1 }"])
    return r.returncode == 1

def doctor():
    s = settings(); bad = 0
    print("settings", SETTINGS, "" if s else "(MISSING)")
    for k in KEYS:
        v = s.get(k)
        if k == "base_project": ok = bool(v) and os.path.isdir(os.path.join(drafts_root(), v))
        elif k == "capcut_dir": ok = True; v = v or f"(default) {capcut_dir()}"
        else: ok = bool(v) and os.path.exists(v)
        bad += not ok; print(f"  {'ok ' if ok else 'BAD'} {k:13s} {v or '-'}")
    try: subprocess.run([ffprobe(), "-version"], capture_output=True, check=True); print("  ok  ffprobe")
    except Exception: bad += 1; print("  BAD ffprobe (must sit next to ffmpeg.exe)")
    try: import numpy, PIL; print(f"  ok  python {sys.version.split()[0]}, numpy {numpy.__version__}, Pillow {PIL.__version__}")
    except ImportError as e: bad += 1; print("  BAD python packages:", e)
    ok = os.path.isdir(drafts_root()); bad += not ok; print(f"  {'ok ' if ok else 'BAD'} CapCut projects folder")
    print("  CapCut is", "OPEN" if capcut_running() else "closed")
    print("SETUP OK" if not bad else f"SETUP INCOMPLETE ({bad})")

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a: doctor()
    elif a[0] == "set" and len(a) >= 3 and len(a) % 2 == 1:
        s = settings()
        for k, v in zip(a[1::2], a[2::2]):
            if k not in KEYS: raise SystemExit(f"unknown key {k}; keys: {', '.join(KEYS)}")
            s[k] = v
        os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
        json.dump(s, open(SETTINGS, "w", encoding="utf-8"), indent=1); print("saved", SETTINGS)
    else: sys.exit(__doc__)
