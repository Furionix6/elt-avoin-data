"""Minimal client for the Statistics Finland PxWeb API (https://pxdata.stat.fi)."""

import time
from dataclasses import dataclass, field
from typing import Any

import httpx

BASE_URL = "https://pxdata.stat.fi/PxWeb/api/v1/fi/StatFin/"
# The API allows 30 calls per 60 seconds per client.
_MIN_INTERVAL_S = 2.0


@dataclass(frozen=True)
class Source:
    """One StatFin table to extract. `selection` maps a dimension code to its values; "*" selects all."""

    name: str
    table: str
    selection: dict[str, list[str] | str] = field(default_factory=dict)


def build_query(selection: dict[str, list[str] | str]) -> dict[str, Any]:
    query = []
    for code, values in selection.items():
        if values == "*":
            query.append({"code": code, "selection": {"filter": "all", "values": ["*"]}})
        else:
            query.append({"code": code, "selection": {"filter": "item", "values": list(values)}})
    return {"query": query, "response": {"format": "json-stat2"}}


class StatFinClient:
    def __init__(self, base_url: str = BASE_URL, timeout_s: float = 60.0, retries: int = 3):
        self._http = httpx.Client(
            base_url=base_url, timeout=timeout_s, headers={"User-Agent": "elt-avoin-data"}
        )
        self._retries = retries
        self._last_call = 0.0

    def __enter__(self) -> "StatFinClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self._http.close()

    def fetch(self, source: Source) -> dict[str, Any]:
        """POST the query and return the JSON-stat 2.0 dataset, retrying on rate limits and server errors."""
        body = build_query(source.selection)
        for attempt in range(1, self._retries + 1):
            wait = _MIN_INTERVAL_S - (time.monotonic() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()
            response = self._http.post(source.table, json=body)
            if response.status_code == 429 or response.status_code >= 500:
                if attempt == self._retries:
                    response.raise_for_status()
                time.sleep(10 * attempt)
                continue
            response.raise_for_status()
            return response.json()
        raise RuntimeError("unreachable")
