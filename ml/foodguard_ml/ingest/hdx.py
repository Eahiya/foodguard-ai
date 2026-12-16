"""Humanitarian Data Exchange (HDX) CKAN API helpers.

We look datasets up through the CKAN API (``package_search``) instead of hard-coding
download links, because HDX resource URLs change whenever a dataset is refreshed.
HDX tags each dataset with the lower-case ISO3 code of its country as a CKAN "group".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from foodguard_ml import config


@dataclass(frozen=True)
class HdxResource:
    """One downloadable file of an HDX dataset."""

    package: str
    name: str
    url: str
    format: str
    last_modified: str


def search_packages(
    client: httpx.Client, organization: str, iso3: str, query: str = "", rows: int = 20
) -> list[dict[str, Any]]:
    """CKAN ``package_search`` for an organisation's datasets about one country."""
    resp = client.get(
        f"{config.HDX_API}/package_search",
        params={
            "fq": f"organization:{organization} groups:{iso3.lower()}",
            "q": query,
            "rows": rows,
        },
    )
    resp.raise_for_status()
    body = resp.json()
    if not body.get("success"):
        raise RuntimeError(f"HDX package_search failed: {body.get('error')}")
    results: list[dict[str, Any]] = body["result"]["results"]
    return results


def resources_of(package: dict[str, Any]) -> list[HdxResource]:
    """Flatten a CKAN package into its resources."""
    return [
        HdxResource(
            package=package["name"],
            name=r.get("name", ""),
            url=r.get("url", ""),
            format=(r.get("format") or "").upper(),
            last_modified=r.get("last_modified") or r.get("created") or "",
        )
        for r in package.get("resources", [])
    ]
