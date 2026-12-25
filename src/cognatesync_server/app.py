"""FastAPI application: REST API, job submission, and a minimal web console."""

from __future__ import annotations

import hmac
import json
import time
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
from cognatesync_server.observability import (
    HttpMetrics,
    build_metrics,
    structured_log,
)

ROLE_RANK = {"viewer": 0, "operator": 1, "admin": 2}


class JobCreate(BaseModel):
    type: str
    language: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = None
    workspace: str | None = None
    priority: int = 0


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
    workspaces: dict[str, Workspace] | None = None,
    workers: int = 1,
    tokens: dict[str, str] | None = None,
    cost_per_million_tokens: float = 0.0,
) -> FastAPI:
    """Create the FastAPI application for a primary and optional extra workspaces."""
    if workers < 1:
        raise ValueError("workers must be at least 1")
    workspace_map: dict[str, Workspace] = {"default": workspace}
    if workspaces:
        workspace_map.update({str(name): item for name, item in workspaces.items()})
    token_entries: list[tuple[str, str]] = []
    if tokens:
        for role, secret in tokens.items():
            role_key = str(role).lower()
            if role_key not in ROLE_RANK:
                raise ValueError(f"unknown role in tokens: {role!r}")
            if secret:
                token_entries.append((role_key, str(secret)))
    if token:
        token_entries.append(("admin", str(token)))

    store = JobStore(workspace)
    store.init()
    worker = (
        JobWorker(workspace, workers=workers, workspaces=workspace_map)
        if start_worker
        else None
    )
    if worker is not None:
        worker.start()
    http_metrics = HttpMetrics()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        structured_log(
            "server.started",
            workspaces=sorted(workspace_map),
            workers=workers,
            jobs_enabled=worker is not None,
        )
        try:
            yield
        finally:
            if worker is not None:
                worker.stop()
            structured_log("server.stopped", workspaces=sorted(workspace_map))

    app = FastAPI(title="CognateSync", version=__version__, lifespan=lifespan)
    templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

    def request_role(request: Request) -> str | None:
        if not token_entries:
            return "admin"
        header = request.headers.get("authorization", "")
        if not header.startswith("Bearer "):
            return None
        supplied = header[len("Bearer ") :]
        matched: str | None = None
        for role, secret in token_entries:
            if hmac.compare_digest(supplied, secret):
                if matched is None or ROLE_RANK[role] > ROLE_RANK[matched]:
                    matched = role
        return matched

    def require_role(minimum: str):
        def dependency(request: Request) -> None:
            if not token_entries:
                return
            role = request_role(request)
            if role is None:
                raise HTTPException(status_code=401, detail="authentication required")
            if ROLE_RANK[role] < ROLE_RANK[minimum]:
                raise HTTPException(status_code=403, detail="insufficient role")

        return Depends(dependency)

    viewer_auth = [require_role("viewer")]
    operator_auth = [require_role("operator")]

    def resolve_workspace(name: str | None) -> tuple[str, Workspace]:
        key = name or "default"
        selected = workspace_map.get(key)
        if selected is None:
            raise HTTPException(status_code=404, detail=f"unknown workspace: {key}")
        return key, selected

    @app.middleware("http")
    async def observe_http(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        matched = request.scope.get("route")
        route = (
            getattr(matched, "path", None) or request.url.path
            if matched is not None
            else request.url.path
        )
        http_metrics.record(
            request.method,
            route,
            response.status_code,
            time.perf_counter() - started,
        )
        return response

    @app.get("/v1/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__}

    @app.get("/v1/workspaces", dependencies=viewer_auth)
    def list_workspaces() -> dict:
        return {
            "workspaces": [
                {"name": name, "path": str(item.root)}
                for name, item in sorted(workspace_map.items())
            ]
        }

    @app.get("/v1/project", dependencies=viewer_auth)
    def project(workspace: str | None = None) -> dict:
        _, target = resolve_workspace(workspace)
        config, glossary, messages, _ledger, status_counts, manifest = _project_data(
            target
        )
        return {
            "workspace": target.root.name,
            "config": config.model_dump(mode="json"),
            "glossary_terms": len(glossary.terms),
            "messages": messages,
            "units": status_counts,
            "manifest": manifest.model_dump(mode="json") if manifest is not None else None,
        }

    @app.get("/v1/assets/glossary", dependencies=viewer_auth)
    def glossary_asset(workspace: str | None = None) -> dict:
        _, target = resolve_workspace(workspace)
        return load_glossary(target).model_dump(mode="json")

    @app.get("/v1/assets/messages", dependencies=viewer_auth)
    def messages_asset(lang: str | None = None, workspace: str | None = None) -> dict:
        _, target = resolve_workspace(workspace)
        config = load_config(target)
        language = lang or config.source_lang
        try:
            return load_messages(target, language).model_dump(mode="json")
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/v1/units", dependencies=viewer_auth)
    def units(workspace: str | None = None) -> dict:
        _, target = resolve_workspace(workspace)
        config = load_config(target)
        ledger = load_ledger_or_empty(target, config.project_id)
        return {"units": [unit.model_dump(mode="json") for unit in ledger.units]}

    @app.get("/v1/reports", dependencies=viewer_auth)
    def reports(workspace: str | None = None) -> dict:
        _, target = resolve_workspace(workspace)
        return {"reports": [path.name for path in list_reports(target)]}

    @app.get("/v1/reports/{name}", dependencies=viewer_auth)
    def report(name: str, workspace: str | None = None) -> Any:
        _, target = resolve_workspace(workspace)
        allowed = {path.name for path in list_reports(target)}
        path = target.reports_dir / name
        if name not in allowed or not path.is_file():
            raise HTTPException(status_code=404, detail="report not found")
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=500, detail="invalid report json") from exc

    @app.get("/v1/manifest", dependencies=viewer_auth)
    def manifest(workspace: str | None = None) -> Any:
        _, target = resolve_workspace(workspace)
        if not target.manifest_path.is_file():
            raise HTTPException(status_code=404, detail="manifest not found")
        return json.loads(target.manifest_path.read_text(encoding="utf-8"))

    @app.get("/v1/metrics", dependencies=viewer_auth)
    def metrics() -> dict:
        return build_metrics(
            http_metrics=http_metrics,
            store=store,
            workspaces=workspace_map,
            price_per_million_tokens=cost_per_million_tokens,
        )

    @app.post("/v1/jobs", status_code=202, dependencies=operator_auth)
    def create_job(payload: JobCreate) -> dict:
        target_name = payload.workspace or "default"
        if target_name not in workspace_map:
            raise HTTPException(
                status_code=400, detail=f"unknown workspace: {target_name}"
            )
        try:
            job = store.create(
                payload.type,
                language=payload.language,
                params=payload.params,
                idempotency_key=payload.idempotency_key,
                workspace=target_name,
                priority=payload.priority,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        structured_log(
            "job.created",
            job_id=job["id"],
            type=job["type"],
            language=job.get("language"),
            workspace=target_name,
            priority=job.get("priority", 0),
        )
        return {"job": job}

    @app.get("/v1/jobs", dependencies=viewer_auth)
    def list_jobs(
        limit: int = 50,
        status: str | None = None,
        workspace: str | None = None,
    ) -> dict:
        if workspace is not None and workspace not in workspace_map:
            raise HTTPException(status_code=404, detail=f"unknown workspace: {workspace}")
        return {
            "jobs": store.list(limit=limit, status=status, workspace=workspace)
        }

    @app.get("/v1/jobs/{job_id}", dependencies=viewer_auth)
    def get_job(job_id: str) -> dict:
        job = store.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="job not found")
        return {"job": job}

    @app.post("/v1/jobs/{job_id}/cancel", dependencies=operator_auth)
    def cancel_job(job_id: str) -> dict:
        ok, message = store.cancel(job_id)
        structured_log("job.cancel", job_id=job_id, ok=ok, message=message)
        if not ok:
            code = 404 if message == "job not found" else 409
            raise HTTPException(status_code=code, detail=message)
        return {"job": store.get(job_id), "message": message}

    @app.get("/", response_class=HTMLResponse)
    def web_dashboard(request: Request):
        config, glossary, messages, _ledger, status_counts, manifest = _project_data(
            workspace
        )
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
        workspace_name = str(form.get("workspace") or "") or "default"
        if workspace_name not in workspace_map:
            return RedirectResponse(
                f"/web/jobs?error=unknown workspace: {workspace_name}", status_code=303
            )
        try:
            priority = int(str(form.get("priority") or "0"))
        except ValueError:
            priority = 0
        try:
            job = store.create(
                job_type,
                language=language,
                workspace=workspace_name,
                priority=priority,
            )
        except ValueError as exc:
            return RedirectResponse(f"/web/jobs?error={exc}", status_code=303)
        structured_log(
            "job.created",
            job_id=job["id"],
            type=job["type"],
            language=job.get("language"),
            workspace=workspace_name,
            priority=job.get("priority", 0),
        )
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
