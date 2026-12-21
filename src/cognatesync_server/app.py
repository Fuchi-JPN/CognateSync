"""FastAPI application: REST API, job submission, and a minimal web console."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from cognatesync_core import __version__
from cognatesync_core.assets.glossary import load_glossary
from cognatesync_core.assets.ledger import load_ledger_or_empty, write_ledger
from cognatesync_core.assets.messages import load_messages
from cognatesync_core.assets.overrides import upsert_override
from cognatesync_core.config import load_config
from cognatesync_core.models import Manifest, TranslationOrigin, TranslationText
from cognatesync_core.report.store import list_reports
from cognatesync_core.workspace import Workspace
from cognatesync_server.jobs import JOB_TYPES, JobStore, JobWorker


class JobCreate(BaseModel):
    type: str
    language: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = None


def _project_data(workspace: Workspace):
    config = load_config(workspace)
    glossary = load_glossary(workspace)
    messages: dict[str, int] = {}
    for lang in {config.source_lang, *config.target_langs}:
        try:
            messages[lang] = len(load_messages(workspace, lang).messages)
        except Exception:  # noqa: BLE001 - missing catalog is shown as 0
            messages[lang] = 0
    ledger = load_ledger_or_empty(workspace, config.project_id)
    status_counts: dict[str, int] = {}
    for unit in ledger.units:
        status_counts[unit.status] = status_counts.get(unit.status, 0) + 1
        for status in unit.translation_statuses.values():
            status_counts[status] = status_counts.get(status, 0) + 1
    manifest = None
    if workspace.manifest_path.is_file():
        try:
            manifest = Manifest.model_validate(
                json.loads(workspace.manifest_path.read_text(encoding="utf-8"))
            )
        except Exception:  # noqa: BLE001 - invalid manifest is shown as missing
            manifest = None
    return config, glossary, messages, ledger, status_counts, manifest


def create_app(
    workspace: Workspace,
    *,
    token: str | None = None,
    start_worker: bool = True,
) -> FastAPI:
    """Create the FastAPI application for ``workspace``."""
    store = JobStore(workspace)
    store.init()
    worker = JobWorker(workspace) if start_worker else None
    if worker is not None:
        worker.start()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        if worker is not None:
            worker.stop()

    app = FastAPI(title="CognateSync", version=__version__, lifespan=lifespan)
    templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

    def require_token(request: Request) -> None:
        if token is None:
            return
        header = request.headers.get("authorization", "")
        if header != f"Bearer {token}":
            raise HTTPException(status_code=401, detail="authentication required")

    auth = [Depends(require_token)]

    @app.get("/v1/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__}

    @app.get("/v1/project", dependencies=auth)
    def project() -> dict:
        config, glossary, messages, ledger, status_counts, manifest = _project_data(workspace)
        return {
            "config": config.model_dump(mode="json"),
            "glossary_terms": len(glossary.terms),
            "messages": messages,
            "units": status_counts,
            "manifest": manifest.model_dump(mode="json") if manifest is not None else None,
        }

    @app.get("/v1/assets/glossary", dependencies=auth)
    def glossary_asset() -> dict:
        return load_glossary(workspace).model_dump(mode="json")

    @app.get("/v1/assets/messages", dependencies=auth)
    def messages_asset(lang: str | None = None) -> dict:
        config = load_config(workspace)
        language = lang or config.source_lang
        try:
            return load_messages(workspace, language).model_dump(mode="json")
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/v1/units", dependencies=auth)
    def units() -> dict:
        config = load_config(workspace)
        ledger = load_ledger_or_empty(workspace, config.project_id)
        return {"units": [unit.model_dump(mode="json") for unit in ledger.units]}

    @app.get("/v1/reports", dependencies=auth)
    def reports() -> dict:
        return {"reports": [path.name for path in list_reports(workspace)]}

    @app.get("/v1/reports/{name}", dependencies=auth)
    def report(name: str) -> Any:
        allowed = {path.name for path in list_reports(workspace)}
        path = workspace.reports_dir / name
        if name not in allowed or not path.is_file():
            raise HTTPException(status_code=404, detail="report not found")
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=500, detail="invalid report json") from exc

    @app.get("/v1/manifest", dependencies=auth)
    def manifest() -> Any:
        if not workspace.manifest_path.is_file():
            raise HTTPException(status_code=404, detail="manifest not found")
        return json.loads(workspace.manifest_path.read_text(encoding="utf-8"))

    @app.post("/v1/jobs", status_code=202, dependencies=auth)
    def create_job(payload: JobCreate) -> dict:
        try:
            job = store.create(
                payload.type,
                language=payload.language,
                params=payload.params,
                idempotency_key=payload.idempotency_key,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"job": job}

    @app.get("/v1/jobs", dependencies=auth)
    def list_jobs(limit: int = 50, status: str | None = None) -> dict:
        return {"jobs": store.list(limit=limit, status=status)}

    @app.get("/v1/jobs/{job_id}", dependencies=auth)
    def get_job(job_id: str) -> dict:
        job = store.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="job not found")
        return {"job": job}

    @app.post("/v1/jobs/{job_id}/cancel", dependencies=auth)
    def cancel_job(job_id: str) -> dict:
        ok, message = store.cancel(job_id)
        if not ok:
            code = 404 if message == "job not found" else 409
            raise HTTPException(status_code=code, detail=message)
        return {"job": store.get(job_id), "message": message}

    @app.get("/", response_class=HTMLResponse)
    def web_dashboard(request: Request):
        config, glossary, messages, ledger, status_counts, manifest = _project_data(workspace)
        return templates.TemplateResponse(
            request,
            "dashboard.html",
            {
                "config": config,
                "glossary_terms": len(glossary.terms),
                "messages": messages,
                "units": status_counts,
                "manifest": manifest,
                "jobs": store.list(limit=5),
            },
        )

    @app.get("/web/jobs", response_class=HTMLResponse)
    def web_jobs(request: Request):
        return templates.TemplateResponse(
            request,
            "jobs.html",
            {
                "jobs": store.list(limit=100),
                "types": JOB_TYPES,
                "error": request.query_params.get("error"),
            },
        )

    @app.post("/web/jobs")
    async def web_create_job(request: Request):
        form = await request.form()
        job_type = str(form.get("type", ""))
        language = str(form.get("language") or "") or None
        try:
            store.create(job_type, language=language)
        except ValueError as exc:
            return RedirectResponse(f"/web/jobs?error={exc}", status_code=303)
        return RedirectResponse("/web/jobs", status_code=303)

    @app.get("/web/jobs/{job_id}", response_class=HTMLResponse)
    def web_job_detail(request: Request, job_id: str):
        job = store.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="job not found")
        return templates.TemplateResponse(request, "job_detail.html", {"job": job})

    @app.get("/web/units", response_class=HTMLResponse)
    def web_units(request: Request):
        config = load_config(workspace)
        ledger = load_ledger_or_empty(workspace, config.project_id)
        target_language = config.target_langs[0] if config.target_langs else "ja"
        return templates.TemplateResponse(
            request,
            "units.html",
            {"units": ledger.units, "target_language": target_language},
        )

    @app.post("/web/units/{unit_id}/override")
    async def web_unit_override(request: Request, unit_id: str):
        form = await request.form()
        text = str(form.get("text", "")).strip()
        language = str(form.get("language") or "") or None
        config = load_config(workspace)
        language = language or (config.target_langs[0] if config.target_langs else "ja")
        if language not in config.target_langs:
            raise HTTPException(status_code=400, detail="unknown target language")
        if not text:
            raise HTTPException(status_code=400, detail="translation text is required")
        ledger = load_ledger_or_empty(workspace, config.project_id)
        entry = next((unit for unit in ledger.units if unit.id == unit_id), None)
        if entry is None:
            raise HTTPException(status_code=404, detail="unit not found")
        upsert_override(workspace, config.project_id, language, unit_id, text)
        entry.translations[language] = TranslationText(lang=language, text=text)
        entry.translation_statuses[language] = "approved"
        entry.origins[language] = TranslationOrigin(engine="override", cache="hit")
        write_ledger(workspace, ledger)
        return RedirectResponse("/web/units", status_code=303)

    @app.post("/web/units/{unit_id}/approve")
    async def web_unit_approve(request: Request, unit_id: str):
        form = await request.form()
        language = str(form.get("language") or "") or None
        config = load_config(workspace)
        language = language or (config.target_langs[0] if config.target_langs else "ja")
        if language not in config.target_langs:
            raise HTTPException(status_code=400, detail="unknown target language")
        ledger = load_ledger_or_empty(workspace, config.project_id)
        entry = next((unit for unit in ledger.units if unit.id == unit_id), None)
        if entry is None:
            raise HTTPException(status_code=404, detail="unit not found")
        translation = entry.translations.get(language)
        if translation is None:
            raise HTTPException(status_code=400, detail="no translation to approve")
        if translation.lang != language:
            raise HTTPException(status_code=400, detail="language mismatch")
        entry.translation_statuses[language] = "approved"
        write_ledger(workspace, ledger)
        return RedirectResponse("/web/units", status_code=303)

    @app.get("/web/assets", response_class=HTMLResponse)
    def web_assets(request: Request):
        config, glossary, _, _, _, _ = _project_data(workspace)
        catalogs = {}
        for lang in {config.source_lang, *config.target_langs}:
            try:
                catalogs[lang] = load_messages(workspace, lang).messages
            except Exception:  # noqa: BLE001 - missing catalog is shown as empty
                catalogs[lang] = []
        return templates.TemplateResponse(
            request,
            "assets.html",
            {"config": config, "glossary": glossary, "catalogs": catalogs},
        )

    @app.get("/web/reports", response_class=HTMLResponse)
    def web_reports(request: Request):
        entries = []
        for path in list_reports(workspace):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                data = {}
            entries.append({"name": path.name, "data": data})
        return templates.TemplateResponse(request, "reports.html", {"entries": entries})

    return app
