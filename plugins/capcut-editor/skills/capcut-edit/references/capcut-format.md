# How CapCut stores a project (advanced: only for adding a new feature)

Verified on CapCut 9.5.0 for Windows (format `new_version` 187.0.0). Other versions may differ: the builder warns.

## Where
- Projects: `%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft\<project name>\`, plain JSON.
- The timeline is written to 4 identical files: `draft_content.json` and `template-2.tmp` in the project folder, plus the
  same two inside `Timelines\<id>\`. The builder refuses projects with more than one timeline.
- `draft_meta_info.json`: name (`draft_name`), folder (`draft_fold_path`), duration (`tm_duration`), id (`draft_id`, new when
  the name changes).
- Never edit CapCut's master list (`root_meta_info.json`). A copied project folder shows up after CapCut restarts.
- New folders created inside AppData from Claude's own shell can be invisible to CapCut (the app virtualises them), so
  copying, installing and verifying run in the user's real terminal. Scripts run there must not live in Temp or AppData.
- CapCut re-saves a project when it opens it and rounds times to the frame rate, so file hashes change without any edit.
  Segment ids survive the re-save: compare per segment (`capcut_build.py diff`), not by hash.

## Units
- Times: microseconds. The builder rounds every time to a whole frame first.
- Position (`clip.transform.x/y`): half-canvas units from the centre, y up (y = 1 is the top edge). Scale 1 = fit to the canvas.
- Keyframes (`common_keyframes`): one entry per property (`KFTypeScaleX`, `KFTypeScaleY`, `KFTypePositionX`,
  `KFTypePositionY`, `KFTypeAlpha`), each with a `keyframe_list` of {time_offset from segment start, values [v]}.
- Volume: linear (1.0 = 0 dB). Values above 1 are untested. Slider floor used: -30 dB.
- Adjust values roughly -1..1. HSL hue/saturation/lightness are whole numbers; colour types 1 red, 2 orange, 3 yellow verified.

## Structure
- `tracks[]`: {type video/text/audio, name, segments[]}. Track order = render order (`track_render_index`).
- Segment: `material_id`, `source_timerange` and `target_timerange` {start, duration}, `speed`, `volume`, `clip` (transform),
  `common_keyframes`, `extra_material_refs`.
- `materials{}`: lists by kind (`videos` hold both video and photo, `texts`, `audios`, `effects`, `hsl`, ...).
- Every segment needs a set of small helper materials listed in `extra_material_refs`, in a fixed order per kind
  (from the templates' `ref_kinds`): video and photo use speeds, placeholder_infos, canvases, material_animations,
  sound_channel_mappings, material_colors, (photo: loudnesses), vocal_separations; text uses material_animations; audio uses
  speeds, placeholder_infos, beats, sound_channel_mappings, vocal_separations. Adjust effects and HSL refs go after the first two.
- A speed change must be set on the segment and on its `speeds` helper material.
- Captions: `texts[].content` is a JSON string {text, styles[]}; each style covers a `range` [start, end) counted in
  characters, line breaks included. Colour per range in `fill.content.solid.color` (0..1 RGB); outline in `strokes`.
  `font_path` is an absolute TTF path.

## Templates (`assets/templates_capcut.json`)
- Harvested from real projects by `extract_templates.py` (personal paths and caption text removed; `{CAPCUT_DIR}` placeholder).
- Holds one example of each segment and material kind, each Adjust effect, one HSL entry, the helper materials and a keyframe.
- After a CapCut update: re-save (or make) a project that uses video, a still, a caption, audio, keyframes, Adjust and HSL in
  the new CapCut, run the updater into a new file, compare, then replace the templates and do one test install.

## Adding a new feature
1. Make it by hand in CapCut on a test project. Close CapCut.
2. Compare that project's JSON before and after (only the changed segment and its materials).
3. Add the new material or field to the templates and the builder; keep everything else the same.
4. Test install into a copied test project, verify, open in CapCut, then move the feature to "Works" in SKILL.md.
