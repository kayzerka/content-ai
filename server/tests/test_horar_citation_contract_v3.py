
import json
from types import SimpleNamespace
import pytest
from services.horary.chart_explanation import chart_citation_tokens, normalize_chart_citations, recover_chart_sections, chart_prompt
from services.horary.explanation import DeepSeekExplanationProvider, validate_provider_response, ExplanationError
from test_horar_claim_recovery_v2 import payload_for_money, sample_raw

def test_actual_logged_role_aliases_resolve_only_matching_roles():
    payload=payload_for_money()
    expected=payload.querent["planet"]
    target=payload.quesited["planet"]
    raw={"cited_fact_ids":["ROLE:QUERENT:"+expected.upper(),"ROLE:QUESITED:"+target.upper(),"PARAM:ASC","ROLE:QUERENT:FAKE"]}
    result=normalize_chart_citations(raw,payload)
    assert result["cited_fact_ids"]==["ROLE:QUERENT:PLANET","ROLE:QUESITED:PLANET","PARAM:ASC","ROLE:QUERENT:FAKE"]
    assert raw["cited_fact_ids"][0]!="ROLE:QUERENT:PLANET"
    # Regression: legacy and canonical IDs coexist in the real money payload.
    legacy="ROLE:QUERENT:"+expected.upper()
    assert legacy in payload.fact_ids and "ROLE:QUERENT:PLANET" in payload.fact_ids
    token=next(t for t,f in chart_citation_tokens(payload).items() if f==legacy)
    both=normalize_chart_citations({"cited_fact_ids":[legacy,token,"ROLE:QUERENT:PLANET"]},payload)
    assert both["cited_fact_ids"]==["ROLE:QUERENT:PLANET"]
    assert normalize_chart_citations(both,payload)==both
    if expected!=target:
        assert normalize_chart_citations({"cited_fact_ids":["ROLE:QUERENT:"+target.upper()]},payload)["cited_fact_ids"]==["ROLE:QUERENT:"+target.upper()]

def test_tokens_are_bijective_and_unknown_not_fabricated():
    payload=payload_for_money()
    tokens=chart_citation_tokens(payload)
    assert set(tokens.values())==payload.fact_ids
    assert len(tokens)==len(payload.fact_ids)
    expected=normalize_chart_citations({"cited_fact_ids":list(tokens.values())+["F999999"]},payload)
    assert normalize_chart_citations({"cited_fact_ids":list(tokens)+["F999999"]},payload)==expected
    assert expected["cited_fact_ids"][-1]=="F999999"
    assert set(expected["cited_fact_ids"][:-1])<=payload.fact_ids

def test_alias_repair_still_rejects_wrong_planet():
    payload=payload_for_money()
    raw,actual,wrong=sample_raw(payload)
    raw["cited_fact_ids"]=[i for i in raw["cited_fact_ids"] if i!="ROLE:QUERENT:PLANET"]+["ROLE:QUERENT:"+payload.querent["planet"].upper(),"PARAM:UNKNOWN"]
    fixed=normalize_chart_citations(raw,payload)
    with pytest.raises(ExplanationError):
        validate_provider_response(fixed,payload)
    recovered=recover_chart_sections(raw,payload)
    assert recovered is not None
    result,rejected,kept=recovered
    assert result.significators_explanation=="Кверент — "+actual+"."
    assert wrong not in result.significators_explanation
    assert "PARAM:UNKNOWN" not in result.cited_fact_ids
    assert recover_chart_sections({**raw,"cited_fact_ids":["PARAM:FAKE"]},payload) is None

def test_provider_sends_and_decodes_exact_short_tokens(monkeypatch):
    payload=payload_for_money()
    from services.horary import explanation as mod
    canonical="ROLE:QUERENT:PLANET"
    def post(url,**kwargs):
        wire=json.loads(kwargs["json"]["messages"][1]["content"])
        facts=wire["decisive_evidence"]+wire["qualifying_evidence"]
        token=next(f["citation_token"] for f in facts if f["fact_id"]==canonical)
        return SimpleNamespace(raise_for_status=lambda:None,json=lambda:{"choices":[{"message":{"content":json.dumps({"cited_fact_ids":[token]})}}]})
    monkeypatch.setattr(mod.requests,"post",post)
    provider=DeepSeekExplanationProvider("fixture","fixture","https://example.invalid")
    output=provider.generate(system_prompt=chart_prompt(payload,"base"),payload=payload)
    assert output["cited_fact_ids"]==[canonical]
