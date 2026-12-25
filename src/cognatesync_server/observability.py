"""Observability helpers: structured logs, metrics, and cost estimates."""

from __future__ import annotations

import json
import logging
import threading
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from cognatesync_core.assets.ledger import load_ledger_or_empty
from cognatesync_core.config import load_config
from cognatesync_core.workspace import Workspace

logger = logging.getLogger("cognatesync.server")


def structured_log(event: str, **fields: Any) -> None:
    """Emit one JSON-line structured log event."""
    payload = {"event": event, **fields}
    logger.info(json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str))


class HttpMetrics:
    """Thread-safe in-memory HTTP request counters."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requests = 0
        self._errors = 0
        self._seconds = 0.0
        self._by_status: Counter[str] = Counter()
        self._by_route: Counter[str] = Counter()

    def record(
        self, method: str, route: str, status: int, seconds: float
    ) -> None:
        route_key = f"{method.upper()} {route}"
        with self._lock:
            self._requests += 1
            if int(status) >= 400:
                self._errors += 1
            self._by_status[str(status)] += 1
            self._by_route[route_key] += 1
            self._seconds += max(0.0, float(seconds))

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "requests": self._requests,
                "errors": self._errors,
                "total_seconds": round(self._seconds, 6),
                "by_status": dict(sorted(self._by_status.items())),
                "by_route": dict(sorted(self._by_route.items())),
            }


def estimate_cost(
    workspaces: dict[str, Workspace],
    price_per_million_tokens: float = 0.0,
) -> dict[str, Any]:
    """Estimate translation tokens and cost from ledger source text."""
    by_workspace: dict[str, dict[str, int]] = {}
    total_chars = 0
    for name, workspace in sorted(workspaces.items()):
        chars = 0
        try:
            config = load_config(workspace)
            ledger = load_ledger_or_empty(workspace, config.project_id)
            chars = sum(
                len(unit.source_text) for unit in ledger.units if unit.source_text
            )
        except Exception:  # noqa: BLE001 - metrics tolerate broken workspaces
            chars = 0
        total_chars += chars
        by_workspace[name] = {
            "source_chars": chars,
            "estimated_tokens": (chars + 3) // 4,
        }
    total_tokens = (total_chars + 3) // 4
    price = max(0.0, float(price_per_million_tokens))
    return {
        "source_chars": total_chars,
        "estimated_tokens": total_tokens,
        "price_per_million_tokens": price,
        "estimated_cost_usd": round(total_tokens / 1_000_000 * price, 6),
        "by_workspace": by_workspace,
    }


def build_metrics(
    *,
    http_metrics: HttpMetrics,
    store: Any,
    workspaces: dict[str, Workspace],
    price_per_million_tokens: float = 0.0,
) -> dict[str, Any]:
    """Return the JSON body served by ``/v1/metrics``."""
    return {
        "schema_version": 1,
        "observed_at": datetime.now(UTC).isoformat(),
        "http": http_metrics.snapshot(),
        "jobs": store.metrics(),
        "workspaces": sorted(workspaces),
        "cost_estimate": estimate_cost(workspaces, price_per_million_tokens),
    }


__all__ = [
    "HttpMetrics",
    "build_metrics",
    "estimate_cost",
    "structured_log",
]
