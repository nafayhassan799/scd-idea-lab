"""Revision-aware client for the private M6 analytics export."""

import time
from urllib.parse import urlsplit

import httpx2
from pydantic import ValidationError

from contracts.trends import (
    AnalyticsManifest,
    AnalyticsPage,
    AnalyticsRecord,
    AnalyticsState,
)


class UpstreamUnavailable(Exception):
    """Knowledge could not provide a valid bounded snapshot."""


class IndexChanged(Exception):
    """The source revision moved during an export or refresh."""


class AnalyticsClient:
    def __init__(self, url: str, token: str, transport: httpx2.BaseTransport | None = None):
        target = urlsplit(url)
        if (
            target.scheme != "http" or target.hostname not in {"kb", "127.0.0.1"}
            or target.username is not None or target.password is not None
            or target.path not in {"", "/"} or target.query or target.fragment
        ):
            raise ValueError("Use the internal KB service or a loopback test address.")
        self.http = httpx2.Client(
            base_url=url, headers={"Authorization": f"Bearer {token}"},
            timeout=10, trust_env=False, follow_redirects=False, transport=transport,
        )

    def _get(self, endpoint: str, params: dict[str, str | int], timeout: float) -> bytes:
        try:
            response = self.http.get(endpoint, params=params, timeout=timeout)
            if response.status_code == 409:
                raise IndexChanged
            response.raise_for_status()
            return response.content
        except httpx2.HTTPError as exc:
            raise UpstreamUnavailable("The knowledge export is unavailable.") from exc

    def state(self) -> AnalyticsState:
        try:
            return AnalyticsState.model_validate_json(self._get("/analytics/state", {}, 4))
        except ValidationError as exc:
            raise UpstreamUnavailable("Invalid knowledge index state.") from exc

    def snapshot(self, max_records: int, deadline: float) -> tuple[AnalyticsState, AnalyticsManifest, list[AnalyticsRecord]]:
        state: AnalyticsState | None = None
        manifest: AnalyticsManifest | None = None
        records: dict[str, AnalyticsRecord] = {}
        cursor: str | None = None
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise UpstreamUnavailable("The knowledge export exceeded its time budget.")
            params: dict[str, str | int] = {"limit": 80}
            if state is not None and cursor is not None:
                params.update({"revision": state.index_revision, "after": cursor})
            try:
                page = AnalyticsPage.model_validate_json(self._get("/analytics/records", params, min(remaining, 10)))
            except ValidationError as exc:
                raise UpstreamUnavailable("Invalid analytics page.") from exc
            observed = AnalyticsState(
                index_revision=page.index_revision, model_revision=page.model_revision,
                coverage_revision=page.coverage_revision,
            )
            if state is None:
                state, manifest = observed, page.manifest
                if manifest is None or manifest.records > max_records:
                    raise UpstreamUnavailable("The analytics manifest is missing or exceeds the configured record limit.")
            elif observed != state:
                raise IndexChanged
            for record in page.records:
                if record.record_id in records or len(records) >= max_records:
                    raise UpstreamUnavailable("The knowledge export repeated rows or exceeded its record limit.")
                records[record.record_id] = record
            if page.next_cursor is None:
                break
            if not page.records or page.next_cursor == cursor or page.next_cursor != page.records[-1].record_id:
                raise UpstreamUnavailable("The knowledge export did not advance its cursor.")
            cursor = page.next_cursor
        assert state is not None and manifest is not None
        if len(records) != manifest.records or len({row.card_id for row in records.values()}) != manifest.cards:
            raise UpstreamUnavailable("The exported rows do not match the analytics manifest.")
        return state, manifest, list(records.values())
