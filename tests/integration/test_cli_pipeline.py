"""End-to-end CLI pipeline test with a local stub translation server."""

from __future__ import annotations

import json
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from cognatesync_cli.main import cli

FIXTURE = Path(__file__).parent.parent / "fixtures" / "sample_l1"
TRANSLATIONS = {
    "Equipment Inventory": "備品在庫管理",
    "Search inventory": "在庫を検索",
    "No equipment to display.": "表示する備品がありません。",
    "Delete {count} selected items?": "選択した{count}件の備品を削除します。よろしいですか？",
}


class StubHandler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        text = body["messages"][0]["content"]
        translation = TRANSLATIONS.get(text, "訳 " + text)
        payload = {
            "choices": [
                {
                    "message": {"role": "assistant", "content": translation},
                    "finish_reason": "stop",
                }
            ]
        }
        data = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args) -> None:
        return


@pytest.fixture()
def stub_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/v1"
    server.shutdown()
    server.server_close()


@pytest.fixture()
def workspace_copy(tmp_path: Path) -> Path:
    target = tmp_path / "sample_l1"
    shutil.copytree(FIXTURE, target)
    return target


def _configure_endpoint(workspace: Path, endpoint: str) -> None:
    path = workspace / ".cognatesync" / "config.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["translation"]["endpoint"] = endpoint
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


def test_full_pipeline_cli(
    workspace_copy: Path, monkeypatch: pytest.MonkeyPatch, stub_server: str
) -> None:
    monkeypatch.chdir(workspace_copy)
    monkeypatch.setenv("PLAMO_API_KEY", "test-key")
    _configure_endpoint(workspace_copy, stub_server)
    runner = CliRunner()
    mirror_dir = workspace_copy.parent / "sample_l1-ja-mirror"
    deploy_dir = workspace_copy.parent / "sample_l1-ja-deploy"

    result = runner.invoke(cli, ["mirror", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["summary"]["translated"] > 0
    assert mirror_dir.is_dir()

    result = runner.invoke(cli, ["verify", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["summary"]["passed"] is True

    result = runner.invoke(cli, ["package", "--json"])
    assert result.exit_code == 0, result.output
    assert deploy_dir.is_dir()
    payload = json.loads(result.output)
    manifest_id = payload["summary"]["manifest_id"]

    result = runner.invoke(cli, ["report", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["data"]["manifest"]["manifest_id"] == manifest_id


def test_gate_full(workspace_copy: Path, monkeypatch: pytest.MonkeyPatch, stub_server: str) -> None:
    monkeypatch.chdir(workspace_copy)
    monkeypatch.setenv("PLAMO_API_KEY", "test-key")
    _configure_endpoint(workspace_copy, stub_server)
    runner = CliRunner()
    result = runner.invoke(cli, ["gate", "--stage", "full", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["summary"]["package_eligible"] is True
    assert [check["id"] for check in payload["data"]["checks"]] == [
        "V0",
        "V1",
        "V2",
        "V3",
        "V4",
        "V5",
        "V6",
    ]
