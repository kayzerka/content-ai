import pytest
from test_horary_api import api

@pytest.mark.parametrize("repeat", range(3))
def test_lilly_exact_difference(
    repeat, api, horary_request, horary_completed
):
    client, _ = api

    response = client.post(
        "/api/horary/analyze",
        json=horary_request.model_dump(mode="json"),
    )
    assert response.status_code == 200, response.text

    actual = response.json()["analysis"]
    expected = horary_completed.model_dump(mode="json")["analysis"]

    differences = []

    def compare(a, b, path="analysis"):
        if isinstance(a, dict) and isinstance(b, dict):
            for key in sorted(set(a) | set(b)):
                if key not in a or key not in b:
                    differences.append(
                        (f"{path}.{key}", a.get(key), b.get(key))
                    )
                else:
                    compare(a[key], b[key], f"{path}.{key}")
        elif isinstance(a, list) and isinstance(b, list):
            if len(a) != len(b):
                differences.append(
                    (f"{path}.length", len(a), len(b))
                )
            for i, (left, right) in enumerate(zip(a, b)):
                compare(left, right, f"{path}[{i}]")
        elif a != b:
            differences.append((path, a, b))

    compare(actual, expected)

    print(f"\n=== LILLY DIFFERENCES RUN {repeat + 1} ===")
    for path, actual_value, expected_value in differences[:60]:
        print("FIELD:", path)
        print("ACTUAL:", repr(actual_value)[:300])
        print("EXPECTED:", repr(expected_value)[:300])

    print("TOTAL DIFFERENCES:", len(differences))

    assert not differences, (
        f"{len(differences)} differences in canonical analysis"
    )
