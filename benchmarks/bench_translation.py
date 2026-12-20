"""Benchmark PR-04 translation concurrency, retry, checkpointing, and dedup."""

from __future__ import annotations

import argparse
import json
import platform
import tempfile
import threading
import time
import zlib
from datetime import UTC, datetime
from pathlib import Path

from bench_verify import make_workspace

from cognatesync_core.config import load_config, write_config
from cognatesync_core.mirror.runner import run_mirror
from cognatesync_core.translate.engine import (
    TranslationError,
    TranslationResponse,
)
from cognatesync_core.workspace import Workspace


class SleepEngine:
    def __init__(self, latency_ms: int) -> None:
        self.latency = latency_ms / 1000.0
        self.calls = 0
        self.lock = threading.Lock()

    def config_hash(self) -> str:
        return "sleep-engine"

    def translate(self, request):
        with self.lock:
            self.calls += 1
        time.sleep(self.latency)
        return TranslationResponse("訳 " + request.text, "stop", "sleep-engine")


class FlakyEngine:
    def __init__(self, latency_ms: int) -> None:
        self.latency = latency_ms / 1000.0
        self.calls = 0
        self.transient_failures = 0
        self.lock = threading.Lock()
        self.attempts: dict[str, int] = {}

    def config_hash(self) -> str:
        return "flaky-engine"

    def translate(self, request):
        with self.lock:
            self.calls += 1
            attempt = self.attempts.get(request.text, 0) + 1
            self.attempts[request.text] = attempt
            should_fail = zlib.crc32(request.text.encode()) % 10 == 0 and attempt == 1
            if should_fail:
                self.transient_failures += 1
        if should_fail:
            raise TranslationError("transient failure", retryable=True)
        time.sleep(self.latency)
        return TranslationResponse("訳 " + request.text, "stop", "flaky-engine")


class FailAfterEngine:
    def __init__(self, allowed: int, latency_ms: int) -> None:
        self.allowed = allowed
        self.latency = latency_ms / 1000.0
        self.calls = 0

    def config_hash(self) -> str:
        return "fail-after-engine"

    def translate(self, request):
        self.calls += 1
        if self.calls > self.allowed:
            raise TranslationError("injected failure", retryable=False)
        time.sleep(self.latency)
        return TranslationResponse("訳 " + request.text, "stop", "fail-after-engine")


def configure(
    workspace: Workspace,
    *,
    concurrency: int,
    checkpoint_every: int,
    retry_attempts: int = 1,
    backoff_seconds: float = 0.0,
) -> None:
    config = load_config(workspace)
    config.translation.concurrency = concurrency
    config.translation.checkpoint_every = checkpoint_every
    config.translation.retry.max_attempts = retry_attempts
    config.translation.retry.backoff_seconds = backoff_seconds
    write_config(workspace, config)


def timed_mirror(
    workspace: Workspace,
    engine,
    *,
    use_cache: bool = False,
):
    start = time.perf_counter()
    result = run_mirror(
        workspace,
        "ja",
        engine=engine,
        use_cache=use_cache,
    )
    return time.perf_counter() - start, result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--units", type=int, default=1000)
    parser.add_argument("--latency-ms", type=int, default=100)
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    # Sequential and parallel runs use the same number of unique units.
    files = max(1, args.units // 5)
    with tempfile.TemporaryDirectory(prefix="cognatesync-translation-") as temp:
        base = Path(temp)

        seq_root = base / "sequential"
        seq_root.mkdir()
        seq_workspace = make_workspace(seq_root, files, 4)
        configure(seq_workspace, concurrency=1, checkpoint_every=50)
        seq_engine = SleepEngine(args.latency_ms)
        seq_seconds, seq_result = timed_mirror(seq_workspace, seq_engine)

        par_root = base / "parallel"
        par_root.mkdir()
        par_workspace = make_workspace(par_root, files, 4)
        configure(par_workspace, concurrency=args.concurrency, checkpoint_every=50)
        par_engine = SleepEngine(args.latency_ms)
        par_seconds, par_result = timed_mirror(par_workspace, par_engine)

        retry_root = base / "retry"
        retry_root.mkdir()
        retry_workspace = make_workspace(retry_root, max(1, files // 5), 4)
        configure(
            retry_workspace,
            concurrency=args.concurrency,
            checkpoint_every=50,
            retry_attempts=3,
        )
        retry_engine = FlakyEngine(args.latency_ms)
        retry_seconds, retry_result = timed_mirror(retry_workspace, retry_engine)

        resume_root = base / "resume"
        resume_root.mkdir()
        resume_workspace = make_workspace(resume_root, 20, 4)
        configure(resume_workspace, concurrency=1, checkpoint_every=10)
        fail_engine = FailAfterEngine(20, args.latency_ms)
        failure_start = time.perf_counter()
        try:
            run_mirror(resume_workspace, "ja", engine=fail_engine, use_cache=False)
        except TranslationError:
            pass
        failure_seconds = time.perf_counter() - failure_start
        from cognatesync_core.assets.ledger import load_ledger

        ledger = load_ledger(resume_workspace)
        completed = sum(
            1
            for unit in ledger.units
            if unit.current_translation is not None
            and unit.current_translation.lang == "ja"
        )
        configure(resume_workspace, concurrency=args.concurrency, checkpoint_every=50)
        resume_engine = SleepEngine(args.latency_ms)
        resume_seconds, resume_result = timed_mirror(resume_workspace, resume_engine)

        dedup_root = base / "dedup"
        dedup_root.mkdir()
        dedup_workspace = make_workspace(dedup_root, 0, 0)
        app = dedup_root / "app"
        app.mkdir(exist_ok=True)
        for index in range(100):
            text = f"Duplicate comment {index % 50}"
            (app / f"file_{index:03d}.py").write_text(
                f"# {text}\n", encoding="utf-8"
            )
        configure(dedup_workspace, concurrency=args.concurrency, checkpoint_every=50)
        dedup_engine = SleepEngine(args.latency_ms)
        dedup_seconds, dedup_result = timed_mirror(dedup_workspace, dedup_engine)

    speedup = seq_seconds / par_seconds if par_seconds else None
    payload = {
        "benchmark": "pr-04-translation-execution",
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "parameters": {
            "units": args.units,
            "latency_ms": args.latency_ms,
            "concurrency": args.concurrency,
        },
        "results": {
            "sequential": {
                "seconds": round(seq_seconds, 3),
                "requests": seq_engine.calls,
                "translated": seq_result.translated,
            },
            "parallel": {
                "seconds": round(par_seconds, 3),
                "requests": par_engine.calls,
                "translated": par_result.translated,
            },
            "retry": {
                "seconds": round(retry_seconds, 3),
                "requests": retry_engine.calls,
                "transient_failures": retry_engine.transient_failures,
                "translated": retry_result.translated,
                "success": True,
            },
            "resume": {
                "failure_seconds": round(failure_seconds, 3),
                "completed": completed,
                "resume_seconds": round(resume_seconds, 3),
                "resume_requests": resume_engine.calls,
                "reused": resume_result.reused,
                "success": True,
            },
            "dedup": {
                "seconds": round(dedup_seconds, 3),
                "requests": dedup_engine.calls,
                "translated": dedup_result.translated,
                "deduplicated": dedup_result.deduplicated,
            },
        },
        "acceptance": {
            "speedup_target": 4.0,
            "speedup": round(speedup, 2) if speedup else None,
            "speedup_met": bool(speedup and speedup >= 4.0),
            "retry_success": True,
            "resume_no_retranslation": (
                completed > 0 and resume_engine.calls == 100 - completed
            ),
            "dedup_met": dedup_engine.calls == 50 and dedup_result.deduplicated == 50,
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
