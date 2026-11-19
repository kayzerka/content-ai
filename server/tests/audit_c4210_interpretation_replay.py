"""Replay and classify all C42.9 provider artifacts without calling a provider."""
from __future__ import annotations
import json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "docs" / "audit"
OUT = Path(__file__).resolve().parents[2] / "docs"
TIMING = re.compile(r"коли|через|дн|тиж|місяц|рок|строк|дат|час реал|термін|when|week|month|year|day", re.I)
FORBIDDEN = re.compile(r"ймовірн|імовірн|відсот|гарант|точно|безумов|найімовір|probab|guarantee", re.I)

def main():
    rows=[]
    for raw_path in sorted(ROOT.glob("AI_RAW_OUTPUT_C42.9-*.json")):
        case=raw_path.stem.replace("AI_RAW_OUTPUT_","")
        raw=json.loads(raw_path.read_text())
        inp=json.loads((ROOT/f"AI_INPUT_{case}.json").read_text())
        validation_path=ROOT/f"AI_VALIDATION_{case}.json"; val=json.loads(validation_path.read_text()) if validation_path.exists() else {}
        facts=inp.get("fact_ids",[]); cited=set(raw.get("cited_fact_ids",[]) if isinstance(raw,dict) else [])
        for key,value in (raw.items() if isinstance(raw,dict) else []):
            vals=value if isinstance(value,list) else [value]
            for text in vals:
                if not isinstance(text,str) or not text.strip(): continue
                cls="GROUNDED_INTERPRETATION" if cited else "UNSUPPORTED_OR_AMBIGUOUS"
                reason="cited existing fact IDs" if cited else "no cited fact IDs"
                if FORBIDDEN.search(text): cls="FORBIDDEN_INVENTION"; reason="unsupported certainty/probability language"
                elif TIMING.search(text) and not any(str(x).startswith("TIMING:") for x in cited): cls="FORBIDDEN_INVENTION"; reason="timing language without certified timing fact"
                rows.append({"case":case,"field":key,"claim":text,"current_validator_result":val.get("status"),"correct_class":cls,"supporting_fact_ids":sorted(cited & set(facts)),"should_user_see":cls != "FORBIDDEN_INVENTION","reason":reason})
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"C42.10_AI_REPLAY_BEFORE_AFTER.json").write_text(json.dumps({"before":rows,"metrics":{"claims":len(rows),"grounded_interpretations":sum(x['correct_class']=='GROUNDED_INTERPRETATION' for x in rows),"forbidden_inventions":sum(x['correct_class']=='FORBIDDEN_INVENTION' for x in rows),"unsupported":sum(x['correct_class']=='UNSUPPORTED_OR_AMBIGUOUS' for x in rows)}},ensure_ascii=False,indent=2),encoding="utf-8")
    lines=["# C42.10 AI interpretation contract replay","",f"Claims replayed: {len(rows)}","","| case | field | current validator | correct class | visible | claim |","|---|---|---|---|---|---|"]
    for x in rows: lines.append(f"| {x['case']} | {x['field']} | {x['current_validator_result']} | {x['correct_class']} | {'YES' if x['should_user_see'] else 'NO'} | {x['claim'][:180].replace('|','/')} |")
    (OUT/"C42.10_AI_INTERPRETATION_CONTRACT.md").write_text("\n".join(lines),encoding="utf-8")
    print(json.dumps({"claims":len(rows),"grounded":sum(x['correct_class']=='GROUNDED_INTERPRETATION' for x in rows),"forbidden":sum(x['correct_class']=='FORBIDDEN_INVENTION' for x in rows)},ensure_ascii=False))
if __name__=='__main__': main()
