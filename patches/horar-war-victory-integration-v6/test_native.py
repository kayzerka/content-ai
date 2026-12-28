"""Native tests, including replay with a disposable SQLite database only."""
import json
from services.horary.war_victory_v1 import classify, recommend, roles
from services.horary.house_assistant import HouseAssistantRequest
from services.horary.models import ChartCalculationRequest
from services.horary.calculation import calculate

Q="Чи переможе Америка у війні з Кубою?"
for q in (Q,"Чи переможуть США у війні з Кубою?","Чи переможе Україна у війні з Росією?",
          "Чи переможе Росія у війні з Україною?","Чи виграє Франція у війні з Німеччиною?",
          "Will USA win the war against Cuba?"):
    e=classify(q)
    assert e and [x["radical_house"] for x in roles(e)]==[1,7,10,4],q
for q in ("Чи почнеться війна між Україною та Росією?","Чи переможе Америка у війні з Америкою?",
          "Чи переможе мій чоловік у війні з Кубою?"):
    assert classify(q) is None,q
rec=recommend(HouseAssistantRequest(question=Q,questioner_perspective="ASTROLOGER_IS_QUERENT"))
assert rec.proposition_type=="WAR_VICTORY" and len(rec.role_bindings)==4 and rec.recommendation_hash
event={"datetime":"2026-12-28T15:28:14+01:00","timezone":"Europe/Berlin","latitude":51.658,"longitude":6.617}
for manual in (True,False):
    base={"question":Q,"event":event,"house":{"mode":"TURNED","reference_house":7,"turned_house_number":10} if manual else {"mode":"RADICAL","radical_house":10},"house_selection_source":"MANUAL" if manual else "AI_RECOMMENDED_ACCEPTED","questioner_perspective":"ASTROLOGER_IS_QUERENT","subject_mode":"OTHER"}
    if not manual:
        base.update(house_recommendation_hash=rec.recommendation_hash,house_assistant_version=rec.assistant_version,
                    proposition_type="WAR_VICTORY",subject_entity_v2_1=rec.semantic_result.model_dump(mode="json"),
                    semantic_metadata={"house_assistant":rec.model_dump(mode="json")})
    request=ChartCalculationRequest.model_validate_json(json.dumps(base))
    result=calculate(request)
    assert result.status=="COMPLETED_ANALYSIS",result
    a=result.analysis
    assert a.chart_calculation=="SUCCESS" and a.final_judgment is None and not a.capabilities.final_judgment
    assert a.house_resolution["radical_house"]==(4 if manual else 10)
    geo=a.semantic_metadata["war_victory_v1"]
    assert len(geo["roles"])==(0 if manual else 4)
    from services.horary.modern_voc_gate import completed_gate
    from services.horary.war_victory_evidence_v2 import KEY, expert_response
    evidence=a.doctrine_comparison[KEY]
    assert evidence["status"]=="READY",evidence
    gate=completed_gate(result)
    assert gate["status"]=="NOT_VOC",gate
    assert gate["evidence"]["first_contact_jd"]<gate["evidence"]["sign_exit_jd"],gate
    expected=0 if manual else 4
    for model in ("MODERN_10","TRADITIONAL_7"):
        profile=evidence["profiles"][model]
        assert len(profile["roles"])==expected and len(profile["pairs"])==(0 if manual else 6),profile
    if not manual:
        modern=evidence["profiles"]["MODERN_10"]["roles"]
        traditional=evidence["profiles"]["TRADITIONAL_7"]["roles"]
        assert modern[2]["planet"]=="Uranus" and traditional[2]["planet"]=="Saturn",(modern,traditional)
    from services.horary.war_victory_judgment_v4 import KEY as JUDGMENT_KEY, AUTHORS, PAIRS
    review=evidence[JUDGMENT_KEY]
    assert review["terminal_authority"] is False and review["event_prediction_certified"] is False
    if manual:
        assert review["status"]=="MANUAL_ROLE_CONTEXT_REQUIRED",review
    else:
        assert set(review["models"])==set(AUTHORS),review
        for model in review["models"].values():
            assert set(model["pairs"])==set(PAIRS),model
            assert set(model["conditions"])=={"1","7","10","4"},model
            assert model["judgment"]["status"]!="PARTIAL_EVIDENCE",model
        print("PASS NATIVE SYMBOLIC:",review["status"],{k:v["judgment"]["status"] for k,v in review["models"].items()},flush=True)
    response=expert_response(result)
    assert response["expert_interpretation"]["mode"]=="SERVER_GROUNDED_CLIENT_SUMMARY"
    assert response["generation_attempt"]["new_generation_saved"] is False
    from services.horary.war_victory_evidence_v2 import replay_evidence_ready
    snapshot=a.model_dump(mode="json")
    assert replay_evidence_ready(snapshot),snapshot["doctrine_comparison"][KEY]
    from services.horary.saved_role_geometry_v1 import binding
    primary=snapshot["doctrine_comparison"]["contextual_judgment_v78"]["modern_primary"]
    specs,mode,ctx=binding(snapshot,primary)
    if manual:
        assert not specs and mode=="VICTORY_ROLE_CONTEXT_REQUIRED"
    else:
        assert mode=="PROJECT_VICTORY_ROLE_HYPOTHESIS" and {b["id"] for b in specs}==set(PAIRS)
        assert not ctx["event_judgment_authorized"] and all(not b["event_semantics_verified"] for b in specs)
        from services.horary.lilly_saved_engine_v1 import build as lilly_build
        from services.horary.frawley_workspace_v1 import build as frawley_build
        for author,fn in (("LILLY",lilly_build),("FRAWLEY",frawley_build)):
            p=fn(snapshot,result.analysis_sha256)
            assert p["role_mode"]=="PROJECT_VICTORY_ROLE_HYPOTHESIS",p["role_mode"]
            assert {b["binding"]["id"] for b in p["branches"]}==set(PAIRS)
            assert not p["terminal_authority"] and p["combined_judgment"] is None
            assert p["victory_symbolic_judgment"]==review["models"][author]["judgment"]
            print("PASS NATIVE WORKSPACE:",author,len(p["branches"]),flush=True)

    from copy import deepcopy
    for mutate in (
        lambda x:x.update(proposition_type="WAR_START"),
        lambda x:x.update(final_judgment={"status":"YES"}),
        lambda x:x["doctrine_comparison"][KEY].update(status="PARTIAL"),
        lambda x:x["doctrine_comparison"][KEY].update(epoch_jd=0),
        lambda x:x["doctrine_comparison"][KEY]["consultation_gate"].update(status="UNKNOWN"),
    ):
        bad=deepcopy(snapshot);mutate(bad)
        assert not replay_evidence_ready(bad)
    if not manual:
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from services.horary.repository import HoraryRepository
        from services.horary.models import CompletedAnalysis, HoraryAnalysisPayloadV1
        from services.horary.serialization import analysis_sha256
        from services.horary.archive_modern_v1 import prepare, modern_only_request, replay_persist, resolve_current
        old_payload=deepcopy(snapshot)
        old_payload["doctrine_comparison"].pop(KEY)
        old_payload["doctrine_comparison"].pop("contextual_judgment_v78")
        old_analysis=HoraryAnalysisPayloadV1.model_validate_json(json.dumps(old_payload))
        old=CompletedAnalysis(analysis=old_analysis,analysis_sha256=analysis_sha256(old_analysis))
        with TemporaryDirectory(prefix="horar_v3_replay_test_") as tmp:
            repo=HoraryRepository(Path(tmp)/"test.sqlite3")
            repo.initialize()
            repo.save(request,old)
            stored_old,replay_request=prepare(repo,old.analysis_sha256)
            replay_request=modern_only_request(replay_request)
            updated=calculate(replay_request)
            assert replay_evidence_ready(updated.analysis.model_dump(mode="json")),updated
            saved=replay_persist(repo,stored_old,replay_request,updated)
            assert saved.analysis_sha256!=old.analysis_sha256
            assert repo.get(old.analysis_sha256).analysis_sha256==old.analysis_sha256
            assert resolve_current(repo,old.analysis_sha256).analysis_sha256==saved.analysis_sha256
            assert saved.analysis.event==old.analysis.event
            assert expert_response(saved) is not None
            print("PASS ARCHIVE REPLAY:",old.analysis_sha256,"->",saved.analysis_sha256,flush=True)
    print("PASS VOC:",gate["status"],gate["evidence"],flush=True)
    print("PASS NATIVE:", "manual TURNED H7/10 -> H4" if manual else "automatic four roles + H10 chart", flush=True)
print("PASS: native semantic and chart tests",flush=True)
