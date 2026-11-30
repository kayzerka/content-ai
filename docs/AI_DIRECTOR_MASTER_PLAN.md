# AI Director — master implementation prompt and acceptance contract

Goal: implement the workflow described in AI-монтажер Наталія Гладкова.pdf, not merely subtitle generation. The PDF describes a workflow, not downloadable source code. Integrate with the existing studio on Mac, keep Render as the existing Instagram gateway, use only existing Qwen and DeepSeek providers, preserve immutable originals and publication permissions. Use the existing editor and a single canonical project timeline. No fake success or hidden fallback.

## Delivery sequence
1. Source ingest: probe metadata, original audio, immutable assets, contact sheet and diagnostics.
2. Full speech transcription with word timestamps; natural-language editing objective.
3. Semantic scoring of all passages, remove repetitions and unnecessary explanations, select strongest coherent excerpts, editable ordered keep-ranges. Never invent spoken words or timestamps.
4. Actual synchronized A/V cutting at a common frame clock, source-to-output time map, re-transcribe the cut. Review plan then actual preview. Preserve original and previous work.
5. Evolve from a flattened rough cut to independently editable source-linked A/V clips in one canonical persistent timeline; support trim, move, remove, reorder and undo without re-encoding originals.
6. Scene/visual analysis: sample frames at 1–2 s, analyze cuts, composition, motion, quality and shot constraints. Text-only models must not claim to see images. Select local visual tooling after measuring hardware.
7. Reference style analysis and saved STYLE/brand profiles, method rules, project versioning; shared cues.json for visual and audio events. Storyboard time / spoken word / visual / audio.
8. Implement Remotion composition where necessary, real 30fps, zoom 4–8% at cuts where appropriate, two subtitle layers, B-roll, graphic inserts, transitions and CTA. Use existing renderer where possible, no duplicate editor.
9. Licensed real SFX library, Openverse CC0/CC BY candidates and Earshot ranking if compatible; audio mixing target -14 LUFS and <= -1 dBTP; voice foreground. Credits and QA.
10. Mobile browser/PWA, upload original phone formats, local job queue, resumability, server persistence, secure access independent of Instagram gateway.
11. End-to-end acceptance: 5-minute real recording, user goal, 30–45s edited result, visual/audio sync, actual playable video, editable project, final export and no unintended publication.

## Current implementation status (V8)
- Ingest and existing speech/subtitles/style tools: implemented, prior regression tests; actual new browser paths need verification.
- V8 semantic scoring and real FFmpeg A/V concatenation: code and tests added. Scores are based on every recognized passage in batches, not image understanding; budget-based selection is deterministic and user may deselect/reorder. Chosen passages are cut on a common 30fps clock; long internal gaps are shortened, not all breaths or duplicates detected. Model can fail or select weak passages; no claim of guaranteed editorial quality.
- V8 produces a private, playable MP4, re-transcribes it and returns its time map. It can replace the existing source and original voice after explicit approval and backup, while preserving original media. Other text/music edits are not remapped. Clip-level non-destructive timeline, persisted plan, shared cues.json, visual analysis, Remotion, SFX and mobile remain open. No publication.
- Acceptance requires actual tests and a real Mac/browser run. Do not mark the entire system complete until all criteria pass.

## V9 — source-linked edit decision versions and cues
Server SQLite stores immutable plan versions with optimistic version checks, source asset IDs, ordered passage ranges, selection flags and goal. Frame IN/OUT and ordering are editable; save and restore older versions, rerender from original. A derivative stores exact source/output frame map and cues manifest with actual re-transcribed words and caption events. Existing video lane displays clip boundaries when a rendered cut is active; changes require reconforming via FFmpeg, not live non-destructive clip playback. Original audio is byte-checked before applying a new cut, and backed up. Draft-to-first-revision copies plan/manifest metadata, preserving original revision. No SFX/visual event scheduling yet. Actual Mac/browser regression and real footage checks required.

## V10 — measured visual analysis
FFmpeg samples source frames every 2 seconds at low resolution locally. Measured brightness, contrast, edge detail, interframe change and clipped pixel fraction are attached to passages and sent as numeric hints to the chosen text model. The raw images never go to DeepSeek. Technical quality breaks relevance ties; conservative cross-batch near-verbatim duplicate rejection applies to passages with at least five distinct words. This is not semantic image understanding, facial expression analysis or reliable scene-cut detection. No new model installed. A real user recording, reference analysis and storyboard effects remain open. Tests added for synthetic media and feature scoring.

## V11 — deterministic scene effects and final mix mastering
A shared source/output frame map generates hard-cut scenes and alternating 4%/8% smooth zoom accents (or no zoom). These are deterministic presets, not yet AI creative storyboards. The same frame-based scale is used in Canvas and Pillow export; 30 actual source frames per second for Director scene renders. Selected style persists with the material. The downloadable cues manifest includes visual events and no invented SFX events. Optional two-pass FFmpeg loudnorm masters the final mixed audio; the actual encoded result is remeasured and rejected if outside -14±1 LUFS or over -1 dBTP. Preview audio remains the existing unmastered mix; final export mastering is distinct. No Remotion, SFX/B-roll, semantic visual model or mobile UI implemented here. Linux module/media checks do not replace Mac/browser regression.

## V11.1 — final MP4 acceptance checks
All Director derivative exports use true 30 fps even with zoom and mastering disabled. Before persisting a finished output, ffprobe verifies 1080×1920 H.264, AAC, actual frame count and audio/video/format duration agreement. Errors block persistence and publication selection. QA measurements returned to the studio; this is technical QA, not editorial/content QA. No Mac/browser E2E result yet.
