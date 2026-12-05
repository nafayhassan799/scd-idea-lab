"""Normalize individually reviewed discussion records without creating product cards."""

import hashlib
import re
from datetime import datetime
from typing import Any

from pydantic import HttpUrl

from contracts.discussion import DiscussionEvidence
from services.tools.sources import clean, timestamp

REPOSITORY = re.compile(r"[A-Za-z0-9-]{1,39}/[A-Za-z0-9_.-]{1,100}")


def independent_id(reviewed_origin: str) -> str:
    # Origin labels are non-personal aliases assigned during allow-list review.
    return "discussion_" + hashlib.sha256(reviewed_origin.encode("utf-8")).hexdigest()


def github_issue(body: Any, repo: str, number: int, topic: str, fetched_at: datetime,
                 reviewed_origin: str) -> DiscussionEvidence | None:
    if (
        not REPOSITORY.fullmatch(repo) or repo.split("/")[1] in {".", ".."}
        or type(number) is not int or number <= 0 or not isinstance(body, dict)
        or body.get("number") != number or "pull_request" in body
    ):
        return None
    expected = f"https://github.com/{repo}/issues/{number}"
    if not isinstance(body.get("html_url"), str) or body["html_url"].casefold() != expected.casefold():
        return None
    title, bad_title = clean(body.get("title"), 300)
    quote, bad_quote = clean(body.get("body"), 4000)
    published, updated = timestamp(body.get("created_at")), timestamp(body.get("updated_at"))
    if (not title or not quote or bad_title or bad_quote or published is None or published > fetched_at
            or (updated is not None and not published <= updated <= fetched_at)):
        return None
    native = f"{repo.lower()}#{number}"
    return DiscussionEvidence(
        kind="github_issue", source="github", native_id=native, record_id="github:issue:" + native,
        url=HttpUrl(expected), topic=topic, title=title, quote=quote, reviewed_origin=reviewed_origin,
        independent_source_id=independent_id(reviewed_origin),
        published_at=published, updated_at=updated, fetched_at=fetched_at,
    )


def hn_comment(body: Any, item_id: int, topic: str, fetched_at: datetime,
               reviewed_origin: str) -> DiscussionEvidence | None:
    if (
        type(item_id) is not int or item_id <= 0 or not isinstance(body, dict) or body.get("id") != item_id
        or body.get("type") != "comment" or body.get("deleted") or body.get("dead")
        or type(body.get("parent")) is not int or body["parent"] <= 0
    ):
        return None
    quote, bad_quote = clean(body.get("text"), 4000)
    published = timestamp(body.get("time"))
    if not quote or bad_quote or published is None or published > fetched_at:
        return None
    return DiscussionEvidence(
        kind="hackernews_comment", source="hackernews", native_id=str(item_id),
        record_id=f"hackernews:comment:{item_id}", url=HttpUrl(f"https://news.ycombinator.com/item?id={item_id}"),
        topic=topic, title=f"Hacker News comment {item_id}", quote=quote,
        reviewed_origin=reviewed_origin, independent_source_id=independent_id(reviewed_origin),
        published_at=published, updated_at=None, fetched_at=fetched_at,
    )
