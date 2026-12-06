"""Load a reviewed source-and-family binding for discussion ingestion."""

import json
from dataclasses import dataclass
from pathlib import Path

from contracts.discussion import DiscussionEvidence
from contracts.discussion_approval import CommentTarget, DiscussionPlan
from services.tools.discussion_allowlist import parse_reviewed


@dataclass(frozen=True)
class DiscussionPolicy:
    entries: frozenset[tuple[str, str, str, str]]
    card_id: str
    source_id: str

    @classmethod
    def load(cls, path: Path) -> "DiscussionPolicy":
        raw = json.loads(path.read_text(encoding="utf-8"))
        entries = parse_reviewed(raw)
        card, source = raw.get("family_card_id"), raw.get("family_source_record_id")
        if not isinstance(card, str) or not card or not isinstance(source, str) or not source or not entries:
            raise ValueError("A reviewed discussion policy must bind a canonical card and source.")
        return cls(entries, card, source)

    def authorize(self, plan: DiscussionPlan, evidence: list[DiscussionEvidence]) -> dict[str, str]:
        if (plan.scope.kind != "run" or plan.card_id != self.card_id
                or plan.product_source_id != self.source_id):
            raise ValueError("The discussion plan is outside the reviewed product family.")
        targets = set()
        for target in plan.targets:
            if isinstance(target, CommentTarget):
                targets.add(("hn_comment", str(target.item_id)))
            else:
                targets.add(("github_issue", f"{target.repository}#{target.number}"))
        permitted = {(operation, key) for operation, key, topic, _ in self.entries if topic == plan.topic}
        if not targets <= permitted:
            raise ValueError("The discussion plan contains an unreviewed target.")
        bindings = {}
        seen = set()
        for item in evidence:
            operation = "github_issue" if item.kind == "github_issue" else "hn_comment"
            key = item.native_id
            if ((operation, key) not in targets or (operation, key, item.topic, item.reviewed_origin) not in self.entries
                    or item.topic != plan.topic or item.record_id in seen):
                raise ValueError("Discussion evidence is outside the reviewed target scope.")
            seen.add(item.record_id)
            bindings[item.reviewed_origin] = self.source_id
        return bindings
