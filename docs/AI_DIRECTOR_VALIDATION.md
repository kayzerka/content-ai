# Validation ledger — AI Director V9–V11

## Executed in the available Linux test environment
- Exact Git blob copies of marketing_director_project_v1.py (3b578008378570018c10c6d9337fa44da57a4c2f) and marketing_director_visual_v1.py (6b102f0b3926bbfa1e50380020b14e25abd84885) tested. SQLite version conflict, historical read, first-revision migration, cut manifest and cue generation passed.
- A 12-second test copy of a real user-attached MP4 was used. Six visual samples at 0/2/4/6/8/10s passed. Source copy kept immutable. The original attachment is about 1353 seconds, outside the current 600-second project bound; it was not imported whole.
- Isolated reproduction of the existing sequential cut_file function on the real test copy produced two reordered 90-frame clips: total 180 frames, video and audio both 6.000 seconds, source copy SHA-256 unchanged. This is not a full API integration test.
- Exact V11 storyboard module (e64105f52495d5c41b78881451a4c8fa96a64344) checked before V11.1 QA addition. Scene zoom and image crop checks passed; final mixed audio mastering on the six-second cut: -14.63 LUFS, -1.50 dBTP. Synthetic tone fixture: -14.03 LUFS, -8.16 dBTP.
- Full updated JavaScript source parsed via JS engine; isolated JS zoom helper matched 1.0, 1.08, 1.0 at selected timestamps.

## Required on Mac
- Full pytest regression suite including new tests and actual browser checks.
- Current Qwen and DeepSeek calls against the full user recording, complete Whisper rerun after cut, apply/restore saved voice, persistent clip edits and final export. No assertion of full E2E success.
- Check actual 30fps renderer and final export verification with a 30–45s real video; verify audio mastering and caption/zoom parity.
- True editable non-destructive clip playback, semantic visual understanding, AI creative storyboard, Remotion, references, licensed B-roll/SFX/Earshot, mobile PWA and full server persistence are still unfinished.

## V11.1 QA execution
- Exact final storyboard module blob 5943f6d550145e3b42c30a4144c7186765fc2f85 tested using ffprobe on actual encoded synthetic vertical MP4. Accepted 1080×1920 H.264/AAC, 30 fps, 90 frames, 3.000s video and audio. Rejected incorrect requested duration and the horizontal 640×360 six-second real-source rough cut as a final vertical export. Full production render still unverified.
