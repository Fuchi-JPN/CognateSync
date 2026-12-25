# CognateSync Benchmarks

Reproducible micro-benchmarks for the scale and diversity improvement plan.
Run them from the repository root with the project virtual environment.

## PR-01 discovery pruning

```sh
python benchmarks/bench_discovery.py \
  --dataset synthetic_discovery \
  --json-out benchmarks/results/2026-12-20/pr-01.json
```

The script creates a temporary workspace with one Python source file and
20,000 files under `node_modules`, then compares the pre-PR-01 `rglob`
implementation with the pruned discovery implementation. The default target is
under 0.1 seconds for the pruned scan.

## PR-02 rematch indexing

```sh
python benchmarks/bench_rematch.py \
  --units 4000 \
  --runs 5 \
  --scaling \
  --json-out benchmarks/results/2026-12-20/pr-02.json
```

The script compares the pre-PR-02 O(N^2) rematch with the indexed
implementation on a synthetic ledger. The target is under 0.2 seconds for
4,000 units and a doubling ratio below 2.5 for 2,000 to 4,000 units.

## PR-03 analysis cache

```sh
python benchmarks/bench_verify.py \
  --dataset synthetic_workspace \
  --suite predeploy \
  --files 1000 \
  --comments-per-file 4 \
  --runs 3 \
  --json-out benchmarks/results/2026-12-20/pr-03.json
```

The script generates a synthetic workspace with 1,000 files and 5,000 units,
then compares predeploy verification without a cache, with a cold cache, and
with a warm cache. The target is a warm-cache verify at least 2x faster than
the no-cache baseline, with extraction, structure, and ledger hit rates of at
least 90%.

## PR-04 translation execution

```sh
python benchmarks/bench_translation.py \
  --units 1000 \
  --latency-ms 100 \
  --concurrency 8 \
  --json-out benchmarks/results/2026-12-20/pr-04.json
```

The script compares sequential and 8-way concurrent translation, retries
transient failures, resumes from a checkpoint, and checks in-run
deduplication. The targets are a 4x or better speedup with 8 workers, a
successful run with transient retries, no re-translation of completed units
after resume, and one request per duplicate text.

## PR-05 dependency copy and setup hooks

```sh
python benchmarks/bench_mirror_package.py \
  --dataset node_fixture \
  --json-out benchmarks/results/2026-12-20/pr-05.json
```

The script uses the Node fixture with its installed `node_modules` and compares
the old dependency-copying behavior with the new dependency-excluding copy. It
also runs mirror generation and packaging with the fixture's setup hook. The
target is a 50% or greater reduction in copied bytes and copy time.

## PR-06 mixed stack

```sh
python benchmarks/bench_mixed_stack.py \
  --dataset mixed_stack \
  --json-out benchmarks/results/2026-12-20/pr-06.json
```

The script adds a TypeScript file and a Nunjucks template to the Python-Flask
fixture and a Jinja2 template to the Node-Express fixture, then runs audit,
mirror, and predeploy verification. The targets are JavaScript/TypeScript
scanned in the Python-Flask stack, per-file template engine selection, and
verification passing for both fixtures.

## PR-07 adapter registry

```sh
python benchmarks/bench_extraction.py \
  --runs 5 \
  --json-out benchmarks/results/2026-12-20/pr-07.json
```

The script extracts every source file from the existing fixtures through the
adapter registry and through direct adapter calls, then compares results and
median extraction times. The targets are identical results and a runtime
within ±10% of the direct dispatch.

## PR-08 tree-sitter adapter

```sh
python benchmarks/bench_treesitter.py \
  --files 40 \
  --runs 10 \
  --json-out benchmarks/results/2026-12-20/pr-08.json
```

The script generates a small synthetic React/TSX app, extracts every component
with the tree-sitter TSX adapter and with the existing lexical scanner, and
compares results and median extraction times. The targets are identical
results, no `unsupported` entries, and TSX extraction within 2x of the
lexical scanner time.

## PR-09 inline script and JSX/TSX text

```sh
python benchmarks/bench_poker.py \
  --json-out benchmarks/results/2026-12-20/pr-09.json
```

The script builds a single-HTML five-card-draw poker game with inline
`<script>` and `<style>`, then runs audit, mirror, and V4. The targets are zero
`inline-script` unsupported entries, audit and mirror success, a passing V4,
and translated UI strings in the mirror HTML.

## PR-10 per-language ledger

```sh
python benchmarks/bench_multilang.py \
  --json-out benchmarks/results/2026-12-20/pr-10.json
```

The script mirrors the sample workspace into `ja` and then `fr` with a fake
engine, checking that the `ja` translations survive the `fr` run and that V1,
V2, and V3 pass for both languages. The targets are simultaneous retention of
both languages, passing V1 for both, and no translation overwrite.

## PR-11 language-independent detection

```sh
python benchmarks/bench_langdetect.py \
  --runs 20 \
  --json-out benchmarks/results/2026-12-20/pr-11.json
```

The script runs the script-profile detection (target and source language) over
every fixture source text and compares the per-text cost with the legacy
single CJK regex, while checking ja / ko / fr detection functionally. The
targets are correct detection for all three languages and a per-text cost
within a small fixed budget of the legacy check.

## PR-12 context, long text, and translation memory

```sh
python benchmarks/bench_translation_memory.py \
  --unique-comments 40 \
  --copies 2 \
  --json-out benchmarks/results/2026-12-20/pr-12.json
```

The script translates a synthetic workspace in two stages, then adds duplicate
units and compares translation memory disabled against enabled. It records
translation requests, estimated tokens, wall time, and the TM hit rate, and it
exercises a single 10,000-character unit through context-aware chunk splitting
and reassembly. The targets are a 30% or greater request reduction on the
duplicate data, a TM hit on the duplicates, and a successful 10,000-character
unit translation.

## PR-13 scenario E2E

```sh
python benchmarks/bench_scenarios.py \
  --json-out benchmarks/results/2026-12-20/pr-13.json
```

The script serves a synthetic two-screen poker app in English and Japanese,
then runs a Playwright scenario that clicks controls, checks language-specific
text, navigates between the game and rules screens, and captures screenshots.
The targets are successful scenarios in both languages with two or more
screens and screenshots per language.

## PR-14 i18n format interoperability

```sh
python benchmarks/bench_i18n.py \
  --messages 1000 \
  --runs 3 \
  --json-out benchmarks/results/2026-12-20/pr-14.json
```

The script builds 1,000 messages (including ICU plurals and placeholders),
then measures export and import time for gettext `.po`, ARB, XLIFF, i18next
JSON, Android `strings.xml`, and iOS `.strings`, verifying exact round-trip
equality for every format. The targets are round-trip equality and practical
per-format time (under 1 second).

## PR-15 monorepo project graph

```sh
python benchmarks/bench_monorepo.py \
  --json-out benchmarks/results/2026-12-20/pr-15.json
```

The script builds a two-package monorepo (`api`, and `web` depending on
`api`) with a shared glossary, then runs audit, mirror, and verify for both
packages. It modifies a file under `web`, computes the impacted package set
from the manifest graph, and reruns only the impacted package. The targets
are package-level execution for both packages and a faster incremental run
that selects only `web`.

## PR-16 multi-worker server jobs

```sh
python benchmarks/bench_server_jobs.py \
  --json-out benchmarks/results/2026-12-20/pr-16.json
```

The script starts a local stub translation endpoint and builds four
workspaces, one mirror job per workspace. It runs the four jobs with one
worker (sequential) and with four workers (parallel), checking job statuses,
metrics output, and wall-time speedup. The targets are four successful jobs,
parallel speedup of at least 2x, and job metrics output.

Results are stored as JSON under `benchmarks/results/<date>/`.
