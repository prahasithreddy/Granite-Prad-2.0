from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from app.api.dependencies import DB, CurrentUser, Editor
from app.api.schemas import DiscoveryInput
from app.core.security import future
from app.models import DiscoveryRun, SystemConfig
from app.providers.discovery import get_providers
from app.services.discovery import create_run, run_dict

router = APIRouter(prefix="/discovery", tags=["product discovery"])


@router.get("/provider")
def provider(request: Request, db: DB, user: CurrentUser):
    heartbeat = db.get(SystemConfig, "worker_heartbeat")
    providers = get_providers()
    return {"name": " then ".join(p.name for p in providers),
            "enabled": request.app.state.settings.discovery_enabled,
            "requires_key": False, "terms_url": providers[0].terms_url,
            "sources": [{"name": p.name, "terms_url": p.terms_url} for p in providers],
            "limitations": "Free public search is best-effort. If one source presents an access challenge the next free source is tried automatically; no CAPTCHA bypass or paid fallback. Target market is not verified company location.",
            "worker_status": "running" if heartbeat and heartbeat.updated_at > future(seconds=-120) else "offline"}


@router.get("/runs")
def runs(db: DB, user: CurrentUser):
    return [run_dict(db, run) for run in db.scalars(select(DiscoveryRun).order_by(DiscoveryRun.created_at.desc()).limit(30))]


@router.post("/runs", status_code=202)
def start(payload: DiscoveryInput, request: Request, db: DB, user: Editor):
    run = create_run(db, payload, user, request.app.state.settings)
    return run_dict(db, run, detailed=True)


@router.get("/runs/{run_id}")
def get_run(run_id: str, db: DB, user: CurrentUser):
    run = db.get(DiscoveryRun, run_id)
    if not run:
        raise HTTPException(404, "Discovery run not found.")
    return run_dict(db, run, detailed=True)