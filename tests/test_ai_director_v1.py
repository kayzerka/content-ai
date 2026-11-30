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


def test_local_uses_chatml_and_bounded_grammar(monkeypatch):
    import json
    from marketing_ai_director_v1 import local
    monkeypatch.setenv("AI_DIRECTOR_LOCAL_URL", "http://127.0.0.1:8082/completion")
    calls = []

    class Response:
        status_code = 200

        def json(self):
            return {"content": GOOD}

    def post(self, url, **kwargs):
        calls.append(kwargs)
        return Response()

    monkeypatch.setattr("requests.Session.post", post)
    payload = json.dumps({"layers": [x.model_dump() for x in request("local").layers]})
    assert json.loads(local(payload)) == json.loads(GOOD)
    assert len(calls) == 1
    body = calls[0]["json"]
    assert body["prompt"].startswith("<|im_start|>system\n")
    assert body["prompt"].endswith("<|im_start|>assistant\n")
    assert body["grammar"].startswith("root ::= ")
    assert body["n_predict"] == 80
    assert calls[0]["timeout"] == (5, 180)


def test_local_timeout_exposes_safe_code(monkeypatch):
    import requests
    monkeypatch.setenv("AI_DIRECTOR_LOCAL_URL", "http://127.0.0.1:8082/completion")

    def post(self, url, **kwargs):
        raise requests.ReadTimeout("private provider details")

    monkeypatch.setattr("requests.Session.post", post)
    with pytest.raises(ProviderUnavailable, match="local:local_read_timeout") as exc:
        make_plan(request("local"), deepseek_call=forbidden)
    assert "private provider details" not in str(exc.value)


def test_auto_animation_rejects_none_but_accepts_static_input():
    body = request("local")
    assert body.layers[0].animation == "none"
    raw = '{"choices":[{"id":2,"animation":"none"},{"id":5,"animation":"none"}]}'
    with pytest.raises(ProviderUnavailable, match="invalid_response"):
        make_plan(body, local_call=lambda _: raw, deepseek_call=forbidden)


def test_local_grammar_excludes_noop():
    from marketing_ai_director_v1 import _local_grammar
    grammar = _local_grammar([2, 5])
    assert '"none"' not in grammar
    assert '"fade"' in grammar
    assert '"word"' in grammar


def test_external_ai_flag_distinguishes_provider():
    local_result = make_plan(request("local"), local_call=lambda _: GOOD, deepseek_call=forbidden)
    cloud_result = make_plan(request("deepseek"), local_call=forbidden, deepseek_call=lambda _: GOOD)
    assert local_result["external_ai_used"] is False
    assert cloud_result["external_ai_used"] is True


def test_speech_context_sent_to_selected_provider_only():
    import json
    body=request("deepseek")
    body.speech_context="Це приклад розпізнаного мовлення."
    seen=[]
    def provider(prompt):
        seen.append(json.loads(prompt))
        return GOOD
    result=make_plan(body,local_call=forbidden,deepseek_call=provider)
    assert result["provider"]=="deepseek"
    assert seen[0]["speech_context"]==body.speech_context

def test_local_receives_bounded_speech_context(monkeypatch):
    import json
    from marketing_ai_director_v1 import local
    monkeypatch.setenv("AI_DIRECTOR_LOCAL_URL","http://127.0.0.1:8082/completion")
    class Response:
        status_code=200
        def json(self):
            return {"content":GOOD}
    def post(self,url,**kwargs):
        assert "speech_context" in kwargs["json"]["prompt"]
        assert "контекст розмови" in kwargs["json"]["prompt"]
        return Response()
    monkeypatch.setattr("requests.Session.post",post)
    payload=json.dumps({"layers":[x.model_dump() for x in request("local").layers],
                        "speech_context":"контекст розмови"},ensure_ascii=False)
    assert json.loads(local(payload))==json.loads(GOOD)
