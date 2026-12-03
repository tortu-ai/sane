"""Feed adapters: GeoJSON URL and ArcGIS layer query, behind the SSRF guard."""

from __future__ import annotations

import json

import httpx
import pytest

from sane_plugin_maps.errors import FeedError
from sane_plugin_maps.feeds import FeedFetcher, normalize_feature_collection
from sane_plugin_maps.layers import ArcGISSource, GeoJSONUrlSource, InlineSource
from tests.helpers import PUBLIC_HOST, collection, feature, square

GEOJSON_URL = f"https://{PUBLIC_HOST}/zones.geojson"
ARCGIS_URL = f"https://{PUBLIC_HOST}/arcgis/rest/services/Zones/FeatureServer/0"


def _json(body: object, status: int = 200, **kwargs) -> httpx.Response:
    return httpx.Response(status, content=json.dumps(body).encode(), **kwargs)


# ---------------------------------------------------------------------------
# GeoJSON URL
# ---------------------------------------------------------------------------


async def test_geojson_url_returns_feature_collection(fetcher_for) -> None:
    seen: list[httpx.Request] = []
    body = collection(feature(square(0, 0), 1, name="a"))

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _json(body)

    data = await fetcher_for(handler).fetch(GeoJSONUrlSource(GEOJSON_URL))
    assert data == body
    assert str(seen[0].url) == GEOJSON_URL
    assert seen[0].headers["user-agent"].startswith("sane-plugin-maps/")


async def test_lone_feature_is_wrapped(fetcher_for) -> None:
    one = feature(square(0, 0), "x")
    data = await fetcher_for(lambda _r: _json(one)).fetch(GeoJSONUrlSource(GEOJSON_URL))
    assert data == collection(one)


async def test_non_feature_entries_are_dropped() -> None:
    data = normalize_feature_collection({"type": "FeatureCollection", "features": [1, {"a": 1}]})
    assert data["features"] == [{"a": 1}]


@pytest.mark.parametrize("body", [[], {"type": "Point"}, {"type": "FeatureCollection"}])
async def test_non_geojson_is_refused(fetcher_for, body) -> None:
    with pytest.raises(FeedError, match="FeatureCollection"):
        await fetcher_for(lambda _r: _json(body)).fetch(GeoJSONUrlSource(GEOJSON_URL))


async def test_invalid_json_is_refused(fetcher_for) -> None:
    with pytest.raises(FeedError, match="valid JSON"):
        await fetcher_for(lambda _r: httpx.Response(200, content=b"<html>")).fetch(
            GeoJSONUrlSource(GEOJSON_URL)
        )


async def test_http_error_status(fetcher_for) -> None:
    with pytest.raises(FeedError, match="HTTP 503"):
        await fetcher_for(lambda _r: httpx.Response(503)).fetch(GeoJSONUrlSource(GEOJSON_URL))


async def test_redirects_are_not_followed(fetcher_for) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest"})

    with pytest.raises(FeedError, match="redirect"):
        await fetcher_for(handler).fetch(GeoJSONUrlSource(GEOJSON_URL))
    assert calls == [GEOJSON_URL]


async def test_timeout(fetcher_for) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(FeedError, match="in time"):
        await fetcher_for(handler).fetch(GeoJSONUrlSource(GEOJSON_URL))


async def test_connection_error(fetcher_for) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(FeedError, match="ConnectError"):
        await fetcher_for(handler).fetch(GeoJSONUrlSource(GEOJSON_URL))


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/zones.geojson",
        "http://169.254.169.254/latest/meta-data",
        "http://10.0.0.5/zones.geojson",
        "https://user:pw@93.184.216.34/zones.geojson",
    ],
)
async def test_ssrf_guard_refuses_before_any_request(fetcher_for, url) -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return _json(collection())

    with pytest.raises(FeedError, match="refused"):
        await fetcher_for(handler).fetch(GeoJSONUrlSource(url))
    assert calls == []


async def test_declared_size_over_cap(monkeypatch, fetcher_for) -> None:
    monkeypatch.setenv("MAPS_FEED_MAX_BYTES", "100")
    big = json.dumps(collection(*[feature(square(0, 0), i) for i in range(5)])).encode()
    with pytest.raises(FeedError, match="100-byte limit"):
        await fetcher_for(lambda _r: httpx.Response(200, content=big)).fetch(
            GeoJSONUrlSource(GEOJSON_URL)
        )


async def test_streamed_size_over_cap(monkeypatch, fetcher_for) -> None:
    monkeypatch.setenv("MAPS_FEED_MAX_BYTES", "100")

    async def chunks():
        for _ in range(10):
            yield b"x" * 30

    with pytest.raises(FeedError, match="limit"):
        await fetcher_for(lambda _r: httpx.Response(200, content=chunks())).fetch(
            GeoJSONUrlSource(GEOJSON_URL)
        )


async def test_inline_source_is_not_fetched() -> None:
    data = await FeedFetcher(transport=httpx.MockTransport(lambda _r: 1 / 0)).fetch(
        InlineSource(collection(feature(square(0, 0))))
    )
    assert len(data["features"]) == 1


# ---------------------------------------------------------------------------
# ArcGIS
# ---------------------------------------------------------------------------


async def test_arcgis_pages_until_the_server_says_done(fetcher_for) -> None:
    pages = [
        {
            **collection(feature(square(0, 0), 1), feature(square(1, 0), 2)),
            "exceededTransferLimit": True,
        },
        {
            **collection(feature(square(2, 0), 3)),
            "properties": {"exceededTransferLimit": True},
        },
        collection(feature(square(3, 0), 4)),
    ]
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _json(pages[len(seen) - 1])

    data = await fetcher_for(handler).fetch(ArcGISSource(ARCGIS_URL, where="LEVEL > 0"))
    assert [f["id"] for f in data["features"]] == [1, 2, 3, 4]
    assert [r.url.params["resultOffset"] for r in seen] == ["0", "2", "3"]
    first = seen[0].url
    assert first.path.endswith("/FeatureServer/0/query")
    assert first.params["f"] == "geojson"
    assert first.params["outSR"] == "4326"
    assert first.params["where"] == "LEVEL > 0"
    assert first.params["outFields"] == "*"
    assert "resultRecordCount" not in first.params


async def test_arcgis_page_size_is_sent(fetcher_for) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _json(collection())

    url = f"https://{PUBLIC_HOST}/arcgis/rest/services/Zones/MapServer/3/"
    data = await fetcher_for(handler).fetch(ArcGISSource(url, page_size=500))
    assert data == collection()
    assert seen[0].url.params["resultRecordCount"] == "500"
    assert seen[0].url.path.endswith("/MapServer/3/query")


async def test_arcgis_stops_on_an_empty_page(fetcher_for) -> None:
    calls: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return _json({**collection(), "exceededTransferLimit": True})

    await fetcher_for(handler).fetch(ArcGISSource(ARCGIS_URL))
    assert len(calls) == 1


async def test_arcgis_error_object(fetcher_for) -> None:
    body = {"error": {"code": 400, "message": "Invalid query parameters"}}
    with pytest.raises(FeedError, match=r"\(400\): Invalid query"):
        await fetcher_for(lambda _r: _json(body)).fetch(ArcGISSource(ARCGIS_URL))


async def test_arcgis_error_without_details(fetcher_for) -> None:
    with pytest.raises(FeedError, match="reported an error"):
        await fetcher_for(lambda _r: _json({"error": "boom"})).fetch(ArcGISSource(ARCGIS_URL))


async def test_arcgis_page_cap(monkeypatch, fetcher_for) -> None:
    monkeypatch.setenv("MAPS_ARCGIS_MAX_PAGES", "2")
    page = {**collection(feature(square(0, 0))), "exceededTransferLimit": True}
    with pytest.raises(FeedError, match="more than 2 pages"):
        await fetcher_for(lambda _r: _json(page)).fetch(ArcGISSource(ARCGIS_URL))


async def test_arcgis_size_cap_spans_pages(monkeypatch, fetcher_for) -> None:
    page = {**collection(feature(square(0, 0))), "exceededTransferLimit": True}
    size = len(json.dumps(page).encode())
    monkeypatch.setenv("MAPS_FEED_MAX_BYTES", str(size * 2 + 10))
    with pytest.raises(FeedError, match="limit"):
        await fetcher_for(lambda _r: _json(page)).fetch(ArcGISSource(ARCGIS_URL))
