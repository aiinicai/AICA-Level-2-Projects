from unittest.mock import patch

from tax_gst.draft import build_reply_draft
from tax_gst.retrieval import DEFAULT_STATUTE_CORPUS


def test_build_reply_draft_includes_disclaimer():
    body = build_reply_draft(
        {"notice_type": "DRC-01", "reference_no": "X1", "tax_period": "2024-25"},
        [{"seq": 1, "text": "ITC mismatch in GSTR-2B", "theme": "itc_mismatch"}],
        [{**c, "id": c["section"]} for c in DEFAULT_STATUTE_CORPUS],
    )
    assert "NOT LEGAL ADVICE" in body["disclaimer"].upper()
    assert body["point_wise"]


def test_external_llm_requires_explicit_opt_in():
    from tax_gst.draft import _llm_reply

    settings = type(
        "Settings",
        (),
        {
            "allow_external_llm": False,
            "llm_api_base": "https://llm.example",
            "llm_api_key": "test-key",
        },
    )()
    with patch("tax_gst.draft.get_settings", return_value=settings), patch("tax_gst.draft.httpx.post") as post:
        response = _llm_reply({"seq": 1, "text": "Test allegation"}, [])

    post.assert_not_called()
    assert "With respect to allegation 1" in response