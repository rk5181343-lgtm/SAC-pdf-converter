"""The BRS tick box, added to the PDF → Excel tool.

It lives in its own small module so the tool registry stays one long table and
this one switch stays easy to find. ``install`` adds it once; a second call does
nothing.
"""
from __future__ import annotations

BRS_OPTION = {
    "name": "brs",
    "label": "BRS copy only — the statement as it looks in the PDF, one neat sheet (no Clean Data)",
    "type": "bool",
    "default": False,
    "help": "For a BRS: the printed page in Excel, set to print one page across.",
}


def install() -> None:
    """Add the option to PDF → Excel, first in its list, only once."""
    from app.tools import TOOLS

    for tool in TOOLS:
        if tool.get("id") != "pdf-to-excel":
            continue
        options = tuple(tool.get("options") or ())
        if any(option.get("name") == "brs" for option in options):
            return
        tool["options"] = (BRS_OPTION,) + options
        return
