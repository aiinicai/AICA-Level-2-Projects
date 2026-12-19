import threading
import time

import pytest

tk = pytest.importorskip("tkinter")


def test_window_loads_a_sample_and_answers(monkeypatch):
    from ar_autopsy import gui

    try:
        app = gui.App()
    except tk.TclError:
        pytest.skip("no display")
    errors = []
    monkeypatch.setattr(gui.messagebox, "showerror", lambda *a: errors.append(a))
    app.key.delete(0, "end")

    def wait():
        end = time.time() + 20
        app.update()
        while app.busy and time.time() < end:
            app.update()
            time.sleep(0.02)

    app.key.insert(0, "claude-key")
    app.provider_box.set("Gemini (Google AI Studio)")
    app.switch_provider()
    assert app.provider == "gemini" and app.key.get() != "claude-key"
    app.key.delete(0, "end")
    app.provider_box.set("Claude (Anthropic)")
    app.switch_provider()
    assert app.key.get() == "claude-key"
    app.key.delete(0, "end")

    app.sample.set("TCS")
    app.load_sample()
    wait()
    assert "Tata Consultancy" in app.headline.cget("text")
    assert app.flag_tree.get_children() and app.fin_tree.get_children()
    app.nb.select(1)
    app.update()
    assert app.verdict_canvas.find_all() and "Rule-based signal" in app.verdict_box.get("1.0", "end")
    app.nb.select(2)  # charts are drawn when the tab is first shown
    app.update()
    assert app.canvas.find_all() and app.cards.find_all()
    assert len(app.result["years"]) == 5
    app.nb.select(3)
    app.update()
    app.draw_price()
    assert app.price_canvas.find_all()
    for span in (1, 3, None):
        app.set_range(span)
    app.price_canvas.event_generate("<Motion>", x=300, y=150)
    app.update()
    tab = app.technical  # candles are injected: the test must not call NSE
    assert tab.symbol == "TCS"
    daily = [[f"2025-{1 + i // 28:02d}-{1 + i % 28:02d}", 100 + i % 9, 112 + i % 9, 95 + i % 9, 105 + i % 9, 1000 + i]
             for i in range(300)]
    app.nb.select(4)
    app.update()
    tab.receive({"symbol": "TCS", "daily": daily, "events": [], "points": [], "quote": None, "open": False,
                 "warnings": []})
    app.update()
    assert tab.canvas.find_all() and "Technical lean" in tab.side.get("1.0", "end")
    for interval in ("Weekly", "5 min", "Daily"):
        tab.interval.set(interval)
        tab.rebuild(reset=True)
    tab.zoom(0.5)
    tab.canvas.event_generate("<ButtonPress-1>", x=200, y=100)
    tab.canvas.event_generate("<B1-Motion>", x=400, y=100, state=256)
    tab.canvas.event_generate("<ButtonRelease-1>", x=400, y=100)
    tab.canvas.event_generate("<Motion>", x=300, y=150)
    app.update()
    assert tab.offset > 0 and tab.canvas.find_withtag("hover")
    app.years.set(3)
    app.load_sample()
    wait()
    assert app.result["years"] == [2024, 2025, 2026]
    assert "Randal Rodrigues" in app.title()
    app.question.insert(0, "what is the interest coverage?")
    app.ask()
    wait()
    assert "Interest coverage" in app.answers.get("1.0", "end")
    # figures appear first; the report and signal follow in the background
    from ar_autopsy import pipeline
    release = threading.Event()

    def slow_report(result, client, progress):
        release.wait(10)
        result["notes"].append("report read")
        return ["page one"]

    monkeypatch.setattr(pipeline, "add_report", slow_report)
    result, pages = pipeline.run_sample("TCS", 5)
    app.show_then_finish((result, pages, ("x", "offline")), object(), "", "claude")
    app.update()
    assert app.result["verdict"]["pending"] and "PROVISIONAL" in app.verdict_box.get("1.0", "end")
    release.set()
    end = time.time() + 10
    while app.pages != ["page one"] and time.time() < end:
        app.update()
        time.sleep(0.02)
    assert app.pages == ["page one"] and not app.result["verdict"].get("pending")
    assert not errors
    app.destroy()
