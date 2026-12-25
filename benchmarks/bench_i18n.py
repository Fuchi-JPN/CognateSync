"""Benchmark PR-14 i18n format import/export round-trips (1,000 messages)."""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path

from cognatesync_core.assets.i18n import (
    I18N_FORMATS,
    parse_messages,
    render_messages,
)


def build_entries(count: int) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    for index in range(count):
        key = f"bench.message_{index:04d}"
        if index % 10 == 0:
            text = (
                "{count, plural, one {# file} other {# files}} "
                f"in batch {index:04d}"
            )
        elif index % 5 == 0:
            text = f"Delete {{count}} entries from {{name}} in set {index:04d}?"
        else:
            text = f"Message number {index:04d} for the inventory application."
        entries.append((key, text))
    return entries


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--messages", type=int, default=1000)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    entries = build_entries(args.messages)
    formats: dict[str, dict[str, object]] = {}
    all_roundtrip = True
    for fmt in I18N_FORMATS:
        export_times: list[float] = []
        import_times: list[float] = []
        rendered = ""
        roundtrip = True
        for _ in range(args.runs):
            started = time.perf_counter()
            rendered = render_messages(
                fmt, entries, language="ja", source_language="en"
            )
            export_times.append(time.perf_counter() - started)
            started = time.perf_counter()
            parsed = parse_messages(fmt, rendered)
            import_times.append(time.perf_counter() - started)
            roundtrip = roundtrip and parsed == entries
        export_seconds = statistics.median(export_times)
        import_seconds = statistics.median(import_times)
        total_seconds = export_seconds + import_seconds
        all_roundtrip = all_roundtrip and roundtrip
        formats[fmt] = {
            "export_seconds": round(export_seconds, 5),
            "import_seconds": round(import_seconds, 5),
            "total_seconds": round(total_seconds, 5),
            "roundtrip_equal": roundtrip,
            "output_chars": len(rendered),
        }

    max_total = max(float(item["total_seconds"]) for item in formats.values())
    target_seconds = 1.0
    payload = {
        "benchmark": "pr-14-i18n-interop",
        "dataset": "synthetic-1000-messages",
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "parameters": {"messages": args.messages, "runs": args.runs},
        "results": {
            "messages": len(entries),
            "runs": args.runs,
            "formats": formats,
            "max_total_seconds": round(max_total, 5),
        },
        "acceptance": {
            "roundtrip_all": all_roundtrip,
            "target_seconds_per_format": target_seconds,
            "within_time_target": max_total <= target_seconds,
            "met": all_roundtrip and max_total <= target_seconds,
        },
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
