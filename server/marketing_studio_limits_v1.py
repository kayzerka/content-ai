"""Resource bounds for local source-video projects, distinct from legacy TTS limits."""
MAX_PROJECT_SECONDS = 600
MIN_PROJECT_SECONDS = .1
MAX_CAPTIONS = 2000
MAX_SOURCE_WAV_BYTES = 55_000_000  # 600 s mono PCM16 44.1 kHz + headers
MAX_EXPORT_AUDIO_BYTES = 110_000_000  # up to 600 s stereo PCM16
MAX_EXPORT_AUDIO_BASE64 = ((MAX_EXPORT_AUDIO_BYTES + 2) // 3) * 4
