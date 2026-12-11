"""Offline annotated-input tests. They do NOT measure LLM semantic accuracy."""
import json
from pathlib import Path
import pytest

from services.horary.semantic_graph_v3 import SemanticQuestionGraph, resolve_semantic_graph
from services.horary.house_assistant import HouseAssistantRequest
from services.horary.models import SubjectPerspective
from horary_engine.houses import resolve_turned_house, resolve_radical_house

CASES = json.loads(Path(__file__).with_name("horar_universal_corpus_v1.json").read_text())["cases"]
NON_EVENT = {"ADVISABILITY", "BENEFIT_HARM", "QUALITY", "COMPARISON"}

def make_request(case):
    question = case["question"]
    scope = case["scope"]
    base = case["base_house"]
    if scope == "RELATED_PERSON":
        relationship = {5:"CHILD",7:"SPOUSE",11:"FRIEND"}[base]
        label = "Confirmed subject"
        form = SubjectPerspective(questioner_perspective="ASTROLOGER_IS_QUERENT",
            querent_role="ASTROLOGER", subject_name=label, relationship=relationship,
            subject_base_house=base, accepted=True, explicit=True, perspective_resolved=True,
            reason="Offline test annotation")
        req = HouseAssistantRequest(question=question, subject_mode="OTHER_PERSON",
            questioner_perspective="ASTROLOGER_IS_QUERENT", subject_perspective=form)
    else:
        label, relationship = "querent", None
        req = HouseAssistantRequest(question=question, subject_mode="OTHER" if scope in {"PUBLIC_EVENT","NON_PERSON"} else "SELF")
    return req, label, relationship

def test_corpus_structure():
    assert len(CASES) == 160
    assert len({c["question"] for c in CASES}) == 160
    dev = {c["family"] for c in CASES if c["split"]=="development"}
    holdout = {c["family"] for c in CASES if c["split"]=="holdout"}
    assert len(dev)==30 and len(holdout)==10 and not (dev & holdout)
    assert {c["language"] for c in CASES} == {"uk","ru","en","de"}

@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_annotated_graph_does_not_invent_house_authority(case):
    req, label, relationship = make_request(case)
    # This fixture supplies human-annotated meaning; it is not a provider prediction.
    code, intent, h = case["matter_code"], case["intent"], case["relative_house"]
    kind = "STATE" if intent in NON_EVENT or intent=="STATE" else "OCCUR"
    g = SemanticQuestionGraph(normalized_question=case["question"],
        subject_scope=case["scope"], subject_label=label, subject_relationship=relationship,
        matter_code=code, matter_description=case["family"], event_kind=kind,
        event_description=case["family"], question_intent=intent,
        advisory_matter_house=h if (intent in NON_EVENT or code=="NO_CERTIFIED_RULE") else None)
    rec = resolve_semantic_graph(g, req)
    if h is None:
        assert rec.house_source in {"UNSUPPORTED","AMBIGUOUS"}
        assert not any(p.get("id")=="OPEN_HOUSE_ADVISORY_V1" for p in rec.alternatives)
    elif intent in NON_EVENT or code=="NO_CERTIFIED_RULE":
        assert rec.house_source == "UNSUPPORTED"
        assert rec.resulting_radical_house is None
        p = next(p for p in rec.alternatives if p.get("id")=="OPEN_HOUSE_ADVISORY_V1")
        expected = (resolve_turned_house(case["base_house"], h).radical_house
                    if case["scope"]=="RELATED_PERSON" else resolve_radical_house(h).radical_house)
        assert p["resulting_radical_house"] == expected
        assert p["requires_owner_approval"] is True
        assert p["status"] == "ADVISORY_NOT_CERTIFIED"
    else:
        assert rec.house_source == "RADICAL"
        assert rec.resulting_radical_house == h
