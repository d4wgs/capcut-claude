"""Harvest the JSON building blocks the builder needs from CapCut drafts you already have.

Usage:  python -I extract_templates.py OUT.json DRAFT_NAME [DRAFT_NAME ...]
Drafts are read only. Run it again after a CapCut update (the builder warns when the format changed): write to a NEW
file first, compare, then replace assets/templates_capcut.json. Use drafts you made or re-saved in the new CapCut.
A good source draft has: a video clip with at least one keyframe, a still image, a text, an audio clip,
and Adjust (contrast, saturation, shadow, highlight, sharpen, temperature, tone) + HSL on some clip.
Personal paths and caption text are scrubbed, so the result is safe to commit."""
import json, os, sys, copy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capcut_env import drafts_root, capcut_dir

ADJUST = ["contrast", "saturation", "sharpen", "highlight", "shadow", "temperature", "tone", "brightness", "exposure",
          "fade", "vignetting", "light_sensation", "particle"]

def scrub(x, cap):
    if isinstance(x, dict): return {k: scrub(v, cap) for k, v in x.items()}
    if isinstance(x, list): return [scrub(v, cap) for v in x]
    if isinstance(x, str):
        s = x.replace("\\", "/")
        if cap and s.lower().startswith(cap.lower()): return "{CAPCUT_DIR}" + s[len(cap):]
        if "/Users/" in s or s[1:3] == ":/": return ""
    return x

def main(out, names):
    root, cap = drafts_root(), capcut_dir().replace("\\", "/")
    T = {"source_drafts": [], "segments": {}, "materials": {}, "effects": {}, "hsl": None, "aux": {}, "keyframe": None}
    for n in names:
        d = json.load(open(os.path.join(root, n, "draft_content.json"), encoding="utf-8"))
        T["source_drafts"].append({"name": n, "version": d.get("version"), "new_version": d.get("new_version"),
                                   "app_version": (d.get("platform") or {}).get("app_version")})
        m = d["materials"]
        byid = {x["id"]: (k, x) for k, v in m.items() if isinstance(v, list) for x in v if isinstance(x, dict) and "id" in x}
        for tr in d["tracks"]:
            for s in tr["segments"]:
                mk, mat = byid.get(s["material_id"], (None, None))
                kind = {"text": "text", "audio": "audio"}.get(tr["type"]) or (mat.get("type") if mk == "videos" else None)
                if kind in ("video", "photo", "text", "audio") and kind not in T["segments"]:
                    T["segments"][kind] = s; T["materials"][kind] = mat
                    T.setdefault("ref_kinds", {})[kind] = [byid[r][0] for r in s["extra_material_refs"] if byid[r][0] not in ("effects", "hsl")]
                    for r in s["extra_material_refs"]:
                        k, x = byid[r]
                        if k not in ("effects", "hsl"): T["aux"].setdefault(k, x)
                if s.get("common_keyframes") and not T["keyframe"]:
                    T["keyframe"] = s["common_keyframes"][0]
        for e in m.get("effects", []):
            if e.get("type") in ADJUST: T["effects"].setdefault(e["type"], e)
        for h in m.get("hsl", []):
            if h.get("resource_id") and not T["hsl"]: T["hsl"] = h
    if "text" in T["materials"]:
        t = T["materials"]["text"]; c = json.loads(t["content"]); c["text"] = "TEXT"; c["styles"] = c["styles"][:1]
        c["styles"][0]["range"] = [0, 4]; c["styles"][0]["font"]["path"] = ""; t["content"] = json.dumps(c)
        t["font_path"] = ""
    for k in ("name", "material_name"):            # source file names of whoever made the drafts
        for mat in T["materials"].values():
            if k in mat: mat[k] = ""
    T = scrub(T, cap)
    missing = [k for k in ("video", "photo", "text", "audio") if k not in T["segments"]] + ([] if T["keyframe"] else ["keyframe"])
    json.dump(T, open(out, "w", encoding="utf-8"), indent=1)
    print("wrote", out, "| segments:", sorted(T["segments"]), "| adjust:", sorted(T["effects"]), "| hsl:", bool(T["hsl"]),
          "| aux:", sorted(T["aux"]), "| MISSING:", missing or "none")

if __name__ == "__main__":
    if len(sys.argv) < 3: sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
