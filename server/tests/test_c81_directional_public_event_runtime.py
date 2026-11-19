from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ADAPTER = ROOT / "server/services/horary/adapter.py"


def test_c81_directional_event_perfection_bridge_present():
    source = ADAPTER.read_text(encoding="utf-8")

    assert "C81_DIRECTIONAL_EVENT_PERFECTION_BRIDGE" in source
    assert '== "DIRECTIONAL_PUBLIC_EVENT"' in source
    assert '"DIRECT_PERFECTION"' in source
    assert '"TRANSLATION_OF_LIGHT"' in source
    assert '"COLLECTION_OF_LIGHT"' in source
    assert '"CANNOT_DETERMINE"' in source


def test_c81_does_not_country_hardcode():
    source = ADAPTER.read_text(encoding="utf-8")
    block = source.split(
        "C81_DIRECTIONAL_EVENT_PERFECTION_BRIDGE", 1
    )[1].split(
        "next_moon_contact_evidence = build_next_moon_contact_evidence", 1
    )[0]

    forbidden = (
        "Germany",
        "Russia",
        "Німеч",
        "Герман",
        "Росі",
        "Россия",
    )

    for token in forbidden:
        assert token not in block


def test_c81_no_perfection_is_not_unconditionally_no():
    source = ADAPTER.read_text(encoding="utf-8")
    block = source.split(
        "C81_DIRECTIONAL_EVENT_PERFECTION_BRIDGE", 1
    )[1].split(
        "next_moon_contact_evidence = build_next_moon_contact_evidence", 1
    )[0]

    assert '_c81_status = "CANNOT_DETERMINE"' in block
    assert "_c81_negative_statuses" in block
