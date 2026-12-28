"""Reproduce the full separate Lilly worker, native ledger, PDFs and readback."""
import base64,json,tempfile
from pathlib import Path
from services.horary.war_victory_v1 import recommend
from services.horary.house_assistant import HouseAssistantRequest
from services.horary.models import ChartCalculationRequest
from services.horary.calculation import calculate
from services.horary.lilly_workspace_v7 import calculate as lilly_calculate, fact_catalog, conclusion
from services.horary.war_victory_judgment_v4 import PAIRS,KEY as JUDGMENT_KEY
from services.horary.war_victory_evidence_v2 import KEY

q="Чи переможе Америка у війні з Кубою?"
rec=recommend(HouseAssistantRequest(question=q,questioner_perspective="ASTROLOGER_IS_QUERENT"))
event={"datetime":"2026-12-28T15:28:14+01:00","timezone":"Europe/Berlin","latitude":51.658,"longitude":6.617}
payload={"question":q,"event":event,"house":{"mode":"RADICAL","radical_house":10},"house_selection_source":"AI_RECOMMENDED_ACCEPTED","questioner_perspective":"ASTROLOGER_IS_QUERENT","subject_mode":"OTHER",
        "house_recommendation_hash":rec.recommendation_hash,"house_assistant_version":rec.assistant_version,
        "proposition_type":"WAR_VICTORY","subject_entity_v2_1":rec.semantic_result.model_dump(mode="json"),
        "semantic_metadata":{"house_assistant":rec.model_dump(mode="json")}}
completed=calculate(ChartCalculationRequest.model_validate_json(json.dumps(payload)))
assert completed.status=="COMPLETED_ANALYSIS",completed
a=completed.analysis
review=a.doctrine_comparison[KEY][JUDGMENT_KEY]
expected=review["models"]["LILLY"]["judgment"]
assert expected["status"]!="PARTIAL_EVIDENCE" and expected["terminal_authority"] is False
with tempfile.TemporaryDirectory(prefix="lilly-victory-workspace-test-") as tmp:
    root=Path(tmp)
    print("RUN LILLY subprocess, enrich, validate, PDF, immutable archive",flush=True)
    data=lilly_calculate(completed,root)
    p=data["packet"]
    assert p["victory_workspace_revision"]=="LILLY_VICTORY_WORKSPACE_V7"
    assert p["role_mode"]=="PROJECT_VICTORY_ROLE_HYPOTHESIS"
    assert {b["binding"]["id"] for b in p["branches"]}==set(PAIRS)
    assert len(p["workspace"]["ledger"])==7
    assert all(isinstance(b["judgment"]["doctrine_assessment"],dict) for b in p["branches"])
    assert all(b["judgment"]["symbolic_outcome"] is None for b in p["branches"])
    assert p["terminal_authority"] is False and p["combined_judgment"] is None
    assert p["synthesis"]["event"] is None
    assert p["victory_symbolic_judgment"]==expected
    assert data["conclusion"]==conclusion(p)==expected["text"]
    facts=fact_catalog(p)
    assert all("DOCTRINE_"+str(i) in facts for i in range(1,7))
    for k in ("technical","client"):
        pdf=base64.b64decode(data["reports"][k]["base64"],validate=True)
        assert pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")
    hit=lilly_calculate(completed,root)
    assert hit["alternative_sha256"]==data["alternative_sha256"]
    print("PASS LILLY WORKER + NATIVE ASSESSMENTS + 7 LEDGER ROWS + 6 BRANCHES + 2 PDFS + AI FACTS + CACHE",flush=True)
