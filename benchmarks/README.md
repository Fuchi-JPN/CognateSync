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

Results are stored as JSON under `benchmarks/results/<date>/`.
