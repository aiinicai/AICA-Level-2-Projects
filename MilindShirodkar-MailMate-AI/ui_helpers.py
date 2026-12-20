"""Shared UI helpers for MailMate AI pages."""

from __future__ import annotations

import re

PRIORITY_ICONS = {"High": "🔴", "Medium": "🟠", "Low": "🟢"}
STATUS_ICONS = {"Pending": "⏳", "In Progress": "🔄", "Completed": "✅"}

_MARKDOWN_SPECIAL = re.compile(r"([\\`*_\[\]<>#|~$])")


def md_escape(text: str | None) -> str:
    """Escape user text so Streamlit markdown shows it literally.

    Also escapes '$' so amounts such as '$100' are not rendered as LaTeX math.
    """
    if not text:
        return ""
    return _MARKDOWN_SPECIAL.sub(r"\\\1", text)
