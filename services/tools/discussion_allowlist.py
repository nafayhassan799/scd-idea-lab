"""Fail-closed operator-reviewed allow-list for bounded public discussion reads."""

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from contracts.scouting import FetchRequest

GITHUB_KEY = re.compile(r"^[a-z0-9-]{1,39}/[a-z0-9_.-]{1,100}#[1-9][0-9]{0,9}$")
HN_KEY = re.compile(r"^[1-9][0-9]{0,15}$")
TOPIC = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}$")


def load_reviewed(path: Path) -> frozenset[tuple[str, str, str, str]]:
    return parse_reviewed(json.loads(path.read_text(encoding="utf-8")))


def parse_reviewed(data: Any) -> frozenset[tuple[str, str, str, str]]:
    if (not isinstance(data, dict) or data.get("status") != "approved"
            or not isinstance(data.get("reviewed_by"), str) or not data["reviewed_by"].strip()):
        raise ValueError("A reviewer must be recorded for the discussion allow-list.")
    reviewed_at = datetime.fromisoformat(data["reviewed_at"])
    if reviewed_at.tzinfo is None or not isinstance(data.get("entries"), list) or len(data["entries"]) > 100:
        raise ValueError("A dated, bounded discussion allow-list is required.")
    result: set[tuple[str, str, str, str]] = set()
    keys: set[tuple[str, str, str]] = set()
    for item in data["entries"]:
        if not isinstance(item, dict) or set(item) != {"operation", "key", "topic", "origin"}:
            raise ValueError("Invalid discussion allow-list entry.")
        op, key, topic, origin = item["operation"], item["key"], item["topic"], item["origin"]
        if (not isinstance(key, str) or not isinstance(topic, str) or not TOPIC.fullmatch(topic)
                or not isinstance(origin, str) or not TOPIC.fullmatch(origin)):
            raise ValueError("Invalid discussion allow-list topic or key.")
        if op == "github_issue":
            valid = GITHUB_KEY.fullmatch(key) is not None and key.split("/", 1)[1].split("#", 1)[0] not in {".", ".."}
        elif op == "hn_comment":
            valid = HN_KEY.fullmatch(key) is not None
        else:
            valid = False
        entry = (op, key, topic, origin)
        identity = (op, key, topic)
        if not valid or identity in keys:
            raise ValueError("Invalid or duplicate discussion allow-list entry.")
        keys.add(identity)
        result.add(entry)
    return frozenset(result)


def origin_for(request: FetchRequest, entries: frozenset[tuple[str, str, str, str]]) -> str | None:
    if request.operation == "github_issue":
        key = f"{request.repository.lower()}#{request.number}"
    elif request.operation == "hn_comment":
        key = str(request.item_id)
    else:
        return None
    return next((origin for op, item, topic, origin in entries
                 if (op, item, topic) == (request.operation, key, request.topic)), None)
