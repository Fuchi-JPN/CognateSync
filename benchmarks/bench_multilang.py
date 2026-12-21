"""Benchmark PR-10 per-language ledger retention on the sample workspace (DS-08)."""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from cognatesync_core.assets.ledger import load_ledger
from cognatesync_core.config import load_config, write_config
from cognatesync_core.mirror.runner import run_mirror
from cognatesync_core.translate.engine import TranslationResponse
from cognatesync_core.verify.runner import check_v1, check_v2, check_v3
from cognatesync_core.workspace import Workspace

FIXTURE_TRANSLATIONS = {
    "Equipment Inventory": "備品在庫管理",
    "Search inventory": "在庫を検索",
    "No equipment to display.": "表示する備品がありません。",
    "Delete {count} selected items?": "選択した{count}件の備品を削除します。よろしいですか？",
}


class FakeEngine:
    def config_hash(self) -> str:
        return "fake-engine-config-hash"

    def translate(self, request):
        text = FIXTURE_TRANSLATIONS.get(request.text, "訳 " + request.text)
        return TranslationResponse(text, "stop", "fake-model")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    fixture = repo_root / "tests" / "fixtures" / "sample_l1"

    with tempfile.TemporaryDirectory(prefix="cognatesync-multilang-") as temp:
        base = Path(temp)
        root = base / "sample_l1"
        shutil.copytree(fixture, root)
        workspace = Workspace(root)
        config = load_config(workspace)
        config.target_langs = ["ja", "fr"]
        write_config(workspace, config)

        run_mirror(workspace, "ja", out_path=base / "ja", engine=FakeEngine())
        ledger_after_ja = load_ledger(workspace)
        ja_before = {
            unit.id: unit.translations["ja"].text
            for unit in ledger_after_ja.units
            if "ja" in unit.translations
        }
        ledger_ja_bytes = workspace.ledger_path.stat().st_size

        run_mirror(workspace, "fr", out_path=base / "fr", engine=FakeEngine())
        ledger = load_ledger(workspace)
        ledger_both_bytes = workspace.ledger_path.stat().st_size

        ledger_by_id = {unit.id: unit for unit in ledger.units}
        ja_retained = sum(
            1
            for unit_id, text in ja_before.items()
            if unit_id in ledger_by_id
            and ledger_by_id[unit_id].translations.get("ja") is not None
            and ledger_by_id[unit_id].translations["ja"].text == text
        )
        units = len(ledger.units)
        ja_count = sum(1 for unit in ledger.units if "ja" in unit.translations)
        fr_count = sum(1 for unit in ledger.units if "fr" in unit.translations)

        v1_ja = check_v1(workspace, "ja")
        v1_fr = check_v1(workspace, "fr")
        v2_ja = check_v2(workspace, "ja")
        v2_fr = check_v2(workspace, "fr")
        v3_ja = check_v3(workspace, "ja")
        v3_fr = check_v3(workspace, "fr")

    payload = {
        "benchmark": "pr-10-per-language-ledger",
        "dataset": "ds-08-sample-workspace-ja-fr",
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "results": {
            "units": units,
            "ja_translations": ja_count,
            "fr_translations": fr_count,
            "ja_before_fr": len(ja_before),
            "ja_retained_after_fr": ja_retained,
            "ledger_bytes_after_ja": ledger_ja_bytes,
            "ledger_bytes_after_fr": ledger_both_bytes,
            "v1_ja": v1_ja.passed,
            "v1_fr": v1_fr.passed,
            "v2_ja": v2_ja.passed,
            "v2_fr": v2_fr.passed,
            "v3_ja": v3_ja.passed,
            "v3_fr": v3_fr.passed,
        },
        "acceptance": {
            "both_languages_retained": (
                ja_count == units
                and fr_count == units
                and ja_retained == len(ja_before)
            ),
            "v1_ja": v1_ja.passed,
            "v1_fr": v1_fr.passed,
            "v2_v3_both": all(
                check.passed for check in (v2_ja, v2_fr, v3_ja, v3_fr)
            ),
            "met": (
                ja_count == units
                and fr_count == units
                and ja_retained == len(ja_before)
                and v1_ja.passed
                and v1_fr.passed
                and all(check.passed for check in (v2_ja, v2_fr, v3_ja, v3_fr))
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
