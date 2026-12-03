# SPDX-License-Identifier: Apache-2.0
"""Feed adapters: fetch a layer's features as a GeoJSON FeatureCollection.

Every request goes through Sane's outbound URL guard
(:func:`sane_core.net.check_outbound_url`) right before it is sent, never
follows redirects, has a timeout, and reads the body as a stream that stops
at ``MAPS_FEED_MAX_BYTES`` (counted over all pages of a paged feed). Feed
URLs come from app code, not from users, but the same rules apply so a
mistyped or hijacked URL can't reach the host's own network.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
from sane_core.net import UnsafeURLError, check_outbound_url

from sane_plugin_maps.config import MapsSettings, get_maps_settings
from sane_plugin_maps.errors import FeedError
from sane_plugin_maps.layers import ArcGISSource, GeoJSONUrlSource, InlineSource, LayerSource

USER_AGENT = "sane-plugin-maps/0.1"


class FeedFetcher:
    """Fetches feeds with one shared set of limits.

    ``transport`` lets tests swap in :class:`httpx.MockTransport`; in
    production it is left as None and httpx uses the network.
    """

    def __init__(
        self,
        settings: MapsSettings | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings or get_maps_settings()
        self.transport = transport

    async def fetch(self, source: LayerSource) -> dict[str, Any]:
        """Return the source's features as a FeatureCollection dict."""
        if isinstance(source, InlineSource):
            return normalize_feature_collection(source.data)
        async with httpx.AsyncClient(
            transport=self.transport,
            timeout=self.settings.feed_timeout_seconds,
            follow_redirects=False,
            headers={"User-Agent": USER_AGENT, "Accept": "application/geo+json, application/json"},
        ) as client:
            budget = _ByteBudget(self.settings.feed_max_bytes)
            if isinstance(source, GeoJSONUrlSource):
                body = await _get_json(client, source.url, None, budget)
                return normalize_feature_collection(body)
            return await self._fetch_arcgis(client, source, budget)

    async def _fetch_arcgis(
        self, client: httpx.AsyncClient, source: ArcGISSource, budget: _ByteBudget
    ) -> dict[str, Any]:
        query_url = source.url.rstrip("/") + "/query"
        features: list[dict[str, Any]] = []
        for _page in range(self.settings.arcgis_max_pages):
            params: dict[str, str] = {
                "where": source.where,
                "outFields": source.out_fields,
                "returnGeometry": "true",
                "outSR": "4326",
                "f": "geojson",
                "resultOffset": str(len(features)),
            }
            if source.page_size is not None:
                params["resultRecordCount"] = str(source.page_size)
            body = await _get_json(client, query_url, params, budget)
            if isinstance(body, dict) and "error" in body:
                # ArcGIS reports query errors as a 200 with an error object.
                raise FeedError(_arcgis_error_message(body["error"]))
            page = normalize_feature_collection(body)
            features.extend(page["features"])
            if not _exceeded_transfer_limit(body) or not page["features"]:
                return {"type": "FeatureCollection", "features": features}
        msg = (
            f"The ArcGIS layer has more than {self.settings.arcgis_max_pages} pages of "
            "features; narrow its 'where' filter or raise MAPS_ARCGIS_MAX_PAGES."
        )
        raise FeedError(msg)


class _ByteBudget:
    """Bytes still allowed across every response of one feed fetch."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.remaining = limit

    def spend(self, size: int) -> None:
        self.remaining -= size
        if self.remaining < 0:
            msg = f"The feed is larger than the {self.limit}-byte limit (MAPS_FEED_MAX_BYTES)."
            raise FeedError(msg)


async def _get_json(
    client: httpx.AsyncClient,
    url: str,
    params: dict[str, str] | None,
    budget: _ByteBudget,
) -> Any:
    try:
        await check_outbound_url(url)
    except UnsafeURLError as exc:
        msg = f"The feed URL was refused: {exc}"
        raise FeedError(msg) from exc

    chunks: list[bytes] = []
    try:
        async with client.stream("GET", url, params=params) as response:
            if response.is_redirect:
                msg = f"The feed answered with a redirect ({response.status_code}); redirects are not followed."
                raise FeedError(msg)
            if response.status_code != httpx.codes.OK:
                msg = f"The feed answered HTTP {response.status_code}."
                raise FeedError(msg)
            declared = response.headers.get("content-length")
            if declared is not None and declared.isdigit() and int(declared) > budget.remaining:
                budget.spend(int(declared))
            async for chunk in response.aiter_bytes():
                budget.spend(len(chunk))
                chunks.append(chunk)
    except httpx.TimeoutException as exc:
        msg = "The feed did not answer in time."
        raise FeedError(msg) from exc
    except httpx.HTTPError as exc:
        msg = f"The feed could not be reached ({type(exc).__name__})."
        raise FeedError(msg) from exc

    try:
        return json.loads(b"".join(chunks))
    except ValueError as exc:
        msg = "The feed did not return valid JSON."
        raise FeedError(msg) from exc


def normalize_feature_collection(body: Any) -> dict[str, Any]:
    """Return ``body`` as a FeatureCollection, wrapping a lone Feature.

    Raises :class:`FeedError` for anything that isn't GeoJSON features.
    """
    if isinstance(body, dict):
        if body.get("type") == "FeatureCollection" and isinstance(body.get("features"), list):
            features = [f for f in body["features"] if isinstance(f, dict)]
            return {"type": "FeatureCollection", "features": features}
        if body.get("type") == "Feature":
            return {"type": "FeatureCollection", "features": [body]}
    msg = "The feed did not return a GeoJSON FeatureCollection."
    raise FeedError(msg)


def _exceeded_transfer_limit(body: dict[str, Any]) -> bool:
    if body.get("exceededTransferLimit") is True:
        return True
    properties = body.get("properties")
    return isinstance(properties, dict) and properties.get("exceededTransferLimit") is True


def _arcgis_error_message(error: Any) -> str:
    if isinstance(error, dict):
        code = error.get("code")
        message = str(error.get("message") or "query failed")[:200]
        return f"The ArcGIS server reported an error ({code}): {message}"
    return "The ArcGIS server reported an error."
