"""Research consent, citation validation and forecast provenance."""
import pytest

from business_twin import benchmark
from business_twin.benchmark import Benchmark, benchmark_scenario, grounded_result, search_market
from business_twin.data import sample, baseline
from business_twin.model import Assumptions, forecast


def response():
    return {"steps": [
        {"type": "thought", "summary": [{"type": "text", "text": "Never display this."}]},
        {"type": "google_search_result", "result": [{"search_suggestions": "<div>Google Search</div>"}]},
        {"type": "model_output", "content": [{"type": "text", "text": "A report is available.",
         "annotations": [
             {"type": "url_citation", "title": "Public filing", "url": "https://example.org/report"},
             {"type": "url_citation", "url": "javascript:alert(1)"},
         ]}]},
    ]}


def test_grounding_sends_only_public_search_scope(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_RESEARCH_MODEL", "test-search-model")
    calls = []

    def post(url, payload, headers, timeout):
        calls.append((url, payload, headers, timeout))
        return response()

    monkeypatch.setattr(benchmark, "post_json", post)
    with pytest.raises(ValueError, match="Authorise"):
        search_market("Auto components", "India", "Sample peer")
    assert calls == []
    result = search_market("Auto components", "India", "Sample peer", authorised=True)
    url, payload, headers, _ = calls[0]
    assert url.endswith("/v1beta/interactions")
    assert payload["tools"] == [{"type": "google_search"}]
    assert payload["store"] is False
    assert payload["model"] == "test-search-model"
    assert all(text in payload["input"] for text in ("Auto components", "India", "Sample peer"))
    assert "test-key" not in payload["input"]
    assert headers["x-goog-api-key"] == "test-key"
    assert result.text == "A report is available."
    assert result.sources == (("Public filing", "https://example.org/report"),)
    assert result.suggestions == ("<div>Google Search</div>",)


def test_reject_uncited_research_and_missing_credentials(monkeypatch):
    data = response()
    data["steps"][-1]["content"][0]["annotations"] = []
    with pytest.raises(ValueError, match="no web citations"):
        grounded_result(data)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        search_market("Automotive components", "India", "", authorised=True)


def test_verified_benchmark_applies_units_and_retains_provenance():
    history = sample("Manufacturing")
    opening, base = baseline(history, 1e6, .12, .10, .25, float(history.principal.iloc[-1]))
    evidence = dict(metric="gross_margin", entity="Peer A", period="FY25",
                    evidence_type="Historical observation", low=35., high=39.,
                    source="https://example.org/results.pdf", comparability="Similar product costs")
    observation = Benchmark(**evidence)
    result = benchmark_scenario(base, [observation], {"gross_margin": 37.},
                                "Allow for our smaller scale.")
    scenario = Assumptions.model_validate(result["assumptions"])
    assert base.gross_margin == pytest.approx(.40)
    assert scenario.gross_margin == pytest.approx(.37)
    assert result["benchmarks"] == [evidence]
    assert forecast(opening, scenario).ebitda.sum() < forecast(opening, base).ebitda.sum()
    with pytest.raises(ValueError, match="upper"):
        Benchmark(**(evidence | {"high": 34.}))
    with pytest.raises(ValueError, match="one verified"):
        benchmark_scenario(base, [observation, observation], {"gross_margin": 37.}, "Compare both")
    with pytest.raises(ValueError, match="scenario value"):
        benchmark_scenario(base, [observation], {"gross_margin": None}, "Compare")
