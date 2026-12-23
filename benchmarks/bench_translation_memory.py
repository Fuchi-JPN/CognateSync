"""Benchmark PR-12 context injection, long-text splitting, and translation memory."""

from __future__ import annotations

import argparse
import json
import platform
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from bench_verify import make_workspace

from cognatesync_core.assets.ledger import load_ledger
from cognatesync_core.config import load_config, write_config
from cognatesync_core.mirror.runner import run_mirror
from cognatesync_core.translate.engine import (
    OpenAICompatibleEngine,
    TranslationResponse,
)
from cognatesync_core.workspace import Workspace

# Rough token estimate: four characters per token.
CHARS_PER_TOKEN = 4


class CountingEngine:
    """Fake engine that counts requests and records the first request context."""

    def __init__(self, latency_ms: int = 0) -> None:
        self.latency = latency_ms / 1000.0
        self.calls = 0
        self.request_chars = 0
        self.first_context: dict[str, object] | None = None

    def config_hash(self) -> str:
        return "counting-engine"

    def translate(self, request):
        if self.first_context is None:
            self.first_context = {
                "file": request.file,
                "symbol": request.symbol,
                "has_context": bool(request.context),
                "has_surrounding": bool(
                    request.context and "surrounding:" in request.context
                ),
            }
        self.calls += 1
        self.request_chars += len(request.text)
        if self.latency:
            time.sleep(self.latency)
        return TranslationResponse("訳 " + request.text, "stop", "counting-engine")


class FakeHTTPResponse:
    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def __enter__(self) -> FakeHTTPResponse:
        return self

    def __exit__(self, *args) -> bool:
        return False

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")


def _comment_text(index: int) -> str:
    return (
        f"Reusable comment number {index:03d} for the inventory "
        f"application workflow."
    )


def _configure_workspace(
    workspace: Workspace, *, tm_enabled: bool, split_threshold: int
) -> None:
    config = load_config(workspace)
    config.translation.tm_enabled = tm_enabled
    config.translation.tm_min_chars = 20
    config.translation.context_lines = 2
    config.translation.split_threshold = split_threshold
    write_config(workspace, config)


def _write_batch1(app_dir: Path, unique_count: int) -> None:
    app_dir.mkdir(parents=True, exist_ok=True)
    for index in range(unique_count):
        (app_dir / f"handler_{index:03d}.py").write_text(
            f"def handler_{index:03d}():\n"
            f"    # {_comment_text(index)}\n"
            f"    return {index}\n",
            encoding="utf-8",
        )


def _write_batch2(app_dir: Path, unique_count: int, copies: int) -> None:
    dupes_dir = app_dir / "duplicates"
    dupes_dir.mkdir(parents=True, exist_ok=True)
    for index in range(unique_count):
        for copy in range(copies):
            (dupes_dir / f"dup_{index:03d}_{copy}.py").write_text(
                f"def dup_handler_{index:03d}_{copy}():\n"
                f"    # {_comment_text(index)}\n"
                f"    return 0\n",
                encoding="utf-8",
            )


def run_tm_scenario(
    root: Path,
    *,
    tm_enabled: bool,
    unique_count: int,
    copies: int,
    latency_ms: int,
    split_threshold: int,
) -> dict[str, object]:
    root.mkdir(parents=True)
    workspace = make_workspace(root, 0, 0)
    _configure_workspace(
        workspace, tm_enabled=tm_enabled, split_threshold=split_threshold
    )
    app_dir = root / "app"
    _write_batch1(app_dir, unique_count)

    engine = CountingEngine(latency_ms)
    stage1_started = time.perf_counter()
    result1 = run_mirror(workspace, "ja", engine=engine, use_cache=False)
    stage1_seconds = time.perf_counter() - stage1_started
    stage1_calls = engine.calls
    stage1_chars = engine.request_chars

    _write_batch2(app_dir, unique_count, copies)
    stage2_started = time.perf_counter()
    result2 = run_mirror(workspace, "ja", engine=engine, use_cache=False)
    stage2_seconds = time.perf_counter() - stage2_started
    stage2_calls = engine.calls - stage1_calls
    stage2_chars = engine.request_chars - stage1_chars

    duplicate_units = unique_count * copies
    tm_hit_rate = result2.tm_hits / duplicate_units if duplicate_units else 0.0
    total_chars = engine.request_chars
    return {
        "stage1_requests": stage1_calls,
        "stage2_requests": stage2_calls,
        "total_requests": engine.calls,
        "stage1_seconds": round(stage1_seconds, 4),
        "stage2_seconds": round(stage2_seconds, 4),
        "total_seconds": round(stage1_seconds + stage2_seconds, 4),
        "request_chars": total_chars,
        "stage2_request_chars": stage2_chars,
        "estimated_tokens": (total_chars + CHARS_PER_TOKEN - 1)
        // CHARS_PER_TOKEN,
        "stage1_translated": result1.translated,
        "stage2_translated": result2.translated,
        "tm_hits": result2.tm_hits,
        "duplicate_units": duplicate_units,
        "tm_hit_rate": round(tm_hit_rate, 4),
        "context_capture": engine.first_context,
    }


def run_long_unit_scenario(
    root: Path, *, threshold: int, target_chars: int
) -> dict[str, object]:
    root.mkdir(parents=True)
    workspace = make_workspace(root, 0, 0)
    config = load_config(workspace)
    config.translation.tm_enabled = False
    config.translation.split_threshold = threshold
    config.translation.endpoint = "http://127.0.0.1:9/v1"
    config.translation.params = {
        **config.translation.params,
        "mode": "plamo_chat_template",
    }
    write_config(workspace, config)

    sentences: list[str] = []
    total = 0
    index = 0
    while total < target_chars:
        sentence = (
            f"Sentence {index:04d} explains the inventory workflow in detail."
        )
        sentences.append(sentence)
        total += len(sentence) + 1
        index += 1
    long_text = " ".join(sentences)

    (root / "app").mkdir(exist_ok=True)
    (root / "app" / "long_document.py").write_text(
        "def long_document():\n"
        f'    """{long_text}"""\n'
        "    return 0\n",
        encoding="utf-8",
    )

    engine = OpenAICompatibleEngine(config.translation)
    calls = {"requests": 0, "chunk_chars": []}

    def fake_urlopen(request, timeout=None):
        body = json.loads(request.data.decode("utf-8"))
        chunk = body["messages"][-1]["content"]
        calls["requests"] += 1
        calls["chunk_chars"].append(len(chunk))
        return FakeHTTPResponse(
            {
                "choices": [
                    {
                        "message": {"content": "訳" + chunk},
                        "finish_reason": "stop",
                    }
                ]
            }
        )

    started = time.perf_counter()
    with patch("urllib.request.urlopen", fake_urlopen):
        result = run_mirror(workspace, "ja", engine=engine, use_cache=False)
    seconds = time.perf_counter() - started

    ledger = load_ledger(workspace)
    long_units = [
        unit for unit in ledger.units if len(unit.source_text) >= target_chars
    ]
    translation = (
        long_units[0].translations.get("ja") if long_units else None
    )
    chunk_chars = calls["chunk_chars"]
    success = (
        len(long_units) == 1
        and translation is not None
        and len(translation.text) >= target_chars
        and calls["requests"] > 1
        and result.translated >= 1
    )
    return {
        "source_chars": len(long_text),
        "chunks": calls["requests"],
        "max_chunk_chars": max(chunk_chars) if chunk_chars else 0,
        "translated_chars": len(translation.text) if translation else 0,
        "seconds": round(seconds, 4),
        "translated_units": result.translated,
        "success": success,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unique-comments", type=int, default=40)
    parser.add_argument("--copies", type=int, default=2)
    parser.add_argument("--latency-ms", type=int, default=0)
    parser.add_argument("--split-threshold", type=int, default=2000)
    parser.add_argument("--long-chars", type=int, default=10_000)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="cognatesync-tm-") as temp:
        base = Path(temp)
        no_tm = run_tm_scenario(
            base / "without_tm",
            tm_enabled=False,
            unique_count=args.unique_comments,
            copies=args.copies,
            latency_ms=args.latency_ms,
            split_threshold=args.split_threshold,
        )
        with_tm = run_tm_scenario(
            base / "with_tm",
            tm_enabled=True,
            unique_count=args.unique_comments,
            copies=args.copies,
            latency_ms=args.latency_ms,
            split_threshold=args.split_threshold,
        )
        long_unit = run_long_unit_scenario(
            base / "long_unit",
            threshold=args.split_threshold,
            target_chars=args.long_chars,
        )

    base_requests = int(no_tm["total_requests"])
    tm_requests = int(with_tm["total_requests"])
    reduction = (
        (base_requests - tm_requests) / base_requests if base_requests else 0.0
    )
    context = with_tm["context_capture"]
    context_captured = bool(
        isinstance(context, dict)
        and context.get("file")
        and context.get("symbol")
        and context.get("has_context")
        and context.get("has_surrounding")
    )

    payload = {
        "benchmark": "pr-12-context-memory",
        "dataset": "synthetic-duplicate-comments",
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "parameters": {
            "unique_comments": args.unique_comments,
            "copies": args.copies,
            "duplicate_units": args.unique_comments * args.copies,
            "latency_ms": args.latency_ms,
            "split_threshold": args.split_threshold,
            "long_chars": args.long_chars,
        },
        "results": {
            "without_tm": no_tm,
            "with_tm": with_tm,
            "request_reduction": round(reduction, 4),
            "long_unit": long_unit,
            "context_capture": context,
        },
        "acceptance": {
            "request_reduction_target": 0.3,
            "request_reduction_met": reduction >= 0.3,
            "tm_hit_rate": with_tm["tm_hit_rate"],
            "long_unit_success": long_unit["success"],
            "context_captured": context_captured,
            "met": bool(
                reduction >= 0.3
                and with_tm["tm_hit_rate"] > 0
                and long_unit["success"]
                and context_captured
            ),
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
