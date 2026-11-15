
from services.horary.adapter import analyze
from services.horary.models import ChartCalculationRequest
from test_c154_f45_semantic_judgment_pipeline import _apply_payload


def test_lilly_default_subject_is_radical_house_one():
    payload = _apply_payload()
    payload["semantic_metadata"].pop("proposition", None)
    payload.pop("proposition", None)

    analysis = analyze(
        ChartCalculationRequest.model_validate(payload)
    ).analysis

    lilly = analysis.doctrine_engine_results["lilly"]

    assert lilly["subject_house"] == 1
    assert lilly["event_house"] == 2

    assert (
        lilly["significators"]["querent"]["planet"]
        == "Mars"
    )

    assert (
        lilly["significators"]["quesited"]["planet"]
        == "Jupiter"
    )
