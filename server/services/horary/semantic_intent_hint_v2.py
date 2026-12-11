"""Conservative semantic fallback independent of house selection.

The full validated semantic graph retains precedence. This fallback identifies
explicit intent only; it supplies neither a house nor event authority.
"""
import re
import unicodedata

SOURCE="SERVER_DETERMINISTIC_INTENT_HINT"
PATTERNS=(
    ("COMPARISON",r"\b(?:який|яка|яке|які|що|де|which|which one|welche\w*|какой|какая|что)\b.{0,100}\b(?:кращ\w*|вигідніш\w*|ліпш\w*|better|best|besser|лучше|выгоднее)\b|\b(?:кращ\w*|вигідніш\w*|ліпш\w*|better|besser|лучше)\b.{0,100}(?:\bніж\b|\bза\b|\bthan\b|\bals\b|\bчем\b)|\b(?:обрати між|вибрати між|порівняти|compare|choose between|vergleichen|сравнить)\b"),
    ("ADVISABILITY",r"\b(?:варто|доцільно|чи є сенс|маю я|слід мені|should i|should we|soll ich|стоит ли|имеет ли смысл)\b"),
    ("BENEFIT_HARM",r"\b(?:вигідно|корисно|шкідливо|корист\w*|шкод\w*|нашкод\w*|beneficial|harmful|benefit|schaden|nützlich|выгодно|полезно|вредно)\b"),
    ("QUALITY",r"\b(?:наскільки|якість|якою буде якість|який рівень|how good|quality|wie gut|качество|насколько)\b"),
    ("STATE",r"\b(?:зараз|наразі|тепер|вже|задоволен\w*|кохає|любить|налаштован\w*|currently|already|jetzt|derzeit|сейчас|доволен)\b"),
    ("EVENT",r"\b(?:призов\w*|мобілізу\w*|відбуд\w*|станеться|стану|стане|стануть|почн\w*|розпочн\w*|заверш\w*|поверн\w*|отрима\w*|зароблю|заробить|куплю|купить|продам|продасть|переїд\w*|поїд\w*|вийду|одруж\w*|напиш\w*|зателефону\w*|віднов\w*|вступ\w*|звільн\w*|працевлашту\w*|народжу|завагітні\w*|will|wird|werde|произойд\w*|получу|верн\w*|начн\w*)\b"),
)
def classify(question):
    text=unicodedata.normalize("NFKC",question or "").casefold()
    # Ambiguous or unrecognized wording must not become an event just
    # because it begins with a yes/no question particle.
    for intent,pattern in PATTERNS:
        if re.search(pattern,text):return intent
    return "OTHER"

def build_hint(question,ctx,entity):
    intent=classify(question)
    return {"source":SOURCE,"question":question,
            **{k:ctx[k] for k in ("subject_house","subject_mode","questioner_perspective")},
            "question_intent":intent,"event_kind":"OCCUR" if intent=="EVENT" else "STATE" if intent!="OTHER" else "UNKNOWN",
            "timing_intent":entity.timing_intent,
            "matter_code":entity.matter if entity.matter not in ("UNRESOLVED","OTHER") else "OPERATOR_SELECTED_MATTER"}
