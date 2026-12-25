"""Benchmark PR-16 multi-worker job execution: 4 mirror jobs, sequential vs parallel."""

from __future__ import annotations

import argparse
import json
import platform
import tempfile
import threading
import time
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cognatesync_core.assets.glossary import write_glossary
from cognatesync_core.assets.messages import write_messages
from cognatesync_core.config import write_config
from cognatesync_core.ids import new_id
from cognatesync_core.models import (
    Config,
    Glossary,
    MessageCatalog,
    TranslationConfig,
)
from cognatesync_core.workspace import Workspace
from cognatesync_server.jobs import JobStore, JobWorker

DONE_STATUSES = {
    "succeeded",
    "failed",
    "unsupported",
    "review-required",
    "canceled",
}


class StubHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {}
        messages = payload.get("messages") or []
        text = str(messages[-1].get("content", "")) if messages else ""
        time.sleep(float(getattr(self.server, "latency", 0.0)))
        content = "訳 " + text
        body = json.dumps(
            {
                "id": "bench-stub",
                "object": "chat.completion",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": content},
                        "finish_reason": "stop",
                    }
                ],
            },
            ensure_ascii=False,
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def build_workspace(path: Path, endpoint: str) -> Workspace:
    workspace = Workspace(path)
    workspace.root.mkdir(parents=True, exist_ok=True)
    workspace.cognatesync_dir.mkdir(parents=True, exist_ok=True)
    project_id = new_id("project")
    config = Config(
        project_id=project_id,
        name=path.name,
        target_langs=["ja"],
        translation=TranslationConfig(
            endpoint=endpoint,
            model="stub-model",
            api_key_env="",
            params={"timeout": 10, "max_tokens": 128},
        ),
    )
    write_config(workspace, config)
    write_glossary(workspace, Glossary(project_id=project_id))
    for language in ("en", "ja"):
        write_messages(
            workspace,
            MessageCatalog(project_id=project_id, language=language, messages=[]),
        )
    source_dir = path / "app"
    source_dir.mkdir(parents=True, exist_ok=True)
    (source_dir / "main.py").write_text(
        "# Translate this comment for the benchmark.\n\nVALUE = 1\n",
        encoding="utf-8",
    )
    return workspace


def wait_for_jobs(store: JobStore, job_ids: list[str], timeout: float = 30.0):
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        jobs = [store.get(job_id) for job_id in job_ids]
        if all(job is not None and job["status"] in DONE_STATUSES for job in jobs):
            return [job for job in jobs if job is not None]
        time.sleep(0.01)
    raise TimeoutError("jobs did not finish before timeout")


def run_scenario(base: Path, endpoint: str, workers: int) -> dict[str, object]:
    base.mkdir(parents=True, exist_ok=True)
    names = ["default", "ws1", "ws2", "ws3"]
    workspaces = {
        name: build_workspace(base / f"pkg-{index}", endpoint)
        for index, name in enumerate(names)
    }
    primary = workspaces["default"]
    store = JobStore(primary)
    store.init()
    jobs = [
        store.create("mirror", language="ja", workspace=name) for name in names
    ]
    worker = JobWorker(
        primary,
        poll_interval=0.01,
        workers=workers,
        workspaces=workspaces,
    )
    started = time.perf_counter()
    worker.start()
    try:
        finished = wait_for_jobs(store, [job["id"] for job in jobs])
    finally:
        worker.stop()
    elapsed = time.perf_counter() - started
    statuses: dict[str, int] = {}
    for job in finished:
        statuses[job["status"]] = statuses.get(job["status"], 0) + 1
    all_ok = all(job["status"] == "succeeded" for job in finished)
    if not all_ok:
        details = [
            {"id": job["id"], "status": job["status"], "error": job["error"]}
            for job in finished
        ]
        raise RuntimeError(f"jobs failed: {details}")
    return {
        "workers": workers,
        "jobs": len(jobs),
        "seconds": round(elapsed, 4),
        "throughput_jobs_per_second": round(len(jobs) / elapsed, 2)
        if elapsed > 0
        else 0.0,
        "statuses": statuses,
        "all_succeeded": all_ok,
        "metrics": store.metrics(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--latency-ms", type=int, default=300)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    server = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
    server.daemon_threads = True
    server.latency = max(0, args.latency_ms) / 1000.0
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    endpoint = f"http://127.0.0.1:{server.server_address[1]}/v1"
    try:
        with tempfile.TemporaryDirectory(prefix="cognatesync-server-bench-") as temp:
            root = Path(temp)
            sequential = run_scenario(root / "sequential", endpoint, workers=1)
            parallel = run_scenario(root / "parallel", endpoint, workers=4)
    finally:
        server.shutdown()
        server.server_close()

    sequential_seconds = float(sequential["seconds"])
    parallel_seconds = float(parallel["seconds"])
    speedup = (
        sequential_seconds / parallel_seconds if parallel_seconds > 0 else 0.0
    )
    target_speedup = 2.0
    payload = {
        "benchmark": "pr-16-server-jobs",
        "dataset": "4-mirror-jobs-4-workspaces",
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "parameters": {
            "jobs": 4,
            "workspaces": 4,
            "latency_ms": args.latency_ms,
            "sequential_workers": 1,
            "parallel_workers": 4,
        },
        "results": {
            "sequential": sequential,
            "parallel": parallel,
            "speedup": round(speedup, 2),
            "metrics_output": parallel["metrics"],
        },
        "acceptance": {
            "four_jobs": sequential["jobs"] == 4
            and parallel["jobs"] == 4,
            "all_jobs_succeeded": bool(
                sequential["all_succeeded"] and parallel["all_succeeded"]
            ),
            "parallel_faster": speedup > 1.0,
            "speedup_target": target_speedup,
            "within_speedup_target": speedup >= target_speedup,
            "metrics_present": isinstance(parallel["metrics"], dict)
            and parallel["metrics"].get("total") == 4,
            "met": bool(
                sequential["jobs"] == 4
                and parallel["jobs"] == 4
                and sequential["all_succeeded"]
                and parallel["all_succeeded"]
                and speedup >= target_speedup
                and parallel["metrics"].get("total") == 4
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
