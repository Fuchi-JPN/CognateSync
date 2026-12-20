# CognateSync M1-C Experiment Results (Node.js Reference Stack, Translation Engine Evaluation, Blockers)
> English translation of the Japanese original: [CognateSync_M1-C実験結果_20261220.md](CognateSync_M1-C実験結果_20261220.md).

- **Version**: v0.1
- **Created**: 2026-12-20
- **Positioning**: M1-C experiment results and confirmation of the M1 exit conditions in the proposal
- **Related documents**: CognateSync仕様案_20261219.md v0.2 / CognateSync_M1実装計画_20261219.md / CognateSync_M0決定_20261219.md

## 1. Experiment Environment

- Ubuntu 24.04.5 LTS (HP-ZBook-15-G6-2 / 12 cores / 78GB RAM)
- Python 3.12.3
- Node.js 26.13.0 LTS (`~/opt/node-v26.13.0-linux-x64`), npm 11.20.0, TypeScript 7.1.2
- Translation engine: PLaMo 3 Translate 31B MLX-4bit (oMLX / `192.0.2.20:1234`, on LAN, API key via environment variable)
- Fully local (D19). No external SaaS or paid contracts

## 2. Three-Layer Experiment of the Node.js Reference Stack (D2)

Sample: `tests/fixtures/sample_node/` (TypeScript + Express 5 + Nunjucks 3, i18n is a thin `t(key)` + `locales/{lang}.json`, tests use `node:test`)

```text
audit   : files: 5, units: 38, violations: 0, unsupported: 0
mirror  : translated=5, reused=0, review_required=0
verify  : V0〜V6 すべて PASS
package : L3 生成、manifest=man_01MA7E0YRV3EHETXGV7RJHP8WP
report  : checks V0〜V8、レポート4件
```

- Translation targets: 1 TypeScript comment + 4 message catalogs
- L3 does not contain `.cognatesync` and retains `cognatesync-manifest.json`
- In the Node.js reference stack, `node_modules` is bundled into L2/L3 (required for execution). In the Python reference stack, it is excluded

## 3. Results of the Python Reference Stack (M1-B) (Reprinted)

```text
audit   : files: 6, units: 40, violations: 0
mirror  : translated=19, reused=0, review_required=0
verify  : V0〜V6 すべて PASS
package : L3 生成、manifest=man_01MA7DPBTYZ5WH8C1RP5CNFFCW
rerun mirror: translated=0, reused=19
```

## 4. Translation Engine Evaluation (D5)

Evaluation set: `experiments/plamo_eval_units.yaml` (8 categories × 5 units × 2 directions = 80 requests)
Script: `experiments/evaluate_engine.py`
Result JSON: `experiments/plamo_eval_report.json`
Human review sample: `experiments/plamo_eval_human_review.md` (20 items, unscored)

| Metric | M0 pass criteria | Measured | Verdict |
|---|---|---|---|
| Contract check (protected tokens match, normal termination, non-empty) | 100% | 80 / 80 (100%) | Pass |
| Glossary compliance rate (raw output, automatic judgment) | ≥ 95% | 79 / 80 (98.75%) | Pass |
| Output stability (temp 0, 3 runs on identical input match exactly) | ≥ 95% | 10 / 10 (100%) | Pass |
| Continuous-run stability (100 requests) | failure rate ≤ 1% | 0 / 100 (0%) | Pass |
| Throughput | 30-item test expected within 24 hours | average 1.892 s/request (151.4 s for 80), short text 0.689 s/request | Pass (projected) |
| Human sample evaluation (20 items, 5-point scale) | average ≥ 4.0, zero critical mistranslations | **Not conducted** (samples generated) | Pending |

**One glossary violation**: `template-attribute-1` (ja→en) "在庫検索" → "Search Inventory" (does not satisfy the glossary's 在庫→stock). Confirmed that the design in which V3 detects it at the final artifact stage works.

**Adoption decision (D5)**: All automatic criteria passed. Because the human sample evaluation has not been conducted, this is **tentative adoption (conditional)**. If the human evaluation confirms critical mistranslations, it will be re-evaluated. Since the V3 gate protects the final artifact, raw-output variation is judged to be within acceptable range.

## 5. Confirmation of M1 Exit Conditions (Proposal M1)

| Condition | Result |
|---|---|
| At least one final artifact (L3) reaches completion in each of Python and Node.js | **Achieved** (both pass V0–V8) |
| Startup check after removing ID annotations | **Achieved** (V7: build, tests, and GUI command execution in L3). Because M1 uses a sidecar approach without inserting inline annotations, the removal targets are the `.cognatesync` sidecar and markers |
| Major technical blockers can be explained | **Achieved** (§6) |

## 6. Technical Blockers and Limitations (as of M1-C)

1. **The TS/JS adapter is a lexical scanner**: limited with regular expression literals and complex nesting of template literal `${}`. Structural paths use in-file ordinals (`comment/0`, etc.) and do not consider scope. V4 is "code match after comment removal," not AST equivalence. → Consider introducing tree-sitter or similar in M2.
2. **Nunjucks protection is a quote-aware scanner**: special syntax such as `{% raw %}` is not supported. Unclosed syntax is detected as F2 (unsupported). The policy is to fail explicitly for notation outside the reference stack.
3. **Bundling Node.js node_modules into L2/L3**: increases size. Dependencies are pinned with package-lock. Consider npm ci / offline cache operation in the future (D17).
4. **TypeScript version differences**: Since TS 7 removed `moduleResolution: node` (node10), `nodenext` + `commonjs` was adopted. The M0 "TypeScript 5.x" notation needs to be read as the latest stable **7.1.2** as of M1-C (updated in specification draft v0.3).
5. **PLaMo speed and input limit**: about 10 tok/s; total throughput is nearly fixed even with parallelism. Practical input limit of 16k tokens, with prefill throttling. For the 30-item test, caching and differential translation are essential.
6. **Glossary compliance 98.75% (raw output)**: designed to be detected at V3 and marked review-required. Final human confirmation (20-item sample) has not been conducted.
7. **V6 uses a configured-command approach**: confirmation via Flask test client / Node fetch, not real-browser inspection (Playwright). Layout breakage and accessibility have not been inspected (D8).
8. **Limited translation targets**: comments, docstrings, message catalogs (and natural-language text in templates). Identifiers and string literals are out of scope (per MVP specification). Because natural-language text in templates violates the i18n rules on the L1 side, in practice the main route is through message catalogs.
9. **Reproduction check on Windows (Docker) has not been conducted**.
10. **Rematching is heuristic**: structural path + hash. ID preservation under large-scale refactoring is unverified.

## 7. Next Steps (M2)

- Resident server (REST + OpenAPI), job queue, MCP agent mode, minimal Web admin screen
- Consider making the TS adapter AST-based (tree-sitter, etc.), strengthen V6 with Playwright
- Prepare materials and specifications for the 30-item test, conduct the D5 human evaluation, finalize D12 (iteration limit R)
- Update specification draft v0.3 (TypeScript 7, details finalized in M1-C)

## 8. Reproduction Steps

```sh
export PATH="$HOME/opt/node-v26.13.0-linux-x64/bin:$PATH"
export PLAMO_API_KEY=...
cd ~/src/CognateSync
. .venv/bin/activate

# Python 参考構成
rm -rf /tmp/cs_demo2 /tmp/cs_demo2-ja-mirror /tmp/cs_demo2-ja-deploy
cp -r tests/fixtures/sample_l1 /tmp/cs_demo2
cd /tmp/cs_demo2 && git init -q -b main && git add -A && git commit -q -m "initial L1"
cognatesync rules && cognatesync audit && cognatesync mirror && cognatesync verify && cognatesync package && cognatesync report

# Node.js 参考構成
cd ~/src/CognateSync/tests/fixtures/sample_node && npm install --no-audit --no-fund
cd ~/src/CognateSync
rm -rf /tmp/cs_node /tmp/cs_node-ja-mirror /tmp/cs_node-ja-deploy
cp -a tests/fixtures/sample_node /tmp/cs_node
cd /tmp/cs_node && git init -q -b main && git add -A && git commit -q -m "initial L1"
cognatesync rules && cognatesync audit && cognatesync mirror && cognatesync verify && cognatesync package && cognatesync report

# 翻訳エンジン評価
cd ~/src/CognateSync
python experiments/evaluate_engine.py
```
