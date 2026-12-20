# CognateSync M3 Trial Procedure (Pre-registered)

> English translation of the Japanese original: [procedure.md](procedure.md).

- **Version**: v0.1
- **Registration date**: 2026-12-20
- **Positioning**: The topics, specifications, procedure, and aggregation method fixed before starting the 30-case M3 trial. If changed, record the reason and preserve the before and after
- **Related**: CognateSync仕様案_20261220.md v0.4 §19 / 企画書 §9 / CognateSync_M0決定_20261219.md §6

---

## 1. Trial set (pre-registered)

- **30 cases = 5 topics × 3 levels × 2 stacks**
- Topics: `todo` (task management), `bbs` (bulletin board), `inventory` (inventory management), `weather` (weather information display), `memo` (Markdown memo)
- Levels: `lv1` basic (single screen, simple CRUD), `lv2` standard (multiple screens, validation, error display), `lv3` extended (state transitions, dynamic messages, more error types)
- Specifications: `docs/m3/specs/<topic>-<level>.md` (15 files, shared by both stacks)
- Case list: `docs/m3/test_matrix.yaml` (30 cases)
- **Pre-registration record**: Before starting the trial, record the git commit of this procedure, the matrix, and the specs. Thereafter, do not change the specifications and the matrix (if changed, record the reason and preserve the old version)

## 2. Environment

- Linux (Ubuntu 24.04), Python 3.12, Node.js 26.13.0 LTS, TypeScript 7.1.2
- Translation engine: PLaMo 3 Translate 31B MLX-4bit (oMLX, `192.0.2.20:1234`)
- CognateSync: the commit at trial start
- Fully local end-to-end (D19). No external SaaS or paid contracts
- Build the Docker image before running (Windows (Docker) verification is performed after the Linux environment build is complete)

## 3. Case execution procedure

1. Create the case working directory: `~/src/cognatesync-m3/cases/<case_id>` (`git init`)
2. `cognatesync init --stack <stack> --hooks`
3. Copy the specification to `docs/spec_ja.md` and run `cognatesync spec --input docs/spec_ja.md --json`
   - Output: `docs/instructions.en.md`, updates to message/glossary assets
4. The coding agent implements L1 following `AGENTS.md` and `docs/instructions.en.md`
   - Reference stacks: `python-flask` = Flask + Jinja2, `node-express` = Express + Nunjucks + TypeScript
   - The agent does not reference the Japanese mirror/deployment (P4)
   - Tests are created in L1
5. `cognatesync rules` → `cognatesync audit --json` → `cognatesync gate --stage precommit`
   - If the audit fails, fix L1 and re-audit (record the number of audit rounds)
6. `cognatesync mirror --json` → `cognatesync verify --json` → `cognatesync package --json`
7. Save the result to `docs/m3/results/<case_id>.json` (§4)
8. On failure: record the failure code F0–F9 (§5). Repair order follows the specification draft §14.2. Iteration limit R = 5 (provisional, D12)
9. Run the revision scenario (§6) on at least one representative case and record it

Auxiliary scripts:

```sh
# ケースの雛形作成(init + 仕様コピー + spec 実行)
python experiments/m3_case.py scaffold --case-id python-todo-lv1 \
  --dest ~/src/cognatesync-m3/cases/python-todo-lv1 \
  --endpoint http://192.0.2.20:1234/v1 \
  --model plamo-3-translate-31b-MLX-4bit --api-key-env PLAMO_API_KEY

# レポートから結果 JSON を収集
python experiments/m3_case.py collect --case-id python-todo-lv1 \
  --case-dir ~/src/cognatesync-m3/cases/python-todo-lv1 \
  --results-dir docs/m3/results
```

`scaffold` also configures the translation engine settings and stack-specific verification commands (`checks.v5_commands` / `v6_commands`).
Prerequisite for the verification commands: place Japanese GUI verification tests in `tests/test_gui.py` for Python and `tests/gui.test.ts` for Node.js.

## 4. Result JSON schema

```json
{
  "case_id": "python-todo-lv1",
  "stack": "python-flask",
  "topic": "todo",
  "level": "lv1",
  "spec": "docs/m3/specs/todo-lv1.md",
  "l1_dev": "pass",
  "l1_valid": true,
  "l1_audit": {"violations": 0, "unsupported": 0},
  "l3_reported": true,
  "checks": {"V0": true, "V1": true, "V2": true, "V3": true, "V4": true, "V5": true, "V6": true, "V7": true, "V8": true},
  "final_completion": true,
  "pipeline_success": true,
  "false_pass": false,
  "manual_intervention": false,
  "manual_intervention_note": "",
  "core_modifications": 0,
  "audit_rounds": 1,
  "failure_code": null,
  "time_seconds": 0,
  "manifest_id": "man_...",
  "notes": "",
  "revision_scenario": {
    "message_change": true,
    "new_screen_or_message": true,
    "file_move_id_preserved": true,
    "comment_change_retranslated": true,
    "unchanged_translation_reused": true,
    "l2_l3_regenerated_verified": true
  },
  "cognatesync_commit": "...",
  "engine": {"model": "plamo-3-translate-31b-MLX-4bit", "endpoint": "..."},
  "started_at": "...",
  "finished_at": "..."
}
```

- `final_completion` = L3 reached and V1–V8 all pass
- `pipeline_success` = generated an L3 that passes V1–V8 from a valid L1 (`l1_valid`)
- `false_pass` = `l3_reported` and any of V1–V8 fails
- `experiments/m3_case.py collect` fills these in automatically from the report. Manual items (`l1_dev` / `manual_intervention` / `core_modifications` / `audit_rounds` / `failure_code` / `time_seconds` / `revision_scenario` / `notes`) are written to `m3_notes.yaml` in the case directory

## 5. Failure codes (specification draft §14.1)

| Code | Meaning |
|---|---|
| F0 | The coding model cannot build the English app as specified |
| F1 | L1 cannot comply with conventions such as i18n |
| F2 | Extraction, templates, or syntax are unsupported |
| F3 | Missing translations, placeholder anomalies, or glossary anomalies |
| F4 | Syntax breakage or test failure caused by Japanese localization |
| F5 | ID collisions, loss, or mismatches |
| F6 | Untranslated text, display defects, or functional differences in the Japanese GUI |
| F7 | Breakage after L3 generation |
| F8 | Infrastructure failures such as model connection, resources, or tools |
| F9 | Japanese translation quality does not meet the practical standard |

## 6. Revision scenario (6 items)

On at least one completed case, modify L1 → re-run audit → mirror → verify → package, and record the following.

1. Change to existing wording
2. Addition of a new screen and new message
3. ID preservation when moving a file
4. Retranslation when a comment is modified
5. Reuse of unchanged translations
6. Regeneration and re-verification of L2 and L3

## 7. Aggregation and pass criteria

```sh
python experiments/m3_stats.py --results docs/m3/results --matrix docs/m3/test_matrix.yaml
```

- Output: JSON (standard output, can be saved with `--json-out`) and a Markdown summary (`--markdown-out`)
- Pass criteria (M0 fixed, specification draft §19.3):
  - Final completion rate **80% or higher** (24 of 30 cases or more)
  - Translation pipeline success rate based on valid L1 **90% or higher**
  - Number of failing L3 cases falsely reported as passing **0**
  - Core modifications specific to an individual app **0**
  - Successful cases on both Python / Node.js **at least 1 each**
  - All 6 revision scenario items confirmed on **at least 1 case**
  - Save results, failure reasons, and reproduction steps for all cases
  - Completion rate without manual intervention is recorded (outside the criteria)
- Retreat/reduction decisions follow T1–T3 (specification draft §6.4)

## 8. A/B/C comparison (as needed)

Compare A (direct instruction in Japanese) / B (live translation such as Kakehashi) / C (CognateSync) on representative topics. Aggregate separately from the 30-case trial.

## 9. Windows (Docker) verification

Performed after the build and trial in the Linux environment are complete (out of scope for this procedure).
