from scripts.horar_local_expert_v4_native import compact_request

def test_compact_preserves_factor_values_and_whole_source_bodies():
    values={"state":"SEPARATING","direction":{"receiver":"Mars","received":"Saturn"}}
    body={"answer":"Complete source text","references":[{"page":4}],"scope":"AUTHOR_METHOD"}
    data={"question":"q","analysis_sha256":"a"*64,"profile":"MARINA_TSAKHLO",
          "factors":[{"id":"ADVISORY:CONTACT","kind":"QUALIFYING","values":values,"text":"duplicate presentation"}],
          "sources":[{"source_id":"T:1","facet":"CONTACT","body":body,"question":"source question"}],
          "project_contract":[{"id":"COMMON","principle":"Rule","source":"project"}]}
    result=compact_request(data)
    assert result["factors"][0]["values"]==values
    assert result["sources"][0]["body"]==body
    assert result["project_contract"][0]["principle"]=="Rule"
    assert "text" not in result["factors"][0]
    assert data["factors"][0]["text"]=="duplicate presentation"
