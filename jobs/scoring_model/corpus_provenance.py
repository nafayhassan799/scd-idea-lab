"""Verify corpus-derived citations against pinned source data and an M6 export.

The operator must obtain the manifest from a trusted M6 index. Matching local
files alone cannot authenticate their creator or establish independent authorship.
"""

import hashlib
import json
from pathlib import Path

from pydantic import Field

from contracts.scouting import PublicRecord
from contracts.trends import Revision
from contracts.verdict import Contract, EvidenceItem
from jobs.ingestion.normalize import chunks, normalize


class CorpusManifest(Contract):
    index_revision: Revision
    evidence: list[EvidenceItem] = Field(min_length=1)


def load_snapshot(path: Path, expected_sha256: str) -> dict[str, tuple[str, str, str]]:
    raw = path.read_bytes()
    if not expected_sha256 or hashlib.sha256(raw).hexdigest() != expected_sha256.lower():
        raise ValueError("The corpus snapshot does not match its pinned SHA-256.")
    found: dict[str, tuple[str, str, str]] = {}
    for line in raw.splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        for source in entry["response"]["sources"]:
            for data in source.get("records", []):
                record = PublicRecord.model_validate(data)
                item = normalize(record)
                if item is None:
                    continue
                for evidence_id, quote in chunks(item):
                    value = (record.source, str(item.card.url), quote)
                    if evidence_id in found and found[evidence_id] != value:
                        raise ValueError("A snapshot evidence ID identifies conflicting content.")
                    found[evidence_id] = value
    return found


def verify_corpus_evidence(
    evidence: list[EvidenceItem], index_revision: str | None,
    snapshot: dict[str, tuple[str, str, str]], manifest: CorpusManifest,
) -> None:
    if not evidence or index_revision != manifest.index_revision:
        raise ValueError("Corpus contributions require evidence at the exported M6 revision.")
    exported = {item.evidence_id: item for item in manifest.evidence}
    if len(exported) != len(manifest.evidence):
        raise ValueError("The M6 evidence manifest contains duplicate IDs.")
    for item in evidence:
        if exported.get(item.evidence_id) != item:
            raise ValueError("Evidence, including card and origin IDs, must match the trusted M6 export.")
        expected = snapshot.get(item.evidence_id)
        if expected != (item.source, str(item.url), item.quote):
            raise ValueError("Evidence source, URL, quote and ID must match the pinned snapshot.")
