# AI Director V1 — initial integration

Base: kayzerka/content-ai sync/voice-local-20261128, c300601 (studio 6.14.44). Never merge into Render main. This is a staged, opt-in feature for the local studio; no Render changes.

## Implemented
- Read-only AI animation proposal for existing text layers (no new text, timing, media, or publishing).
- Local-only, DeepSeek-only, and explicitly selected hybrid (local first, DeepSeek on invalid/unavailable local output).
- Strict JSON, allowed effects, exact layer IDs, campaign/content revision checks, existing CRM authorization.
- Studio controls preview the proposed effects and ask before applying; existing render path remains unchanged.
- AI output never executes code or supplies file paths.

## Configuration on Mac
- AI_DIRECTOR_ENABLED=1 enables the route.
- AI_DIRECTOR_LOCAL_URL must be the verified, dedicated lightweight Qwen llama.cpp /completion loopback endpoint. No default, no automatic model startup, no reuse of LOCAL_LLM_URL. Verify the served model before setting this variable (port 8082 is only a candidate, not confirmed).
- DeepSeek uses existing DEEPSEEK_API_KEY, DEEPSEEK_MODEL and DEEPSEEK_API_BASE/DEEPSEEK_BASE_URL.
- Hybrid sends only current layer text and effect IDs to DeepSeek if local fails. Local mode never calls DeepSeek.
- No new Python dependencies. No Anthropic or OpenAI API.

## Test
From repository root: python -m pytest -q tests/test_ai_director_v1.py tests/test_studio_word_animation_sync_v1.py
Also check node --check server/static/js/marketing-publication-center-v1.js, existing studio tests, and manually verify preview/export with a real Qwen and DeepSeek before enabling. Do not merge over uncommitted local changes.

## Next stages (not implemented)
1. Server-side revisioned timeline and media storage, cue IDs/word alignment reuse, job queue.
2. iPhone MOV/HEVC/HDR ingest, resumable uploads and proxies; editable video clips.
3. Storyboard and silence cuts, licensed SFX, true 30 FPS renderer and preview/export parity.
4. Dedicated least-privilege mobile auth and HTTPS route; PWA manifest, touch controls, progress. Never expose CRM admin session/token to the phone. Keep existing Meta gateway and tunnel configuration intact.
5. Existing approved asset publication pathway, no auto-publish without explicit approval.

## Lightweight Qwen transport
Uses ChatML and finite GBNF with exact layer IDs; batches up to three layers, 32 + 24 tokens per layer per batch (maximum 104), 180-second read timeout per batch. A failed batch rejects the whole local proposal. No automatic cloud retry in local mode. Real-machine latency and grammar compatibility must be checked before activation.

## Animation proposal quality
The explicit auto-animation action proposes actual supported effects, not `none`. Static input and manual `none` in the editor remain supported. Role-based prompt hints guide the choice, and external_ai_used identifies successful DeepSeek generation. Visual quality and distinct choices are not guaranteed by schema validation alone. No change to timeline, audio or rendering.

## Source video analysis V1
Select an uploaded MP4 background (3–60 seconds with audio), click Analyze video · Whisper. It uses existing local Whisper small.pt and ffmpeg, returns the source transcript, actual word timings, caption groups and pause candidates. Applying imports mono PCM into the existing manual voice track only when the project has no voice, and stores an editable caption track in browser localStorage scoped to content revision. No source media is changed. Captions are painted in Live Preview and burned in by the existing renderer; timing is shared, exact font/geometry parity is not yet certified. Original audio is decoded/downmixed to mono 44.1 kHz. A changed background/voice timing blocks export until captions are cleared or the matching source is restored. Existing text layers and music remain. No automatic cuts, no SFX, no full storyboard or PWA yet. Analyze may take several minutes; no cloud call. Test with actual uploaded media before rollout.

## Source ingest V2
Dedicated source MP4 upload and extract-current-source action call a local ffmpeg-only endpoint; Whisper is not required for audio import. Existing silent background upload remains unchanged. Import uses current manual voice track storage and duration, and refuses to overwrite an existing voice. Whisper captions can be applied later to the same unmodified source WAV without a second voice import; exact bytes and timing are checked at apply. Existing 3–60s and 100MB limits remain. Browser and actual-machine tests required.

## Studio workspace V1
AI Studio groups all tasks by planned date, with format/search filters and one mounted editor. Selection is per campaign in sessionStorage; unsaved publication text remains in memory while switching tasks (save version before reload). Existing media storage keys and editor are unchanged. Video tasks always show an AI Director entry, with a specific blocked-state reason when the backend's editable_media/product/revision rules forbid edits. Image and unsupported formats are labeled separately. No publication or campaign-state override. Browser navigation and restore regression tests required.

## Private draft editing (revision 0)
PLAN_READY/REVIEW_REQUIRED campaigns with DRAFT materials can import media, analyze with AI Director, extract audio, and render privately without first generating publication copy. Revision zero cannot create publication media references, verified assets, selected assets or public URLs. Existing active/stale state guards remain. On the first saved/generated text, private media rows carry forward without public verification; server voice files are copied to revision 1 while retaining revision 0. The browser copies known missing studio settings and IndexedDB tracks on opening revision 1, without replacing existing revision-1 settings. Final public output must be rendered again at the saved revision. Cross-filesystem/database/browser migration is not a single atomic transaction; original files remain available. No change to subsequent text revision semantics. Test first-save restore in the actual browser.

## Primary AI Director action V2
The top AI Director button runs the local source video analysis and applies original audio/captions to the existing editor after input and voice checks. It is not a navigation-only button. The director panel is outside the preview-mode containers so results/errors stay visible. A currently viewed uploaded MP4 may be selected as input; generated renders are not treated as source files. Existing unrelated audio is protected; existing subtitles require confirmation. Actual video cuts, AI visual storyboard, SFX and mobile workflow remain separate future stages. Browser end-to-end verification is still required.

## Studio sections V3
The existing editor DOM is organized into Media, Montage, Text, Voice and Export collapsible sections. One shared preview/timeline remains; section navigation does not run AI or recreate tracks. Exactly one main AI Director button runs the existing local video workflow. Animation suggestions are a separate text tool, not a second Director. Voice editing follows the same selected text layer with a synchronized selector. JPEG input belongs to Media; importing finished MP4 belongs to Export. No changes to backend, storage keys, models, or publishing permissions. Browser layout/restore and actual controls require verification on Mac.

## Unified media import V4
One file picker in Media. Default auto routes MP4 to private source video with immediate audio extraction, duration and existing timeline; JPEG/PNG/WebP are routed according to current material format. Explicit silent background and finished-file modes use the same picker. Existing source audio remains protected against replacement. Upload errors are shown inline; codec/container errors are distinct. H.264 MP4, 3–60 seconds for source audio, 100 MB video and 8 MB image limits remain. Existing media and publication controls unchanged. Browser end-to-end testing required.

## Full source project V5
Source import and timeline accept 0.1–600 seconds with full mono PCM, independent of AI enablement. Audio import updates duration and dispatches input to redraw ruler/track geometry; restore and trim no longer clamp source audio to 60 seconds. Existing saved MP4 can be selected once in auto mode to import sound when the voice track is empty. Failed extraction keeps the uploaded source selected. Whisper caption timings and export schema support longer projects; renderer uses duration-scaled timeouts and disk-space guard. Exports outside 3–60 seconds stay private and are never auto-selected or verified for publication. Legacy Zonos3 generation/word-replacement and music loop-specific bounds are unchanged. MP4 upload cap remains 100 MB, H.264 only. Original WAV is mono PCM and transported as bounded base64; long clips incur more memory/disk cost. A real long-file browser test and local render remain necessary.

## Director model selection V6
The single provider selector is in Montage / AI Director; the Text animation tool uses the same setting. Selection is saved per material in browser localStorage, default local. Source audio ingest and Whisper are always local. After Whisper and caption application, the main action invokes the chosen provider for text effects with a bounded speech-context sample (first, middle, last subtitle cues, max 900 characters). If existing text layers are present, validated effects are applied using the existing layer mechanism. With no layers, the model returns visible recommendations for sampled spoken phrases, not new layers or animated captions. The report names the actual provider and fallback; a provider failure does not undo successful Whisper captions/audio. Local-only mode never calls DeepSeek. No new paid API, no new model, no automatic scene cuts or caption animation changes. Browser and actual DeepSeek verification remain required.

## Caption style V7
Text / Caption styling now offers four presets and independent enabled, size, text/background color, opacity, vertical position, font family, uppercase and outline controls. Shared logical geometry and parameters drive Live Preview and server export. A sample is rendered immediately. Style persists per material revision independently of caption text, survives reanalysis, and is copied on first text save. Disabling subtitles retains the timed cue list and avoids caption export. Browser and Pillow fonts can differ slightly; exact raster parity not certified. This change does not implement semantic editing, pause cutting, or visual-frame analysis.

## Semantic rough cut V8
See docs/AI_DIRECTOR_MASTER_PLAN.md for implementation contract. Goal, target length, optional silence tightening and strongest-first order use the existing selector. All recognized words are grouped and scored; selected complete passages can be deselected/reordered, then FFmpeg actually cuts and concatenates video/audio together. A private derivative is re-transcribed and previewed; explicit apply backs up original voice and replaces source in editor. Existing text/music are not remapped. No visual understanding or true clip timeline yet. Tests require local execution.
