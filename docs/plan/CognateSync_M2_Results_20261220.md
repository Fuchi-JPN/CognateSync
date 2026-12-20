# CognateSync M2 Implementation Results (Resident Server, Jobs, MCP, Minimal Web)
> English translation of the Japanese original: [CognateSync_M2実装結果_20261220.md](CognateSync_M2実装結果_20261220.md).

- **Version**: v0.1
- **Created**: 2026-12-20
- **Positioning**: M2 implementation results and demo results. Explicitly state the remaining items
- **Related documents**: CognateSync仕様案_20261220.md v0.3 / CognateSync_M1-C実験結果_20261220.md

## 1. Implementation Details

### 1.1 Resident Server (`cognatesync_server`)

- FastAPI + uvicorn. REST + JSON + **auto-generated OpenAPI** (`/docs` / `/openapi.json`)
- Default bind `127.0.0.1:8000`. Optional Bearer authentication on `/v1` via `--token` or `COGNATESYNC_SERVER_TOKEN`
- Main APIs:

| Method | Path | Content |
|---|---|---|
| GET | `/v1/health` | Liveness check |
| GET | `/v1/project` | Settings, asset counts, unit states, manifest summary |
| GET | `/v1/assets/glossary` | Glossary |
| GET | `/v1/assets/messages?lang=` | Message catalog |
| GET | `/v1/units` | Translation unit ledger |
| GET | `/v1/reports` / `/v1/reports/{name}` | Report list and contents |
| GET | `/v1/manifest` | manifest |
| POST | `/v1/jobs` | Submit a job (`type` / `language` / `params` / `idempotency_key`) |
| GET | `/v1/jobs` / `/v1/jobs/{id}` | Job list and status |
| POST | `/v1/jobs/{id}/cancel` | Cancel a queued job |

- Job infrastructure: `.cognatesync/jobs.db` (SQLite, WAL). Types `audit` / `mirror` / `verify` / `package`, states `queued` / `running` / `succeeded` / `failed` / `unsupported` / `review-required` / `canceled`, duplicate-submission control via `idempotency_key`, single worker (in-process thread), recovery on startup by marking `running` as `failed`, cancellation only for queued jobs

### 1.2 Minimal Web Admin Screen (Jinja2, server-side rendering)

| Screen | Path | Content |
|---|---|---|
| Overview | `/` | Project information, asset counts, unit states, recent jobs |
| Jobs | `/web/jobs` | List, submission form with type/language specified |
| Job detail | `/web/jobs/{id}` | Parameters, results, errors |
| Translation units | `/web/units` | ID, type, path, state, translated text |
| Bilingual assets | `/web/assets` | Glossary, message catalogs (by language) |
| Reports | `/web/reports` | Saved reports (including V0–V8 check results) |

### 1.3 MCP Server (`cognatesync_mcp`)

- Startup: `cognatesync mcp` or `cognatesync-mcp` (stdio). No resident server required
- Uses `MCPServer` from MCP SDK 2.4
- **agent mode 7 tools** (specification draft §9.2): `session_start` / `lookup_term` / `classify_string` / `register_ui_string` / `audit_working_tree` / `precommit_check` / `report_violations`
- Responses are in English only. Does not return Japanese assets, overrides, or API keys (P4). Calls the same core functions as the CLI
- `register_ui_string` only registers into the English source message catalog (it does not translate)

### 1.4 CLI Additions

- `cognatesync serve` (start the server)
- `cognatesync job list` / `cognatesync job status <id>`
- `cognatesync mcp` (stdio MCP server)
- `cognatesync spec` (Japanese specification → English implementation instruction document + updates to message/term assets)

### 1.5 `spec` Command (Japanese Specification → Detailed English Implementation Instructions)

- Input: Japanese Markdown specification (`--input`). Translates while preserving the structure of headings, lists, and code fences
- Output: default `docs/instructions.en.md`. Outputs 11 required headings (Scope and non-goals / Functional requirements / Screens and navigation / Data model / Application structure / Localization architecture / Message catalog references / Comment and docstring rules / Validation and error handling / Tests and acceptance checks / CognateSync packaging requirements)
- Extracts Japanese strings enclosed in 「」『』“”`` ` `` as message candidates, and registers the English translation in `messages/en.yaml` and the Japanese original in `messages/ja.yaml` (approved) (key `spec.message.mNNN`; if it matches existing Japanese text, the existing key is reused)
- `--terms <yaml>` allows adding term definitions in the form `{ja, en, identifier?}` (registered as draft in the glossary)
- Translation checks only `{placeholder}` matching (Japanese terms inside inline code are translation targets)
- Approved message catalogs for target languages are thereafter used preferentially as human-confirmed translations in mirrors (not overwritten)

### 1.6 Human Confirmation and Overrides

- Added `.cognatesync/overrides/<lang>.yaml`. `OverrideFile` / `OverrideEntry` models
- `mirror` applies overrides with top priority (with protected token checking). On application, records the ledger status as `approved` and the origin as `engine=override`
- Added a translation editing form for each unit (save override) and an approve button to Web `/web/units`. Added audit/mirror/verify/package execution buttons to the dashboard
- POST `/web/units/{id}/override` / `/web/units/{id}/approve`

### 1.7 Docker (D17)

- Added a single image `Dockerfile`. Includes Python 3.12 + Node.js 26 LTS + TypeScript + Flask/pytest + CognateSync CLI/server/MCP
- Does not include LLM weights, API keys, or user assets. Mount the L1 repository at `/workspace` and use it
- Build confirmed: `docker build -t cognatesync:m2 .` → confirmed `cognatesync --version`, `node --version`, `tsc --version`, `status`, and `serve` + `/v1/health` inside the container

### 1.8 V6 Browser Inspection with Playwright (D8)

- Added `checks.v6_browser` (command / url / expect_text / timeout_seconds / executable_path)
- In V6 / V7, when configured, launches Playwright Chromium, opens the page, and checks for the presence of Japanese characters and the display of `expect_text`
- Confirmed passing on a real demo (sample Flask app, Japanese mirror, google-chrome). Configurations with only `v6_commands` continue to work as before

## 2. Demo Results (2026-12-20, Python Reference Stack + PLaMo 3 Translate)

```text
/v1/health   -> {"status":"ok","version":"0.1.0"}
/v1/project  -> sample-inventory / terms=2 / messages en=4, ja=4
jobs: audit -> succeeded, mirror -> succeeded, verify -> succeeded, package -> succeeded
/v1/reports  -> mirror-ja.json, package-ja.json, verify-ja-deploy.json, verify-ja-predeploy.json
/v1/manifest -> man_01MA7F1TPQFP78V6NF9DK1JZAV (ja, V0〜V8)
web          -> / , /web/jobs , /web/units , /web/assets , /web/reports すべて 200
MCP          -> initialize 応答(protocolVersion 2025-06-18, serverInfo cognatesync)

spec         -> 9ブロック翻訳、メッセージ2件追加(We're running low on stock. / Saving failed. Please try again.)
override     -> Web から override 登録(HTTP 303)後、mirror ジョブ succeeded(overridden=1, catalog_approved=2)
verify/package -> succeeded(override 反映後の L3 を生成)
docker       -> cognatesync:m2 ビルド成功、コンテナ内 CLI / node v26.15.1 / tsc 7.1.2 / serve 動作確認
playwright   -> V6 ブラウザ検査(google-chrome)合格
```

## 3. Tests

- **116 tests passed** (including Node.js pipeline integration tests and Playwright browser inspection), ruff clean
- M2 added tests: job store/worker 6, REST API/Web 7, MCP tools 6, CLI 2, spec 2, mirror override 1, V6 browser 1

## 4. Design Notes

- The job worker is single (to avoid concurrent updates to asset files). Parallelism control is a future issue
- `/v1` authentication is an optional token. Web screens assume localhost by default and are not subject to token protection (external exposure requires authentication and TLS in front)
- Cooperative cancellation of running jobs is not implemented (only queued jobs can be canceled)
- MCP does not depend on the resident server and calls core directly via stdio
- The Web admin screen covers display and job submission only (UI for override registration, translation confirmation, and regeneration instructions remains)

## 5. M2 Remaining Items and Limitations

1. Job parallelism control, in-flight cancellation, detailed logs (currently a single worker, only queued jobs cancellable)
2. MCP operator mode (optional)
3. Preparation of the 30-item test, D5 human evaluation, finalization of D12 (iteration limit R) (M3)
4. Reproduction check on Windows (Docker)
5. Making the TS/JS adapter AST-based (tree-sitter, etc.)
6. More advanced automatic section composition for `spec` (currently some required headings refer to Functional requirements)
7. The Web admin translation confirmation flow is minimal (override registration, approval, job submission). Translation history, diff display, etc. are future work

## 6. Next Steps

- M2 remaining: `spec` command, Dockerfile, Web UI confirmation/override features
- M3 preparation: materials and specifications for 30 items, test procedures, statistics scripts
