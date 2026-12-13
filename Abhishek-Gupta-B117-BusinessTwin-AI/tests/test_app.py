from pathlib import Path

from streamlit.testing.v1 import AppTest


def widget(items, label):
    return next(item for item in items if item.label == label)


def test_offline_workflow(tmp_path, monkeypatch):
    from business_twin.data import Store
    path = Path(__file__).resolve().parents[1] / "app.py"
    monkeypatch.setattr(Store, "__init__", isolated_store(tmp_path, Store.__init__))
    app = AppTest.from_file(str(path), default_timeout=50).run()
    assert not app.exception
    for route in ("Business Profiles", "Financial Data Import", "Financial Health Check", "Digital Twin",
                  "Industry & Competitor Benchmarks", "Scenario Simulator", "Monte Carlo Simulation", "Reverse Stress Testing",
                  "Decision Optimiser", "AI Virtual CFO", "Reports", "Settings and Help"):
        widget(app.radio, "Module").set_value(route).run()
        assert not app.exception, route
        assert not app.error, route
        if route == "Scenario Simulator":
            widget(app.selectbox, "Scenario basis").set_value("Working capital crisis").run()
            assert not app.exception
            assert any("reserve in month 1" in alert.value for alert in app.warning)
        if route == "Monte Carlo Simulation":
            widget(app.button, "Run simulation").click().run()
            assert widget(app.metric, "Reserve breach").value.endswith("%")
        if route == "Reverse Stress Testing":
            widget(app.button, "Find breaking point").click().run()
            assert any(heading.value == "Threshold found" for heading in app.subheader)
        if route == "Decision Optimiser":
            widget(app.button, "Find feasible actions").click().run()
            assert not app.exception and not app.error
            assert widget(app.metric, "Funding shortfall").value == "₹0.00 lakh"
        if route == "AI Virtual CFO":
            widget(app.button, "Analyse").click().run()
            assert any(heading.value == "Deterministic CFO analysis" for heading in app.subheader)
        if route == "Reports":
            assert len(app.get("download_button")) == 3


def test_benchmark_review_to_saved_scenario(tmp_path, monkeypatch):
    from business_twin.benchmark import GroundedResearch
    from business_twin.data import Store
    from business_twin import pages

    calls = []

    def research(industry, market, competitors, authorised):
        assert authorised
        calls.append((industry, market, competitors))
        return GroundedResearch("A public filing is available.", (("Peer A", "https://example.org"),), ())

    monkeypatch.setattr(pages, "search_market", research)
    monkeypatch.setattr(Store, "__init__", isolated_store(tmp_path, Store.__init__))
    path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(path), default_timeout=50).run()
    widget(app.radio, "Module").set_value("Industry & Competitor Benchmarks").run()
    widget(app.text_input, "Industry or subsector").set_value("Automotive components")
    widget(app.checkbox, "Send these public research fields to Gemini and Google Search").check()
    widget(app.button, "Search public sources").click().run()
    assert calls == [("Automotive components", "India", "")]
    assert any("A public filing is available." in item.value for item in app.text)
    widget(app.selectbox, "Forecast metric").set_value("debtor_days").run()
    widget(app.text_input, "Industry, competitor or lender").set_value("Peer A")
    widget(app.text_input, "Source period").set_value("FY25")
    widget(app.number_input, "Observed value or lower end (days)").set_value(80.)
    widget(app.text_input, "Original source URL").set_value("https://example.org/report")
    widget(app.text_input, "Metric definition and comparability").set_value("Trade receivables over revenue")
    widget(app.button, "Record verified benchmark").click().run()
    assert not app.exception and not app.error
    assert len(calls) == 1
    select = widget(app.multiselect, "Evidence to use (one entry per metric)")
    select.select(select.options[0]).run()
    widget(app.text_input, "Why these values fit this business").set_value("Comparable payment terms")
    widget(app.text_input, "Benchmark scenario name").set_value("Peer collections")
    widget(app.button, "Save and compare benchmark scenario").click().run()
    assert not app.exception and not app.error
    assert any("Saved benchmark scenario Peer collections." in item.value for item in app.success)
    widget(app.radio, "Module").set_value("Scenario Simulator").run()
    widget(app.selectbox, "Scenario basis").set_value("Saved · Peer collections").run()
    assert not app.exception and not app.error
    assert widget(app.number_input, "Debtor days").value == 80.
    assert any("Comparable payment terms" in item.value for item in app.text)
    widget(app.radio, "Module").set_value("Reports").run()
    widget(app.multiselect, "Include benchmark scenarios and their sources").select("Peer collections").run()
    assert not app.exception and not app.error


def test_guided_home_to_director_brief(tmp_path, monkeypatch):
    from business_twin.data import Store

    monkeypatch.setattr(Store, "__init__", isolated_store(tmp_path, Store.__init__))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=50).run()
    assert app.title[0].value == "What decision are you evaluating?"
    widget(app.button, "Try the guided sample").click().run()
    assert app.title[0].value == "Add financial data"
    widget(app.button, "Continue to assumptions").click().run()
    assert app.title[0].value == "Review assumptions"
    assert widget(app.metric, "Opening cash").value.startswith("₹")
    widget(app.button, "Confirm assumptions and continue").click().run()
    assert app.title[0].value == "Compare a decision"
    widget(app.button, "Calculate and review decision").click().run()
    assert not app.exception and not app.error
    assert app.title[0].value == "Review and export"
    assert widget(app.metric, "Largest reserve gap").value == "₹21.76 lakh"
    assert len(app.get("download_button")) == 3
    widget(app.radio, "Module").set_value("Reports").run()
    assert not app.exception and not app.error
    assert widget(app.radio, "Report basis").value == "Latest guided analysis"
    assert widget(app.metric, "Largest reserve gap").value == "₹21.76 lakh"


def test_guided_empty_business_offers_data_entry(tmp_path, monkeypatch):
    from business_twin.data import Store

    monkeypatch.setattr(Store, "__init__", isolated_store(tmp_path, Store.__init__))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=50).run()
    widget(app.button, "Use my business data").click().run()
    widget(app.text_input, "Business name").set_value("Test SME")
    widget(app.text_input, "Industry").set_value("Manufacturing")
    widget(app.button, "Create business profile").click().run()
    assert not app.exception and not app.error
    assert widget(app.radio, "Entry method").value == "Upload"
    assert widget(app.button, "Review assumptions").disabled


def test_report_uses_one_horizon_and_case_after_advanced_comparison(tmp_path, monkeypatch):
    from business_twin.data import Store
    from business_twin import report as exporter

    captured = []

    def capture(*args, review, **kwargs):
        captured.append(review)
        return b"report preview"

    monkeypatch.setattr(exporter, "report", capture)
    monkeypatch.setattr(Store, "__init__", isolated_store(tmp_path, Store.__init__))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=50).run()
    widget(app.radio, "Module").set_value("Scenario Simulator").run()
    widget(app.radio, "Projection horizon (months)").set_value(36).run()
    widget(app.radio, "Module").set_value("Reports").run()
    assert not app.exception and not app.error
    review = captured[-1]
    assert set(map(len, review.frames.values())) == {12}
    assert review.run.name == "Working capital crisis"
    assert review.outcome["funding_shortfall"] > 2_000_000
    assert review.actions("Lakh")[0]["Action"].startswith("Review aged receivables")


def isolated_store(tmp_path, original):
    def setup(self):
        original(self, tmp_path / "app-test.sqlite")
    return setup
