# CognateSync Usage Guide

> English translation of the Japanese original: [CognateSync利用ガイド_20261226.md](../plan/CognateSync利用ガイド_20261226.md).

- **Version**: 2026-12-20
- **Audience**: People who want to use CognateSync on a Linux server and build an application with a general-purpose AI coding agent and the web management console (Japanese)
- **Related**: `README.md`, `docs/plan/CognateSync仕様案_20261220.md`, `docs/plan/CognateSync開発報告書_20261226.md`

---

## 0. What This Guide Lets You Do

1. Set up CognateSync on a Linux server
2. Write a **Japanese specification** for any web application and convert it into English implementation instructions
3. Have an AI coding agent implement **L1 (English source)**
4. Pass the audit and generate the Japanese mirror (L2)
5. Review, correct, and approve translations in the **Japanese web management console**, and run verification (V0–V8) and packaging (L3)
6. Distribute and run L3 (Japanese deployment)

### Key Assumptions

- **The English source (L1) is the single source of truth.** Agents edit only the English code in L1
- Japanese is used in specifications, the web management console, translation review, and L3
- There are two reference stacks: **Python (Flask + Jinja2)** and **Node.js (Express + Nunjucks + TypeScript)**
- Supported sources are Python / Jinja2 / TypeScript and JavaScript / Nunjucks and HTML templates. Other languages and frameworks are not supported (they can be extended)
- No external SaaS is used. Translation uses an OpenAI-compatible API (reference configuration: PLaMo 3 Translate 31B MLX-4bit)
- **Do not edit L2 / L3 by hand.** Fix L1 and re-run mirror / verify / package

---

## 1. CognateSync at a Glance

```
日本語仕様書 (docs/spec_ja.md)
        │  cognatesync spec
        ▼
英語実装手順書 (docs/instructions.en.md) + メッセージ資産
        │  AI コーディングエージェントが実装
        ▼
L1: 英語正本 (カレントディレクトリ)
        │  cognatesync rules / audit / gate --stage precommit
        │  cognatesync mirror
        ▼
L2: 日本語ミラー (../<repo>-ja-mirror/)
        │  cognatesync verify (V0〜V6)
        │  cognatesync package (V0〜V6 再検証 + L3 生成 + V7〜V8)
        ▼
L3: 日本語デプロイ (../<repo>-ja-deploy/) + cognatesync-manifest.json
```

### The Three Trees

| Tree | Location | Role |
|---|---|---|
| **L1** | Project root | English source. Edit only here |
| **L2** | `../<repo>-ja-mirror/` | Japanese mirror. For translation and verification (do not edit) |
| **L3** | `../<repo>-ja-deploy/` | Japanese deployment. For distribution and execution (do not edit) |

### Verification Levels

| ID | Name | Content |
|---|---|---|
| V0 | Asset integrity | Presence of schemas, IDs, references, message catalogs, and the mirror |
| V1 | Translation coverage | All units translated, no review-required, all message keys covered |
| V2 | Protected tokens | `{placeholder}`, template placeholders, and backticked code are preserved |
| V3 | Glossary | If a term appears in the source, its translation appears in the translated text |
| V4 | Structural equivalence | Python AST (excluding docstrings), template structure, and for TS/JS, code matches after comments are removed |
| V5 | Build and tests | Configured commands succeed in L1 and L2 |
| V6 | Japanese GUI | Configured GUI checks succeed in L2 (Japanese) (optionally with a real browser) |
| V7 | Deployment integrity | L3 contains no `.cognatesync`, no tracking notes, a valid manifest, and build/test/GUI succeed |
| V8 | Provenance | Manifest hashes match the source tree, glossary, ledger, and engine configuration |

`mirror` is rejected if the audit fails. `package` does not create L3 if V0–V6 fail.

---

## 2. Preparing the Linux Server

### 2.1 Requirements

- Python 3.12+
- Git
- Node.js 26.x LTS and `tsc` (when using the Node.js stack)
- Google Chrome or Playwright Chromium (when using real-browser checks for V6/V7)
- Translation engine (OpenAI-compatible API; reference configuration: PLaMo 3 Translate 31B MLX-4bit)
- Network: the translation engine endpoint must be reachable

### 2.2 Installation

```sh
git clone <CognateSync のリポジトリ> ~/src/CognateSync
cd ~/src/CognateSync
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
cognatesync --help
```

- When using the Node.js stack, add Node.js 26's `bin` to `PATH` so that `tsc` is available
- When using real-browser checks, prepare Playwright and Chromium (or Google Chrome)

### 2.3 Configuring the Translation Engine

Set the API key in an environment variable (do not write the key in the config):

```sh
export PLAMO_API_KEY=...        # config の translation.api_key_env で指定した名前
```

Translation engine settings go in each project's `.cognatesync/config.yaml` (see 3.2 below).

### 2.4 Docker (Optional)

You can build an image with the bundled Dockerfile:

```sh
docker build -t cognatesync:m2 .
docker run --rm -v /path/to/l1:/workspace cognatesync:m2 status
docker run --rm -p 8000:8000 -v /path/to/l1:/workspace cognatesync:m2 serve --host 0.0.0.0 --port 8000
```

The image includes Python 3.12, Node.js 26, TypeScript, Flask, pytest, and the CognateSync CLI/server/MCP. It does not include LLM weights, API keys, or user assets.

---

## 3. Creating a Project

### 3.1 Directory and Initialization

```sh
mkdir ~/apps/my-app
cd ~/apps/my-app
git init
cognatesync init --stack python-flask --hooks
```

- `--stack` is `python-flask` or `node-express`
- `--hooks` installs `cognatesync gate --stage precommit` as a git pre-commit hook
- `init` creates `.cognatesync/` (config, glossary, en/ja message catalogs)

### 3.2 Editing `.cognatesync/config.yaml`

Immediately after `init`, the translation engine's endpoint / model / api_key_env are empty. You must set them.

```yaml
schema_version: 1
project_id: proj_...              # 変更しない
name: my-app
source_lang: en
target_langs:
  - ja
reference_stack: python-flask    # python-flask | node-express
i18n:
  function: t
  catalog_dir: locales
translation:
  engine: openai_compatible
  endpoint: http://<翻訳エンジンのホスト>:1234/v1
  model: plamo-3-translate-31b-MLX-4bit
  api_key_env: PLAMO_API_KEY
  params:
    mode: plamo_chat_template
    temperature: 0
    max_tokens: 1024
    stop:
      - "<|plamo:tag|>"
      - "<|plamo:bos|>"
checks:
  v5_commands:
    - python -m pytest -q tests
  v6_commands:
    - python -m pytest -q tests/test_gui.py
  # 任意: 実ブラウザチェック
  # v6_browser:
  #   command: python -m flask --app app run --port 5055
  #   url: http://127.0.0.1:5055/
  #   expect_text: ["..."]
  #   timeout_seconds: 30
  #   executable_path: /usr/bin/google-chrome
```

- `params.mode: plamo_chat_template` sends the `chat_template_kwargs` (target_lang / source_lang / glossary / context) for PLaMo 3 Translate
- `checks.v5_commands` runs in L1/L2/L3, and `checks.v6_commands` runs in L2/L3 with `COGNATESYNC_LANG` set
- `checks.v6_browser` starts the server, opens the URL with Playwright, and checks that Japanese is present and that `expect_text` is present

### 3.3 Generating AGENTS.md

```sh
cognatesync rules
```

- `AGENTS.md` is generated at the project root (rules that the agent reads)
- After changing the config or glossary, always re-run `cognatesync rules` (if stale, you get CS-A006)

### 3.4 Checking Status

```sh
cognatesync status
```

---

## 4. Writing a Specification and Creating English Instructions

### 4.1 How to Write a Specification

Write it in Japanese Markdown in `docs/spec_ja.md`. Recommended headings:

```markdown
# アプリ名 仕様書

## 1. 目的とスコープ
## 2. 画面
## 3. データモデル
## 4. ルールとアルゴリズム(または機能要件)
## 5. ルート
## 6. バリデーション
## 7. 永続化
## 8. 受入条件
## 9. E2Eテストシナリオ
## 10. 非機能要件
## 11. メッセージ一覧(この順で登録する)
```

### 4.2 How to Write Messages (Important)

- Wrap text displayed in the UI in **「」** (『』 and “” are also included)
- **「」 are registered in order of appearance across the entire specification** as `spec.message.m001`, `m002`, ...
- If you wrap anything other than UI text in 「」, it will also be registered as a message. **We recommend collecting UI text in the message list and not using 「」 elsewhere**
- Placeholders such as `{count}` are preserved in translations (verified by V2)
- **Backticks `` ` `` are treated as code and are not extracted as messages** (they are also protected during translation). Write code, routes, and identifiers in backticks
- Backticks that contain Japanese also do not become messages

Example:

```markdown
## 11. メッセージ一覧(この順で登録する)

1. 「タスク名を入力してください。」
2. 「{count}件のタスクを表示しています。」
```

### 4.3 Glossary (Optional)

If you want to fix terminology, prepare YAML:

```yaml
terms:
  - ja: 品目
    en: item
    identifier: item
    note: ""
```

### 4.4 Generating the English Instructions

```sh
cognatesync spec --input docs/spec_ja.md
# 用語も登録する場合
cognatesync spec --input docs/spec_ja.md --terms docs/terms.yaml
```

- Output: `docs/instructions.en.md` (English implementation instructions)
- Messages are registered in `.cognatesync/messages/en.yaml` (English, draft) and `ja.yaml` (Japanese, approved)
- If you modify the specification and remove unneeded messages, you can delete stale `spec.message.*` entries with `cognatesync spec --input docs/spec_ja.md --prune`
- After generation, re-run `cognatesync rules` (because changes to the glossary make AGENTS.md stale)

### 4.5 Registering Additional UI Text

Labels and button names that are not in the specification are registered in English by the agent (or by a person):

```sh
cognatesync glossary add-message --key button.save --text "Save"
cognatesync glossary add-message --key app.title --text "Task Manager"
```

- They are added to the English (source) catalog. Japanese is translated by mirror
- Keys are dot-separated identifiers (e.g. `button.save`, `label.title`)
- To check used keys, unresolved keys, and unused keys: `cognatesync glossary extract`

---

## 5. Implementing with an AI Coding Agent

### 5.1 Basic Policy

- Have the agent edit **only L1 (English source)**
- The agent reads `AGENTS.md` and `docs/instructions.en.md` and implements
- All user-facing text goes through **`t("key")`**. Hardcoding is an audit violation (CS-A001)
- Comments and docstrings are in English (CS-A002)
- Keys for `t()` must be **literals** (`t(variable)` is CS-A005)
- Do not let the agent edit L2 / L3
- After implementation, run `cognatesync rules` → `cognatesync audit` → `cognatesync gate --stage precommit` and have the agent fix all violations

### 5.2 MCP Server (Recommended)

CognateSync provides a stdio MCP server. It can be used from MCP-compatible coding agents (Claude Code / Codex / DSH / Cursor, etc.).

```sh
cognatesync mcp        # または cognatesync-mcp
```

- Set the working directory (cwd) to the **root of the L1 repository**
- Example client configuration:

```json
{
  "mcpServers": {
    "cognatesync": {
      "command": "cognatesync-mcp",
      "cwd": "/home/you/apps/my-app"
    }
  }
}
```

- Provided tools (responses are in English only; Japanese assets are not returned):

| Tool | Purpose |
|---|---|
| `session_start` | Returns English rules, terms, allowed paths, and constraints (call first) |
| `lookup_term` | Looks up English term and identifier candidates |
| `classify_string` | Classifies a string as translate / skip / review-required |
| `register_ui_string` | Registers English UI text in the source catalog |
| `audit_working_tree` | Audits the English tree and returns violations in English |
| `precommit_check` | Fast pre-commit audit |
| `report_violations` | Detailed violation report |

Even agents that do not use MCP can follow the same flow by having them read `AGENTS.md` / `docs/instructions.en.md` and run `cognatesync` commands in a shell.

### 5.3 Example Request to the Agent (Japanese)

```
このリポジトリは CognateSync の L1(英語正本)です。
1. AGENTS.md と docs/instructions.en.md を読んでください。
2. 仕様に従って英語で実装してください。
3. ユーザー向けの文言は必ず t("key") を使い、新しい文言は
   .cognatesync/messages/en.yaml に英語で登録してください
   (cognatesync glossary add-message を使用)。
4. コメントと docstring は英語で書いてください。
5. 実装が終わったら次を実行し、違反をすべて直してください:
   cognatesync rules
   cognatesync audit
   cognatesync gate --stage precommit
6. L2/L3 と .cognatesync の台帳は編集しないでください。
```

### 5.4 Implementation Rules the Agent Must Follow (Details)

- **Messages**: UI text uses `t("key")`. In templates, `{{ t("key") }}`. Writing English directly in a template text node triggers CS-A001 (even a single word is detected)
- **No dynamic keys**: `t(action.label)` is not allowed. Translate the label first with `t("action.fold")` or similar and put it in a variable
- **No inline `<script>`**: Inline scripts in templates are CS-A101. UI text goes in the message catalog
- **Tests**: `pytest` / `node:test`. Tests must **pass in both English and Japanese (`COGNATESYNC_LANG=en/ja`)**. Compare messages with `t("key")`, and when comparing HTML use `markupsafe.escape` (because translations may contain apostrophes). Do not depend on whether the 404 error is plain text or a template
- **Nunjucks**: An empty array is truthy, so use `{% if items|length > 0 %}`
- **Testability**: Add `data-testid` to interactive elements and a JSON API (e.g. `/api/state`) for checking state
- **Markers** (when you absolutely want to exclude something from translation): `# cognate:skip` (Python), `// cognate:skip` / `/* cognate:skip */` (TS/JS), `{# cognate:skip #}` / `<!-- cognate:skip -->` (templates). Do not overuse

### 5.5 Preparing the L1 Runtime Catalog (`locales/en.json`)

The L1 application reads `locales/{lang}.json`. The `ja.json` for L2/L3 is generated by mirror, but **you must generate the L1 `en.json` yourself** (the catalog contents grow through `spec` and `add-message`).

```sh
python - <<'PY'
import json
from pathlib import Path
import yaml

data = yaml.safe_load(Path(".cognatesync/messages/en.yaml").read_text(encoding="utf-8"))
payload = {"messages": [{"key": m["key"], "text": m["text"]} for m in data["messages"]]}
Path("locales").mkdir(exist_ok=True)
Path("locales/en.json").write_text(
    json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
print(f"wrote locales/en.json ({len(payload['messages'])} messages)")
PY
```

- Re-run this after adding messages with `spec` or `add-message`
- `locales/en.json` is an ordinary file referenced by the L1 application code (not subject to audit or translation)

### 5.6 Implementation Loop

```sh
cognatesync rules                 # AGENTS.md 更新
cognatesync audit                 # 違反を確認(終了コード 4 = 違反)
cognatesync audit --json          # 機械可読
cognatesync gate --stage precommit
```

- Fix until `audit` reports 0 violations
- Audit codes: CS-A001 (hardcoded), CS-A002 (non-English comment), CS-A003 (unresolved key), CS-A004 (invalid marker), CS-A005 (dynamic key), CS-A006 (stale AGENTS.md), CS-A101 (unsupported syntax / inline script)

---

## 6. Translation and Japanese Localization (mirror)

```sh
export PLAMO_API_KEY=...
cognatesync mirror
```

- Generates L2 (`../<repo>-ja-mirror/`)
- Translates comments, docstrings, templates, and messages, and updates the ledger (`.cognatesync/units/ledger.yaml`)
- Outputs: `locales/ja.json`, `.cognatesync/mirror/units.json`
- Unchanged units are reused; only changed and added units are translated
- It cannot run while the audit is failing

### 6.1 Reviewing and Correcting Translations

Translations can be **reviewed and approved by humans**. There are two ways:

1. In the **web management console**'s "Translation Units" (`/web/units`), edit the translation and click "Save override", or click "Approve"
2. **Approved catalog**: Add an entry with `status: approved` to the message catalog for the target language (`.cognatesync/messages/ja.yaml`). mirror gives priority to the approved target-language catalog

```yaml
# .cognatesync/messages/ja.yaml の例(既存キーの訳文を差し替える)
messages:
  - key: button.call
    text: コール
    placeholders: []
    status: approved
```

- Overrides are saved in `.cognatesync/overrides/<lang>.yaml` and take top priority on the next mirror
- After correcting, re-run `cognatesync mirror`
- Terminology consistency is checked by V3 (glossary)

### 6.2 Tips for Checking Translation Quality

- If you write Japanese in the specification's "message list", that Japanese is registered as **approved**, so the main UI text stays stable
- Additional messages (translated from English) are prone to terminology mistranslation, so check them in the web management console and, if necessary, fix them with an override or the approved catalog
- Poker terminology examples: `call` → 「コール」, `river` → 「リバー」, `pot` → 「ポット」, `one pair` → 「ワンペア」

---

## 7. Using the Web Management Console (Japanese)

### 7.1 Starting the Server

At the root of the L1 repository:

```sh
cognatesync serve
# 既定: http://127.0.0.1:8000
cognatesync serve --port 8080
cognatesync serve --port 8000 --token SECRET   # /v1 に Bearer 認証
```

- The server starts in the **L1 workspace**
- The UI is in Japanese
- **The web UI itself has no authentication** (`--token` applies only to the `/v1` API). It is intended for localhost

### 7.2 Secure Connection to the Server (Linux Server Operation)

It is safer to start `cognatesync serve` on the server and connect from your local PC via SSH port forwarding:

```sh
# 手元の PC で
ssh -L 8000:127.0.0.1:8000 user@linux-server
# ブラウザで http://127.0.0.1:8000/ を開く
```

- If you expose it externally, add authentication and TLS with a reverse proxy (do not expose it directly)
- When using the API, add `Authorization: Bearer <token>`

### 7.3 Screen List

| Screen | URL | What you can do |
|---|---|---|
| Overview | `/` | Project information, term count, message count, unit status, manifest, recent jobs, and one-click execution of `audit` / `mirror` / `verify` / `package` |
| Jobs | `/web/jobs` | List and submit jobs (type, language); check status, time, and errors |
| Job details | `/web/jobs/{id}` | Check parameters and results (summary) |
| Translation units | `/web/units` | List units, edit translations (save override), approve |
| Translation assets | `/web/assets` | View the glossary and message catalogs (en/ja) |
| Reports | `/web/reports` | View verification reports (PASS/FAIL for V0–V8 and details) |

### 7.4 Running Jobs

- Run them from the buttons on the overview screen or the form at `/web/jobs`
- Types: `audit` / `mirror` / `verify` / `package`
- Language: usually `ja` (if blank, the first target language)
- Jobs run sequentially on a single worker
- States: `queued` / `running` / `succeeded` / `failed` / `unsupported` / `review-required` / `canceled`
- If `mirror` returns review-required, review and approve in `/web/units`
- There is no way to cancel a job in the web UI. Use the REST API:

```sh
curl -X POST \
  -H "Authorization: Bearer $COGNATESYNC_SERVER_TOKEN" \
  http://127.0.0.1:8000/v1/jobs/<job_id>/cancel
```

### 7.5 Reviewing and Approving Translations

1. Run `mirror` in `/web/jobs` (or `cognatesync mirror` in the CLI)
2. Open `/web/units`
3. Check the translation; if it needs correction, edit the text area and click "Save override"
4. If there are no problems, click "Approve"
5. Re-run `mirror`, then proceed to `verify` → `package`

- "Save override" saves to `.cognatesync/overrides/<lang>.yaml` and marks the unit as approved
- "Approve" sets the ledger status to approved
- Translation review targets the **first target language** (default `ja`)

### 7.6 Translation Assets and Reports

- `/web/assets`: view the glossary list and the per-language message catalogs (key, text, placeholders, status) (read-only)
- `/web/reports`: displays reports from `.cognatesync/reports/`. You can check the V0–V8 check results (PASS/FAIL) and details

### 7.7 What the Web UI Cannot Do

- Running `spec`, editing the config, adding glossary terms, editing message catalogs, and canceling jobs
- For these, use the CLI (`cognatesync spec` / `glossary` / `job`) or the REST API

### 7.8 REST API (for Automation)

- `/v1/health`, `/v1/project`, `/v1/assets/glossary`, `/v1/assets/messages`, `/v1/units`, `/v1/reports`, `/v1/reports/{name}`, `/v1/manifest`, `/v1/jobs` (POST/GET), `/v1/jobs/{id}`, `/v1/jobs/{id}/cancel`
- OpenAPI: `/docs`, `/openapi.json`
- Authentication: if `--token` / `COGNATESYNC_SERVER_TOKEN` is set, `/v1` requires `Authorization: Bearer <token>` (except `/v1/health`)
- Job creation supports `idempotency_key`

```sh
curl -X POST http://127.0.0.1:8000/v1/jobs \
  -H "Authorization: Bearer $COGNATESYNC_SERVER_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"type":"mirror","language":"ja","idempotency_key":"mirror-1"}'
```

---

## 8. Verification and Deployment

### 8.1 Verification

```sh
cognatesync verify                 # predeploy: V0〜V6
cognatesync verify --suite all     # deploy も含む
```

- V5 runs `checks.v5_commands` in **L1 and L2**
- V6 runs `checks.v6_commands` and `checks.v6_browser` in **L2**
- Results are saved to `.cognatesync/reports/verify-<lang>-predeploy.json` and similar files

### 8.2 Verification Gate (Checking Everything at Once)

```sh
cognatesync gate --stage precommit   # 高速監査
cognatesync gate --stage full        # audit → mirror → verify(V0〜V6)して package 可否を返す
```

### 8.3 Packaging (L3 Generation)

```sh
cognatesync package
```

- Re-verifies V0–V6 and generates L3 (`../<repo>-ja-deploy/`) only if they pass
- L3 does not include `.cognatesync`; it includes `cognatesync-manifest.json`
- Runs V7 (L3 integrity) and V8 (provenance)

### 8.4 Checking

```sh
cognatesync report     # manifest と保存済みレポート
cognatesync status
```

### 8.5 Example of Running L3

```sh
cd ../my-app-ja-deploy
python -m flask --app app run --port 8080
# または Node.js スタック
# npm install は不要(node_modules は L3 に同梱)
```

---

## 9. Supporting Arbitrary Applications

### 9.1 Supported Stacks and Files

| Stack | Source analysis | Templates | Tests |
|---|---|---|---|
| `python-flask` | Python (`.py`) | Jinja2 (`.html`, etc.) | pytest |
| `node-express` | TypeScript / JavaScript (`.ts` `.tsx` `.js` `.jsx` `.mjs` `.cjs`) | Nunjucks (`.njk`, etc.) | `tsc` + `node --test` |

- Other languages and frameworks are not supported at present (adding an extraction adapter is required)
- Inline `<script>` in templates is not supported (CS-A101). Put UI text in the message catalog
- The python-flask stack does not scan `.js` files. Either do not put UI text in client-side JS, or use the node-express stack

### 9.2 Configuring Checks

```yaml
checks:
  v5_commands:
    - python -m pytest -q tests
  v6_commands:
    - python -m pytest -q tests/test_gui.py
  v6_browser:
    command: python -m flask --app app run --port 5055
    url: http://127.0.0.1:5055/
    expect_text: ["..."]
    timeout_seconds: 30
    executable_path: /usr/bin/google-chrome
```

- `v5_commands` runs the build + unit tests (L1/L2/L3)
- `v6_commands` runs the GUI tests (L2/L3)
- `v6_browser` is a real-browser smoke check (optional)
- Commands run at the root of each of L1/L2/L3, with `COGNATESYNC_LANG` set
- Write tests to pass in **both en and ja** (compare text with `t()`, HTML with `markupsafe.escape`)

### 9.3 Adding Real-Browser E2E

- `v6_browser` is a smoke check for "does the page open and contain Japanese + expect_text"
- For E2E with interactions, add Playwright tests (e.g. `python -m pytest -q e2e`) to `v6_commands`, or run them against L3 with a separate script

### 9.4 Node.js Stack Notes

- Run `npm install` in the project to prepare `node_modules`
- mirror / package bundles `node_modules` into L2/L3
- Make `tsc` available in `PATH` (Node.js 26 LTS + TypeScript)

---

## 10. Troubleshooting

| Symptom | Cause and remedy |
|---|---|
| `audit` reports CS-A001 | Hardcoded natural language. Use `t("key")` and register with `glossary add-message`. Single-word labels in templates are also detected |
| CS-A002 | Non-English comment/docstring. Make it English or use `cognate:skip` |
| CS-A003 | Unresolved message key. Add it with `glossary add-message` |
| CS-A004 | Invalid marker. Use the form `cognate:skip` / `cognate:translate` / `cognate:id=cs_<ULID26>` |
| CS-A005 | Dynamic key `t(variable)`. Use a literal key. Translate the label first with `t("key")` |
| CS-A006 | AGENTS.md is stale. Run `cognatesync rules` |
| CS-A101 | Unsupported syntax / inline script. Remove `<script>` from the template and put UI text in the catalog |
| `mirror` cannot run (exit code 4) | Audit failed. Fix with `cognatesync audit` |
| review-required in V1 | Review, override, and approve in `/web/units` → re-run `mirror` |
| Tests fail in V5 | They run in both L1 and L2. Check en/ja support, escaping, and differences in 404 responses |
| Browser fails in V6 | Check `v6_browser.command` startup, port, and URL, the Chrome path, and the timeout |
| Translation fails (exit code 6) | Check the engine's endpoint / model / API key environment variable and PLaMo params (such as `mode`) |
| `package` does not create L3 (exit code 5) | One of V0–V6 failed. Check with `/web/reports` or `cognatesync report` |
| Cannot access the web UI | Check `serve` host / port, the SSH tunnel, and the firewall |
| `/v1` returns 401 | Check `--token` / `COGNATESYNC_SERVER_TOKEN` and `Authorization: Bearer` |
| YAML parse error | Check indentation and quotes in the config, catalogs, and glossary |
| Node.js tests have missing dependencies | Run `npm install` in the project and check that `tsc` is in PATH |
| Japanese translation is unnatural | Override/approve in `/web/units`, or replace via the approved catalog → re-run `mirror` |

---

## 11. Operations and Security

- **Pass API keys via environment variables**; do not write them in the config or repository
- **The web UI has no authentication**. Start it on `127.0.0.1` and use it via an SSH tunnel. When exposing it, add authentication and TLS with a reverse proxy
- **Do not edit L2 / L3**. Fix L1 and regenerate
- **Do not manually break the `.cognatesync/` ledger or overrides**. Use the web UI or CLI
- **Backups**: Back up the L1 repository and `.cognatesync/`, and L3 if needed
- **Translation engine**: Do not use external SaaS; configure a local OpenAI-compatible endpoint
- **Jobs**: Run sequentially on a single worker. Long-running mirror jobs are queued
- **AGENTS.md / reports**: Regenerate `AGENTS.md` with `rules`. Reports accumulate in `.cognatesync/reports/`

---

## 12. Appendix

### 12.1 Command Quick Reference

| Command | Purpose |
|---|---|
| `cognatesync init --stack python-flask --hooks` | Initialize and install hooks |
| `cognatesync spec --input docs/spec_ja.md [--terms terms.yaml] [--prune]` | Japanese specification → English instructions and message registration |
| `cognatesync rules [--check]` | Generate and check AGENTS.md |
| `cognatesync glossary lookup/add-term/add-message/list/extract` | Manage terms and messages |
| `cognatesync audit [--json] [--fast]` | Audit |
| `cognatesync gate --stage precommit|full` | Verification gate |
| `cognatesync mirror [--lang ja] [--out ...]` | Generate L2 |
| `cognatesync verify [--suite predeploy|deploy|all]` | V0–V8 verification |
| `cognatesync package [--lang ja]` | Generate L3 + manifest + V7/V8 |
| `cognatesync report` / `status` | Reports and status |
| `cognatesync serve [--host 127.0.0.1] [--port 8000] [--token ...]` | REST + web management console |
| `cognatesync job list|status <id>` | Check jobs |
| `cognatesync mcp` | MCP server (stdio) |

### 12.2 Exit Codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | General error |
| 2 | Input/config error |
| 3 | Unsupported syntax |
| 4 | Audit violation |
| 5 | Verification failure |
| 6 | Translation engine failure |
| 7 | Job control error |

### 12.3 Markers

- `# cognate:skip` (Python) / `// cognate:skip` / `/* cognate:skip */` (TS/JS) / `{# cognate:skip #}` / `<!-- cognate:skip -->` (templates)
- `# cognate:translate` (make an ambiguous string a translation target)
- `# cognate:id=cs_<ULID26>` (explicitly specify the translation unit ID)

### 12.4 Reference Documents

- `README.md`: Overview of commands, configuration, and verification
- `docs/plan/CognateSync仕様案_20261220.md`: Specification
- `docs/plan/CognateSyncアーキテクチャ検討_20261215.md`: Architecture
- `docs/plan/CognateSync開発報告書_20261226.md`: Development report (experiment results and bug fixes)
- `docs/m3/realistic_e2e_report.md`: Test report for realistic cases
- `docs/m3/poker_cognatesync_report.md`: Implementation report for the poker game
- `docs/m3/p1_p2_improvements.md`: Record of audit and spec improvements

---

## Appendix: Minimal Quick Start (Memo App)

```sh
# 1. プロジェクト
mkdir ~/apps/memo && cd ~/apps/memo
git init
cognatesync init --stack python-flask --hooks
# .cognatesync/config.yaml の translation を設定し、AGENTS.md を生成
cognatesync rules

# 2. 仕様書を書く(docs/spec_ja.md)。メッセージは「」で「メッセージ一覧」にまとめる
cognatesync spec --input docs/spec_ja.md

# 3. エージェントに L1 を実装させる
#    - AGENTS.md と docs/instructions.en.md を読む
#    - 英語で実装、UI 文言は t()、コメントは英語
#    - 追加文言は glossary add-message
#    - 完了後に rules / audit / gate --stage precommit
#    - locales/en.json を生成

# 4. 監査
cognatesync audit

# 5. 日本語化
export PLAMO_API_KEY=...
cognatesync mirror

# 6. Web 管理画面でレビュー
cognatesync serve
# 手元: ssh -L 8000:127.0.0.1:8000 user@linux-server
# ブラウザ: http://127.0.0.1:8000/ → ジョブ → 翻訳ユニット → 承認

# 7. 検証とパッケージ
cognatesync verify
cognatesync package

# 8. L3 を実行
cd ../memo-ja-deploy
python -m flask --app app run --port 8080
```

This lets you proceed consistently from the Japanese specification → English source → Japanese mirror → Japanese deployment using an AI agent and the web management console.
