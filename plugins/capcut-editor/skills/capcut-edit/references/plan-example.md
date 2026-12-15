# Edit plan: worked example

The plan is one JSON file, `<work_root>\<project>\plan.json`. Times are seconds. Change one line, rebuild, preview.

```json
{
  "draft": "Boss Fight Short",
  "media_dir": "D:\\Clips\\Boss Fight",
  "fps": 60,
  "canvas": [1080, 1920],

  "clips": {
    "walk":  {"video": "Walk in.mp4"},
    "fight": {"video": "Fight.mp4", "audio": "Fight (Audio).mp3", "offset": 0.85},
    "loot":  {"video": "Loot.mp4",  "audio": "Loot.mp4"}
  },

  "segments": [
    {"clip": "walk",  "in": 1.20, "out": 3.00, "scale": [[0, 1.0], [1.8, 1.15]], "center": [[0, 0.5, 0.45]]},
    {"clip": "fight", "in": 12.40, "out": 14.40, "scale": [[0, 1.4]], "center": [[0, 0.40, 0.55], [1.0, 0.48, 0.50]],
     "punch": [[0.233, 0.10]]},
    {"clip": "fight", "in": 20.00, "out": 21.50, "speed": 0.5, "scale": [[0, 1.6]], "center": [[0, 0.5, 0.5]], "look": "night"},
    {"clip": "loot",  "in": 2.00, "out": 4.50, "scale": [[0, 1.1]], "push": 0.08, "audio_gain_db": -2},
    {"freeze": {"clip": "loot", "at": 4.40}, "dur": 1.2, "scale": [[0, 1.2]], "center": [[0, 0.5, 0.45]], "look": "night"}
  ],

  "looks": {
    "night": {"adjust": {"shadow": 0.3, "highlight": -0.1, "contrast": 0.05, "saturation": 0.1},
              "hsl": {"orange": {"hue": 0, "saturation": 10, "lightness": 0}}}
  },

  "flashes": [{"at": 1.80, "alpha": 0.9}],

  "captions": {
    "font": "Minecraft.ttf", "size": 15, "color": "#FFFFFF", "stroke": 0.08, "stroke_color": "#000000", "y_px": 400,
    "items": [
      {"text": "He walked in\nunarmed.", "start": 0.10, "end": 1.80},
      {"text": "Bad idea.", "start": 1.80, "end": 3.80, "colors": {"Bad": "#FF4444"}},
      {"text": "LOOT", "start": 6.80, "end": 8.80, "size": 19, "y_px": 600}
    ]
  },

  "audio": {
    "gameplay": {"peak_db": -3},
    "layers": [{"file": "wind loop.wav", "at": 3.80, "dur": 3.0, "gain_db": -8, "track": "Ambience"}],
    "sfx": [{"file": "hit.wav", "at": 2.033, "gain_db": -4}, {"file": "whoosh.wav", "at": 3.65}],
    "music": {"file": "calm beat.mp3", "start": "first_beat", "gain_db": -20, "ducks": [[1.8, 3.8]], "duck_db": -10, "fade_out": 0.35},
    "master": {"lufs": -14, "true_peak": -1.5}
  },

  "check_events": [{"name": "first hit", "at": 2.033}]
}
```

## Notes, field by field
- **draft**: the CapCut project name. A new name means a new project (copied from the base project at install).
- **media_dir**: the clip folder (read only). Relative file names are looked up in: clip folder, cleared sounds folder,
  fonts folder, Windows fonts, plan folder. **fps** 60 and **canvas** 1080x1920 are the defaults.
- **clips**: short names for the source videos. `audio` = the clip's sound: the same file if the video has sound, a separate
  file, or leave it out for silence. `offset`: audio time = video time + offset (find it with offset_probe.py).
- **segments** play back to back on the main track, in this order (no gaps). Output length = (out - in) / speed.
  - `in`/`out`: source seconds. Stay a frame inside the clip's end.
  - Times inside a segment (`scale`, `center`, `punch`) are seconds from the segment's own start.
  - `scale` [[t, s], ...]: 1 = fit to the canvas; for vertical clips 1 fills the screen. A 16:9 clip at 1 leaves black bars
    (about 3.16 fills a 9:16 screen). Larger zooms in. Keyframes ease linearly.
  - `center` [[t, x, y], ...]: the source point (0..1, from top-left) put in the middle. Clamped so no black edges show.
  - `push`: extra slow zoom over the segment (0.08 = +8% by the end). `punch` [[t, gain], ...]: quick zoom kick
    (0.10 = +10%), optional rise and fall times as 3rd and 4th numbers (default 0.05 and 0.30).
  - `speed`: not 1.0 drops that segment's gameplay sound (a warning says so). `audio: false` mutes it; `audio_gain_db` trims it.
  - `freeze` {clip, at}: a still of that source frame, for `dur` seconds. `image`: a still picture file, for `dur` seconds.
  - `look`: name of an entry in `looks`.
- **looks**: `adjust` values are about -1..1. Proven: contrast, saturation, sharpen, highlight, shadow, temperature, tone.
  `hsl`: only red, orange, yellow are verified; hue/saturation/lightness are whole numbers.
- **flashes**: white flash on its own track around output time `at` (`before` 0.05 s, `after` 0.067 s, peak `alpha`).
- **captions**: output times. `y_px` = the caption's centre, in pixels from the top (400 = top third, under the app's top band).
  `\n` breaks a line. `colors` colours whole words (first time each word appears). `size` is CapCut's font size: set per video
  and check it by hand. Per-item values override the shared ones.
- **audio** (levels in dB, before the final loudness step):
  - `gameplay.peak_db`: each clip's sound is brought to this peak (never boosted above it).
  - `layers`: beds such as ambience, from `at` for `dur`, with short fades. `sfx`: one-shots at `at`.
  - `music`: `start` "first_beat" skips leading silence (or a number of seconds). `ducks` [[from, to]] lowers it by `duck_db`.
  - `master`: whole mix to -14 LUFS, true peak under -1.5 dB, with one shared limiter. Each sound is saved as its own file
    at -1 dB peak and its level goes into CapCut's volume slider (lowest -30 dB), so the user can still rebalance in CapCut.
- **check_events**: output times of sharp picture moments; the builder reports where the gameplay sound jumps nearby (sync check).

## Builder output to read
`CHECK: OK` (no gaps, overlaps, missing files, overruns), `FINAL MIX` loudness and true peak, `sync` lines, and every `WARNING:`.
