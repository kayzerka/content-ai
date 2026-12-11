import pytest
from services.horary.explanation import validate_provider_response
from services.horary.explanation_claims import validate_authority_claims, SemanticClaimError
from services.horary.serialization import serialize_structure
from test_horar_validator_scope_v13 import payload, response, citations

LIVE="Прямий механізм і трансляції не є заблокованими — вони залишаються нерозв’язаними (NOT_EVALUABLE)."

@pytest.mark.parametrize("separator",[" — "," – ","; "])
@pytest.mark.parametrize("word",["нерозв’язаними","нерозв'язаними","невирішеними"])
def test_logged_grammar(payload,separator,word):
    sentence=LIVE.replace(" — ",separator).replace("нерозв’язаними",word)
    raw=response(payload,blockers_explanation=sentence)
    assert validate_provider_response(raw,payload).blockers_explanation==sentence

@pytest.mark.parametrize("family,status",[("direct","BLOCKED"),("direct","CERTIFIED"),("translations","BLOCKED"),("translations","CERTIFIED")])
def test_contradictory_route_rejected(payload,family,status):
    pom=serialize_structure(payload.perfection_of_matter)
    target=pom[family] if family=="direct" else pom[family][0]
    target["status"]=status
    p=payload.model_copy(update={"perfection_of_matter":pom})
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response(p,blockers_explanation=LIVE),p)

@pytest.mark.parametrize("missing",["POM:BLOCKED_MECHANISMS","POM:UNRESOLVED_MECHANISMS"])
def test_citation_required(payload,missing):
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response(payload,blockers_explanation=LIVE,
            cited_fact_ids=[i for i in citations(payload) if i!=missing]),payload)

def test_positive_block_rejected(payload):
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response(payload,blockers_explanation=LIVE.replace("не є","є")),payload)
