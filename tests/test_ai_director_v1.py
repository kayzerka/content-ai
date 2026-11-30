import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from marketing_ai_director_v1 import PlanRequest, ProviderUnavailable, make_plan

GOOD = '{"choices":[{"id":2,"animation":"fade"},{"id":5,"animation":"word"}]}'


def request(mode):
    return PlanRequest(revision=1, mode=mode, layers=[
        {"id":2,"text":"Питання","animation":"none"},
        {"id":5,"text":"Відповідь","animation":"zoom"},
    ])


def forbidden(_):
    pytest.fail("unselected provider called")


def test_local_does_not_call_cloud():
    result = make_plan(request("local"), local_call=lambda _: GOOD, deepseek_call=forbidden)
    assert result["provider"] == "local"
    assert result["choices"][0]["animation"] == "fade"
    assert result["outbound"] is False


def test_deepseek_does_not_call_local():
    result = make_plan(request("deepseek"), local_call=forbidden, deepseek_call=lambda _: GOOD)
    assert result["provider"] == "deepseek"


def test_hybrid_fallback_only_after_invalid_local():
    result = make_plan(request("hybrid"), local_call=lambda _: "not JSON", deepseek_call=lambda _: GOOD)
    assert result["provider"] == "deepseek"
    assert result["fallback"] is True


@pytest.mark.parametrize("bad", [
    '{"choices":[{"id":2,"animation":"fade"}]}',
    '{"choices":[{"id":2,"animation":"fade"},{"id":2,"animation":"zoom"}]}',
    '{"choices":[{"id":2,"animation":"exec"},{"id":5,"animation":"word"}]}',
    '{"choices":[{"id":2,"animation":"fade","text":"rewrite"},{"id":5,"animation":"word"}]}',
    '{"choices":[{"id":2,"animation":"fade"},{"id":7,"animation":"word"}]}',
])
def test_bad_proposals_fail_closed(bad):
    with pytest.raises(ProviderUnavailable):
        make_plan(request("local"), local_call=lambda _: bad, deepseek_call=forbidden)


def test_duplicate_input_ids_rejected():
    body = request("local")
    body.layers[1].id = 2
    with pytest.raises(ValueError):
        make_plan(body, local_call=forbidden, deepseek_call=forbidden)
