"""GeoJSON builders for tests."""

from __future__ import annotations

PUBLIC_HOST = "93.184.216.34"


def square(x0: float, y0: float, size: float = 1.0) -> dict:
    """A GeoJSON polygon for a square with its lower-left corner at (x0, y0)."""
    ring = [[x0, y0], [x0 + size, y0], [x0 + size, y0 + size], [x0, y0 + size], [x0, y0]]
    return {"type": "Polygon", "coordinates": [ring]}


def feature(geometry: dict | None, fid: str | int | None = None, **props) -> dict:
    out: dict = {"type": "Feature", "geometry": geometry, "properties": props}
    if fid is not None:
        out["id"] = fid
    return out


def collection(*features: dict) -> dict:
    return {"type": "FeatureCollection", "features": list(features)}
