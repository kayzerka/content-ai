from services.horary.doctrine_fallback import (
    DoctrineEvidence,
    build_proposal,
    certify_proposal,
    resolve_with_fallback,
)
from services.horary.doctrine_registry import resolve_doctrine
from services.horary.doctrine_sources import find_doctrine_evidence, validate_source_evidence
from services.horary.house_assistant import recommendation_from_subject_entity_v21
from services.horary.subject_entity_v21 import classify_subject_entity_v21
from services.horary.subject_entity_v21 import EntityRefV21, V21SemanticStatus, SubjectEntityV21


def test_c57_certified_doctrine_bypasses_c59():
    entity = classify_subject_entity_v21(
        "Коли закінчиться війна України з Росією?",
        questioner_role="CLIENT_IS_QUERENT",
    )
    result = resolve_with_fallback(entity)
    assert result.triggered is False
    assert result.proposal is None
    assert result.registry_resolution.doctrine_id == "C57.WAR_END_ARMED_CONFLICT_H1_H7"
    explicit = classify_subject_entity_v21(
        "Коли закінчиться війна України з Росією?",
        questioner_role="CLIENT_IS_QUERENT",
        armed_contact_home_side="Ukraine",
    )
    assert recommendation_from_subject_entity_v21(explicit).doctrine_fallback_triggered is False


def test_unresolved_complete_semantics_trigger_controlled_proposal():
    entity = classify_subject_entity_v21("Чи виграє компанія суд?", questioner_role="CLIENT_IS_QUERENT")
    result = resolve_with_fallback(entity)
    assert result.triggered is True
    assert result.proposal is not None
    assert result.proposal.proposal_status == "INSUFFICIENT_EVIDENCE"
    assert result.proposal.certified is False
    assert result.proposal.candidate_house_bindings == ()
    rec = recommendation_from_subject_entity_v21(entity)
    assert rec.doctrine_fallback_triggered is True
    assert rec.doctrine_proposal_status == "INSUFFICIENT_EVIDENCE"
    assert rec.house_source == "UNSUPPORTED"


def test_semantically_incomplete_or_unsupported_cases_do_not_trigger():
    for question in ("Що буде з боргом?", "Чи буде війна в Німеччині у 2027 році?"):
        entity = classify_subject_entity_v21(question, questioner_role="CLIENT_IS_QUERENT")
        result = resolve_with_fallback(entity)
        assert result.triggered is False
        assert result.proposal is None


def test_source_retrieval_is_project_only_and_provenance_validated():
    entity = SubjectEntityV21(
        questioner={"perspective": "CLIENT_IS_QUERENT"},
        primary_subject=EntityRefV21(kind="PERSON", name="Friend", role="FRIEND"),
        matter="FRIEND_OR_ALLY", proposition_type="EVENT_OCCURRENCE",
        timing_intent="NONE", semantic_status=V21SemanticStatus.READY,
    )
    evidence = find_doctrine_evidence(entity)
    assert evidence
    proposal = build_proposal(entity)
    assert proposal.proposal_status == "EVIDENCE_SUPPORTED"
    assert proposal.candidate_house_bindings[0]["house"] == 11
    assert all(item.provenance == "PROJECT_APPROVED_LILLY_SOURCE" for item in evidence)
    assert validate_source_evidence(evidence) is True
    fake = DoctrineEvidence("FAKE_LILLY", "WEB", "CA I Ch. 1", "fake", {"radical_house": 1}, "", "AI_INTERPRETATION_ONLY")
    assert validate_source_evidence((fake,)) is False
    forged = DoctrineEvidence("HORAR_HOUSE_SELECTION_DOCTRINE_V1", "PROJECT_APPROVED_LILLY_SOURCE", "FAKE_LILLY_REF", "fake", {"radical_house": 1}, "", "PROJECT_APPROVED_LILLY_SOURCE")
    assert validate_source_evidence((forged,)) is False


def test_certification_is_explicit_and_never_mutates_registry():
    entity = SubjectEntityV21(
        questioner={"perspective": "CLIENT_IS_QUERENT"},
        primary_subject=EntityRefV21(kind="PERSON", name="Friend", role="FRIEND"),
        matter="FRIEND_OR_ALLY", proposition_type="EVENT_OCCURRENCE",
        timing_intent="NONE", semantic_status=V21SemanticStatus.READY,
    )
    proposal = build_proposal(entity)
    before = resolve_doctrine(entity)
    review = certify_proposal(proposal, reviewer_id="reviewer-1")
    assert review.status == "REVIEW_REQUIRED"
    approved = certify_proposal(proposal, reviewer_id="reviewer-1", approve=True)
    assert approved.status == "CERTIFICATION_CANDIDATE"
    assert approved.approved is False
    assert approved.registry_mutated is False
    assert resolve_doctrine(entity) == before
