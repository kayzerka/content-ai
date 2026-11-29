"""Local ZONOS3 voice clips for marketing studio; no publishing or remote TTS."""
import hashlib
import math
import json
import os
import re
import shutil
import subprocess
import threading
import time
import unicodedata
import wave
from array import array
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi import Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import Literal
from marketing_voice_prosody_v1 import correct_vowel
from marketing_voice_acoustic_v1 import locate_word, vowel_bounds, stretch_vowel, stress_prominence

ROOT = Path(os.getenv("ZONOS3_ROOT", "/Volumes/B/Regresolog/zonos3_voice_engine"))
VOICE = Path(os.getenv("ZONOS3_VOICE", str(ROOT / "output/raw_reference_20261127_150040/Dasha_voice_codes.npy")))
ASR = Path(os.getenv("ZONOS3_ASR_PYTHON", "/Volumes/B/Regresolog/mova_voice_engine/asr_venv/bin/python"))
ASR_MODEL = Path(os.getenv("ZONOS3_ASR_MODEL", "/Volumes/B/Regresolog/mova_voice_engine/models/whisper/small.pt"))
STORE = Path(os.getenv("ZONOS3_STUDIO_STORE", str(Path(__file__).parent / "data/marketing_voice_v1")))
BASE = "/marketing/v1/campaigns/{cid}/content/{tid}/voice"
LOCK = threading.Lock()
WORD = re.compile(r"[^\W_]+(?:[’'\u02bc-][^\W_]+)*", re.UNICODE)
KEY = r"^[A-Za-z0-9_-]{1,64}$"
ASSET = re.compile(r"^[0-9a-f]{32}$")
REFERENCE_TEXT = "Вітаю вас. Сьогодні я хочу поділитися з вами своїм досвідом та розповісти, як наші щоденні рішення впливають на наше майбутнє."
REFERENCE_WAV = ROOT / "output/dasha_phonetics_20261127_161042/Dasha_CFG_2.4_PLAIN.wav"

class Settings(BaseModel):
    similarity: float = Field(2.4, ge=1.8, le=2.4)
    speed: float = Field(1, ge=.75, le=1.30)
    expression: float = Field(0, ge=-2, le=2)
    energy: float = Field(0, ge=-1.5, le=1.5)
    loudness: float = Field(0, ge=-1, le=1)
    dynamics: float = Field(0, ge=0, le=100)
    emotion: Literal["neutral", "serene"] = "neutral"
    seed: int = Field(42, ge=0, le=2147483647)

class TimelineWordAlignment(BaseModel):
    revision: int = Field(ge=0)
    data: str = Field(min_length=1, max_length=15000000)
    texts: list[str] = Field(min_length=1, max_length=12)
    ranges: list[tuple[float,float]] | None = Field(default=None,max_length=12)
    manual_bounds: list[list[tuple[float,float] | None]] | None = Field(default=None,max_length=12)

class LayerSnapshot(BaseModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    size: int = Field(ge=10, le=100)
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    serif: bool = True
    align: Literal["left","center","right"] = "center"
    animation: Literal["none","word","zoom","left","right","bottom","fade","typing"] = "none"
    start: float = Field(0, ge=0, le=60)
    speed: float = Field(1.2, ge=.1, le=60)

class Pronunciation(BaseModel):
    mode: Literal["text", "ipa"]
    value: str = Field(min_length=1, max_length=100)

class StressOverride(BaseModel):
    start: int = Field(ge=0, le=500)
    end: int = Field(gt=0, le=500)
    vowel: int = Field(ge=0, le=99)
    method: Literal["acute", "acoustic"] = "acoustic"

class Generate(BaseModel):
    stress_override: StressOverride | None = None
    remember_stress: bool = False
    use_saved_pronunciations: bool = True
    phrase_phonetics: bool = False
    auto_ipa_uk: bool = False
    phrase_stress_overrides: list[StressOverride] = Field(default_factory=list, max_length=3)
    layer: LayerSnapshot | None = None
    revision: int = Field(ge=0)
    layer_key: str = Field(pattern=KEY)
    text: str = Field(min_length=1, max_length=500)
    settings: Settings = Field(default_factory=Settings)

class WordEffects(BaseModel):
    duration_factor: float = Field(1, ge=.65, le=1.8)
    gain_db: float = Field(0, ge=-6, le=6)
    pitch_semitones: float = Field(0, ge=-3, le=3)

class ReplaceWord(Generate):
    vowel_duration_factor: float = Field(1, ge=.65, le=1.8)
    word_effects: WordEffects | None = None
    preview_only: bool = False
    generate_acoustic_take: bool = False
    original_pcm_take: bool = False
    original_word_bounds: tuple[float,float] | None = None
    pronunciation: Pronunciation | None = None
    asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    start: int = Field(ge=0, le=500)
    end: int = Field(gt=0, le=500)

class AcceptWord(BaseModel):
    revision: int = Field(ge=0)
    layer_key: str = Field(pattern=KEY)
    asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    candidate_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    remember: bool = False

class WordBoundsRequest(BaseModel):
    revision: int = Field(ge=0)
    layer_key: str = Field(pattern=KEY)
    asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    start: int = Field(ge=0, le=500)
    end: int = Field(gt=0, le=500)

class TakeRequest(BaseModel):
    revision: int = Field(ge=0)
    layer_key: str = Field(pattern=KEY)
    asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    take_id: str = Field(pattern=r"^[0-9a-f]{32}$")

class ProsodyRequest(TakeRequest):
    vowel_start: float = Field(ge=0, le=60)
    vowel_end: float = Field(gt=0, le=60)
    duration_factor: float = Field(1.4, ge=.65, le=1.8)
    gain_db: float = Field(3, ge=-6, le=6)
    pitch_semitones: float = Field(1, ge=-3, le=3)

class AutoTimelineInsert(TakeRequest):
    remember: bool = False
    confirm_unverified: bool = False

class TimelineInsert(TakeRequest):
    confirm_unverified: bool = False
    old_start: float = Field(ge=0, le=60)
    old_end: float = Field(gt=0, le=60)
    new_start: float = Field(0, ge=0, le=60)
    new_end: float | None = Field(None, gt=0, le=60)
    remember: bool = False

class TimelineEdit(BaseModel):
    revision: int = Field(ge=0)
    layer_key: str = Field(pattern=KEY)
    asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    clip_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    position: int = Field(ge=0, le=2646000)
    length: int = Field(gt=0, le=2646000)
    source_start: int = Field(ge=0, le=2646000)
    source_end: int = Field(gt=0, le=2646000)
    fade_in_samples: int | None = Field(None, ge=0, le=2646000)
    fade_out_samples: int | None = Field(None, ge=0, le=2646000)

class TimelineRegion(BaseModel):
    revision: int = Field(ge=0)
    layer_key: str = Field(pattern=KEY)
    asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    start: int = Field(ge=0, le=2646000)
    end: int = Field(gt=0, le=2646000)
    split_at: int | None = Field(None, ge=0, le=2646000)
    operation: Literal["isolate", "split", "glue", "cut"] = "isolate"


class TimelineDelete(BaseModel):
    revision: int = Field(ge=0)
    layer_key: str = Field(pattern=KEY)
    asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    clip_id: str = Field(pattern=r"^[0-9a-f]{32}$")

class TimelineGain(BaseModel):
    revision: int = Field(ge=0)
    layer_key: str = Field(pattern=KEY)
    asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    clip_id: str | None = Field(None, pattern=r"^[0-9a-f]{32}$")
    gain_db: float = Field(ge=-24, le=12, allow_inf_nan=False)


class OriginalProsodyRequest(BaseModel):
    revision: int = Field(ge=0)
    layer_key: str = Field(pattern=KEY)
    asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    stress_override: StressOverride
    word_start: float = Field(ge=0, le=60)
    word_end: float = Field(gt=0, le=60)
    vowel_start: float = Field(ge=0, le=60)
    vowel_end: float = Field(gt=0, le=60)
    duration_factor: float = Field(1.4, ge=.65, le=1.8)
    gain_db: float = Field(3, ge=-6, le=6)
    pitch_semitones: float = Field(1, ge=-3, le=3)

class ManualSplice(TakeRequest):
    old_start: float = Field(ge=0, le=60)
    old_end: float = Field(gt=0, le=60)
    new_start: float = Field(ge=0, le=60)
    new_end: float = Field(gt=0, le=60)

def norm(s):
    s = unicodedata.normalize("NFC", s).casefold().replace("’", "'").replace("\u02bc", "'")
    return s.replace("\u0301", "")

def words(text):
    return [(norm(m.group()), m.start(), m.end()) for m in WORD.finditer(text)]

def stress_rule(text, override):
    override = StressOverride.model_validate(override)
    a,b = override.start,override.end
    word = next((w for w,lo,hi in words(text) if (lo,hi)==(a,b)), None)
    if word is None:
        raise ValueError("stress_select_exact_word")
    source = text[a:b]
    i = override.vowel
    if i >= len(source) or source[i].casefold() not in "аеєиіїоуюя":
        raise ValueError("stress_select_ukrainian_vowel")
    if override.method == "acute":
        value = source[:i+1] + "\u0301" + source[i+1:]
    else:
        # Acoustic stress uses unchanged spelling.
        value = source
    return {"start":a,"end":b,"word":word,
            "pronunciation":{"mode":"text","value":value},
            "stress":override.model_dump()}

def render_pronunciation(rule):
    rule = Pronunciation.model_validate(rule)
    value = unicodedata.normalize("NFC", rule.value.strip())
    if not value:
        raise ValueError("empty_pronunciation")
    if rule.mode == "ipa":
        # The released phoneme inventory does not include lexical stress marks.
        if any(c in value for c in "ˈˌ\u0301. "):
            raise ValueError("ipa_stress_or_separator_not_supported")
        if not all(unicodedata.category(c)[0] in "LM" or c == "ː" for c in value):
            raise ValueError("invalid_ipa_symbols")
        return "\ue000" + value + "\ue001"
    # Preserve user-entered acute accent for experimental orthographic prompts.
    # No automatic accent insertion: the base model can misread those marks.
    if not all(c in "’'ʼ- \u0301" or unicodedata.category(c).startswith("L") for c in value):
        raise ValueError("invalid_pronunciation_text")
    return value

def ukrainian_lengthened_ipa(word, vowel_index, raw_ipa=None):
    """Native EDIT conditioning: use Ukrainian eSpeak phones and the
    checkpoint's existing length symbol. Never invent stress-token IDs."""
    vowels="аеєиіїоуюя"
    letters=[i for i,c in enumerate(word) if c.casefold() in vowels]
    if vowel_index not in letters:
        raise ValueError("stress_select_ukrainian_vowel")
    if raw_ipa is None:
        exe=os.getenv("ZONOS3_ESPEAK_CLI") or shutil.which("espeak-ng")
        if not exe:
            exe=next((str(p) for p in (Path("/usr/local/bin/espeak-ng"),Path("/opt/homebrew/bin/espeak-ng")) if p.is_file()),None)
        if not exe:
            raise ValueError("ukrainian_phonemizer_missing")
        try:
            proc=subprocess.run([exe,"-q","--ipa","-v","uk",word],
                                capture_output=True,text=True,timeout=8)
        except (OSError,subprocess.SubprocessError) as exc:
            raise ValueError("ukrainian_phonemizer_failed") from exc
        if proc.returncode:
            raise ValueError("ukrainian_phonemizer_failed")
        raw_ipa=proc.stdout
    ipa=unicodedata.normalize("NFC",raw_ipa)
    ipa="".join(c for c in ipa if c not in "ˈˌ.‿'-_\u200d\u200c" and not c.isspace())
    ipa=ipa.replace("g","ɡ").replace(":","ː")
    # Match the inventory supplied by the installed EDIT model. Unknown
    # symbols must not turn into unintended BPE or zero embeddings.
    inventory=set("abcdefhijklmnopqrstuvwxyz²³¹ãäæçïðõøħĩŋœũɐɑɒɓɔɕɖɗɘəɚɛɜɝɟɡɣɤɥɦɧɨɪɫɭɯɰɱɲɳɴɵɸɹɻɽʀʁʂʃʈʉʊʋʌʍʎʏʐʑʒʔʕʝʰʱʲʷʼˀːˣˤ˥˦˧˨˩̝̞̟̠̥̩̪̯̹͈̃̊̍̚͡βθχᵝẽỹ⁴⁵⁻⁽⁾")
    if not ipa or any(c not in inventory for c in ipa):
        raise ValueError("ukrainian_ipa_unsupported")
    # The iotation glide j is not a vowel. Count the phonetic nuclei.
    nuclei=[i for i,c in enumerate(ipa) if c in "aeiouyɐɑɒæɔəɚɛɜɝɘɨɪɯɵɤʉʊʌʏøœãĩõũẽỹ"]
    if len(nuclei)!=len(letters):
        raise ValueError("ukrainian_vowel_mapping_uncertain")
    index=nuclei[letters.index(vowel_index)]
    after=index+1
    while after<len(ipa) and unicodedata.combining(ipa[after]):
        after+=1
    modified=ipa if ipa[after:after+1]=="ː" else ipa[:after]+"ː"+ipa[after:]
    return {"base_ipa":ipa,"ipa":modified,"letter":word[vowel_index],
            "letter_index":vowel_index,"phone_index":index,
            "method":"uk_espeak_native_length_v1","lexical_stress_guaranteed":False}


def ukrainian_allophone_ipa(word, vowel_index, raw_ipa=None):
    """Use HolosTTS IPA-UK and retain its stress-dependent allophones."""
    if vowel_index < 0 or vowel_index >= len(word) or word[vowel_index].casefold() not in "аеєиіїоуюя":
        raise ValueError("stress_select_ukrainian_vowel")
    marked=word[:vowel_index+1]+"\u0301"+word[vowel_index+1:]
    if raw_ipa is None:
        exe=Path(os.getenv("ZONOS3_IPA_UK_PYTHON",
                          "/Volumes/B/Regresolog/holos_tts_engine/venv/bin/python"))
        if not exe.is_file():
            raise ValueError("ipa_uk_python_missing")
        try:
            proc=subprocess.run([str(exe),"-c",
                "import sys; from ipa_uk import ipa; print(ipa(sys.argv[1],check_accent=True))",
                marked],capture_output=True,text=True,timeout=10)
        except (OSError,subprocess.SubprocessError) as exc:
            raise ValueError("ipa_uk_phonemizer_failed") from exc
        if proc.returncode:
            print("ZONOS3 IPA-UK:",proc.stderr[-1500:],flush=True)
            raise ValueError("ipa_uk_phonemizer_failed")
        raw_ipa=proc.stdout
    raw_ipa=raw_ipa.strip()
    phones=raw_ipa.replace("ˈ","").replace("ˌ","")
    inventory=set("abcdefhijklmnopqrstuvwxyz²³¹ãäæçïðõøħĩŋœũɐɑɒɓɔɕɖɗɘəɚɛɜɝɟɡɣɤɥɦɧɨɪɫɭɯɰɱɲɳɴɵɸɹɻɽʀʁʂʃʈʉʊʋʌʍʎʏʐʑʒʔʕʝʰʱʲʷʼˀːˣˤ˥˦˧˨˩̝̞̟̠̥̩̪̯̹͈̃̊̍̚͡βθχᵝẽỹ⁴⁵⁻⁽⁾")
    if not phones or any(c not in inventory for c in phones):
        raise ValueError("ukrainian_ipa_unsupported")
    return {"ipa":phones,"raw_ipa":raw_ipa,"marked_word":marked,
            "letter_index":vowel_index,"method":"ipa_uk_allophones_v1",
            "lexical_stress_guaranteed":False}


def contextual_ipa_rules(text, overrides, *, phonemize=None):
    phonemize=phonemize or ukrainian_allophone_ipa
    tokens=words(text)
    if not overrides or len(overrides)>3 or len(overrides)>=len(tokens):
        raise ValueError("contextual_ipa_requires_plain_context")
    rules=[]
    seen=set()
    report=[]
    for override in overrides:
        override=StressOverride.model_validate(override)
        rule=stress_rule(text,override)
        a,b=rule["start"],rule["end"]
        if (a,b) in seen:
            raise ValueError("contextual_ipa_duplicate_word")
        seen.add((a,b))
        native=phonemize(text[a:b],override.vowel)
        rules.append({"start":a,"end":b,"word":rule["word"],
                      "pronunciation":{"mode":"ipa","value":native["ipa"]},
                      "ipa_uk_vowel":override.vowel})
        report.append({"start":a,"end":b,"word":text[a:b],**native})
    return rules,report


def dictionary_stressed_text(text):
    """Run the installed local dictionary CLI. No implicit package installs,
    Stanza model downloads, network calls or neural inference."""
    exe=os.getenv("ZONOS3_STRESS_CLI")
    if not exe:
        local=ROOT/"stress_venv/bin/ukrainian-word-stress"
        exe=str(local) if local.is_file() else shutil.which("ukrainian-word-stress")
    if not exe:
        raise ValueError("ukrainian_stress_dictionary_missing")
    try:
        proc=subprocess.run([exe,"--disambiguation=dictionary","--on-ambiguity=skip","--symbol=combining"],
                            input=text,text=True,capture_output=True,timeout=25)
    except (OSError,subprocess.SubprocessError) as exc:
        raise ValueError("ukrainian_stress_dictionary_failed") from exc
    if proc.returncode:
        print("ZONOS3 STRESS DICTIONARY:",proc.stderr[-1500:],flush=True)
        raise ValueError("ukrainian_stress_dictionary_failed")
    return proc.stdout.rstrip("\r\n")


def phrase_phonetic_plan(text, manual_rules, *, stressify=None, lengthen=None):
    """Build mixed orthographic/IPA conditioning for one phrase.
    Dictionary marks select vowel nuclei; length is an experimental proxy
    for lexical stress, not an actual stress token. Uncertain words are
    left in ordinary text. No separate TTS call for individual words.
    """
    stressify=stressify or dictionary_stressed_text
    lengthen=lengthen or ukrainian_lengthened_ipa
    if any(c in text for c in "\u0301\u00b4\ue000\ue001"):
        raise ValueError("phrase_phonetics_plain_text_required")
    core=text.strip()
    offset=len(text)-len(text.lstrip())
    marked=stressify(core)
    plain=[]
    accents=set()
    for c in marked:
        if c in "\u0301\u00b4":
            if plain:
                accents.add(offset+len(plain)-1)
        else:
            plain.append(c)
    if "".join(plain)!=core:
        raise ValueError("ukrainian_stress_dictionary_text_changed")
    occupied={(r["start"],r["end"]) for r in manual_rules}
    rules=list(manual_rules)
    applied=[]
    skipped=[]
    cached={}
    vowels="аеєиіїоуюя"
    alphabet="абвгґдеєжзиіїйклмнопрстуфхцчшщьюя’'ʼ-"
    for word,a,b in words(text):
        source=text[a:b]
        if (a,b) in occupied:
            applied.append({"word":source,"start":a,"end":b,"source":"confirmed_override"})
            continue
        if not all(c.casefold() in alphabet for c in source):
            continue
        indices=[i for i,c in enumerate(source) if c.casefold() in vowels]
        if len(indices)<2:
            continue
        selected=[i for i in indices if a+i in accents]
        if len(selected)!=1:
            skipped.append({"word":source,"start":a,"end":b,"reason":"dictionary_unknown_or_multiple_stresses"})
            continue
        key=(source.casefold(),selected[0])
        try:
            if key not in cached:
                cached[key]=lengthen(source,selected[0])
            native=cached[key]
        except ValueError as exc:
            if str(exc) not in ("ukrainian_ipa_unsupported","ukrainian_vowel_mapping_uncertain"):
                raise
            skipped.append({"word":source,"start":a,"end":b,"reason":str(exc)})
            continue
        rules.append({"start":a,"end":b,"word":word,
                      "pronunciation":{"mode":"ipa","value":native["ipa"]}})
        applied.append({"word":source,"start":a,"end":b,"vowel":source[selected[0]],
                        "ipa":native["ipa"],"source":"dictionary_length_proxy"})
    return rules,{"mode":"uk_dictionary_mixed_ipa_v1","marked_text":marked,
                  "applied":applied,"skipped":skipped,
                  "dictionary_applied":sum(x["source"]=="dictionary_length_proxy" for x in applied),
                  "lexical_stress_guaranteed":False}


def automatic_ipa_uk_plan(text, manual_rules, *, stressify=None, phonemize=None):
    """Automatic dictionary + IPA-UK, with one full-phrase TTS invocation.
    Leave ambiguous or unsupported words in Cyrillic; no artificial length.
    """
    rules,report=phrase_phonetic_plan(text,manual_rules,stressify=stressify,
                                    lengthen=phonemize or ukrainian_allophone_ipa)
    report["mode"]="uk_dictionary_ipa_uk_allophones_v1"
    for item in report["applied"]:
        if item["source"]=="dictionary_length_proxy":
            item["source"]="dictionary_ipa_uk_allophones"
    return rules,report


def word_take_text(text, start, end, pronunciation=None):
    if not any((a,b)==(start,end) for _,a,b in words(text)):
        raise ValueError("select_exactly_one_complete_word")
    source = text[start:end]
    return (source, render_pronunciation(pronunciation) if pronunciation else source)

def spoken_text(text, rules):
    spans = {(a,b): word for word,a,b in words(text)}
    output = text
    seen = set()
    for rule in sorted(rules, key=lambda x:x["start"], reverse=True):
        a,b = rule["start"],rule["end"]
        if (a,b) not in spans or (a,b) in seen or spans[(a,b)] != rule["word"]:
            raise ValueError("pronunciation_rule_text_changed")
        seen.add((a,b))
        output = output[:a] + render_pronunciation(rule["pronunciation"]) + output[b:]
    return output

def saved_rules(meta, text):
    return [r for r in meta.get("pronunciations", []) if (r.get("stress") or {}).get("method") not in
            ("uppercase","lengthen","acoustic")] if meta and meta.get("text") == text else []

def replace_rule(rules, patch):
    a,b = patch["start"],patch["end"]
    rest = [r for r in rules if (r["start"],r["end"]) != (a,b)]
    if patch.get("pronunciation"):
        rest.append({"start":a,"end":b,"word":patch["word"],"pronunciation":patch["pronunciation"], **({"stress":patch["stress"]} if patch.get("stress") else {})})
    return rest

def scope(cid, tid, revision):
    return STORE / hashlib.sha256(json.dumps([cid, tid, revision]).encode()).hexdigest()

def audio(path):
    with wave.open(str(path), "rb") as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2 or w.getcomptype() != "NONE":
            raise ValueError("expected_mono_pcm16")
        sr, count = w.getframerate(), w.getnframes()
        data = w.readframes(count)
    if sr != 44100 or not 0 < count <= sr * 60 or len(data) != count * 2:
        raise ValueError("invalid_voice_duration_or_rate")
    return sr, data

def write_wav(path, sr, data):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(data)

def run(args, timeout=300, include_stderr=False):
    p = subprocess.run([str(x) for x in args], capture_output=True, timeout=timeout)
    if p.returncode:
        # Keep local paths and arbitrary command diagnostics out of API responses.
        print("ZONOS3 studio command failed:", p.returncode, "executable:", str(args[0]), "\nSTDERR:", p.stderr.decode(errors="replace")[-4000:], "\nSTDOUT:", p.stdout.decode(errors="replace")[-4000:], flush=True)
        raise ValueError("local_voice_command_failed")
    return p.stdout+b"\n"+p.stderr if include_stderr else p.stdout

def pcm_metrics(path):
    sr, pcm = audio(path)
    samples = array("h", pcm)
    peak = max(abs(x) for x in samples) / 32768
    rms = math.sqrt(sum(x*x for x in samples)/len(samples)) / 32768
    return {"duration": round(len(samples)/sr, 4), "rms": round(rms, 6),
            "peak": round(peak, 6), "pcm_sha256": hashlib.sha256(pcm).hexdigest()}

def delivery_filters(settings, metrics):
    filters = []
    if settings.speed != 1:
        filters.append(f"atempo={settings.speed:.5f}")
    if settings.dynamics:
        threshold = max(.003, min(.1, metrics["rms"]*.7))
        filters.append(f"acompressor=threshold={threshold:.6f}:ratio={1+3*settings.dynamics/100:.4f}:attack=10:release=120")
    if settings.loudness:
        # Deterministic gain, rather than a weak hidden-space loudness direction.
        db = settings.loudness*6
        if db > 0 and metrics["peak"] > 0:
            db = min(db, max(0, 20*math.log10(.95/metrics["peak"])))
        filters.append(f"volume={db:.4f}dB")
    return filters

def word_frame_limit(source_word, spoken=None):
    """Bound autoregressive decoding for a single word, not a phrase.
    This is a conservative token-count heuristic, not a measured phoneme
    duration model. Allow extra frames for vowels and explicit IPA length.
    """
    word=unicodedata.normalize("NFC",source_word.casefold())
    syllables=sum(c in "аеєиіїоуюя" for c in word)
    ipa=re.fullmatch(r"\ue000([^\ue000\ue001]+)\ue001",spoken or "")
    if ipa:
        phones=sum(unicodedata.category(c).startswith("L") and c not in "ʲʷʰʱˀˣˤː" for c in ipa[1])
        lengths=ipa[1].count("ː")
    else:
        phones=sum(c.isalpha() for c in word)
        # Iotated vowels may contain a glide; leave room for their realization.
        phones+=sum(c in "яюєї" for c in word)
        lengths=0
    # The released codec runs at 15 Hz. Allow a conservative speaking-time
    # estimate plus ten autoregressive rows for delayed codebook drainage.
    seconds=max(.8,.30+.32*syllables+.05*phones+.10*lengths)
    return max(24,min(65,10+math.ceil(15*seconds)))

def require_word_eos(stdout, max_frames):
    matches = re.findall(r"tts: (\d+) frames, eos_frame=(-?\d+)", stdout.decode(errors="replace"))
    if not matches:
        raise ValueError("word_generation_no_eos")
    frames,eos=map(int,matches[-1])
    if not 0<=eos<max_frames:
        print("ZONOS3 WORD LIMIT:",json.dumps({"max_frames":max_frames,"generated_frames":frames,"eos_frame":eos}),flush=True)
        raise ValueError("word_generation_no_eos")
    return {"generated_frames":frames,"eos_frame":eos,"max_frames":max_frames}

def word_decode_report(log, max_frames):
    """A valid capped WAV is auditionable, but not confirmed complete.
    The hard decoder budget still applies; no automatic retry.
    """
    matches=re.findall(r"tts: (\d+) frames, eos_frame=(-?\d+)",log.decode(errors="replace"))
    frames,eos=map(int,matches[-1]) if matches else (None,None)
    complete=eos is not None and 0<=eos<max_frames
    return {"generated_frames":frames,"eos_frame":eos,"max_frames":max_frames,
            "complete":complete,"warning":None if complete else
            ("word_generation_no_eos" if matches else "word_eos_telemetry_missing")}


def phrase_decode_report(log, max_frames):
    """Reject explicit decoder truncation before replacing a good recording."""
    report = word_decode_report(log, max_frames)
    if report["generated_frames"] is None:
        # Some CLI builds do not emit telemetry. Do not claim completion.
        report.update(complete=None, warning="phrase_eos_telemetry_missing")
        return report
    if not report["complete"]:
        print("ZONOS3 PHRASE INCOMPLETE:", json.dumps(report), flush=True)
        raise ValueError("phrase_generation_no_eos")
    return report


def synth(text, settings, output, *, max_frames=1000, timeout=300, word_only=False):
    started = time.monotonic()
    cli, model = ROOT / "build/zonos3-cli", ROOT / "models/gguf/backbone-ptq.gguf"
    if "\ue000" in text:
        model = ROOT / "models/gguf/backbone-ptq-edit.gguf"
        if not model.is_file():
            raise ValueError("ipa_checkpoint_not_installed")
    if not all(p.is_file() for p in (cli, model, VOICE)):
        raise ValueError("local_zonos3_not_configured")
    args = ["nice", "-n", "19", cli, model, "--tts", text, output,
            "--reference-codes", VOICE, "--cfg-scale", settings.similarity,
            "--cpu", "--seed", settings.seed, "--max", str(max_frames)]
    # Keep pronunciation independent of quantized speaking-rate conditioning.
    controls = {"expressive.expressive": settings.expression, "mood.arousal": settings.energy}
    if settings.emotion != "neutral":
        controls["emotions." + settings.emotion] = 1
    if any(controls.values()):
        steer = ROOT / "models/gguf/steer.gguf"
        if not steer.is_file():
            raise ValueError("steering_module_missing")
        args += ["--steer", steer]
        for key, value in controls.items():
            if value:
                args += ["--control", f"{key}={value}"]
    print("ZONOS3 REQUEST " + json.dumps({"text": text, "settings": settings.model_dump(),
          "model": model.name, "max_frames": max_frames, "scope":"word" if word_only else "phrase",
          "controls": controls}, ensure_ascii=False), flush=True)
    try:
        stdout = run(args, timeout=timeout, include_stderr=True)
    except subprocess.TimeoutExpired as e:
        if word_only:
            raise ValueError("word_generation_timeout") from e
        raise
    except ValueError as e:
        if word_only and str(e) == "local_voice_command_failed":
            raise ValueError("word_engine_command_failed") from e
        raise
    phrase_info = None if word_only else phrase_decode_report(stdout, max_frames)
    raw = pcm_metrics(output)
    if word_only and (raw["duration"]<.045 or raw["rms"]<.0005):
        raise ValueError("word_empty_audio")
    generation_info=word_decode_report(stdout,max_frames) if word_only else None
    if generation_info and not generation_info["complete"]:
        print("ZONOS3 WORD LIMIT AUDITION:",json.dumps(generation_info),flush=True)
    filters = delivery_filters(settings, raw)
    if filters:
        temp = output.with_name(output.stem + ".delivery.wav")
        try:
            run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", output,
                 "-af", ",".join(filters), "-c:a", "pcm_s16le", temp])
        except (ValueError, OSError, subprocess.SubprocessError) as e:
            if word_only:
                raise ValueError("word_delivery_command_failed") from e
            raise
        audio(temp)
        os.replace(temp, output)
    report = {"version": "delivery-v6", "model": model.name, "spoken_text": text,
              "settings": settings.model_dump(), "controls": {k:v for k,v in controls.items() if v},
              "filters": filters, "raw": raw, "output": pcm_metrics(output),
              "scope":"word" if word_only else "phrase", "max_frames":max_frames,
              "elapsed_seconds":round(time.monotonic()-started,3)}
    if generation_info is not None:
        report["word_decode"]=generation_info
    if phrase_info is not None:
        report["phrase_decode"]=phrase_info
    print("ZONOS3 DELIVERY " + json.dumps(report, ensure_ascii=False), flush=True)
    return report

def fallback_pitch_filters(pitch_semitones, duration_factor, sr=44100):
    """Native ffmpeg pitch shift: resample, then compensate tempo.
    Unlike Rubber Band this also shifts formants.
    """
    shifted=round(sr*2**(pitch_semitones/12))
    ratio=shifted/sr
    tempo=1/(ratio*duration_factor)
    filters=[f"asetrate={shifted}",f"aresample={sr}"]
    while tempo<.5:
        filters.append("atempo=0.5")
        tempo*=2
    while tempo>2:
        filters.append("atempo=2")
        tempo/=2
    filters.append(f"atempo={tempo:.8f}")
    return filters


def process_whole_word(path, effects):
    """Optional DSP on the entire isolated take; not phoneme stress control."""
    filters=[]
    if effects.pitch_semitones!=0:
        # Only pitch correction needs the optional Rubber Band build.
        filters.append(f"rubberband=tempo={1/effects.duration_factor:.8f}:pitch={2**(effects.pitch_semitones/12):.8f}:formant=preserved")
    elif effects.duration_factor!=1:
        filters.append(f"atempo={1/effects.duration_factor:.8f}")
    if effects.gain_db:
        peak=pcm_metrics(path)["peak"]
        db=min(effects.gain_db,20*math.log10(.99/peak)) if effects.gain_db>0 and peak>0 else effects.gain_db
        filters.append(f"volume={db:.5f}dB")
    if filters:
        output=path.with_name("word_effects.wav")
        try:
            run(["ffmpeg","-nostdin","-v","error","-y","-i",path,"-af",",".join(filters),"-c:a","pcm_s16le",output],timeout=20)
            audio(output)
        except (ValueError,OSError,subprocess.SubprocessError) as e:
            if effects.pitch_semitones==0:
                raise ValueError("word_dsp_processing_failed") from e
            filters=fallback_pitch_filters(effects.pitch_semitones,effects.duration_factor)+[f for f in filters if f.startswith("volume=")]
            output.unlink(missing_ok=True)
            print("ZONOS3 WORD PITCH FALLBACK:",",".join(filters),flush=True)
            try:
                run(["ffmpeg","-nostdin","-v","error","-y","-i",path,"-af",",".join(filters),"-c:a","pcm_s16le",output],timeout=20)
                audio(output)
            except (ValueError,OSError,subprocess.SubprocessError) as exc:
                raise ValueError("word_pitch_processing_failed") from exc
        os.replace(output,path)
    return filters

def estimate_vowel_nucleus(pcm, sr, word, vowel_index):
    """Estimate voiced vowel nuclei, not a phoneme-level forced aligner.

    Only map the selected letter by ordinal when the isolated waveform has
    the expected number of distinct, sufficiently separated voiced nuclei.
    Adjacent vowels and other ambiguous cases are intentionally unsupported.
    """
    vowel_chars = "аеєиіїоуюя"
    indices = [i for i, ch in enumerate(word) if ch.casefold() in vowel_chars]
    if vowel_index not in indices:
        raise ValueError("stress_select_ukrainian_vowel")
    if any(b == a+1 for a,b in zip(indices, indices[1:])):
        raise ValueError("vowel_alignment_uncertain")
    raw = array("h", pcm)
    if sr != 44100 or len(raw) < sr*.07:
        raise ValueError("vowel_alignment_uncertain")
    # Average down to 8820 Hz. Short-time periodicity rejects stop/fricative
    # noise; first-difference energy suppresses low-frequency nasal voicing.
    rate = sr//5
    x = [sum(raw[i:i+5])/5 for i in range(0,len(raw)-4,5)]
    win, hop = round(rate*.025), round(rate*.005)
    frames = []
    for pos in range(0,len(x)-win+1,hop):
        v = x[pos:pos+win]
        mean = sum(v)/win
        v = [z-mean for z in v]
        e = sum(z*z for z in v)
        rms = math.sqrt(e/win)
        diff = math.sqrt(sum((a-b)**2 for a,b in zip(v,v[1:]))/max(e,1))
        periodicity = 0.0
        if rms >= 30:
            for lag in range(round(rate/400),round(rate/65)+1,2):
                left,right=v[:-lag:2],v[lag::2]
                denom=math.sqrt(sum(z*z for z in left)*sum(z*z for z in right))
                if denom:
                    periodicity=max(periodicity,sum(a*b for a,b in zip(left,right))/denom)
        frames.append((pos+win//2,rms,diff,periodicity))
    if not frames:
        raise ValueError("vowel_alignment_uncertain")
    peak=max(f[1] for f in frames)
    if peak < 60:
        raise ValueError("vowel_alignment_uncertain")
    def find_nuclei(energy_floor, diff_floor, periodicity_floor, bridge_ms):
        active=[rms>=max(25,peak*energy_floor) and diff>=diff_floor and periodicity>=periodicity_floor
                for _,rms,diff,periodicity in frames]
        runs=[]
        i=0
        while i<len(active):
            if not active[i]:
                i+=1
                continue
            j=i+1
            while j<len(active) and active[j]:
                j+=1
            if runs and (i-runs[-1][1])*hop<=rate*bridge_ms/1000:
                runs[-1]=(runs[-1][0],j)
            else:
                runs.append((i,j))
            i=j
        # Reject short, isolated voicing (e.g. consonant transitions).
        runs=[(i,j) for i,j in runs if (j-i)*hop>=rate*.06]
        if len(runs)!=len(indices) or any((n[0]-q[1])*hop<rate*.015 for q,n in zip(runs,runs[1:])):
            return None
        i,j=runs[indices.index(vowel_index)]
        a=round((frames[i][0]+hop/2)*sr/rate)
        b=round((frames[j-1][0]-hop/2)*sr/rate)
        if not 0<=a<b<=len(raw) or b-a<sr*.06:
            return None
        return a,b

    strict=find_nuclei(.16,.09,.67,10)
    if strict:
        return strict
    # Lower thresholds help quiet or breathy vowels. Require two independent
    # parameter sets to agree on the same interval; never guess by letter length.
    candidates=[find_nuclei(*config) for config in
                ((.09,.065,.58,10),(.12,.07,.55,10),(.07,.055,.62,15),(.20,.06,.55,5))]
    valid=[c for c in candidates if c is not None]
    for i,(a,b) in enumerate(valid):
        for c,d in valid[i+1:]:
            left,right=max(a,c),min(b,d)
            if right-left>=sr*.06 and (right-left)/max(b-a,d-c)>=.70:
                return left,right
    print("ZONOS3 VOWEL ALIGNMENT UNCERTAIN:", json.dumps({
        "word":word,"letter_index":vowel_index,"expected_nuclei":len(indices),
        "duration":len(raw)/sr,"peak":peak,"candidate_intervals":valid
    },ensure_ascii=False),flush=True)
    raise ValueError("vowel_alignment_uncertain")



def apply_selected_vowel_duration(path, word, vowel_index, factor):
    sr,pcm=audio(path)
    a,b=vowel_bounds(pcm,word,vowel_index)
    result,actual=stretch_vowel(pcm,a,b,factor)
    temp=path.with_name(path.stem+".vowel.wav")
    write_wav(temp,sr,result)
    audio(temp)
    os.replace(temp,path)
    return {"letter":word[vowel_index],"letter_index":vowel_index,
            "vowel_start_sample":a,"vowel_end_sample":b,
            "new_vowel_end_sample":a+round((b-a)*actual),
            "duration_factor":factor,"actual_duration_factor":actual,
            "outside_vowel_unchanged":True,"alignment":"ordered_harmonic_nucleus_v2",
            "processing":"wsola_duration_only"}


def apply_optional_vowel_duration(path, word, vowel_index, factor, engine):
    """Keep the usable isolated take even when optional vowel DSP fails."""
    try:
        engine["vowel_duration"]=apply_selected_vowel_duration(path,word,vowel_index,factor)
    except (ValueError,OSError,subprocess.SubprocessError) as exc:
        # apply_selected_vowel_duration only replaces the source after validating
        # the processed WAV; the unmodified take remains available.
        code=str(exc) if isinstance(exc,ValueError) and re.fullmatch(r"[a-z0-9_]+",str(exc)) else "vowel_processing_failed"
        engine["vowel_duration_warning"]={"code":code,"letter":word[vowel_index],
                                          "letter_index":vowel_index,"requested_factor":factor,
                                          "applied":False}
        print("ZONOS3 OPTIONAL VOWEL DSP:",code,flush=True)
    engine["output"]=pcm_metrics(path)


def separate_touching_vowels(intervals, sr):
    """The detector can include the same boundary frame in two nuclei."""
    result=dict(intervals)
    ordered=sorted(result)
    for left,right in zip(ordered,ordered[1:]):
        a,b=result[left]
        c,d=result[right]
        if b>c:
            if b-c>round(sr*.02) or not a<c<b<d:
                raise ValueError("vowel_alignment_uncertain")
            split=(b+c)//2
            result[left]=(a,split)
            result[right]=(split,d)
    if any(b-a<round(sr*.04) for a,b in result.values()):
        raise ValueError("vowel_alignment_uncertain")
    return result

def apply_acoustic_stress(path, word, vowel_index, factor, engine):
    """Process stress on every acoustic stress request, including 100% duration."""
    sr,pcm=audio(path)
    try:
        indices=[i for i,ch in enumerate(word) if ch.casefold() in "аеєиіїоуюя"]
        intervals=separate_touching_vowels({i:vowel_bounds(pcm,word,i) for i in indices},sr)
        result,evidence=stress_prominence(pcm,intervals,vowel_index,factor)
        lo,hi=intervals[vowel_index]
        actual=evidence["actual_duration_factor"]
        temp=path.with_name(path.stem+".stress.wav")
        write_wav(temp,sr,result)
        audio(temp)
        os.replace(temp,path)
        engine["acoustic_stress"]={**evidence,"letter":word[vowel_index],"applied":True}
        engine["vowel_duration"]={"letter":word[vowel_index],"letter_index":vowel_index,
                                  "vowel_start_sample":lo,"vowel_end_sample":hi,
                                  "new_vowel_end_sample":lo+round((hi-lo)*actual),
                                  "duration_factor":factor,"actual_duration_factor":actual,
                                  "processing":"wsola_duration_only"}
    except (ValueError,OSError,subprocess.SubprocessError) as exc:
        code=str(exc) if isinstance(exc,ValueError) and re.fullmatch(r"[a-z0-9_]+",str(exc)) else "vowel_processing_failed"
        engine["acoustic_stress"]={"applied":False,"letter":word[vowel_index],"code":code}
        engine["vowel_duration_warning"]={"code":code,"letter":word[vowel_index],"letter_index":vowel_index,
                                          "requested_factor":factor,"applied":False}
        print("ZONOS3 ACOUSTIC STRESS:",code,flush=True)
    engine["output"]=pcm_metrics(path)


def deterministic_take_bounds(directory, old, patch, raw_take):
    # Existing montage positions are authoritative for repeated corrections.
    for clip in (old.get("montage") or {}).get("clips",[]):
        if (clip["word_start"],clip["word_end"])==(patch["start"],patch["end"]):
            return {"a":clip["cut_start"],"b":clip["cut_end"],"source":"existing_clip"}
    base_id=(old.get("montage") or {}).get("base_asset_id") or old["asset_id"]
    tokens=words(old["text"])
    index=next((i for i,(_,a,b) in enumerate(tokens) if (a,b)==(patch["start"],patch["end"])),None)
    if index is None:
        raise ValueError("select_exactly_one_complete_word")
    # Reuse already established original timestamps, but never invoke Whisper here.
    cache=directory/(base_id+".word-bounds-v1.json")
    if cache.is_file():
        try:
            saved=json.loads(cache.read_text())
            bound=saved["intervals"][index]
            if (saved["asset_id"]==base_id and saved["text"]==old["text"]
                and (bound["start"],bound["end"])==(patch["start"],patch["end"])
                and 0<=bound["a"]<bound["b"]<=round(old["duration"]*44100)):
                return {"a":bound["a"],"b":bound["b"],"source":"cached_word_bounds"}
        except (ValueError,OSError,KeyError,IndexError,TypeError):
            pass
    sr,original=audio(directory/(base_id+".wav"))
    word=tokens[index][0]
    relative=(patch["start"]+patch["end"])/2/max(1,len(old["text"]))
    try:
        return locate_word(original,raw_take,index,len(tokens),relative,
                           sum(w==word for w,_,_ in tokens)>1,allow_estimate=True)
    except ValueError as exc:
        if str(exc) not in ("word_acoustic_alignment_uncertain","acoustic_audio_too_short"):
            raise
        # Explicit approximate placement, not a purported word timestamp.
        # Weighted textual position is only a starting point for manual dragging.
        total=len(original)//2
        weights=[max(1,len(w)) for w,_,_ in tokens]
        start=round(total*sum(weights[:index])/sum(weights))
        end=round(total*sum(weights[:index+1])/sum(weights))
        return {"a":min(start,max(0,total-1)),"b":max(start+1,min(total,end)),
                "source":"text_position_estimate","estimated":True,
                "reason":str(exc)}


def exact_clip_interval(start, count, total):
    """Same number of samples removed and inserted. Never silently stretch."""
    if not (1985<=count<=220500 and 0<=start<total and start+count<=total):
        raise ValueError("word_clip_outside_timeline")
    return start,start+count

def auto_word_clip_interval(start, count, total, max_samples=2646000):
    """Keep the original word anchor and full source take, extending only the tail."""
    if not (1985 <= count <= 220500 and 0 <= start < total <= max_samples):
        raise ValueError("word_clip_outside_timeline")
    end = start + count
    if end > max_samples:
        raise ValueError("word_clip_project_limit")
    return start, end, max(total, end)


def montage_base_pcm(base, manifest):
    """Extend the immutable source with silence; do not rewrite source WAV."""
    original = len(base) // 2
    total = manifest.get("timeline_samples", original)
    if not isinstance(total, int) or not original <= total <= 2646000:
        raise ValueError("invalid_montage_length")
    return base + bytes((total - original) * 2)


def montage_insert_interval(start, count, total, clips):
    """Fit the entire source clip into a free interval without overwriting
    another edit; use exact sample counts. Return whether placement moved."""
    if not 1985<=count<=220500:
        raise ValueError("word_clip_outside_timeline")
    blocked=sorted((int(c[k]),int(c[k])+int(c[n]) if n=="length" else int(c[n]))
                   for c in clips for k,n in (("position","length"),("cut_start","cut_end")))
    gaps=[]
    cursor=0
    for a,b in blocked:
        if a>cursor:
            gaps.append((cursor,a))
        cursor=max(cursor,b)
    if cursor<total:
        gaps.append((cursor,total))
    options=[max(a,min(b-count,start)) for a,b in gaps if b-a>=count]
    if not options:
        raise ValueError("word_clip_no_free_interval")
    a=min(options,key=lambda x:(abs(x-start),x))
    return a,a+count,a!=start

# This runs inside the existing Whisper environment, never downloading a model.
ALIGN_CODE = """
import json, sys, torch, whisper
torch.set_num_threads(4)
model = whisper.load_model(sys.argv[2], device='cpu')
r = model.transcribe(sys.argv[1], language='uk', fp16=False, word_timestamps=True,
                     temperature=0, condition_on_previous_text=False, verbose=None)
print(json.dumps([w for s in r['segments'] for w in s.get('words', [])], ensure_ascii=False))
"""

def isolated_word_prompt(spoken, expected):
    # EDIT markers enclose a single phoneme sequence, not a sentence.
    # Textual pronunciation must likewise be exactly one word.
    if len(words(expected.replace("\u0301","")))!=1 or not spoken:
        raise ValueError("word_pronunciation_requires_single_word")
    if spoken.startswith("\ue000"):
        if not re.fullmatch(r"\ue000[^\ue000\ue001\s]+\ue001",spoken):
            raise ValueError("word_pronunciation_requires_single_word")
    elif len(words(spoken.replace("\u0301","")))!=1:
        raise ValueError("word_pronunciation_requires_single_word")
    if any(ch.isspace() for ch in spoken):
        raise ValueError("word_pronunciation_requires_single_word")
    return spoken

def isolated_word_review(path, expected, decode, *, cleanup=None):
    # Inspect the isolated WAV, never synthesize or align its neighboring
    # phrase here. A recognizer failure is not a TTS failure.
    report=(cleanup or word_take_cleanup)(path,expected,{"complete":False})
    report["requires_confirmation"]=(report.get("status") not in ("verified","trimmed")
                                     or not decode.get("complete"))
    return report

def require_word_review(meta, confirmed):
    if (meta.get("engine") or {}).get("word_cleanup",{}).get("requires_confirmation") and not confirmed:
        raise ValueError("word_listen_confirmation_required")

def context_word_prompt(text, start, end, spoken, expected):
    tokens=words(text)
    index=next((i for i,(_,a,b) in enumerate(tokens) if (a,b)==(start,end)),None)
    if index is None or len(words(expected))!=1:
        raise ValueError("select_exactly_one_complete_word")
    lo=tokens[max(0,index-1)][1]
    hi=tokens[min(len(tokens)-1,index+1)][2]
    # Keep one natural neighboring word on each available side.
    return (text[lo:start]+spoken+text[end:hi]+".",
            text[lo:start]+expected+text[end:hi],
            index-max(0,index-1))

def context_target_interval(expected, target_index, observed, sr, count):
    """Match the target, not the entire context transcript.
    When neighbors disagree, require a unique target and an adjacent anchor.
    Never choose between ambiguous repetitions or overlapping intervals.
    """
    tokens=[w for w,_,_ in words(expected)]
    if not 0<=target_index<len(tokens):
        raise ValueError("word_context_verification_failed")
    recognized=[]
    for item in observed:
        pieces=words(str(item["word"]))
        if not pieces:
            continue
        if len(pieces)!=1:
            raise ValueError("word_context_verification_failed")
        start,end,prob=map(float,(item["start"],item["end"],item.get("probability",0)))
        if not all(math.isfinite(x) for x in (start,end,prob)):
            raise ValueError("word_context_verification_failed")
        a,b=round(start*sr),round(end*sr)
        if not 0<=a<b<=count:
            raise ValueError("word_context_verification_failed")
        recognized.append((pieces[0][0],a,b,prob))
    names=[v[0] for v in recognized]
    if names==tokens:
        hit_index=target_index
        match="complete_context"
    else:
        target=tokens[target_index]
        hits=[i for i,w in enumerate(names) if w==target]
        if len(hits)!=1 or tokens.count(target)!=1:
            raise ValueError("word_context_verification_failed")
        hit_index=hits[0]
        left=target_index>0 and hit_index>0 and names[hit_index-1]==tokens[target_index-1] and recognized[hit_index-1][3]>=.45
        right=target_index+1<len(tokens) and hit_index+1<len(names) and names[hit_index+1]==tokens[target_index+1] and recognized[hit_index+1][3]>=.45
        if not (left or right):
            raise ValueError("word_context_verification_failed")
        match="anchored_target"
    _,a,b,prob=recognized[hit_index]
    if prob<.65 or b-a<sr*.045 or any(
        i!=hit_index and a<other[2] and b>other[1]
        for i,other in enumerate(recognized)
    ):
        raise ValueError("word_context_verification_failed")
    return {"a":a,"b":b,"probability":prob,"match":match,"observed":names}

def verified_context_take(path, target_path, expected, target_index, decode, *, aligner=None):
    if not decode.get("complete"):
        raise ValueError("word_generation_no_eos")
    sr,pcm=audio(path)
    try:
        if aligner is not None:
            intervals=aligner(path,expected,timeout=45)
            if len(intervals)!=len(words(expected)) or not 0<=target_index<len(intervals):
                raise ValueError("word_context_verification_failed")
            hit=intervals[target_index]
        else:
            if not ASR.is_file() or not ASR_MODEL.is_file():
                raise ValueError("local_whisper_alignment_not_configured")
            out=run(["nice","-n","19",ASR,"-c",ALIGN_CODE,path,ASR_MODEL],timeout=45)
            observed=json.loads(out.decode().splitlines()[-1])
            hit=context_target_interval(expected,target_index,observed,sr,len(pcm)//2)
    except (ValueError,OSError,KeyError,TypeError,IndexError,subprocess.SubprocessError) as exc:
        print("ZONOS3 CONTEXT VERIFY:",type(exc).__name__,str(exc)[:200],flush=True)
        raise ValueError("word_context_verification_failed") from exc
    a,b=hit["a"],hit["b"]
    if not 0<=a<b<=len(pcm)//2 or b-a<sr*.045 or hit.get("probability",0)<.65:
        raise ValueError("word_context_verification_failed")
    samples=array("h",pcm[a*2:b*2])
    n=min(round(sr*.004),len(samples)//2)
    for i in range(n):
        gain=i/max(1,n-1)
        samples[i]=round(samples[i]*gain)
        samples[-1-i]=round(samples[-1-i]*gain)
    write_wav(target_path,sr,samples.tobytes())
    return {"status":"verified_context","probability":hit["probability"],
            "start_sample":a,"end_sample":b,"context_words":len(words(expected)),
            "match":hit.get("match","complete_context"),"observed":hit.get("observed")}

def audition_context_take(path, target_path, expected, target_index, decode, *, verifier=None):
    """Keep actual generated audio for listening when isolation fails.
    A raw context preview is deliberately not a word take and cannot be inserted.
    """
    try:
        return (verifier or verified_context_take)(path,target_path,expected,target_index,decode)
    except ValueError as exc:
        if str(exc) not in ("word_context_verification_failed","word_generation_no_eos"):
            raise
        audio(path)
        shutil.copyfile(path,target_path)
        return {"status":"context_preview","reason":str(exc),"insertable":False,
                "expected_context":expected}

def locate_original_word_for_edit(path, text, start, end, *, recognizer=None):
    """Resolve the selected occurrence on the actual rendered WAV."""
    index=next((i for i,(_,a,b) in enumerate(words(text)) if (a,b)==(start,end)),None)
    if index is None:
        raise ValueError("select_exactly_one_complete_word")
    sr,pcm=audio(path)
    if recognizer is None:
        if not ASR.is_file() or not ASR_MODEL.is_file():
            raise ValueError("local_whisper_alignment_not_configured")
        def recognizer(wav):
            out=run(["nice","-n","19",ASR,"-c",ALIGN_CODE,wav,ASR_MODEL],timeout=45)
            return json.loads(out.decode().splitlines()[-1])
    try:
        hit=context_target_interval(text,index,recognizer(path),sr,len(pcm)//2)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("word_alignment_timeout") from exc
    except (ValueError,KeyError,TypeError,IndexError) as exc:
        raise ValueError("word_original_bounds_required") from exc
    return (hit["a"]/sr,hit["b"]/sr)

def original_take_bounds(directory, old, start, end, supplied=None):
    clips=(old.get("montage") or {}).get("clips",[])
    same=next((c for c in clips if not c.get("muted") and c.get("kind")!="region" and
               (c.get("word_start"),c.get("word_end"))==(start,end)),None)
    total=round(old["duration"]*44100)
    if same:
        a,b=same["position"],same["position"]+same["length"]
        source="existing_clip_position"
    elif supplied is not None:
        if not all(math.isfinite(x) for x in supplied):
            raise ValueError("word_original_bounds_required")
        a,b=(round(v*44100) for v in supplied)
        source="confirmed_timeline_bounds"
    else:
        asset=(old.get("montage") or {}).get("base_asset_id") or old["asset_id"]
        try:
            cached=json.loads((directory/(asset+".word-bounds-v1.json")).read_text())
            if cached["asset_id"]!=asset or cached["text"]!=old["text"]:
                raise ValueError("stale")
            hit=next(v for v in cached["intervals"] if (v["start"],v["end"])==(start,end))
            a,b=hit["a"],hit["b"]
        except (OSError,ValueError,TypeError,KeyError,StopIteration):
            raise ValueError("word_original_bounds_required")
        source="cached_word_bounds"
    if not 0<=a<b<=total or not 1985<=b-a<=220500:
        raise ValueError("word_original_bounds_required")
    # A non-muted region is already rendered into the current WAV. It can
    # supply original speech with its gain/fade intact, not block audition.
    if any(c is not same and a<c["position"]+c["length"] and b>c["position"]
           and (c.get("kind")!="region" or c.get("muted")) for c in clips):
        raise ValueError("word_original_bounds_overlap")
    return {"a":a,"b":b,"source":source}

def word_take_cleanup(path, expected, decode_report, *, verifier=None):
    """Check suspicious short takes only, without regenerating or aligning the
    original phrase. Crop only a confidently recognized leading target word.
    An uncertain ASR result leaves the audition intact and reports uncertainty.
    """
    sr,pcm=audio(path)
    count=len(pcm)//2
    duration=count/sr
    expected_tokens=words(expected)
    if len(expected_tokens)!=1:
        return {"status":"unverified","reason":"non_single_word_target"}
    target=expected_tokens[0][0]
    syllables=sum(c in "аеєиіїоуюя" for c in target)
    # This is a suspicion threshold, not a cut location.
    soft_limit=max(.85,.38+.32*syllables+.045*len(target))
    if decode_report.get("complete") and duration<=soft_limit:
        return {"status":"not_checked","reason":"short_eos_take","duration":round(duration,4)}
    if verifier is None:
        if not ASR.is_file() or not ASR_MODEL.is_file():
            return {"status":"unverified","reason":"local_whisper_alignment_not_configured"}
        def verifier(wav):
            result=run(["nice","-n","19",ASR,"-c",ALIGN_CODE,wav,ASR_MODEL],timeout=30)
            return json.loads(result.decode().splitlines()[-1])
    try:
        recognized=verifier(path)
        entries=[]
        for item in recognized:
            tokens=words(item["word"])
            if not tokens:
                continue
            if len(tokens)!=1:
                return {"status":"unverified","reason":"ambiguous_asr_word"}
            start,end,prob=float(item["start"]),float(item["end"]),float(item.get("probability",0))
            if not all(math.isfinite(x) for x in (start,end,prob)) or not 0<=start<end<=duration+.10:
                return {"status":"unverified","reason":"asr_timestamps_out_of_range"}
            entries.append((tokens[0][0],start,min(end,duration),prob))
    except (ValueError,OSError,KeyError,TypeError,IndexError,subprocess.SubprocessError) as exc:
        print("ZONOS3 WORD VERIFY:",type(exc).__name__,str(exc)[:200],flush=True)
        return {"status":"unverified","reason":"word_verification_failed"}
    observed=[x[0] for x in entries]
    if not entries or entries[0][0]!=target or entries[0][3]<.65:
        return {"status":"unverified","reason":"target_not_confidently_recognized","observed":observed}
    _,start,end,prob=entries[0]
    if start>.30 or end-start<.09:
        return {"status":"unverified","reason":"target_boundary_uncertain","observed":observed}
    # Leave a small release after the target, but never include the next
    # recognized word. Do not cut an overlapped/ambiguous word boundary.
    if len(entries)>1 and entries[1][1]<end-.025:
        return {"status":"unverified","reason":"overlapping_asr_words","observed":observed}
    cut_end=min(duration,end+.055)
    if len(entries)>1:
        cut_end=min(cut_end,entries[1][1])
    b=min(count,round(cut_end*sr))
    if b<round(.09*sr):
        return {"status":"unverified","reason":"target_boundary_uncertain","observed":observed}
    report={"status":"verified","observed":observed,"probability":prob,
            "original_duration":round(duration,4),"duration":round(duration,4)}
    if len(entries)>1 or duration-cut_end>.18:
        if count-b<round(.025*sr):
            if len(entries)>1:
                return {"status":"unverified","reason":"extra_word_boundary_uncertain","observed":observed}
            return report
        samples=array("h",pcm[:2*b])
        # Only fade the last 5 ms, never compress/stretch the target here.
        n=min(len(samples),round(sr*.005))
        for i in range(n):
            samples[len(samples)-n+i]=round(samples[len(samples)-n+i]*(n-1-i)/max(1,n-1))
        temp=path.with_name(path.stem+".word-clean.wav")
        write_wav(temp,sr,samples.tobytes())
        audio(temp)
        os.replace(temp,path)
        report.update(status="trimmed",duration=round(b/sr,4),
                      removed_seconds=round((count-b)/sr,4))
    return report


def align(path, text, timeout=300):
    if not ASR.is_file() or not ASR_MODEL.is_file():
        raise ValueError("local_whisper_alignment_not_configured")
    out = run(["nice", "-n", "19", ASR, "-c", ALIGN_CODE, path, ASR_MODEL], timeout=timeout)
    observed = json.loads(out.decode().splitlines()[-1])
    expected = words(text)
    result = []
    for item in observed:
        tokens = words(item["word"])
        if not tokens:
            continue
        if len(tokens) != 1:
            raise ValueError("ambiguous_word_alignment")
        result.append((tokens[0][0], float(item["start"]), float(item["end"]), float(item.get("probability", 0))))
    if [v[0] for v in expected] != [v[0] for v in result]:
        raise ValueError("word_alignment_transcript_mismatch")
    sr, pcm = audio(path)
    last = 0
    intervals = []
    for (_, lo, hi), (_, start, end, prob) in zip(expected, result):
        a, b = round(start * sr), round(end * sr)
        if not last <= a < b <= len(pcm)//2 or prob < .45 or b-a < sr*.045:
            raise ValueError("word_alignment_uncertain")
        intervals.append({"start": lo, "end": hi, "a": a, "b": b, "probability": prob})
        last = b
    if not intervals:
        raise ValueError("no_aligned_words")
    return intervals

# Timeline alignment is intentionally separate from strict replacement alignment.
TIMELINE_ALIGN_CODE = """
import json, sys, torch, whisper
torch.set_num_threads(4)
model = whisper.load_model(sys.argv[2], device='cpu')
pcm = whisper.load_audio(sys.argv[1])
plan = json.loads(sys.argv[3])
result = []
for item in plan:
    start, end = item['range']
    left = max(0, round(start * 16000))
    right = min(len(pcm), round(end * 16000))
    if right <= left:
        result.append([])
        continue
    prompt = item.get('prompt')
    chunk = pcm[left:right]
    # Pad the leading edge for short words that Whisper can otherwise omit.
    # Remove that padding from every returned timestamp.
    pad = 3200 if item.get('retry') else 0
    if pad:
        import numpy as np
        chunk = np.pad(chunk, (pad, pad))
    options = dict(language='uk', fp16=False, word_timestamps=True,
                   temperature=0, condition_on_previous_text=False, verbose=None)
    if prompt:
        options['initial_prompt'] = prompt
    r = model.transcribe(chunk, **options)
    offset = (left-pad) / 16000
    result.append([dict(w, start=float(w['start'])+offset,
                           end=float(w['end'])+offset)
                   for s in r['segments'] for w in s.get('words', [])])
print(json.dumps(result, ensure_ascii=False))
"""

_TIMELINE_NUMBERS = {
    "0":"нуль", "1":"один", "2":"два", "3":"три", "4":"чотири",
    "5":"пять", "6":"шість", "7":"сім", "8":"вісім", "9":"девять",
    "10":"десять",
}

def timeline_token(s):
    s=unicodedata.normalize("NFC",s).casefold().replace("\u0301","")
    s="".join(ch for ch in s if ch.isalnum())
    return _TIMELINE_NUMBERS.get(s,s)

def timeline_similarity(a,b,probability):
    if not a or not b:
        return 0
    if a==b and probability>=.30:
        return 4
    # Allow only a single transcription edit in a long, confident token.
    if min(len(a),len(b))<5 or abs(len(a)-len(b))>1 or probability<.60:
        return 0
    row=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        next_row=[i]
        for j,y in enumerate(b,1):
            next_row.append(min(row[j]+1,next_row[-1]+1,row[j-1]+(x!=y)))
        row=next_row
    return 2 if row[-1]==1 else 0

def match_timeline_tokens(texts, observed, span):
    """Monotonic weighted matching of display words to actual ASR timestamps.
    Missing words remain None; punctuation alone may share a neighboring timestamp.
    """
    import math
    tokens=[token for text in texts for token in text.split()]
    expected=[timeline_token(token) for token in tokens]
    indices=[i for i,w in enumerate(expected) if w]
    candidates=[]
    for item in observed:
        try:
            token=timeline_token(str(item["word"]))
            a,b,p=map(float,(item["start"],item["end"],item.get("probability",0)))
        except (ValueError,TypeError,KeyError):
            continue
        if not token or not all(math.isfinite(v) for v in (a,b,p)):
            continue
        a,b=max(span[0],a),min(span[1],b)
        if b-a>=.025 and p>=.30:
            candidates.append((token,a,b,p))
    candidates.sort(key=lambda t:(t[1],t[2]))
    n,m=len(indices),len(candidates)
    dp=[[0]*(m+1) for _ in range(n+1)]
    for i in range(n-1,-1,-1):
        for j in range(m-1,-1,-1):
            score=timeline_similarity(expected[indices[i]],candidates[j][0],candidates[j][3])
            dp[i][j]=max(dp[i+1][j],dp[i][j+1],score+dp[i+1][j+1] if score else 0)
    bounds=[None]*len(tokens)
    i=j=0
    last=span[0]
    while i<n and j<m:
        w,a,b,p=candidates[j]
        score=timeline_similarity(expected[indices[i]],w,p)
        if score and dp[i][j]==score+dp[i+1][j+1]:
            a=max(a,last)
            if b-a>=.025:
                bounds[indices[i]]=[a,b]
                last=b
            i+=1
            j+=1
        elif dp[i][j]==dp[i][j+1]:
            j+=1
        else:
            i+=1
    result=[]
    cursor=0
    for text in texts:
        count=len(text.split())
        group=bounds[cursor:cursor+count]
        for k,token in enumerate(expected[cursor:cursor+count]):
            if not token:
                group[k]=next((v for v in reversed(group[:k]) if v is not None),None) or next((v for v in group[k+1:] if v is not None),None)
        result.append(group)
        cursor+=count
    return result

def timeline_recovery_windows(tokens, bounds, span):
    """Retry the missing run with its nearest spoken neighbors, not the whole mix."""
    missing=[i for i,t in enumerate(tokens) if timeline_token(t) and bounds[i] is None]
    runs=[]
    for i in missing:
        if runs and i==runs[-1][-1]+1:
            runs[-1].append(i)
        else:
            runs.append([i])
    result=[]
    for run in runs[:4]:
        first,last=run[0],run[-1]
        left=next((i for i in range(first-1,-1,-1) if timeline_token(tokens[i]) and bounds[i] is not None),None)
        right=next((i for i in range(last+1,len(tokens)) if timeline_token(tokens[i]) and bounds[i] is not None),None)
        lo=left if left is not None else first
        hi=right+1 if right is not None else last+1
        a=max(span[0],bounds[left][0]-.20) if left is not None else span[0]
        b=min(span[1],bounds[right][1]+.20) if right is not None else span[1]
        if b-a>=.08:
            result.append((lo,hi,(a,b)))
    return result

def merge_timeline_recovery(tokens, original, candidate, lo=0):
    """Accept new evidence only when nearby recognized words agree.
    Keep all original timestamps unless a complete, anchored retry improves them.
    """
    if lo<0 or lo+len(candidate)>len(original):
        return original
    result=list(original)
    anchors=[]
    for j,new in enumerate(candidate):
        i=lo+j
        old=original[i]
        if not timeline_token(tokens[i]):
            continue
        if old is not None and new is not None:
            if abs(old[0]-new[0])>.40 or abs(old[1]-new[1])>.40:
                return original
            anchors.append(i)
    gains=[lo+j for j,new in enumerate(candidate)
           if new is not None and original[lo+j] is None and timeline_token(tokens[lo+j])]
    if not gains:
        return original
    # Do not let a prompted result relocate words without acoustic neighbors.
    if not anchors and any(v is not None for v in original):
        return original
    if not anchors:
        return original
    for i in gains:
        a,b=candidate[i-lo]
        left=next((result[k][1] for k in range(i-1,-1,-1)
                   if result[k] is not None and timeline_token(tokens[k])),None)
        right=next((result[k][0] for k in range(i+1,len(result))
                    if result[k] is not None and timeline_token(tokens[k])),None)
        if left is not None:
            a=max(a,left)
        if right is not None:
            b=min(b,right)
        if b-a>=.025:
            result[i]=[a,b]
    # A full retry may adjust close neighboring boundaries when the first pass
    # swallowed an omitted word. Never lose an existing recognized spoken word.
    if lo==0 and len(candidate)==len(original) and anchors:
        original_count=sum(v is not None and bool(timeline_token(t)) for t,v in zip(tokens,original))
        result_count=sum(v is not None and bool(timeline_token(t)) for t,v in zip(tokens,result))
        new_count=sum(v is not None and bool(timeline_token(t)) for t,v in zip(tokens,candidate))
        if new_count>result_count and new_count>original_count and all(
            old is None or new is not None or not timeline_token(t)
            for t,old,new in zip(tokens,original,candidate)
        ):
            result=list(candidate)
    for i,t in enumerate(tokens):
        if not timeline_token(t):
            result[i]=next((result[k] for k in range(i-1,-1,-1) if result[k] is not None and timeline_token(tokens[k])),None) or next((result[k] for k in range(i+1,len(tokens)) if result[k] is not None and timeline_token(tokens[k])),None)
    return result

def apply_timeline_manual(tokens, automatic, manual, span):
    """Manual timestamps are authoritative; clip conflicting automatic neighbors."""
    if len(tokens)!=len(automatic) or len(tokens)!=len(manual):
        raise ValueError("invalid_manual_word_count")
    previous=span[0]
    for token,bound in zip(tokens,manual):
        if bound is None:
            continue
        a,b=bound
        if not timeline_token(token) or not span[0]-1e-6<=a<b<=span[1]+1e-6 or a<previous-1e-6:
            raise ValueError("invalid_manual_word_bounds")
        previous=b
    result=[list(m) if m is not None else list(v) if v is not None else None
            for v,m in zip(automatic,manual)]
    for i,token in enumerate(tokens):
        if manual[i] is not None or result[i] is None or not timeline_token(token):
            continue
        a,b=result[i]
        left=next((v for v in reversed(manual[:i]) if v is not None),None)
        right=next((v for v in manual[i+1:] if v is not None),None)
        if left is not None: a=max(a,left[1])
        if right is not None: b=min(b,right[0])
        result[i]=[a,b] if b-a>=.001 else None
    for i,token in enumerate(tokens):
        if not timeline_token(token):
            result[i]=next((result[j] for j in range(i-1,-1,-1) if result[j] is not None and timeline_token(tokens[j])),None) or next((result[j] for j in range(i+1,len(tokens)) if result[j] is not None and timeline_token(tokens[j])),None)
    return result

def timeline_display_word_bounds(path, texts, ranges=None, manual_bounds=None):
    if any(not isinstance(t,str) or not t.strip() or len(t)>500 for t in texts):
        raise ValueError("invalid_animation_text")
    if not ASR.is_file() or not ASR_MODEL.is_file():
        raise ValueError("local_whisper_alignment_not_configured")
    sr,pcm=audio(path)
    duration=len(pcm)/(2*sr)
    if ranges is not None:
        if len(ranges)!=len(texts) or any(not 0<=a<b<=duration+.001 for a,b in ranges):
            raise ValueError("invalid_animation_ranges")
        groups=[[t] for t in texts]
        spans=[(a,min(b,duration)) for a,b in ranges]
    else:
        groups=[texts]
        spans=[(0,duration)]
    if manual_bounds is None:
        manual_bounds=[[None]*len(t.split()) for t in texts]
    if len(manual_bounds)!=len(texts) or any(len(m)!=len(t.split()) for t,m in zip(texts,manual_bounds)):
        raise ValueError("invalid_manual_word_count")
    cursor=0
    for group,span in zip(groups,spans):
        tokens=[t for text in group for t in text.split()]
        manual=[v for part in manual_bounds[cursor:cursor+len(group)] for v in part]
        apply_timeline_manual(tokens,[None]*len(tokens),manual,span)
        cursor+=len(group)
    plan=[{"range":span} for span in spans]
    try:
        out=run(["nice","-n","19",ASR,"-c",TIMELINE_ALIGN_CODE,path,ASR_MODEL,json.dumps(plan)],timeout=180)
    except subprocess.TimeoutExpired as e:
        raise ValueError("word_alignment_timeout") from e
    observed=json.loads(out.decode().splitlines()[-1])
    if len(observed)!=len(groups):
        raise ValueError("word_alignment_uncertain")
    result=[]
    retry_plan=[]
    retry_targets=[]
    for group,items,span in zip(groups,observed,spans):
        bounds=match_timeline_tokens(group,items,span)
        first=len(result)
        tokens=[t for text in group for t in text.split()]
        manual=[v for part in manual_bounds[first:first+len(group)] for v in part]
        flat=apply_timeline_manual(tokens,[v for part in bounds for v in part],manual,span)
        pos=0
        for text in group:
            count=len(text.split())
            result.append(flat[pos:pos+count])
            pos+=count
        if any(v is None and timeline_token(t) for t,v in zip(tokens,flat)):
            print("ZONOS3 TIMELINE ASR:",json.dumps(items,ensure_ascii=False),flush=True)
            targets=[(0,len(tokens),span)]+timeline_recovery_windows(tokens,flat,span)
            for lo,hi,window in dict.fromkeys(targets):
                if len(retry_plan)>=12:
                    break
                retry_plan.append({"range":window,"retry":True,"prompt":" ".join(tokens[lo:hi])})
                retry_targets.append((first,group,tokens,lo,hi,window,span))
    if retry_plan:
        print("ZONOS3 TIMELINE RETRY:",len(retry_plan),"windows",flush=True)
        try:
            out=run(["nice","-n","19",ASR,"-c",TIMELINE_ALIGN_CODE,path,ASR_MODEL,json.dumps(retry_plan)],timeout=120)
            retries=json.loads(out.decode().splitlines()[-1])
            if len(retries)==len(retry_targets):
                for (first,group,tokens,lo,hi,window,span),items in zip(retry_targets,retries):
                    flat=[v for part in result[first:first+len(group)] for v in part]
                    candidate=match_timeline_tokens([" ".join(tokens[lo:hi])],items,window)[0]
                    merged=merge_timeline_recovery(tokens,flat,candidate,lo)
                    manual=[v for part in manual_bounds[first:first+len(group)] for v in part]
                    merged=apply_timeline_manual(tokens,merged,manual,span)
                    pos=0
                    for i,text in enumerate(group):
                        count=len(text.split())
                        result[first+i]=merged[pos:pos+count]
                        pos+=count
                    print("ZONOS3 TIMELINE RETRY ASR:",json.dumps(items,ensure_ascii=False),flush=True)
        except (subprocess.TimeoutExpired, ValueError, OSError) as exc:
            print("ZONOS3 TIMELINE RETRY FAILED:",type(exc).__name__,flush=True)
    for text,bounds in zip(texts,result):
        missing=[w for w,t in zip(text.split(),bounds) if t is None]
        print("ZONOS3 TIMELINE ALIGN:",json.dumps({"matched":len(bounds)-len(missing),"total":len(bounds),"missing":missing},ensure_ascii=False),flush=True)
    return result

def phrase_coverage(text, observed, duration):
    """Distinguish a likely omitted tail from uncertain ASR recognition."""
    tokens = text.split()
    bounds = match_timeline_tokens([text], observed, (0, duration))[0]
    indices = [i for i, t in enumerate(tokens) if timeline_token(t)]
    matched = [i for i in indices if bounds[i] is not None]
    missing = [tokens[i] for i in indices if bounds[i] is None]
    tail = [tokens[i] for i in indices if not matched or i > matched[-1]]
    # ASR is imperfect, especially for short words and custom pronunciations.
    # Require a substantial recognized prefix before diagnosing early stopping.
    likely_tail = bool(tail and len(matched) >= 2 and
                       len(matched) >= .5 * len(indices) and
                       (len(tail) >= 2 or len(indices) >= 4))
    return {"status": "likely_incomplete" if likely_tail else ("matched" if not missing else "unverified"),
            "matched": len(matched), "total": len(indices), "missing": missing, "tail": tail}


def verify_phrase_audio(path, text):
    if not ASR.is_file() or not ASR_MODEL.is_file():
        return {"status": "unverified", "reason": "local_whisper_alignment_not_configured"}
    try:
        sr, pcm = audio(path)
        out = run(["nice", "-n", "19", ASR, "-c", ALIGN_CODE, path, ASR_MODEL], timeout=90)
        observed = json.loads(out.decode().splitlines()[-1])
        return phrase_coverage(text, observed, len(pcm)/(2*sr))
    except (ValueError, OSError, subprocess.SubprocessError, IndexError, TypeError) as exc:
        print("ZONOS3 PHRASE VERIFICATION UNAVAILABLE:", repr(exc), flush=True)
        return {"status": "unverified", "reason": "phrase_asr_unavailable"}


def synth_complete_phrase(text, prompt, settings, output):
    """One bounded retry; never publish an explicitly truncated replacement."""
    attempts = []
    for attempt in range(2):
        actual = settings if attempt == 0 else settings.model_copy(update={"seed": (settings.seed+1)%2147483648})
        try:
            engine = synth(prompt, actual, output)
        except ValueError as exc:
            if str(exc) != "phrase_generation_no_eos" or attempt:
                raise
            attempts.append({"seed": actual.seed, "status": "decoder_incomplete"})
            continue
        coverage = verify_phrase_audio(output, text)
        attempts.append({"seed": actual.seed, **coverage})
        print("ZONOS3 PHRASE COVERAGE:", json.dumps(attempts[-1], ensure_ascii=False), flush=True)
        if coverage["status"] == "likely_incomplete":
            if attempt == 0:
                continue
            raise ValueError("phrase_generation_missing_tail")
        engine["phrase_coverage"] = coverage
        engine["phrase_attempts"] = attempts
        return engine
    raise ValueError("phrase_generation_no_eos")


def selected_word_bounds(directory, meta, start, end):
    """Align the immutable backing WAV once; montage edits must not change its word timestamps."""
    tokens=words(meta["text"])
    index=next((i for i,(_,a,b) in enumerate(tokens) if (a,b)==(start,end)),None)
    if index is None:
        raise ValueError("select_exactly_one_complete_word")
    for clip in (meta.get("montage") or {}).get("clips",[]):
        if (clip["word_start"],clip["word_end"])==(start,end):
            # Preserve the cut in the original backing track when replacing an existing clip.
            return {"start":clip["cut_start"]/44100,"end":clip["cut_end"]/44100,"source":"existing_clip"}
    asset=(meta.get("montage") or {}).get("base_asset_id") or meta["asset_id"]
    cache=directory/(asset+".word-bounds-v1.json")
    intervals=None
    if cache.is_file():
        try:
            saved=json.loads(cache.read_text())
            if saved["text"]==meta["text"] and saved["asset_id"]==asset:
                intervals=saved["intervals"]
        except (ValueError,OSError,KeyError,TypeError):
            pass
    if intervals is None:
        print("ZONOS3 WORD BOUNDS "+asset,flush=True)
        try:
            intervals=align(directory/(asset+".wav"),meta["text"],timeout=90)
        except subprocess.TimeoutExpired as e:
            raise ValueError("word_alignment_timeout") from e
        tmp=directory/(uuid4().hex+".bounds.tmp")
        tmp.write_text(json.dumps({"asset_id":asset,"text":meta["text"],"intervals":intervals},ensure_ascii=False))
        os.replace(tmp,cache)
    if len(intervals)!=len(tokens):
        raise ValueError("word_alignment_uncertain")
    bound=intervals[index]
    a,b=bound["a"],bound["b"]
    if (bound["start"],bound["end"])!=(start,end) or not 0<=a<b<=round(meta["duration"]*44100) or b-a<1985:
        raise ValueError("word_alignment_uncertain")
    return {"start":a/44100,"end":b/44100,"source":"whisper","probability":bound["probability"]}

def splice(pcm, replacement, a, b, sr):
    """Fixed-duration replacement; outside [a,b) bytes remain identical."""
    if not 0 <= a < b <= len(pcm)//2 or len(replacement) != (b-a)*2:
        raise ValueError("invalid_splice")
    old, new = array("h", pcm[a*2:b*2]), array("h", replacement)
    n = min(round(sr*.005), len(new)//4)
    for i in range(n):
        weight = (i+1)/(n+1)
        new[i] = round(old[i]*(1-weight)+new[i]*weight)
        j = len(new)-1-i
        new[j] = round(old[j]*(1-weight)+new[j]*weight)
    return pcm[:a*2]+new.tobytes()+pcm[b*2:]

def fit_word(raw, sr, count, temp):
    source_count = len(raw)//2
    ratio = source_count/count
    if not .01 <= ratio <= 120:
        raise ValueError("replacement_duration_out_of_range")
    tempos=[]
    while ratio>2:
        tempos.append(2.0);ratio/=2
    while ratio<.5:
        tempos.append(.5);ratio/=.5
    tempos.append(ratio)
    tempo_filter=",".join(f"atempo={r:.8f}" for r in tempos)
    inp, out = temp/"word.wav", temp/"fit.wav"
    write_wav(inp, sr, raw)
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", inp,
         "-af", f"{tempo_filter},apad,atrim=end_sample={count}", "-c:a", "pcm_s16le", out])
    _, data = audio(out)
    if len(data) != count*2:
        raise ValueError("replacement_length_mismatch")
    return data

def checked_word_splice(pcm, new, a, b, na, nb, sr, temp):
    if not (0 <= a < b <= len(pcm)//2 and 0 <= na < nb <= len(new)//2):
        raise ValueError("invalid_word_boundaries")
    if not all(sr*.045 <= n <= sr*5 for n in (b-a,nb-na)):
        raise ValueError("invalid_word_duration")
    replacement = new[na*2:nb*2]
    if replacement == pcm[a*2:b*2]:
        raise ValueError("word_audio_identical")
    # Avoid introducing processing artifacts just to manufacture a difference.
    fitted = replacement if nb-na == b-a else fit_word(replacement, sr, b-a, temp)
    result = splice(pcm, fitted, a, b, sr)
    if result[:a*2] != pcm[:a*2] or result[b*2:] != pcm[b*2:] or len(result)!=len(pcm):
        raise ValueError("outside_word_changed")
    before, after = pcm[a*2:b*2], result[a*2:b*2]
    changed = sum(x!=y for x,y in zip(array("h",before),array("h",after)))
    if not changed:
        raise ValueError("word_audio_identical")
    return result, {"changed_samples": changed, "word_samples": b-a,
                    "before_sha256": hashlib.sha256(before).hexdigest(),
                    "after_sha256": hashlib.sha256(after).hexdigest(),
                    "outside_word_unchanged": True}

def remove_montage_clip(manifest,clip_id):
    removed=next((c for c in manifest["clips"] if c["id"]==clip_id),None)
    if removed is None:
        raise ValueError("voice_clip_not_found")
    return {**manifest,
            "clips":[dict(c) for c in manifest["clips"] if c["id"]!=clip_id]},removed


def gain_pcm16(pcm, gain_db):
    if not math.isfinite(gain_db) or not -24<=gain_db<=12:
        raise ValueError("invalid_timeline_gain")
    if gain_db==0:
        return pcm
    multiplier=10**(gain_db/20)
    samples=array("h",pcm)
    return array("h",(max(-32768,min(32767,round(x*multiplier))) for x in samples)).tobytes()


def montage_with_gain(manifest, clip_id, gain_db):
    if not math.isfinite(gain_db) or not -24<=gain_db<=12:
        raise ValueError("invalid_timeline_gain")
    result={**manifest,"clips":[dict(c) for c in manifest["clips"]]}
    if clip_id is None:
        result["base_gain_db"]=gain_db
    else:
        clip=next((c for c in result["clips"] if c["id"]==clip_id),None)
        if clip is None:
            raise ValueError("voice_clip_not_found")
        clip["gain_db"]=gain_db
    return result


def clip_fade_lengths(clip, sr=44100):
    """Legacy clips retain the previous 4 ms anti-click ramps."""
    length=clip["length"]
    default=min(round(sr*.004),length//4)
    a=clip.get("fade_in_samples",default)
    b=clip.get("fade_out_samples",default)
    if not isinstance(a,int) or not isinstance(b,int) or a<0 or b<0:
        raise ValueError("invalid_clip_fade")
    # Trimming may shorten an existing envelope. Scale only if needed.
    if a+b>length:
        a=round(length*a/(a+b))
        b=length-a
    return a,b


def apply_clip_fades(samples, fade_in, fade_out):
    """Linear ramps applied only to the clip, never to the adjacent base."""
    for i in range(fade_in):
        samples[i]=round(samples[i]*(i+1)/(fade_in+1))
    for i in range(fade_out):
        samples[-1-i]=round(samples[-1-i]*(i+1)/(fade_out+1))
    return samples


def region_partition(manifest, snapshot_id, total, start, end, split_at=None, *, min_samples=1985, mute=False):
    """Overlay exact samples from the current immutable rendered asset.
    Existing word corrections remain underneath. Partition overlapping region
    overlays into untouched left/right snapshot pieces, preserving their PCM.
    A region is a reversible, fixed-time edit, not a destructive ripple cut.
    """
    if not 0<=start<end<=total or end-start<min_samples:
        raise ValueError("invalid_region_bounds")
    if split_at is not None and not start+min_samples<=split_at<=end-min_samples:
        raise ValueError("region_split_too_close_to_edge")
    def make(a,b):
        return {"id":uuid4().hex,"kind":"region","source_id":snapshot_id,"word":"Ділянка",
                "word_start":-1,"word_end":-1,"cut_start":a,"cut_end":b,
                "position":a,"length":b-a,"source_start":a,"source_end":b,"source_count":total,
                "source_min":a,"source_max":b,"cut_follows_clip":True,
                "gain_db":0,"fade_in_samples":0,"fade_out_samples":0}
    clips=[]
    for c in manifest["clips"]:
        a,b=c["position"],c["position"]+c["length"]
        if c.get("kind")!="region" or b<=start or a>=end:
            clips.append(dict(c))
            continue
        # Even tiny leftover portions must keep their exact samples.
        if a<start:
            clips.append(make(a,start))
        if b>end:
            clips.append(make(end,b))
    created=[make(start,end)] if split_at is None else [make(start,split_at),make(split_at,end)]
    if mute:
        for c in created:
            c["muted"]=True
            c["word"]="Вирізано"
    clips.extend(created)
    if len(clips)>100:
        raise ValueError("too_many_voice_clips")
    return {**manifest,"clips":clips},[c["id"] for c in created]


def fixed_word_region_replacement(manifest, snapshot_id, total, start, end, count, previous_word=None):
    """Expose exactly one replacement interval under non-muted overlays.
    Preserve the already rendered PCM outside the word in snapshot fragments.
    Reject a duration change or collision with a different word; never shift.
    """
    if not 0<=start<end<=total or count!=end-start:
        raise ValueError("word_region_requires_fixed_duration")
    if previous_word is not None and (
        previous_word["cut_start"]!=start or previous_word["cut_end"]!=end
        or previous_word["position"]!=start or previous_word["length"]!=count
    ):
        raise ValueError("word_region_requires_fixed_duration")
    for clip in manifest["clips"]:
        p,q=clip["position"],clip["position"]+clip["length"]
        if clip.get("kind")=="region":
            if clip.get("muted") and p<end and q>start:
                raise ValueError("word_original_bounds_overlap")
        elif (p<end and q>start or clip["cut_start"]<end and clip["cut_end"]>start):
            raise ValueError("word_original_bounds_overlap")
    # region_partition captures leftover samples from the CURRENT mix,
    # including any previous gain/fade. Discard its middle region so that
    # the new word clip is audible rather than hidden beneath an overlay.
    result,created=region_partition(manifest,snapshot_id,total,start,end)
    middle=set(created)
    return [c for c in result["clips"] if c["id"] not in middle]

def overwrite_word_interval(manifest, snapshot_id, total, start, end, word_start, word_end):
    """Remove the destination from the montage, not from its time axis.
    Preserve the old rendered samples outside the overwritten interval.
    Legacy moved clips can have separate cut and destination ranges: include
    both, so removing such a clip cannot resurrect old audio elsewhere.
    """
    exact_clip_interval(start, end-start, total)
    remaining=[dict(c) for c in manifest["clips"]]
    spans=[(start,end)]
    def intersects(a,b):
        return any(a<y and b>x for x,y in spans)
    # Include connected legacy overlays/cuts until no affected clip remains.
    # Unrelated clips retain their identities, parameters and source files.
    while True:
        keep=[]
        changed=False
        for c in remaining:
            p,q=c["position"],c["position"]+c["length"]
            a,b=c["cut_start"],c["cut_end"]
            same=(c.get("kind")!="region" and
                  (c.get("word_start"),c.get("word_end"))==(word_start,word_end))
            if same or intersects(p,q) or intersects(a,b):
                spans.extend(((p,q),(a,b)))
                changed=True
            else:
                keep.append(c)
        remaining=keep
        if not changed:
            break
    merged=[]
    for a,b in sorted(spans):
        if not 0<=a<b<=total:
            raise ValueError("invalid_clip_bounds")
        if merged and a<=merged[-1][1]:
            merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
        else:
            merged.append((a,b))
    def snapshot(a,b):
        return {"id":uuid4().hex,"kind":"region","source_id":snapshot_id,
                "word":"Ділянка","word_start":-1,"word_end":-1,
                "position":a,"length":b-a,"cut_start":a,"cut_end":b,
                "source_start":a,"source_end":b,"source_count":total,
                "source_min":a,"source_max":b,"cut_follows_clip":True,
                "gain_db":0,"fade_in_samples":0,"fade_out_samples":0}
    for a,b in merged:
        if a<start:
            remaining.append(snapshot(a,min(b,start)))
        if b>end:
            remaining.append(snapshot(max(a,end),b))
    if len(remaining)>=100:
        raise ValueError("too_many_voice_clips")
    return remaining

def overwrite_clip_edit(manifest, snapshot_id, total, original, edited):
    """Fixed-axis move/trim. Destination wins; vacated audio is silence.
    Snapshot only affected old overlays, keeping PCM outside both intervals.
    """
    a,b=edited["position"],edited["position"]+edited["length"]
    x,y=original["position"],original["position"]+original["length"]
    if not (0<=a<b<=total and 0<=x<y<=total):
        raise ValueError("invalid_clip_bounds")
    spans=[(a,b),(x,y),(original["cut_start"],original["cut_end"])]
    remaining=[dict(c) for c in manifest["clips"] if c["id"]!=original["id"]]
    while True:
        keep=[]
        for c in remaining:
            p,q=c["position"],c["position"]+c["length"]
            u,v=c["cut_start"],c["cut_end"]
            if any(p<r and q>l or u<r and v>l for l,r in spans):
                spans.extend(((p,q),(u,v)))
            else:
                keep.append(c)
        if len(keep)==len(remaining):
            break
        remaining=keep
    merged=[]
    for p,q in sorted(spans):
        if not 0<=p<q<=total:
            raise ValueError("invalid_clip_bounds")
        if merged and p<=merged[-1][1]:
            merged[-1]=(merged[-1][0],max(q,merged[-1][1]))
        else:
            merged.append((p,q))
    for p,q in merged:
        edges=sorted({p,q,*[v for v in (a,b,x,y) if p<v<q]})
        for l,r in zip(edges,edges[1:]):
            if a<=l and r<=b:
                continue
            muted=x<=l and r<=y
            remaining.append({"id":uuid4().hex,"kind":"region","source_id":snapshot_id,
                "word":"Вирізано" if muted else "Ділянка","word_start":-1,"word_end":-1,
                "position":l,"length":r-l,"cut_start":l,"cut_end":r,
                "source_start":l,"source_end":r,"source_count":total,"source_min":l,"source_max":r,
                "cut_follows_clip":True,"gain_db":0,"fade_in_samples":0,"fade_out_samples":0,
                "muted":muted})
    remaining.append({**edited,"cut_start":a,"cut_end":b,"cut_follows_clip":True})
    if len(remaining)>100:
        raise ValueError("too_many_voice_clips")
    return remaining

def compose_voice_montage(base, clips, source_reader, sr, temp, base_gain_db=0):
    """Fixed timeline; cut original ranges and place independently editable clips."""
    total=len(base)//2
    if len(clips)>100:
        raise ValueError("too_many_voice_clips")
    destinations={False:[],True:[]}
    cuts={False:[],True:[]}
    for c in clips:
        region=c.get("kind")=="region"
        minimum,maximum=(1,total) if region else (sr*.045,sr*5)
        a,b,p,n,u,v=(c[k] for k in ("cut_start","cut_end","position","length","source_start","source_end"))
        if not (0<=a<b<=total and 0<=p<p+n<=total and minimum<=n<=maximum and 0<=u<v and minimum<=v-u<=maximum):
            raise ValueError("invalid_clip_bounds")
        if region and (a!=p or b!=p+n or v-u!=n):
            raise ValueError("invalid_region_bounds")
        if any(p<q and p+n>r for r,q in destinations[region]):
            raise ValueError("voice_clips_overlap")
        if any(a<q and b>r for r,q in cuts[region]):
            raise ValueError("voice_cuts_overlap")
        destinations[region].append((p,p+n));cuts[region].append((a,b))
    output=bytearray(gain_pcm16(base,base_gain_db))
    for a,b in cuts[False]:
        output[a*2:b*2]=bytes((b-a)*2)
    # Word corrections first, then reversible region overlays.
    for c in sorted(clips,key=lambda c:c.get("kind")=="region"):
        raw=source_reader(c["source_id"])
        u,v,p,n=(c[k] for k in ("source_start","source_end","position","length"))
        if v>len(raw)//2:
            raise ValueError("clip_source_out_of_range")
        source=raw[u*2:v*2]
        if c.get("kind")=="region" and c.get("muted"):
            output[p*2:(p+n)*2]=bytes(n*2)
            continue
        fitted=source if v-u==n else fit_word(source,sr,n,temp)
        # Fade only inside the placed clip; do not touch neighbouring samples.
        samples=array("h",gain_pcm16(fitted,c.get("gain_db",0)))
        fade_in,fade_out=clip_fade_lengths(c,sr)
        apply_clip_fades(samples,fade_in,fade_out)
        output[p*2:(p+n)*2]=samples.tobytes()
    return bytes(output)

def original_word_prosody(pcm, sr, a, b, va, vb, factor, gain, pitch, temp):
    if not (0 <= a <= va < vb <= b <= len(pcm)//2 and sr*.045 <= b-a <= sr*5):
        raise ValueError("vowel_must_be_inside_word")
    source = pcm[a*2:b*2]
    adjusted, prosody = correct_vowel(source,sr,va-a,vb-a,factor,gain,pitch)
    result,evidence = checked_word_splice(pcm,adjusted,a,b,0,len(adjusted)//2,sr,temp)
    prosody["source"]="original_pcm"
    prosody["word_timing_preserved"]=True
    prosody["word_fit_factor"]=(b-a)/(len(adjusted)//2)
    return result,prosody,evidence

def read_meta(directory, asset):
    if not ASSET.fullmatch(asset):
        raise HTTPException(404, "voice_not_found")
    try:
        meta = json.loads((directory / (asset + ".json")).read_text())
        if not (directory / (asset + ".wav")).is_file():
            raise FileNotFoundError()
        return meta
    except (OSError, ValueError):
        raise HTTPException(404, "voice_not_found")

def latest(directory, key):
    pointer = directory / (key + ".latest")
    if not pointer.is_file():
        return None
    try:
        return read_meta(directory, pointer.read_text().strip())
    except FileNotFoundError:
        return None

def persist(directory, body, source, previous=None, patch=None, activate=True, rules=None, engine=None):
    sr, pcm = audio(source)
    asset = uuid4().hex
    meta = {"asset_id": asset, "layer_key": body.layer_key, "revision": body.revision,
            "text": body.text, "settings": body.settings.model_dump() if not previous else previous["settings"],
            "duration": len(pcm)/2/sr, "previous_asset_id": previous["asset_id"] if previous else None,
            "patch": patch, "layer": body.layer.model_dump() if body.layer else (previous or {}).get("layer"),
            "candidate": not activate, "pronunciations": rules if rules is not None else saved_rules(previous, body.text),
            "engine": engine, "pcm": pcm_metrics(source)}
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / (asset + ".wav")
    shutil.copyfile(source, target)
    (directory / (asset+".json")).write_text(json.dumps(meta, ensure_ascii=False))
    if activate:
        set_latest(directory, body.layer_key, asset)
    return meta

def set_latest(directory, key, asset):
    pointer = directory / (key+".latest")
    temp = directory / (uuid4().hex+".pointer")
    temp.write_text(asset)
    os.replace(temp, pointer)

def register(router, auth, connect):
    from marketing_campaign_core_v1 import read
    from marketing_campaign_content_v1 import get

    def guard(cid, tid, revision, write=False):
        db = connect()
        try:
            # Local preview clips are not verified/published media. Keep auth and
            # revision checks, but do not require campaign approval to rehearse audio.
            read(db, cid)
            task = get(db, cid, tid)
            if revision < 0 or task["revision"] != revision:
                raise HTTPException(409, "voice_revision_changed")
        finally:
            db.close()

    def locked(fn):
        if not LOCK.acquire(blocking=False):
            raise HTTPException(409, "voice_engine_busy")
        try:
            return fn()
        except (ValueError, OSError, subprocess.SubprocessError) as e:
            code = str(e) if isinstance(e, ValueError) and re.fullmatch(r"[a-z0-9_]+", str(e)) else "voice_generation_failed"
            print("ZONOS3 VOICE ERROR:",code,repr(e),flush=True)
            raise HTTPException(422, code) from e
        finally:
            LOCK.release()

    @router.get(BASE, dependencies=[Depends(auth)])
    def list_voice(cid: str, tid: str, revision: int):
        guard(cid, tid, revision)
        directory = scope(cid, tid, revision)
        return [m for p in sorted(directory.glob("*.latest")) if (m := latest(directory, p.stem)) is not None]

    @router.delete(BASE + "/layers/{layer_key}", dependencies=[Depends(auth)])
    def remove_layer(cid: str, tid: str, layer_key: str, revision: int):
        guard(cid, tid, revision, True)
        if not re.fullmatch(KEY, layer_key):
            raise HTTPException(422, "invalid_voice_layer")
        def work():
            pointer = scope(cid, tid, revision) / (layer_key + ".latest")
            pointer.unlink(missing_ok=True)
            return {"removed": True}
        return locked(work)

    @router.get(BASE + "/{asset_id}/wav", dependencies=[Depends(auth)])
    def get_voice(cid: str, tid: str, asset_id: str, revision: int):
        guard(cid, tid, revision)
        directory = scope(cid, tid, revision)
        read_meta(directory, asset_id)
        return FileResponse(directory / (asset_id+".wav"), media_type="audio/wav",
                            headers={"Cache-Control": "private, no-store"})

    @router.post(BASE + "/phrase-phonetics-preview", dependencies=[Depends(auth)])
    def preview_phrase_phonetics(cid: str, tid: str, body: Generate):
        guard(cid,tid,body.revision)
        def work():
            directory=scope(cid,tid,body.revision)
            old=latest(directory,body.layer_key)
            rules=saved_rules(old,body.text) if body.use_saved_pronunciations else []
            _,report=automatic_ipa_uk_plan(body.text,rules)
            return report
        return locked(work)

    @router.post(BASE + "/generate", dependencies=[Depends(auth)])
    def generate(cid: str, tid: str, body: Generate):
        guard(cid, tid, body.revision, True)
        def work():
            if not words(body.text):
                raise ValueError("empty_voice_text")
            directory = scope(cid, tid, body.revision)
            old = latest(directory, body.layer_key)
            rules = saved_rules(old, body.text) if body.use_saved_pronunciations else []
            applied = rules
            if body.stress_override:
                if body.stress_override.method == "acoustic":
                    raise ValueError("acoustic_requires_word_take")
                rule = stress_rule(body.text, body.stress_override)
                applied = replace_rule(rules, rule)
                if body.remember_stress:
                    rules = applied
            if body.phrase_phonetics or body.auto_ipa_uk:
                # Both bulk phonemization paths worsened actual auditions.
                # Preserve the dictionary preview, never run bulk IPA inference.
                raise ValueError("phrase_ipa_synthesis_disabled")
            contextual=None
            stored=rules if body.use_saved_pronunciations or body.remember_stress else saved_rules(old,body.text)
            if body.phrase_stress_overrides:
                manual,contextual=contextual_ipa_rules(body.text,body.phrase_stress_overrides)
                selected={(r["start"],r["end"]) for r in manual}
                stored=[r for r in stored if (r["start"],r["end"]) not in selected]+manual
                applied=manual
            with TemporaryDirectory() as d:
                output = Path(d)/"generated.wav"
                engine = synth_complete_phrase(body.text, spoken_text(body.text, applied), body.settings, output)
                if contextual is not None:
                    engine["contextual_ipa"]={"method":"ipa_uk_allophones_v1","words":contextual,
                                              "lexical_stress_guaranteed":False}
                guard(cid, tid, body.revision, True)
                # Recompute dictionary rules on each run; persist only manual rules.
                return persist(directory, body, output, rules=stored, engine=engine)
        return locked(work)

    def make_word_candidate(directory, body, old, take_meta, a,b,na,nb, alignment):
        sr, pcm = audio(directory / (old["asset_id"]+".wav"))
        _, new = audio(directory / (take_meta["asset_id"]+".wav"))
        with TemporaryDirectory() as d:
            temp = Path(d)
            result, evidence = checked_word_splice(pcm,new,a,b,na,nb,sr,temp)
            output = temp/"replaced.wav"
            write_wav(output,sr,result)
            patch = {**take_meta["patch"], "kind":"word", "take_id":take_meta["asset_id"],
                     "sample_start":a,"sample_end":b,"take_sample_start":na,"take_sample_end":nb,
                     "alignment":alignment, "take_duration":take_meta["duration"], **evidence}
            return persist(directory,body,output,old,patch,activate=False,engine=take_meta["engine"])

    @router.get(BASE + "/diagnostics", dependencies=[Depends(auth)])
    def voice_diagnostics(cid: str, tid: str, revision: int):
        guard(cid, tid, revision)
        return {"version":"delivery-v6","word_take_scope":"word","word_alignment":"on_demand","asr_python_exists":ASR.is_file(),
                "prosody":"original_pcm_v2","generate_acoustic_take":True,"asr_model_exists":ASR_MODEL.is_file(),"asr_python":str(ASR),
                "asr_model":str(ASR_MODEL)}

    @router.post(BASE + "/timeline-word-bounds", dependencies=[Depends(auth)])
    def timeline_word_bounds(cid: str, tid: str, body: TimelineWordAlignment):
        guard(cid,tid,body.revision)
        def work():
            import base64
            raw=base64.b64decode(body.data,validate=True)
            if not raw or len(raw)>11_000_000:
                raise ValueError("invalid_audio_size")
            with TemporaryDirectory() as d:
                source=Path(d)/"source.audio"
                wav=Path(d)/"voice.wav"
                source.write_bytes(raw)
                run(["ffmpeg","-nostdin","-v","error","-y","-i",source,"-vn","-ac","1","-ar","44100","-c:a","pcm_s16le","-t","60.001",wav],timeout=30)
                audio(wav)
                bounds=timeline_display_word_bounds(wav,body.texts,body.ranges,body.manual_bounds)
            guard(cid,tid,body.revision)
            return {"source":"whisper","bounds":bounds}
        return locked(work)

    @router.post(BASE + "/word-bounds", dependencies=[Depends(auth)])
    def word_bounds(cid: str, tid: str, body: WordBoundsRequest):
        guard(cid,tid,body.revision)
        def work():
            directory=scope(cid,tid,body.revision)
            old=latest(directory,body.layer_key)
            if not old or old["asset_id"]!=body.asset_id:
                raise HTTPException(409,"voice_candidate_outdated")
            result=selected_word_bounds(directory,old,body.start,body.end)
            guard(cid,tid,body.revision)
            return {"asset_id":old["asset_id"],"word_start":body.start,"word_end":body.end,**result}
        return locked(work)

    @router.post(BASE + "/replace-word", dependencies=[Depends(auth)])
    def replace_word(cid: str, tid: str, body: ReplaceWord):
        guard(cid, tid, body.revision, True)
        def work():
            directory = scope(cid, tid, body.revision)
            old = latest(directory, body.layer_key)
            if not old or old["asset_id"] != body.asset_id or old["text"] != body.text:
                raise HTTPException(409, "voice_or_text_changed_regenerate_phrase")
            tokens = words(body.text)
            index = next((i for i, (_, a, b) in enumerate(tokens) if a == body.start and b == body.end), -1)
            if index < 0:
                raise ValueError("select_exactly_one_complete_word")
            pronunciation = body.pronunciation
            stress = None
            if body.stress_override:
                if (body.stress_override.start, body.stress_override.end) != (body.start, body.end):
                    raise ValueError("stress_word_selection_mismatch")
                if body.stress_override.method == "acoustic" and not body.generate_acoustic_take:
                    raise ValueError("acoustic_requires_original_pcm")
                rule = stress_rule(body.text, body.stress_override)
                pronunciation = Pronunciation.model_validate(rule["pronunciation"])
                stress = rule["stress"]
            if pronunciation is None and body.use_saved_pronunciations:
                rule = next((r for r in saved_rules(old, body.text) if r["start"]==body.start and r["end"]==body.end), None)
                if rule:
                    pronunciation = Pronunciation.model_validate(rule["pronunciation"])
                    stress = rule.get("stress")
            # Only the selected word goes to TTS. The full original phrase
            # is used solely for locating the target and splicing its PCM.
            source_word, spoken = word_take_text(body.text,body.start,body.end,pronunciation)
            if body.generate_acoustic_take:
                if not stress or stress.get("method")!="acoustic":
                    raise ValueError("acoustic_mode_required")
                if spoken!=source_word:
                    raise ValueError("acoustic_prompt_must_be_original_word")
            if body.vowel_duration_factor != 1 and (not body.generate_acoustic_take or not body.stress_override):
                raise ValueError("vowel_duration_requires_acoustic_stress")
            native=None
            if body.original_pcm_take and not body.generate_acoustic_take:
                raise ValueError("acoustic_mode_required")
            if body.generate_acoustic_take and not body.original_pcm_take:
                # IPA-UK analyzes the word, but the normal voice synthesizes it.
                try:
                    native=ukrainian_allophone_ipa(source_word,body.stress_override.vowel)
                except ValueError as exc:
                    native={"analysis_error":str(exc)}
                native["analysis_only"]=True
                spoken=source_word
            with TemporaryDirectory() as d:
                take = Path(d)/"take.wav"
                # Preserve the settings actually used by the original phrase.
                # Only the seed may vary for neural takes.
                settings=Settings.model_validate({**old["settings"],"seed":body.settings.seed})
                take_scope="word"
                if body.original_pcm_take:
                    try:
                        bounds=original_take_bounds(directory,old,body.start,body.end,body.original_word_bounds)
                    except ValueError as exc:
                        if str(exc)!="word_original_bounds_required" or body.original_word_bounds is not None:
                            raise
                        # Only on explicit original-word editing, if no stored
                        # bounds exist. No animation synchronization is started.
                        selected=locate_original_word_for_edit(directory/(old["asset_id"]+".wav"),old["text"],body.start,body.end)
                        bounds=original_take_bounds(directory,old,body.start,body.end,selected)
                    sr,pcm=audio(directory/(old["asset_id"]+".wav"))
                    original=pcm[bounds["a"]*2:bounds["b"]*2]
                    write_wav(take,sr,original)
                    engine={"version":"delivery-v6","scope":"word","source":"original_pcm",
                            "settings":old["settings"],"spoken_text":None,
                            "word_cleanup":{"status":"original_pcm"},"insert_bounds":bounds}
                    apply_acoustic_stress(take,source_word,body.stress_override.vowel,body.vowel_duration_factor,engine)
                    if not engine.get("acoustic_stress",{}).get("applied"):
                        engine["word_cleanup"]["requires_confirmation"]=True
                else:
                    expected=source_word
                    if pronunciation and pronunciation.mode=="text" and not body.generate_acoustic_take:
                        expected=pronunciation.value
                    prompt=isolated_word_prompt(spoken,expected)
                    engine=synth(prompt,settings,take,max_frames=word_frame_limit(source_word,prompt),timeout=60,word_only=True)
                    engine["source"]="isolated_tts"
                    engine["word_cleanup"]=isolated_word_review(take,expected.replace("\u0301",""),engine.get("word_decode") or {})
                    if native:
                        engine["native_phonetics"]=native
                    try:
                        engine["insert_bounds"]=original_take_bounds(directory,old,body.start,body.end,body.original_word_bounds)
                    except ValueError:
                        try:
                            engine["insert_bounds"]=deterministic_take_bounds(directory,old,{"start":body.start,"end":body.end},audio(take)[1])
                        except ValueError as exc:
                            engine["insert_bounds_error"]=str(exc)
                    if body.generate_acoustic_take:
                        apply_acoustic_stress(take,source_word,body.stress_override.vowel,body.vowel_duration_factor,engine)
                        if not engine.get("acoustic_stress",{}).get("applied"):
                            engine["word_cleanup"]["requires_confirmation"]=True
                if body.word_effects is not None:
                    engine["word_effects"]=body.word_effects.model_dump()
                    try:
                        engine["word_effect_filters"]=process_whole_word(take,body.word_effects)
                    except (ValueError,OSError,subprocess.SubprocessError) as exc:
                        engine["word_effect_warning"]=str(exc)
                        engine["word_cleanup"]["requires_confirmation"]=True
                if body.original_pcm_take or (engine.get("insert_bounds") and not engine["insert_bounds"].get("estimated")):
                    # Fit a confirmed replacement to the known word interval by
                    # default; an explicit duration slider is the only expansion.
                    fit_bounds=engine["insert_bounds"]
                    target=round((fit_bounds["b"]-fit_bounds["a"])*(body.word_effects.duration_factor if body.word_effects else 1))
                    sr,processed=audio(take)
                    if len(processed)//2!=target and target>=1985 and not engine["word_cleanup"].get("requires_confirmation"):
                        try:
                            write_wav(take,sr,fit_word(processed,sr,target,Path(d)))
                        except (ValueError,OSError,subprocess.SubprocessError) as exc:
                            engine["word_effect_warning"]=str(exc)
                            engine["word_cleanup"]["requires_confirmation"]=True
                engine["output"]=pcm_metrics(take)
                guard(cid, tid, body.revision, True)
                take_meta = persist(directory,body,take,old,{"kind":"take","start":body.start,"end":body.end,
                    "word":tokens[index][0],"pronunciation":pronunciation.model_dump() if pronunciation else None,
                    "stress":stress,"settings":body.settings.model_dump(),
                    "take_scope":take_scope,"source_word":source_word,"take_text":spoken},activate=False,engine=engine)
            # Return the generated word immediately, without starting Whisper.
            # A previous accepted patch for the same occurrence has exact saved bounds.
            hints = {"new":{"start":0.0,"end":take_meta["duration"],"source":"whole_word_take"}}
            patch=old.get("patch") or {}
            if (patch.get("kind")=="word" and patch.get("start")==body.start and patch.get("end")==body.end
                and isinstance(patch.get("sample_start"),int) and isinstance(patch.get("sample_end"),int)):
                hints["old"]={"start":patch["sample_start"]/44100,"end":patch["sample_end"]/44100,"source":"previous_patch"}
            return {**take_meta,"alignment_error":"manual_alignment_required","alignment_hints":hints}
        return locked(work)

    @router.post(BASE + "/prosody-original", dependencies=[Depends(auth)])
    def prosody_original(cid: str, tid: str, body: OriginalProsodyRequest):
        guard(cid,tid,body.revision,True)
        def work():
            started=time.monotonic()
            directory=scope(cid,tid,body.revision)
            old=latest(directory,body.layer_key)
            if not old or old["asset_id"]!=body.asset_id:
                raise HTTPException(409,"voice_candidate_outdated")
            rule=stress_rule(old["text"],body.stress_override)
            if body.stress_override.method!="acoustic":
                raise ValueError("acoustic_mode_required")
            sr,pcm=audio(directory/(old["asset_id"]+".wav"))
            a,b,va,vb=[round(x*sr) for x in (body.word_start,body.word_end,body.vowel_start,body.vowel_end)]
            with TemporaryDirectory() as d:
                temp=Path(d)
                result,prosody,evidence=original_word_prosody(pcm,sr,a,b,va,vb,body.duration_factor,body.gain_db,body.pitch_semitones,temp)
                source_word=old["text"][rule["start"]:rule["end"]]
                request=Generate(revision=body.revision,layer_key=body.layer_key,text=old["text"],
                                 layer=old.get("layer"),settings=old["settings"])
                engine={"version":"delivery-v6","scope":"word","source":"original_pcm",
                        "spoken_text":None,"settings":old["settings"],"elapsed_seconds":round(time.monotonic()-started,3)}
                patch={"kind":"take","start":rule["start"],"end":rule["end"],"word":rule["word"],
                       "source_word":source_word,"take_scope":"word","stress":rule["stress"],"pronunciation":None,
                       "settings":old["settings"],"prosody":prosody,"sample_start":a,"sample_end":b,
                       "alignment":"manual_original_pcm",**evidence}
                isolated=temp/"corrected_word.wav"
                write_wav(isolated,sr,result[a*2:b*2])
                guard(cid,tid,body.revision,True)
                take=persist(directory,request,isolated,old,patch,activate=False,engine=engine)
                output=temp/"corrected_phrase.wav"
                write_wav(output,sr,result)
                final_patch={**patch,"kind":"word","take_id":take["asset_id"],"take_duration":take["duration"],
                             "take_sample_start":0,"take_sample_end":b-a}
                return persist(directory,request,output,old,final_patch,activate=False,engine=engine)
        return locked(work)

    @router.post(BASE + "/prosody-word", dependencies=[Depends(auth)])
    def prosody_word(cid: str, tid: str, body: ProsodyRequest):
        guard(cid,tid,body.revision,True)
        def work():
            directory=scope(cid,tid,body.revision)
            old=latest(directory,body.layer_key)
            base=read_meta(directory,body.take_id)
            patch=base.get("patch") or {}
            if (not old or old["asset_id"]!=body.asset_id or base.get("previous_asset_id")!=body.asset_id
                or base.get("layer_key")!=body.layer_key or base.get("text")!=old["text"]
                or patch.get("kind")!="take" or patch.get("take_scope")!="word" or patch.get("prosody")
                or (patch.get("stress") or {}).get("method")!="acoustic"):
                raise HTTPException(409,"voice_candidate_outdated")
            sr,pcm=audio(directory/(base["asset_id"]+".wav"))
            result,evidence=correct_vowel(pcm,sr,round(body.vowel_start*sr),round(body.vowel_end*sr),
                body.duration_factor,body.gain_db,body.pitch_semitones)
            with TemporaryDirectory() as d:
                output=Path(d)/"prosody.wav"
                write_wav(output,sr,result)
                request=Generate(revision=body.revision,layer_key=body.layer_key,text=old["text"],
                                 layer=old.get("layer"),settings=patch["settings"])
                guard(cid,tid,body.revision,True)
                corrected=persist(directory,request,output,old,{**patch,"prosody":evidence,
                    "prosody_source_id":base["asset_id"]},activate=False,engine=base["engine"])
            hints={"new":{"start":0.0,"end":corrected["duration"],"source":"whole_word_take"}}
            prior=old.get("patch") or {}
            if prior.get("kind")=="word" and (prior.get("start"),prior.get("end"))==(patch["start"],patch["end"]):
                hints["old"]={"start":prior["sample_start"]/sr,"end":prior["sample_end"]/sr,"source":"previous_patch"}
            return {**corrected,"alignment_error":"manual_alignment_required","alignment_hints":hints}
        return locked(work)

    @router.post(BASE + "/align-word", dependencies=[Depends(auth)])
    def align_word(cid: str, tid: str, body: TakeRequest):
        guard(cid,tid,body.revision,True)
        def work():
            directory=scope(cid,tid,body.revision)
            old=latest(directory,body.layer_key)
            take_meta=read_meta(directory,body.take_id)
            patch=take_meta.get("patch") or {}
            if (not old or old["asset_id"]!=body.asset_id or take_meta.get("previous_asset_id")!=body.asset_id
                or take_meta.get("layer_key")!=body.layer_key or take_meta.get("text")!=old["text"]
                or patch.get("kind")!="take" or patch.get("take_scope")!="word"):
                raise HTTPException(409,"voice_candidate_outdated")
            tokens=words(old["text"])
            index=next((i for i,(_,a,b) in enumerate(tokens) if (a,b)==(patch["start"],patch["end"])), -1)
            if index<0:
                raise ValueError("select_exactly_one_complete_word")
            source_word=old["text"][patch["start"]:patch["end"]]
            request=Generate(revision=body.revision,layer_key=body.layer_key,text=old["text"],
                             layer=old.get("layer"),settings=patch["settings"])
            hints, failures = {}, []
            for prefix, asset, expected, target_index in (
                ("old",old["asset_id"],old["text"],index),
                ("new",take_meta["asset_id"],source_word,0)):
                try:
                    print("ZONOS3 ALIGN START "+prefix, flush=True)
                    bound = align(directory/(asset+".wav"),expected,timeout=90)[target_index]
                    hints[prefix] = {"start":bound["a"]/44100,"end":bound["b"]/44100,
                                     "probability":bound["probability"]}
                except (ValueError,OSError,subprocess.SubprocessError) as e:
                    failures.append(str(e) if isinstance(e,ValueError) and re.fullmatch(r"[a-z0-9_]+",str(e)) else "alignment_failed")
                    if not ASR.is_file() or not ASR_MODEL.is_file():
                        break
            if len(hints)==2:
                try:
                    guard(cid, tid, body.revision, True)
                    return make_word_candidate(directory,request,old,take_meta,
                        round(hints["old"]["start"]*44100),round(hints["old"]["end"]*44100),
                        round(hints["new"]["start"]*44100),round(hints["new"]["end"]*44100),"whisper")
                except (ValueError,OSError,subprocess.SubprocessError) as e:
                    failures.append(str(e) if isinstance(e,ValueError) and re.fullmatch(r"[a-z0-9_]+",str(e)) else "alignment_failed")
            return {**take_meta,"alignment_error":failures[0] if failures else "alignment_failed","alignment_hints":hints}
        return locked(work)

    def commit_montage(cid,tid,body,directory,old,manifest,rules):
        base_meta=read_meta(directory,manifest["base_asset_id"])
        if base_meta["layer_key"]!=old["layer_key"] or base_meta["text"]!=old["text"]:
            raise ValueError("invalid_montage_base")
        sr,base_pcm=audio(directory/(base_meta["asset_id"]+".wav"))
        def source_reader(asset):
            source=read_meta(directory,asset)
            if source["layer_key"]!=old["layer_key"] or source["text"]!=old["text"]:
                raise ValueError("invalid_clip_source")
            return audio(directory/(asset+".wav"))[1]
        with TemporaryDirectory() as d:
            temp=Path(d)
            result=compose_voice_montage(montage_base_pcm(base_pcm,manifest),manifest["clips"],source_reader,sr,temp,manifest.get("base_gain_db",0))
            path=temp/"montage.wav"
            write_wav(path,sr,result)
            request=Generate(revision=body.revision,layer_key=body.layer_key,text=old["text"],
                             layer=old.get("layer"),settings=old["settings"])
            guard(cid,tid,body.revision,True)
            meta=persist(directory,request,path,old,None,activate=False,rules=rules,engine=old.get("engine"))
            meta["montage"]=manifest
            meta["candidate"]=False
            target=directory/(meta["asset_id"]+".json")
            tmp=directory/(uuid4().hex+".json.tmp")
            tmp.write_text(json.dumps(meta,ensure_ascii=False))
            os.replace(tmp,target)
            set_latest(directory,body.layer_key,meta["asset_id"])
            return meta

    @router.post(BASE + "/timeline-insert-auto", dependencies=[Depends(auth)])
    def timeline_insert_auto(cid: str, tid: str, body: AutoTimelineInsert):
        guard(cid,tid,body.revision,True)
        def work():
            directory=scope(cid,tid,body.revision)
            old=latest(directory,body.layer_key)
            take=read_meta(directory,body.take_id)
            patch=take.get("patch") or {}
            if (old and old.get("previous_asset_id")==body.asset_id and take.get("previous_asset_id")==body.asset_id
                and take.get("layer_key")==body.layer_key and take.get("text")==old["text"]
                and any(c["source_id"]==body.take_id for c in (old.get("montage") or {}).get("clips",[]))):
                inserted=next(c for c in old["montage"]["clips"] if c["source_id"]==body.take_id)
                return {**old,"overwrite_word_interval":[inserted["position"],inserted["position"]+inserted["length"]]}
            if (not old or old["asset_id"]!=body.asset_id or take.get("previous_asset_id")!=body.asset_id
                or take.get("layer_key")!=body.layer_key or take.get("text")!=old["text"]
                or patch.get("kind")!="take" or patch.get("take_scope")!="word"):
                raise HTTPException(409,"voice_candidate_outdated")
            require_word_review(take,body.confirm_unverified)
            bounds=(take.get("engine") or {}).get("insert_bounds")
            if not bounds:
                # Legacy takes or failed pre-match: local deterministic DSP only.
                bounds=deterministic_take_bounds(directory,old,patch,audio(directory/(take["asset_id"]+".wav"))[1])
            previous=old.get("montage") or {"base_asset_id":old["asset_id"],"clips":[]}
            sr,base_pcm=audio(directory/(previous["base_asset_id"]+".wav"))
            take_sr,take_pcm=audio(directory/(take["asset_id"]+".wav"))
            if sr!=take_sr or sr!=44100:
                raise ValueError("invalid_clip_sample_rate")
            total,count=len(montage_base_pcm(base_pcm,previous))//2,len(take_pcm)//2
            a,b,new_total=auto_word_clip_interval(int(bounds["a"]),count,total)
            clips=overwrite_word_interval(previous,old["asset_id"],new_total,a,b,patch["start"],patch["end"])
            moved=False
            placement={"source":bounds.get("source","unknown"),"estimated":bool(bounds.get("estimated") or moved),
                       "requested_start":int(bounds["a"]),"actual_start":a,"length":count,
                       "extended_samples":new_total-total}
            print("ZONOS3 TIMELINE INSERT "+json.dumps(placement),flush=True)
            clip={"id":uuid4().hex,"source_id":take["asset_id"],"word":patch.get("source_word") or patch["word"],
                  "word_start":patch["start"],"word_end":patch["end"],"cut_start":a,"cut_end":b,
                  "position":a,"length":count,"source_start":0,"source_end":count,"source_count":count,
                  "cut_follows_clip":True,"placement":placement}
            clips.append(clip)
            rules=saved_rules(old,old["text"])
            native=(take.get("engine") or {}).get("native_phonetics")
            if body.remember and native and native.get("ipa") and not native.get("analysis_only"):
                # Store the accepted native conditioning, not its unaccented
                # source spelling or the old acoustic-mode placeholder.
                rules=replace_rule(rules,{**patch,"stress":None,
                                          "pronunciation":{"mode":"ipa","value":native["ipa"]}})
            elif body.remember and (patch.get("stress") or {}).get("method")!="acoustic":
                rules=replace_rule(rules,patch)
            else:
                rules=[r for r in rules if (r["start"],r["end"])!=(patch["start"],patch["end"])]
            result=commit_montage(cid,tid,body,directory,old,{**previous,"clips":clips,"timeline_samples":new_total},rules)
            return {**result,"overwrite_word_interval":[a,b]}
        return locked(work)

    @router.post(BASE + "/timeline-insert", dependencies=[Depends(auth)])
    def timeline_insert(cid: str, tid: str, body: TimelineInsert):
        guard(cid,tid,body.revision,True)
        def work():
            directory=scope(cid,tid,body.revision)
            old=latest(directory,body.layer_key)
            take=read_meta(directory,body.take_id)
            patch=take.get("patch") or {}
            if (not old or old["asset_id"]!=body.asset_id or take.get("previous_asset_id")!=body.asset_id
                or take.get("layer_key")!=body.layer_key or take.get("text")!=old["text"]
                or patch.get("kind")!="take" or patch.get("take_scope")!="word"):
                raise HTTPException(409,"voice_candidate_outdated")
            require_word_review(take,body.confirm_unverified)
            sr=44100
            total=round(old["duration"]*sr)
            count=round(take["duration"]*sr)
            a,b=min(total,round(body.old_start*sr)),min(total,round(body.old_end*sr))
            u,v=round(body.new_start*sr),min(count,round(body.new_end*sr)) if body.new_end is not None else count
            if body.old_end>old["duration"]+.001 or (body.new_end is not None and body.new_end>take["duration"]+.001):
                raise ValueError("invalid_clip_bounds")
            if not (0<=a<b<=total and 0<=u<v<=count and sr*.045<=b-a<=sr*5 and sr*.045<=v-u<=sr*5):
                raise ValueError("invalid_clip_bounds")
            previous=old.get("montage") or {"base_asset_id":old["asset_id"],"clips":[]}
            clips=overwrite_word_interval(previous,old["asset_id"],total,a,b,patch["start"],patch["end"])
            clip={"id":uuid4().hex,"source_id":take["asset_id"],"word":patch.get("source_word") or patch["word"],
                  "word_start":patch["start"],"word_end":patch["end"],"cut_start":a,"cut_end":b,
                  "position":a,"length":b-a,"source_start":u,"source_end":v,"source_count":count}
            clips.append(clip)
            rules=saved_rules(old,old["text"])
            if body.remember and (patch.get("stress") or {}).get("method")!="acoustic":
                rules=replace_rule(rules,patch)
            elif (patch.get("stress") or {}).get("method")=="acoustic":
                rules=[r for r in rules if (r["start"],r["end"])!=(patch["start"],patch["end"])]
            result=commit_montage(cid,tid,body,directory,old,{**previous,"clips":clips},rules)
            return {**result,"overwrite_word_interval":[a,b]}
        return locked(work)

    @router.post(BASE + "/timeline-region", dependencies=[Depends(auth)])
    def timeline_region(cid: str, tid: str, body: TimelineRegion):
        guard(cid,tid,body.revision,True)
        def work():
            directory=scope(cid,tid,body.revision)
            old=latest(directory,body.layer_key)
            if not old or old["asset_id"]!=body.asset_id:
                raise HTTPException(409,"voice_candidate_outdated")
            _,pcm=audio(directory/(old["asset_id"]+".wav"))
            manifest=old.get("montage") or {"base_asset_id":old["asset_id"],"clips":[]}
            if (body.operation=="split")!=(body.split_at is not None):
                raise ValueError("invalid_region_operation")
            changed,created=region_partition(manifest,old["asset_id"],len(pcm)//2,
                                             body.start,body.end,body.split_at,mute=body.operation=="cut")
            result=commit_montage(cid,tid,body,directory,old,changed,saved_rules(old,old["text"]))
            return {**result,"created_clip_ids":created}
        return locked(work)

    @router.post(BASE + "/timeline-edit", dependencies=[Depends(auth)])
    def timeline_edit(cid: str, tid: str, body: TimelineEdit):
        guard(cid,tid,body.revision,True)
        def work():
            directory=scope(cid,tid,body.revision)
            old=latest(directory,body.layer_key)
            if not old or old["asset_id"]!=body.asset_id or not old.get("montage"):
                raise HTTPException(409,"voice_candidate_outdated")
            manifest=old["montage"]
            clips=[dict(c) for c in manifest["clips"]]
            clip=next((c for c in clips if c["id"]==body.clip_id),None)
            if not clip:
                raise ValueError("voice_clip_not_found")
            if (body.source_end>clip.get("source_max",clip["source_count"]) or
                body.source_start<clip.get("source_min",0)):
                raise ValueError("clip_source_out_of_range")
            original=dict(clip)
            clip.update(position=body.position,length=body.length,source_start=body.source_start,source_end=body.source_end)
            if body.fade_in_samples is not None:
                clip["fade_in_samples"]=body.fade_in_samples
            if body.fade_out_samples is not None:
                clip["fade_out_samples"]=body.fade_out_samples
            if "fade_in_samples" in clip or "fade_out_samples" in clip:
                clip["fade_in_samples"],clip["fade_out_samples"]=clip_fade_lengths(clip)
            geometry_changed=any(clip[k]!=original[k] for k in ("position","length","source_start","source_end"))
            if not geometry_changed:
                if clip==original:
                    return old
                return commit_montage(cid,tid,body,directory,old,{**manifest,"clips":clips},saved_rules(old,old["text"]))
            # Regions are sample-exact; legacy word takes may have been fitted.
            old_source=original["source_end"]-original["source_start"]
            new_source=body.source_end-body.source_start
            if (clip.get("kind")=="region" and body.length!=new_source or
                clip.get("cut_follows_clip") and clip.get("kind")!="region" and
                abs(new_source-body.length*old_source/original["length"])>1.000001):
                raise ValueError("clip_trim_must_preserve_speed")
            _,base_pcm=audio(directory/(manifest["base_asset_id"]+".wav"))
            total=len(montage_base_pcm(base_pcm,manifest))//2
            clips=overwrite_clip_edit(manifest,old["asset_id"],total,original,clip)
            result=commit_montage(cid,tid,body,directory,old,{**manifest,"clips":clips},saved_rules(old,old["text"]))
            return {**result,"edited_clip_intervals":[
                [original["position"],original["position"]+original["length"]],
                [clip["position"],clip["position"]+clip["length"]]]}
        return locked(work)

    @router.post(BASE + "/timeline-gain", dependencies=[Depends(auth)])
    def timeline_gain(cid: str, tid: str, body: TimelineGain):
        guard(cid,tid,body.revision,True)
        def work():
            directory=scope(cid,tid,body.revision)
            old=latest(directory,body.layer_key)
            if not old or old["asset_id"]!=body.asset_id:
                raise HTTPException(409,"voice_candidate_outdated")
            manifest=old.get("montage") or {"base_asset_id":old["asset_id"],"clips":[]}
            current=(manifest.get("base_gain_db",0) if body.clip_id is None else
                     next((c.get("gain_db",0) for c in manifest["clips"] if c["id"]==body.clip_id),None))
            changed=montage_with_gain(manifest,body.clip_id,body.gain_db)
            if current==body.gain_db:
                return old
            return commit_montage(cid,tid,body,directory,old,changed,saved_rules(old,old["text"]))
        return locked(work)

    @router.post(BASE + "/timeline-delete", dependencies=[Depends(auth)])
    def timeline_delete(cid: str, tid: str, body: TimelineDelete):
        guard(cid,tid,body.revision,True)
        def work():
            directory=scope(cid,tid,body.revision)
            old=latest(directory,body.layer_key)
            if not old or old["asset_id"]!=body.asset_id or not old.get("montage"):
                raise HTTPException(409,"voice_candidate_outdated")
            clip=next((c for c in old["montage"]["clips"] if c["id"]==body.clip_id),None)
            if clip is None:
                raise ValueError("voice_clip_not_found")
            if clip.get("muted"):
                return old
            _,pcm=audio(directory/(old["asset_id"]+".wav"))
            manifest,_=region_partition(old["montage"],old["asset_id"],len(pcm)//2,
                                        clip["position"],clip["position"]+clip["length"],
                                        min_samples=1,mute=True)
            return commit_montage(cid,tid,body,directory,old,manifest,saved_rules(old,old["text"]))
        return locked(work)

    @router.post(BASE + "/splice-word", dependencies=[Depends(auth)])
    def manual_splice(cid: str, tid: str, body: ManualSplice):
        guard(cid,tid,body.revision,True)
        def work():
            directory=scope(cid,tid,body.revision)
            old=latest(directory,body.layer_key)
            take=read_meta(directory,body.take_id)
            if (not old or old["asset_id"]!=body.asset_id or take.get("previous_asset_id")!=body.asset_id
                or take.get("layer_key")!=body.layer_key or take.get("text")!=old["text"]
                or (take.get("patch") or {}).get("kind")!="take"):
                raise HTTPException(409,"voice_candidate_outdated")
            request=Generate(revision=body.revision,layer_key=body.layer_key,text=old["text"],
                             layer=old.get("layer"),settings=take["patch"]["settings"])
            return make_word_candidate(directory,request,old,take,
                   round(body.old_start*44100),round(body.old_end*44100),
                   round(body.new_start*44100),round(body.new_end*44100),"manual")
        return locked(work)

    @router.post(BASE + "/accept-word", dependencies=[Depends(auth)])
    def accept_word(cid: str, tid: str, body: AcceptWord):
        guard(cid, tid, body.revision, True)
        def work():
            directory = scope(cid, tid, body.revision)
            old = latest(directory, body.layer_key)
            candidate = read_meta(directory, body.candidate_id)
            if (not old or old["asset_id"] != body.asset_id or not candidate.get("candidate")
                or candidate.get("previous_asset_id") != body.asset_id
                or candidate["layer_key"] != body.layer_key or candidate["text"] != old["text"]
                or (candidate.get("patch") or {}).get("kind") == "take"):
                raise HTTPException(409, "voice_candidate_outdated")
            rules = saved_rules(old, old["text"])
            if body.remember and (candidate["patch"].get("stress") or {}).get("method")!="acoustic":
                rules = replace_rule(rules, candidate["patch"])
            elif (candidate["patch"].get("stress") or {}).get("method")=="acoustic":
                rules = [r for r in rules if (r["start"],r["end"])!=(candidate["patch"]["start"],candidate["patch"]["end"])]
            candidate["pronunciations"] = rules
            candidate["candidate"] = False
            guard(cid, tid, body.revision, True)
            temp = directory / (uuid4().hex+".json.tmp")
            temp.write_text(json.dumps(candidate, ensure_ascii=False))
            os.replace(temp, directory / (body.candidate_id+".json"))
            set_latest(directory, body.layer_key, body.candidate_id)
            return candidate
        return locked(work)
