# AI Director — local Reels editing method

- Original video and reference assets are read-only. Work inside the per-video project directory.
- Inspect and transcribe, select spoken passages, tighten pauses, cut, then transcribe the cut again. All graphic and sound anchors must use the final cut word clock at 30 fps.
- Apply the selected saved style and persistent editing rules. Reference-derived rhythm is not a reason to copy somebody else's colors, signature or exact layout.
- Plan a hook in the first half-second if speech permits, hold it for three seconds; vary the visual design about every one to three seconds. Prefer a real spoken CTA in the last four to six seconds; never invent it.
- Design a unique scene around the meaning and the selected words, not just a subtitle on a fixed rectangle. Use real React JSX and frame-relative animation. Shared Remotion code handles the video, safe caption layer, transitions, tracking and masks.
- Keep the bottom 235 pixels and the face clear. No fabricated numbers or claims. Use the selected accent and type tokens; do not color-grade footage or add an unsolicited signature.
- Recorded sound first: local library, then commercial-use CC0/CC BY sources. Earshot must listen and reject weak/synthetic candidates; never silently replace the listening step with duration matching.
- Review and approve the storyboard before generating individual scene source. Render the first fifteen seconds at half resolution, revise the direction if necessary. Reuse exactly the same approved source and soundtrack at final export. Keep versioned outputs.
- Final target 1080x1920 H.264, 30fps. Master to -14 LUFS and <= -1 dBTP when mastering is enabled. Report actual sound gaps, timing and verification failures rather than marking them passed.
