"""HTTP API for the configuration UI. Run: ``uvicorn app.main:app --port 8077``."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from . import store
from .engine.live import live_request
from .engine.mapping import MappingError
from .engine.merge import describe_differences, effective_profile
from .engine.preview import build_request, map_status, mapping_rows, status_inputs

app = FastAPI(title="ERP configuration POC")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5177", "http://127.0.0.1:5177"],
    allow_methods=["GET", "PUT", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(store.Invalid)
def _invalid(_request: Any, exc: store.Invalid) -> JSONResponse:
    return JSONResponse(status_code=422, content={"issues": exc.issues})


@app.exception_handler(store.NotFound)
def _not_found(_request: Any, exc: store.NotFound) -> JSONResponse:
    return JSONResponse(status_code=404, content={"issues": [f"'{exc}' was not found"]})


@app.exception_handler(store.Conflict)
def _conflict(_request: Any, exc: store.Conflict) -> JSONResponse:
    return JSONResponse(status_code=409, content={"issues": [str(exc)]})


def _dump(model: BaseModel) -> dict[str, Any]:
    return model.model_dump(exclude_defaults=True)


# ---- ERP profiles ------------------------------------------------------------------------


@app.get("/api/profiles")
def list_profiles() -> list[dict[str, Any]]:
    instances = store.list_instances()
    return [
        {
            "erp_type": p.erp_type,
            "name": p.name,
            "api_style": p.api_style,
            "allowed_login_methods": p.auth.allowed_methods,
            "operations": list(p.operations),
            "instances": sum(1 for i in instances if i.erp_type == p.erp_type),
        }
        for p in store.list_profiles()
    ]


@app.get("/api/profiles/{code}")
def get_profile(code: str) -> dict[str, Any]:
    return _dump(store.get_profile(code))


@app.put("/api/profiles/{code}")
def save_profile(code: str, body: dict[str, Any]) -> dict[str, Any]:
    if str(body.get("erp_type", "")).upper() != code.upper():
        raise store.Invalid(["erp_type in the JSON must match the profile being saved"])
    return _dump(store.save_profile(body))


@app.post("/api/profiles/validate")
def validate_profile(body: dict[str, Any]) -> dict[str, Any]:
    store.parse_profile(body)
    return {"issues": []}


class NewProfile(BaseModel):
    erp_type: str
    name: str
    copy_from: str | None = None


@app.post("/api/profiles/draft")
def draft_profile(body: NewProfile) -> dict[str, Any]:
    """A starting point for a new ERP type: a blank skeleton or a copy. Not saved yet."""
    code = body.erp_type.strip().upper()
    if not body.name.strip():
        raise store.Invalid(["name: give the ERP type a name"])
    if body.copy_from:
        return store.copy_profile(body.copy_from, code, body.name.strip())
    return store.profile_template(code, body.name.strip())


@app.post("/api/profiles", status_code=201)
def create_profile(body: dict[str, Any]) -> dict[str, Any]:
    return _dump(store.create_profile(body))


@app.delete("/api/profiles/{code}", status_code=204, response_class=Response)
def delete_profile(code: str) -> Response:
    store.delete_profile(code)
    return Response(status_code=204)


@app.get("/api/profiles/{code}/instance-form")
def instance_form(code: str) -> dict[str, Any]:
    return store.instance_form(code)


# ---- ERP instances -----------------------------------------------------------------------


@app.get("/api/instances")
def list_instances() -> list[dict[str, Any]]:
    return [
        {
            "instance_id": i.instance_id,
            "label": i.label,
            "erp_type": i.erp_type,
            "auth_method": i.auth_method,
            "differences": len(describe_differences(i.override)),
        }
        for i in store.list_instances()
    ]


@app.get("/api/instances/{instance_id}")
def get_instance(instance_id: str) -> dict[str, Any]:
    instance = store.get_instance(instance_id)
    return {
        "instance": _dump(instance),
        "differences": describe_differences(instance.override),
    }


@app.put("/api/instances/{instance_id}")
def save_instance(instance_id: str, body: dict[str, Any]) -> dict[str, Any]:
    if body.get("instance_id") != instance_id:
        raise store.Invalid(["instance_id in the JSON must match the instance being saved"])
    return _dump(store.save_instance(body))


@app.post("/api/instances/validate")
def validate_instance(body: dict[str, Any]) -> dict[str, Any]:
    store.parse_instance(body)
    return {"issues": []}


@app.post("/api/instances", status_code=201)
def create_instance(body: dict[str, Any]) -> dict[str, Any]:
    return _dump(store.create_instance(body))


@app.delete("/api/instances/{instance_id}", status_code=204, response_class=Response)
def delete_instance(instance_id: str) -> Response:
    store.delete_instance(instance_id)
    return Response(status_code=204)


@app.get("/api/instances/{instance_id}/effective")
def effective(instance_id: str) -> dict[str, Any]:
    instance = store.get_instance(instance_id)
    return _dump(effective_profile(store.get_profile(instance.erp_type), instance))


# ---- dry run and status test -------------------------------------------------------------


class DryRun(BaseModel):
    instance: dict[str, Any]
    order: dict[str, Any]


class StatusTest(BaseModel):
    instance: dict[str, Any]
    fields: dict[str, str]


@app.get("/api/sample-order")
def sample_order() -> dict[str, Any]:
    return store.sample_order()


@app.post("/api/dry-run")
def dry_run(body: DryRun) -> dict[str, Any]:
    """Uses the instance as sent (possibly unsaved), so the UI can preview edits."""
    instance = store.parse_instance(body.instance)
    profile = store.get_profile(instance.erp_type)
    try:
        request = build_request(profile, instance, body.order, today=date.today().isoformat())
    except MappingError as exc:
        return {
            "ok": False,
            "error": str(exc),
            "rows": mapping_rows(profile, instance, None),
            "differences": describe_differences(instance.override),
        }
    return {
        "ok": True,
        "request": request,
        "rows": mapping_rows(profile, instance, request["body"]),
        "differences": describe_differences(instance.override),
    }


class InstancePreview(BaseModel):
    instance: dict[str, Any]
    operation: str = "submit"
    order: dict[str, Any] | None = None


class ProfilePreview(BaseModel):
    profile: dict[str, Any]
    operation: str = "submit"
    order: dict[str, Any] | None = None


@app.post("/api/preview/instance")
def preview_instance(body: InstancePreview) -> dict[str, Any]:
    """Live preview for the instance form: works on a half-filled, unsaved instance."""
    profile = store.get_profile(str(body.instance.get("erp_type", "")))
    order = body.order or store.sample_order()
    return live_request(
        profile, body.instance, order, operation=body.operation, today=date.today().isoformat()
    )


@app.post("/api/preview/profile")
def preview_profile(body: ProfilePreview) -> dict[str, Any]:
    """Live preview for the ERP type form, against an example instance with default settings."""
    try:
        profile = store.parse_profile(body.profile)
    except store.Invalid as exc:
        return {"operation": body.operation, "available": False, "issues": exc.issues}
    example = {"base_url": "https://erp.example.com", "auth_method": profile.auth.default}
    return live_request(
        profile,
        example,
        body.order or store.sample_order(),
        operation=body.operation,
        today=date.today().isoformat(),
        sample_lookups=True,
        check_instance=False,
    )


@app.post("/api/status-test")
def status_test(body: StatusTest) -> dict[str, Any]:
    instance = store.parse_instance(body.instance)
    profile = store.get_profile(instance.erp_type)
    if not body.fields:
        raise HTTPException(status_code=422, detail="give at least one ERP status value")
    return {
        "inputs": status_inputs(profile, instance),
        "result": map_status(profile, instance, body.fields),
        "rules": [r.model_dump() for r in effective_profile(profile, instance).status_rules],
    }
