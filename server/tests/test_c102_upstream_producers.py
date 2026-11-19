from services.horary.war_start import classify_negotiation_state, build_c101_event_topology, enumerate_certified_proposition_events


def test_negotiation_truth_table():
    assert classify_negotiation_state(negotiation_context="NEGOTIATION_ABSENT")["state"] == "NOT_NEGOTIATION_ONLY"
    assert classify_negotiation_state(negotiation_context="NEGOTIATION_PRESENT", armed_event=False, armed_event_evidence_complete=True)["state"] == "NEGOTIATION_ONLY"
    assert classify_negotiation_state(negotiation_context="NEGOTIATION_PRESENT", armed_event=True, armed_event_evidence_complete=True)["state"] == "NOT_NEGOTIATION_ONLY"
    assert classify_negotiation_state(negotiation_context="UNKNOWN", armed_event=True, armed_event_evidence_complete=True)["state"] == "NOT_NEGOTIATION_ONLY"
    assert classify_negotiation_state(negotiation_context="UNKNOWN", armed_event=False, armed_event_evidence_complete=False)["state"] == "UNKNOWN"
    assert classify_negotiation_state(negotiation_context="NEGOTIATION_ABSENT", scope_match=False)["state"] == "UNKNOWN"


def test_topology_single_requires_complete_search_and_multi_requires_linked_records():
    direct = {"direct_perfection_verified": True, "applying_state": "APPLYING"}
    assert build_c101_event_topology(
        proposition_type="WAR_START", direct_evidence=direct,
        translation_evidence=(), collection_evidence=(), search_complete=False,
    )["topology"] == "UNKNOWN"
    assert build_c101_event_topology(
        proposition_type="WAR_START", direct_evidence=direct,
        translation_evidence=(), collection_evidence=(), search_complete=True,
    )["topology"] == "SINGLE_BOUNDED_EVENT"


def test_c103_enumeration_deduplicates_and_preserves_stage_provenance():
    direct = {"direct_perfection_verified": True, "status": "DIRECT_PERFECTION_VERIFIED", "route_id": "D1", "aspect": "TRINE"}
    result = enumerate_certified_proposition_events(
        proposition_type="WAR_START", direct_evidence=direct,
        translation_evidence=(), collection_evidence=(), search_complete=True,
    )
    assert len(result["records"]) == 1
    assert result["records"][0]["event_stage_id"].startswith("EVENT_STAGE:")
    assert result["records"][0]["source_candidate_ids"] == ["D1"]


def test_c103_multiple_unlinked_records_fail_closed_for_topology():
    direct = {"direct_perfection_verified": True, "status": "DIRECT_PERFECTION_VERIFIED", "route_id": "D1"}
    translation = [{"status": "TRANSLATION_VERIFIED", "route_id": "T1"}]
    result = build_c101_event_topology(
        proposition_type="WAR_START", direct_evidence=direct,
        translation_evidence=translation, collection_evidence=(), search_complete=True,
    )
    assert result["topology"] == "UNKNOWN"


def test_c103_explicit_linkage_can_reach_multi_stage_topology():
    direct = {"direct_perfection_verified": True, "status": "DIRECT_PERFECTION_VERIFIED", "route_id": "D1", "linked_to": "T1"}
    translation = [{"status": "TRANSLATION_VERIFIED", "route_id": "T1", "linked_to": "D1"}]
    result = build_c101_event_topology(
        proposition_type="WAR_START", direct_evidence=direct,
        translation_evidence=translation, collection_evidence=(), search_complete=True,
    )
    assert result["topology"] == "MULTI_STAGE_LINKED_EVENT"
