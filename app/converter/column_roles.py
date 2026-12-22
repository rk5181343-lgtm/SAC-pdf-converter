"""Map column headings to their roles (date, description, debit, ...).

Two cases from real statements are handled here on top of the raw heading
words:

* "Narration" is the description column, the way SBI and others print it.
* An unclaimed column left of Balance is only taken as Amount when the statement
  has no Debit and Credit columns. With Debit and Credit present, that column is
  a reference or a date, not an amount.
"""
from __future__ import annotations

from app.converter.extract import DIRECTION_HEADER, ROLE_KEYWORDS, _header_matches, clean_text


def _keywords(role: str) -> tuple[str, ...]:
    words = ROLE_KEYWORDS[role]
    if role == "description" and "narration" not in words:
        words = (*words, "narration")
    return words


def classify_columns(columns: list[str]) -> dict[str, int | None]:
    roles: dict[str, int | None] = {role: None for role in ROLE_KEYWORDS}
    taken: set[int] = set()
    normalised = [clean_text(column).lower() for column in columns]

    for index, name in enumerate(normalised):
        if name and DIRECTION_HEADER.search(name):
            roles["direction"] = index
            taken.add(index)
            break

    for role in ("date", "balance", "debit", "credit", "description", "amount"):
        for index, name in enumerate(normalised):
            if index in taken or not name:
                continue
            if role == "amount" and any(
                token in name for token in ("balance", "debit", "credit", "date")
            ):
                continue
            if any(_header_matches(name, keyword) for keyword in _keywords(role)):
                roles[role] = index
                taken.add(index)
                break

    if (
        roles["amount"] is None
        and roles["balance"] is not None
        and roles["debit"] is None
        and roles["credit"] is None
    ):
        for index in range(int(roles["balance"]) - 1, -1, -1):
            if index not in taken:
                roles["amount"] = index
                break
    return roles
