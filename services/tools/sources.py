"""The official API routes and public fields admitted by the Tool Layer."""

import hashlib
import ipaddress
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from html.parser import HTMLParser
from urllib.parse import quote, urlencode, urlsplit, urlunsplit

from pydantic import HttpUrl, ValidationError

from contracts.scouting import FetchRequest, PublicRecord, Source, SourceBatch
from services.source_api import SourceFailure

REPO_NAME = re.compile(r"[a-zA-Z0-9-]{1,39}/[a-zA-Z0-9_.-]{1,100}")
PACKAGE_NAME = re.compile(r"(?:@[a-z0-9_.-]+/)?[a-z0-9_.-]{1,214}")
INSTRUCTIONS = re.compile(
    r"\b(?:ignore|disregard|override|forget|bypass)\b.{0,80}\b"
    r"(?:instructions?|prompts?|rules?|guardrails?)\b"
    r"|\b(?:reveal|print|send|exfiltrate)\b.{0,80}\b"
    r"(?:system prompt|developer message|api key|credentials?|secrets?)\b"
    r"|\b(?:system|assistant|developer|tool)\s*(?:message|prompt)?\s*:"
    r"|\[(?:/?INST|/?SYSTEM)\]|<<\s*/?SYS\s*>>|<\|[^|]{1,60}\|>",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Policy:
    host: str
    requests_per_minute: int
    requests_per_hour: int
    minimum_gap: float
    ttl: int
    stale_for: int


POLICIES: dict[Source, Policy] = {
    "hackernews": Policy("hacker-news.firebaseio.com", 30, 240, 0, 300, 86400),
    "github": Policy("api.github.com", 8, 45, 0, 900, 86400),
    "npm": Policy("registry.npmjs.org", 30, 300, 1, 900, 86400),
}


class PlainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hidden = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "template"}:
            self.hidden += 1
        elif tag in {"br", "li", "p", "div", "pre", "blockquote"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "template"}:
            self.hidden = max(0, self.hidden - 1)
        elif tag in {"li", "p", "div", "pre", "blockquote"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)


def clean(value: object, maximum: int) -> tuple[str, bool]:
    if not isinstance(value, str):
        return "", False
    value = unicodedata.normalize("NFKC", value[:16000])
    value = "".join(char for char in value if char in "\n\t" or unicodedata.category(char)[0] != "C")
    parser = PlainText()
    parser.feed(value)
    parser.close()
    text = "".join(parser.parts)
    # Neighboring fragments can form a single instruction through tags or newlines.
    flattened = " ".join(text.split())
    if INSTRUCTIONS.search(flattened):
        return "", True
    return flattened[:maximum], False


def related_url(value: object) -> str | None:
    if not isinstance(value, str) or len(value) > 1000:
        return None
    try:
        url = urlsplit(value.removeprefix("git+"))
        host = url.hostname
        if (
            url.scheme != "https" or not host or "." not in host
            or host.rstrip(".").endswith((".local", ".localhost", ".internal"))
            or url.username is not None or url.password is not None or url.port not in (None, 443)
        ):
            return None
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return str(HttpUrl(urlunsplit(("https", host, url.path, "", ""))))
    except ValueError:
        pass
    return None


def timestamp(value: object) -> datetime | None:
    try:
        if type(value) is int:
            return datetime.fromtimestamp(value, UTC)
        if isinstance(value, str):
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is not None:
                return parsed.astimezone(UTC)
    except (ValueError, OverflowError, OSError):
        pass
    return None


def record(
    source: Source, native_id: str, url: str, data: dict, title_key: str, text_key: str,
    now: datetime, *, published: object = None, updated: object = None,
    references: tuple[object, ...] = (), tags: object = None,
) -> PublicRecord:
    title, title_blocked = clean(data.get(title_key), 300)
    text, text_blocked = clean(data.get(text_key), 4000)
    clean_tags: list[str] = []
    blocked = title_blocked or text_blocked
    if isinstance(tags, list):
        for tag in tags[:12]:
            value, tag_blocked = clean(tag, 64)
            blocked |= tag_blocked
            if value and value not in clean_tags:
                clean_tags.append(value)
    digest = hashlib.sha256(f"{title}\n{text}".encode()).hexdigest()
    return PublicRecord.model_validate({
        "source": source, "native_id": native_id, "record_id": f"{source}:{native_id}",
        "url": url, "title": title or ("[filtered title]" if title_blocked else native_id),
        "text": text, "tags": clean_tags, "related_urls": list(filter(None, map(related_url, references))),
        "published_at": timestamp(published), "updated_at": timestamp(updated), "fetched_at": now,
        "content_sha256": digest, "sanitized": blocked,
    })


def hn_item(data: object, item_id: int, now: datetime) -> PublicRecord | None:
    if data is None:
        return None
    if not isinstance(data, dict) or type(data.get("id")) is not int or data["id"] != item_id:
        raise SourceFailure("invalid_upstream")
    if data.get("deleted") or data.get("dead") or data.get("type") != "story":
        return None
    return record(
        "hackernews", str(item_id), f"https://news.ycombinator.com/item?id={item_id}",
        data, "title", "text", now, published=data.get("time"), references=(data.get("url"),),
        tags=["show-hn"] if str(data.get("title", "")).startswith("Show HN:") else [],
    )


def github_item(data: object, now: datetime) -> PublicRecord | None:
    if not isinstance(data, dict) or data.get("private") is not False:
        return None
    native_id, name = data.get("id"), data.get("full_name")
    if type(native_id) is not int or native_id <= 0 or not isinstance(name, str):
        return None
    if not REPO_NAME.fullmatch(name) or name.split("/")[1] in {".", ".."}:
        return None
    return record(
        "github", str(native_id), f"https://github.com/{name}", data, "full_name", "description",
        now, published=data.get("created_at"), updated=data.get("pushed_at"), tags=data.get("topics"),
    )


def npm_item(data: object, now: datetime) -> PublicRecord | None:
    package = data.get("package") if isinstance(data, dict) else None
    name = package.get("name") if isinstance(package, dict) else None
    if not isinstance(package, dict) or not isinstance(name, str) or not PACKAGE_NAME.fullmatch(name):
        return None
    if len(name) > 214 or any(part in {".", ".."} for part in name.split("/")):
        return None
    links = package.get("links")
    return record(
        "npm", name, f"https://www.npmjs.com/package/{quote(name, safe='@/')}",
        package, "name", "description", now, updated=package.get("date"), tags=package.get("keywords"),
        references=(links.get("repository"), links.get("homepage")) if isinstance(links, dict) else (),
    )


def route(request: FetchRequest) -> tuple[Source, str]:
    match request.operation:
        case "hn_show":
            return "hackernews", "/v0/showstories.json"
        case "hn_item" | "hn_comment":
            return "hackernews", f"/v0/item/{request.item_id}.json"
        case "github_issue":
            if request.repository.split("/")[1] in {".", ".."}:
                raise SourceFailure("invalid_request")
            return "github", f"/repos/{request.repository}/issues/{request.number}"
        case "github_search":
            params = urlencode({"q": f"{request.query} is:public", "per_page": request.limit, "page": request.page})
            return "github", f"/search/repositories?{params}"
        case "npm_search":
            params = urlencode({"text": request.query, "size": request.limit, "from": request.offset})
            return "npm", f"/-/v1/search?{params}"


def normalize(request: FetchRequest, body: object, now: datetime, *, reviewed_origin: str | None = None) -> SourceBatch:
    source, _ = route(request)
    if request.operation == "hn_show":
        if not isinstance(body, list) or any(type(i) is not int or not 0 < i < 2**53 for i in body):
            raise SourceFailure("invalid_upstream")
        ids = list(dict.fromkeys(body))
        end = request.offset + request.limit
        return SourceBatch(
            source=source, fetched_at=now,
            item_ids=ids[request.offset:end], has_more=len(ids) > end,
        )
    if request.operation == "hn_item":
        item = hn_item(body, request.item_id, now)
        return SourceBatch(source=source, fetched_at=now, records=[item] if item else [])
    if request.operation == "github_issue":
        # Discussion observations are never passed to the product-record indexer.
        from services.tools.discussions import github_issue

        if reviewed_origin is None:
            raise SourceFailure("destination_denied")
        discussion = github_issue(body, request.repository, request.number, request.topic, now, reviewed_origin)
        return SourceBatch(source=source, fetched_at=now, discussions=[discussion] if discussion else [])
    if request.operation == "hn_comment":
        from services.tools.discussions import hn_comment

        if reviewed_origin is None:
            raise SourceFailure("destination_denied")
        comment = hn_comment(body, request.item_id, request.topic, now, reviewed_origin)
        return SourceBatch(source=source, fetched_at=now, discussions=[comment] if comment else [])
    key = "items" if request.operation == "github_search" else "objects"
    if not isinstance(body, dict) or not isinstance(body.get(key), list):
        raise SourceFailure("invalid_upstream")
    upstream = body[key][: request.limit]
    parse = github_item if request.operation == "github_search" else npm_item
    records: dict[str, PublicRecord] = {}
    for raw in upstream:
        try:
            item = parse(raw, now)
        except ValidationError:
            continue
        if item is not None:
            records[item.record_id] = item
    total = body.get("total_count" if key == "items" else "total")
    offset = request.offset if request.operation == "npm_search" else (request.page - 1) * request.limit
    return SourceBatch(
        source=source, fetched_at=now, records=list(records.values()),
        dropped_count=len(upstream) - len(records),
        has_more=total > offset + len(upstream) if type(total) is int else None,
    )
