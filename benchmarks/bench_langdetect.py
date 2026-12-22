"""Benchmark PR-11 language-independent detection (script profiles)."""

from __future__ import annotations

import argparse
import json
import platform
import re
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path

from cognatesync_core.langdetect import (
    contains_target_language,
    is_source_language_text,
)

# The pre-PR-11 detection: a single CJK regex.
LEGACY_CJK_RE = re.compile(
    r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]"
)

TEXT_SUFFIXES = {".html", ".htm", ".njk", ".jinja", ".j2", ".py", ".ts", ".js"}


def collect_texts(repo_root: Path) -> list[str]:
    texts: list[str] = []
    fixtures = repo_root / "tests" / "fixtures"
    for fixture in ("sample_l1", "sample_node"):
        base = fixtures / fixture
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file() or "node_modules" in path.parts:
                continue
            if path.suffix.lower() in TEXT_SUFFIXES:
                texts.append(path.read_text(encoding="utf-8"))
    return texts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    texts = collect_texts(repo_root)
    if not texts:
        raise SystemExit("no fixture texts found")

    functional = {
        "ja_detected": contains_target_language("在庫を管理する", "ja"),
        "ko_detected": contains_target_language("재고 관리", "ko"),
        "fr_detected": contains_target_language(
            "Gestion des équipements", "fr"
        ),
        "english_not_ja": not contains_target_language("Hello world", "ja"),
        "english_is_source": is_source_language_text("Hello world", "en"),
        "korean_not_source_en": not is_source_language_text("재고 관리", "en"),
    }

    new_times: list[float] = []
    legacy_times: list[float] = []
    for _ in range(args.runs):
        started = time.perf_counter()
        for text in texts:
            contains_target_language(text, "ja")
            is_source_language_text(text, "en")
        new_times.append(time.perf_counter() - started)

        started = time.perf_counter()
        for text in texts:
            bool(LEGACY_CJK_RE.search(text))
        legacy_times.append(time.perf_counter() - started)

    new_seconds = statistics.median(new_times)
    legacy_seconds = statistics.median(legacy_times)
    # The legacy check performed one regex per text; the new check performs
    # the target-language and source-language detection per text.
    per_text_new = new_seconds / len(texts)
    per_text_legacy = legacy_seconds / len(texts)
    ratio = (per_text_new / per_text_legacy) if per_text_legacy else None
    within_budget = ratio is not None and ratio <= 4.0

    payload = {
        "benchmark": "pr-11-language-independent",
        "dataset": "fixture-source-texts",
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "results": {
            "texts": len(texts),
            "runs": args.runs,
            "detection_seconds": round(new_seconds, 5),
            "detection_per_text_us": round(per_text_new * 1_000_000, 3),
            "legacy_cjk_per_text_us": round(per_text_legacy * 1_000_000, 3),
            "ratio": round(ratio, 4) if ratio is not None else None,
            "functional": functional,
        },
        "acceptance": {
            "languages_supported": all(functional.values()),
            "within_budget": within_budget,
            "met": all(functional.values()) and within_budget,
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
