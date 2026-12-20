"""Shared pytest fixtures."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from cognatesync_core.translate.engine import TranslationResponse

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "sample_l1"
NODE_FIXTURE_DIR = Path(__file__).parent / "fixtures" / "sample_node"

FIXTURE_TRANSLATIONS = {
    "Equipment Inventory": "備品在庫管理",
    "Search inventory": "在庫を検索",
    "No equipment to display.": "表示する備品がありません。",
    "Delete {count} selected items?": "選択した{count}件の備品を削除します。よろしいですか？",
}


class FakeEngine:
    """Deterministic translation engine for tests."""

    def __init__(self, mapping: dict[str, str] | None = None):
        self.mapping = dict(FIXTURE_TRANSLATIONS if mapping is None else mapping)
        self.calls: list = []

    def config_hash(self) -> str:
        return "fake-engine-config-hash"

    def translate(self, request):
        self.calls.append(request)
        text = self.mapping.get(request.text, "訳 " + request.text)
        return TranslationResponse(text=text, finish_reason="stop", model="fake-model")


@pytest.fixture()
def sample_workspace(tmp_path: Path) -> Path:
    target = tmp_path / "sample_l1"
    shutil.copytree(FIXTURE_DIR, target)
    return target


@pytest.fixture()
def node_workspace(tmp_path: Path) -> Path:
    if shutil.which("node") is None or shutil.which("tsc") is None:
        pytest.skip("node/tsc is not available on PATH")
    if not (NODE_FIXTURE_DIR / "node_modules").is_dir():
        pytest.skip("sample_node/node_modules is not installed (run npm install)")
    target = tmp_path / "sample_node"
    shutil.copytree(NODE_FIXTURE_DIR, target, symlinks=True)
    return target


@pytest.fixture()
def make_fake_engine():
    def factory(mapping: dict[str, str] | None = None) -> FakeEngine:
        return FakeEngine(mapping)

    return factory


@pytest.fixture()
def fake_engine(make_fake_engine) -> FakeEngine:
    return make_fake_engine()
