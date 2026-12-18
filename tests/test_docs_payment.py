"""The docs say how buying works the way the `buy_credits` tool does.

`buy_credits` charges a card saved on the account once it is called with
`confirm=true`. The MCP README, the plugin's setup guide and its analyst agent
still said a purchase is only ever a checkout link after that was built
(content review in YouCited/cited, 2026-12-17).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "packages/core/src/cited_core/tools.json"
CHECKOUT_ONLY = [
    re.compile(r"only (ever )?returns? (a |an )?(stripe )?`?checkout", re.IGNORECASE),
    re.compile(r"can(no|')t pay (on its own|for you)", re.IGNORECASE),
]
DOCS = [
    "README.md",
    "CLAUDE.md",
    "packages/mcp/README.md",
    "chatgpt-plugin/README.md",
    *sorted(str(p.relative_to(ROOT)) for p in (ROOT / "cited-plugins").rglob("*.md")),
]
# The pages that tell a person or an agent how to buy credits
SAYS_HOW_BUYING_WORKS = [
    "README.md",
    "CLAUDE.md",
    "packages/mcp/README.md",
    "cited-plugins/CLAUDE_DESKTOP_SETUP.md",
    "cited-plugins/agents/geo-analyst.md",
]


def test_buy_credits_can_charge_a_saved_card() -> None:
    tools = json.loads(TOOLS.read_text())["tools"]
    buy = next(tool for tool in tools if tool["name"] == "buy_credits")
    assert {"confirm", "use_saved_card"} <= set(buy["input_schema"]["properties"])


@pytest.mark.parametrize("relative", DOCS)
def test_no_doc_says_a_purchase_is_only_a_checkout_link(relative: str) -> None:
    text = " ".join((ROOT / relative).read_text(encoding="utf-8").split())
    for pattern in CHECKOUT_ONLY:
        assert not pattern.search(text), f"{relative}: {pattern.pattern}"


@pytest.mark.parametrize("relative", SAYS_HOW_BUYING_WORKS)
def test_the_doc_names_the_saved_card_and_the_link(relative: str) -> None:
    text = " ".join((ROOT / relative).read_text(encoding="utf-8").split()).lower()
    assert "saved" in text and "card" in text, relative
    assert "checkout" in text, relative
