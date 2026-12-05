"""Normalize source-owned facts and derive candidate product identities."""

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from urllib.parse import unquote, urlsplit

from contracts.knowledge import IdeaCard
from contracts.scouting import PublicRecord
from services.tools.sources import clean

WORD = re.compile(r"[^\W_]+", re.UNICODE)
GENERIC = re.compile(
    r"^[\s@]*(?:types? definitions|typing stubs|placeholder package|hello world|"
    r"test package|example package|starter template|boilerplate|a simple test)\b",
    re.IGNORECASE,
)
REPO = re.compile(r"^[\w.-]+/[\w.-]+$")
LAUNCH = re.compile(r"^Show HN:\s*", re.IGNORECASE)
DELIMITER = re.compile(r"\s+[–—-]\s+|:\s+")
TOPICS = {
    "accessibility": ("accessibility", "accessible", "wcag"),
    "analytics": ("analytics", "dashboard", "visualization", "metrics"),
    "automation": ("automation", "workflow", "orchestration", "automate"),
    "collaboration": ("collaboration", "collaborative", "teams", "shared"),
    "education": ("education", "learning", "school", "students", "teaching"),
    "finance": ("budget", "expenses", "finance", "invoice", "accounting"),
    "productivity": ("productivity", "calendar", "scheduling", "tasks", "notes", "meeting"),
    "search": ("search", "retrieval", "discovery", "indexing"),
    "developer-tools": ("developer", "testing", "typescript", "debugging", "deployment"),
}


def stable_id(prefix: str, value: str) -> str:
    return f"{prefix}_{hashlib.sha256(value.encode('utf-8')).hexdigest()[:32]}"


def words(value: str) -> list[str]:
    return WORD.findall(value.casefold())


def matches_query(record: PublicRecord, query: str) -> bool:
    if record.source == "hackernews":
        return True
    vocabulary = set(words(" ".join([record.title, record.text, *record.tags])))
    return all(
        any(word.startswith(term[:max(4, len(term) - 2)]) for word in vocabulary)
        for term in words(query)
    )


def canonical_url(value: str) -> str | None:
    url = urlsplit(value)
    host = (url.hostname or "").lower().rstrip(".")
    if url.scheme != "https" or not host or url.username or url.password or url.port not in (None, 443):
        return None
    path = unquote(url.path).rstrip("/")
    if host == "github.com":
        base = "/".join(path.strip("/").split("/")[:2]).removesuffix(".git")
        return f"https://github.com/{base.lower()}" if REPO.fullmatch(base) else None
    if host in {"www.npmjs.com", "npmjs.com"}:
        return f"https://www.npmjs.com{path}" if path.startswith("/package/") else None
    if host == "news.ycombinator.com":
        return f"https://{host}/item?{url.query}" if url.path == "/item" and re.fullmatch(r"id=\d+", url.query) else None
    host = host.removeprefix("www.")
    return f"https://{host}{path}"


def similar(left: str, right: str) -> bool:
    first, second = set(words(left)), set(words(right))
    if min(len(first), len(second)) < 5:
        return False
    return (
        len(first & second) / len(first | second) >= 0.8
        or SequenceMatcher(None, " ".join(words(left)), " ".join(words(right)), autojunk=False).ratio() >= 0.90
    )


@dataclass(frozen=True)
class Normalized:
    record_id: str
    card: IdeaCard
    links: tuple[str, ...]
    name_key: str
    statement: str
    origin: str | None
    fingerprint: str
    updated_at: datetime | None


def normalize(record: PublicRecord) -> Normalized | None:
    if not record.native_id or record.record_id != f"{record.source}:{record.native_id}" or record.sanitized:
        return None
    title, bad_title = clean(record.title, 300)
    description, bad_description = clean(record.text, 4000)
    if not title or bad_title or bad_description:
        return None
    primary = canonical_url(str(record.url))
    if not primary or (
        record.source == "github" and not primary.startswith("https://github.com/")
    ) or (
        record.source == "npm" and primary != f"https://www.npmjs.com/package/{record.native_id}"
    ) or (
        record.source == "hackernews" and primary != f"https://news.ycombinator.com/item?id={record.native_id}"
    ):
        return None

    name = title
    if record.source == "hackernews":
        if not LAUNCH.match(title):
            return None
        launch = LAUNCH.sub("", title)
        parts = DELIMITER.split(launch, maxsplit=1)
        name = parts[0] if len(parts) > 1 and 2 <= len(parts[0]) <= 80 else launch[:120]
        description = description or (parts[1] if len(parts) > 1 else launch)
    elif record.source == "github":
        name = title.rsplit("/", 1)[-1]
    elif record.native_id.startswith("@types/"):
        return None

    vocabulary = set(words(description))
    if len(description) < 35 or len(vocabulary) < 6 or GENERIC.match(description):
        return None
    if re.match(r"^(awesome[- ]|hello[- ]world|test[- ]package|example[- ]repo)", name, re.IGNORECASE):
        return None

    links = tuple(sorted({
        value for url in [record.url, *record.related_urls]
        if (value := canonical_url(str(url))) is not None
    }))
    origin = next((link for link in links if link.startswith("https://github.com/")), None)
    if record.source == "hackernews":
        origin = None  # A third-party discussion can have different wording from the linked project.
    fields = (*record.tags, *(topic for topic, signals in TOPICS.items() if vocabulary.intersection(signals)))
    tags: set[str] = set()
    for tag in fields:
        safe, rejected = clean(tag, 64)
        if safe and not rejected:
            tags.add("-".join(words(safe))[:64])
    card = IdeaCard(
        id=stable_id("card", record.record_id), name=name, summary=description[:280],
        niche_tags=sorted(tags - {""}), source=record.source, url=record.url,
        published_at=record.published_at, fetched_at=record.fetched_at, text=description,
    )
    statement = stable_id("statement", " ".join(words(description)))
    identity = card.model_dump_json(exclude={"fetched_at"})
    fingerprint = stable_id("record", f"{identity}\n{links}\n{record.updated_at}")
    name_key = "".join(words(name.rsplit("/", 1)[-1]))
    return Normalized(record.record_id, card, links, name_key, statement, origin, fingerprint, record.updated_at)


def chunks(record: Normalized) -> list[tuple[str, str]]:
    matches = list(re.finditer(r"\S+", record.card.text))
    output: dict[str, str] = {}
    for offset in range(0, len(matches), 110):
        end = min(offset + 125, len(matches))
        quote = record.card.text[matches[offset].start():matches[end - 1].end()]
        output[stable_id("ev", f"{record.record_id}\n{quote}")] = quote
        if end == len(matches):
            break
    return list(output.items())
