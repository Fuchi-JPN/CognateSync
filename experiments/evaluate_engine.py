"""Evaluate a translation engine against the M0 evaluation criteria.

Usage:
  PLAMO_API_KEY=... python experiments/evaluate_engine.py \
      --endpoint http://192.0.2.20:1234/v1 \
      --model plamo-3-translate-31b-MLX-4bit

The script measures:
- contract checks (protected tokens, non-empty output, clean finish)
- glossary adherence (raw output)
- output stability (temperature 0, 3 runs on sampled units)
- continuous execution stability (N short requests)
- throughput (wall-clock time)
It also writes a human-review sample file (manual review is still required).
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
from pathlib import Path

import yaml

from cognatesync_core.models import TranslationConfig
from cognatesync_core.pipeline.units import protected_tokens
from cognatesync_core.translate.engine import (
    OpenAICompatibleEngine,
    TranslationError,
    TranslationRequest,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--endpoint", default="http://192.0.2.20:1234/v1")
    parser.add_argument("--model", default="plamo-3-translate-31b-MLX-4bit")
    parser.add_argument("--api-key-env", default="PLAMO_API_KEY")
    parser.add_argument("--units", default="experiments/plamo_eval_units.yaml")
    parser.add_argument("--out", default="experiments/plamo_eval_report.json")
    parser.add_argument("--human-out", default="experiments/plamo_eval_human_review.md")
    parser.add_argument("--stability-samples", type=int, default=10)
    parser.add_argument("--continuous-requests", type=int, default=100)
    return parser.parse_args()


def oriented_glossary(pairs: list[dict[str, str]], direction: str) -> list[dict[str, str]]:
    result = []
    for pair in pairs:
        if direction == "ja-en":
            result.append({"source": pair["source_ja"], "target": pair["target_en"]})
        else:
            result.append({"source": pair["target_en"], "target": pair["source_ja"]})
    return result


def glossary_check(
    text: str, translation: str, pairs: list[dict[str, str]], direction: str
) -> bool:
    for pair in pairs:
        if direction == "ja-en":
            source, target = pair["source_ja"], pair["target_en"]
            if source in text and target.lower() not in translation.lower():
                return False
        else:
            source, target = pair["target_en"], pair["source_ja"]
            if source.lower() in text.lower() and target not in translation:
                return False
    return True


def main() -> None:
    args = parse_args()
    data = yaml.safe_load(Path(args.units).read_text(encoding="utf-8"))
    units = data["units"]
    pairs = data["glossary"]
    config = TranslationConfig(
        engine="openai_compatible",
        endpoint=args.endpoint,
        model=args.model,
        api_key_env=args.api_key_env,
        params={
            "mode": "plamo_chat_template",
            "temperature": 0,
            "max_tokens": 1024,
            "stop": ["<|plamo:tag|>", "<|plamo:bos|>"],
            "timeout": 600,
        },
    )
    engine = OpenAICompatibleEngine(config)

    def translate(
        text: str, source_lang: str, target_lang: str
    ) -> tuple[str | None, float, str | None]:
        direction = "ja-en" if target_lang == "en" else "en-ja"
        start = time.monotonic()
        try:
            response = engine.translate(
                TranslationRequest(
                    unit_id="eval",
                    text=text,
                    source_lang=source_lang,
                    target_lang=target_lang,
                    kind="eval",
                    glossary=oriented_glossary(pairs, direction),
                )
            )
        except (TranslationError, urllib.error.URLError) as exc:
            return None, time.monotonic() - start, str(exc)
        return response.text, time.monotonic() - start, None

    results = []
    contract_ok = 0
    glossary_ok = 0
    glossary_total = 0
    total_time = 0.0
    for unit in units:
        for direction in ("ja-en", "en-ja"):
            if direction == "ja-en":
                source, source_lang, target_lang = unit["ja"], "ja", "en"
            else:
                source, source_lang, target_lang = unit["en"], "en", "ja"
            translation, elapsed, error = translate(source, source_lang, target_lang)
            total_time += elapsed
            entry = {
                "id": unit["id"],
                "kind": unit["kind"],
                "direction": direction,
                "source": source,
                "translation": translation,
                "elapsed": round(elapsed, 3),
                "error": error,
            }
            if translation is not None and protected_tokens(source) == protected_tokens(
                translation
            ):
                contract_ok += 1
                entry["contract"] = "ok"
            else:
                entry["contract"] = "failed"
                if translation is not None:
                    entry["expected_tokens"] = dict(protected_tokens(source))
                    entry["actual_tokens"] = dict(protected_tokens(translation))
            if translation is not None:
                glossary_total += 1
                if glossary_check(source, translation, pairs, direction):
                    glossary_ok += 1
                else:
                    entry["glossary"] = "violation"
            results.append(entry)

    total_requests = len(results)

    # stability: repeat sampled requests 3 times at temperature 0
    sample = [entry for entry in results if entry["translation"] is not None][
        : args.stability_samples
    ]
    stable_ok = 0
    stable_total = 0
    for entry in sample:
        source_lang = "ja" if entry["direction"] == "ja-en" else "en"
        target_lang = "en" if entry["direction"] == "ja-en" else "ja"
        outputs = [entry["translation"]]
        for _ in range(2):
            translation, _, _ = translate(entry["source"], source_lang, target_lang)
            outputs.append(translation)
        stable_total += 1
        if all(output == outputs[0] for output in outputs):
            stable_ok += 1

    # continuous execution stability: short requests
    short_sources = [
        ("在庫を確認する。", "ja", "en"),
        ("Check the stock.", "en", "ja"),
    ]
    continuous_failures = 0
    continuous_time = 0.0
    for index in range(args.continuous_requests):
        text, source_lang, target_lang = short_sources[index % 2]
        translation, elapsed, error = translate(text, source_lang, target_lang)
        continuous_time += elapsed
        if translation is None:
            continuous_failures += 1

    report = {
        "engine": {"name": args.model, "endpoint": args.endpoint},
        "units": len(units),
        "requests": total_requests,
        "contract_ok": contract_ok,
        "contract_rate": round(contract_ok / total_requests, 4) if total_requests else 0,
        "glossary_ok": glossary_ok,
        "glossary_total": glossary_total,
        "glossary_rate": round(glossary_ok / glossary_total, 4) if glossary_total else 0,
        "stability_ok": stable_ok,
        "stability_total": stable_total,
        "stability_rate": round(stable_ok / stable_total, 4) if stable_total else 0,
        "continuous_requests": args.continuous_requests,
        "continuous_failures": continuous_failures,
        "continuous_failure_rate": round(continuous_failures / args.continuous_requests, 4)
        if args.continuous_requests
        else 0,
        "total_eval_seconds": round(total_time, 1),
        "avg_seconds_per_request": round(total_time / total_requests, 3) if total_requests else 0,
        "continuous_seconds": round(continuous_time, 1),
        "results": results,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # human review sample (20 units, both directions of the first 10 pairs)
    human_lines = [
        "# Translation engine human-review sample",
        "",
        "20 units for manual review (5-point scale). Fill in scores manually.",
        "",
    ]
    for entry in results[:20]:
        if entry["translation"] is None:
            continue
        human_lines += [
            f"## {entry['id']} ({entry['kind']}, {entry['direction']})",
            "",
            "Source:",
            "```text",
            entry["source"],
            "```",
            "Translation:",
            "```text",
            entry["translation"],
            "```",
            "Score (1-5): ",
            "",
        ]
    Path(args.human_out).write_text("\n".join(human_lines) + "\n", encoding="utf-8")

    summary = {key: value for key, value in report.items() if key != "results"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
