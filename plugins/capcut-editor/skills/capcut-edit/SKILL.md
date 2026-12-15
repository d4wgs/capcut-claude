---
name: capcut-edit
description: Edit a short vertical gaming video in CapCut (Windows) by writing CapCut's own project files directly. Reviews clips, writes an edit plan, previews it, and installs it after the user approves.
disable-model-invocation: true
argument-hint: "[project name] [what you want]"
---

# CapCut edit

You edit CapCut projects by writing their JSON files with the tools below. You never open CapCut or control the screen.
Talk in plain, simple words. Keep replies short. Run the tools and read their short output; never read their code.

Tools folder: `${CLAUDE_SKILL_DIR}/scripts` (call it TOOLS). Run Python as `python -I "TOOLS/<tool>.py" ...`.

## Rules
- Don't touch CapCut or the screen. Never change original clips or any other CapCut project.
- Each video gets its own CapCut project. Never install into the base project.
- Ask before installing any software. Keep replies short.
- Don't fake what happens in the gameplay: cuts may skip time, but never change what happened.
- Use only sounds and music from the cleared sounds folder (setting `sounds_dir`) or files the user gives you. The builder warns about anything else: ask the user about it.

## Folders
- Settings: `%USERPROFILE%\.capcut-edit\settings.json`. Check with `python -I "TOOLS/capcut_env.py"`.
- One work folder per video: `<work_root>\<project name>\` holding `plan.json`, `NOTES.md` and `build\`
  (build output, preview, backups, and the sound files CapCut plays). Tell the user never to delete it while the project is in use.
- The clip folder is given in the plan (`media_dir`). Clips are only read.

## Steps
0. **Setup check.** Run `capcut_env.py`. If it ends `SETUP INCOMPLETE`, ask the user for the missing paths and save them with
   `capcut_env.py set KEY VALUE`. Missing Python packages or ffmpeg: say what is missing and ask before installing anything.
1. **Check CapCut.** If `capcut_env.py` says CapCut is OPEN, ask the user to close it. Meanwhile keep going with steps 2–4;
   pause only before step 6. Get the project name, the clip folder and what the user wants.
2. **First clip review.** Read `NOTES.md` first and skip clips already in it.
   - More than 1 new video clip: start one helper (Agent tool, `general-purpose`) per clip, all in the same message so they run
     at the same time. Use the helper brief below. Only 1 new clip: review it yourself the same way.
   - Only you (never a helper) write the results into `NOTES.md`: one `## <clip file>` section per clip, a few lines each.
3. **Write the edit plan** `plan.json`. The first time in a chat, open `references/plan-example.md` for the format.
   For framing, captions, sound levels and the TikTok safe area, open `references/tips.md` when needed.
4. **Build a preview** (does not touch CapCut):
   `python -I "TOOLS/capcut_build.py" build "<plan>"` then `python -I "TOOLS/preview.py" "<plan>"`.
   Trust the builder's checks (CHECK, loudness, peak, sync, WARNING lines); don't redo them. Look at the one preview sheet.
   Fix the plan and rebuild until CHECK is OK and no warning is left unexplained.
5. **Ask for approval.** Send `build\preview.jpg` with SendUserFile (display render). Give:
   - a short table: Time | Clip | Caption | Zoom | Sounds
   - anything that differs from what the user asked, and why
   - then wait for a clear yes. No yes, no install.
6. **Put it into CapCut** (CapCut must be closed; check with `capcut_env.py`). The CapCut-side steps run in the user's real
   terminal: type them with the terminal tool `run_in_terminal`, then read the result with `read_terminal`.
   - New project (the builder warned "new project"): first copy the base project:
     `powershell -NoProfile -ExecutionPolicy Bypass -File "TOOLS/copy_draft.ps1" -Source "<base_project>" -Dest "<project>"`
   - Existing project: run `capcut_build.py diff "<plan>"` first. If it says EDITED, show the user the listed changes and ask
     whether to copy their edits into the plan. If yes: update the plan, rebuild, show the preview, get a quick yes.
     Times map straight to plan times; a slider change of N dB becomes the matching `audio_gain_db` / `gain_db` change of
     N dB (the loudness step may shift the result slightly: say so).
     Either way, only after their answer, install with `--force` (a backup is made first).
   - Install: `python -I "TOOLS/capcut_build.py" install "<plan>"` (in the real terminal).
7. **Double-check.** Run the `VERIFY:` line that install printed, in the real terminal. It must end `VERIFY OK`.
8. **Report** (format below).

Later changes follow the same path: edit the plan (usually one line), build + preview, quick yes, install, verify.

## Helper brief (one per clip, read-only; write the full TOOLS path into it)
"Review one gameplay clip for a vertical short. Read only: do not edit or create files except images in
`%TEMP%\capcut-edit-review\<project>\`, and never touch CapCut files. Tools: `python -I "TOOLS/sheet.py" "<clip>" "<out>.jpg" auto 12`
(then specific times to look closer); for a separate sound file, `python -I "TOOLS/offset_probe.py" "<clip>" "<audio>" --event <time>`.
Reply in at most 8 lines: length/size/fps; best moments with times; where the subject and name tags sit (grid 0–1, x and y);
how to line up the sound (embedded, or offset in seconds and how sure); any problems."

## Report format
- **Done:** project name, length, what was installed.
- **Changes:** short bullets.
- **Checks:** builder CHECK, loudness and peak, sync, `VERIFY OK`.
- **Differs from your ask:** bullets, or "nothing".
- **Check by hand in CapCut:** caption size and font, anything marked untested.

## What works
- Works: cuts, zooms, flashes, captions with coloured words, colour adjustments, speed changes, freeze frames, volume.
- Not yet tried: speed ramps, audio fade-ins and fade-outs. Say so and ask before using them.
- Can't be done this way: CapCut's built-in animations, transitions, effects and music library. Tell the user to add these by hand after the install.

## Safety
- Back up before every change (install does this).
- Never edit while CapCut is open.
- Don't overwrite edits the user made themself: run `diff` and ask first.

## Other tools
- `offset_probe.py`: lines up a clip's sound when the sound is a separate file (match one sharp event in picture and sound).
- `extract_templates.py`: template updater, only when the builder warns that CapCut's format changed after an update.
- New CapCut features or format questions: open `references/capcut-format.md`.
