"""Director-only Whisper quality settings. Never alters voice synthesis alignment."""
import os
from pathlib import Path

DEFAULT_PROMPT = ("Українська мова, природне мовлення. Терміни: карма, кармічний, "
                  "регресія, медитація, аркан, помірність, хорарна астрологія, "
                  "нумерологія, фотосесія, стовідсотково, свічки.")

DIRECTOR_ASR_CODE = """
import json, sys, torch, whisper
torch.set_num_threads(4)
model = whisper.load_model(sys.argv[2], device='cpu')
beam = int(sys.argv[3])
prompt = sys.argv[4]
r = model.transcribe(sys.argv[1], language='uk', fp16=False, word_timestamps=True,
                     temperature=0, beam_size=beam, condition_on_previous_text=False,
                     initial_prompt=prompt or None, verbose=None)
print(json.dumps([w for s in r['segments'] for w in s.get('words', [])], ensure_ascii=False))
"""


def settings(default_model):
    override=os.getenv("AI_DIRECTOR_ASR_MODEL","").strip()
    model=Path(override).expanduser() if override else Path(default_model)
    if not model.is_file():
        raise ValueError("director_whisper_model_missing" if override else "local_whisper_not_configured")
    profile=os.getenv("AI_DIRECTOR_ASR_PROFILE","accurate").strip().lower()
    if profile not in ("accurate","fast"):
        raise ValueError("director_whisper_invalid_profile")
    prompt=os.getenv("AI_DIRECTOR_ASR_PROMPT",DEFAULT_PROMPT).strip()
    if len(prompt)>1000:
        raise ValueError("director_whisper_prompt_too_long")
    return model,profile,5 if profile=="accurate" else 1,prompt


def confidence(words):
    # Whisper probabilities are heuristic, not calibrated word error rates.
    return {"word_count":len(words),
            "low_confidence_words":sum(w["probability"]<.5 for w in words),
            "threshold":.5}
