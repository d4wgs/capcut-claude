# Tips: framing, captions, sound

## Choosing zoom spots
- Use the clip review grid (sheet.py): read the subject's x, y (0..1) and put that in `center`.
- Zoom for a reason: to show a small subject, or to kick on a hit. 1.1–1.7 is the normal range; above ~2 the picture gets soft.
- Use `punch` (+8–15%) exactly on the frame of a hit, landing or burst, and put the matching sound effect on the same time.
- Slow `push` (+5–10%) keeps a calm shot alive. Pan `center` slowly towards where the action is going.
- Keep consecutive shots of the same thing at a similar zoom and centre so the cut doesn't jump.
- When the next shot continues the same moment (a freeze, or the same clip later), match its framing to the end of the last shot.

## Name tags and captions
- Name tags float above heads. Note their y in the clip review and keep caption boxes clear of them, after zoom.
  Zoom moves them: for a vertical clip at scale s around centre (cx, cy), a source point y lands at 0.5 + (y - cy) * s
  of the screen height.
- Captions: short (2–5 words), one idea each, two lines at most. Break lines with `\n` when wider than ~80% of the screen.
- Colour one key word (red for danger, yellow or gold for rewards), not whole sentences.
- Keep each caption up at least ~1.2 s; change captions on cuts where possible.
- Font size is set per video: check it once by hand in CapCut, then keep it for the whole video.

## Safe area (TikTok and Shorts buttons)
On a 1080x1920 canvas:
- Top ~190 px (10%): status bar and tabs. Keep text below it.
- Bottom ~25% (below ~1440 px): caption, username and music line. Keep text and key action above it.
- Right ~150 px from about 900 px down: like/comment/share buttons. Keep faces and text left of it.
- Good caption centres: 400 px (top third) or 600–700 px. The preview sheet draws the top 10% and top-third lines.

## How loud
- Whole video: -14 LUFS, true peak under -1.5 dB (the builder does this; read its FINAL MIX line).
- Gameplay is the star: sound effects at or below the gameplay sound at the same moment.
- Music around 15–20 dB under gameplay. Duck it a further ~10 dB under big moments (`ducks`) and let it come back after.
- Ambience beds (wind, fire) quiet, mainly to fill silent gaps. The builder warns about any silent gap.
- The levels end up in CapCut's volume sliders (lowest -30 dB), so the user can rebalance by hand after install.

## Lining up sound
- If the video has its own sound, use the same file as `audio` with no offset.
- If the sound is a separate file, find one sharp event (a hit, a landing, a burst) and match picture to sound with
  offset_probe.py. Do it for a second event if you can. Matching the whole clip at once was unreliable.
- Add `check_events` at those moments; the builder reports the sound jump nearest to each one.
