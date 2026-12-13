from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select, text

from app.api.dependencies import DB, CurrentUser, Editor
from app.api.schemas import JobInput
from app.models import Job
from app.providers.web import CollectionError, validate_url
from app.services.audit import audit
from app.services.buyers import columns

router = APIRouter(prefix="/jobs", tags=["collection jobs"])


def job_dict(job):
    return {k: v for k, v in columns(job).items() if k not in {"lease_token", "actor_id", "raw_record_id"}}


@router.get("")
def list_jobs(db: DB, user: CurrentUser):
    return [job_dict(j) for j in db.scalars(select(Job).order_by(Job.created_at.desc()).limit(100))]


@router.post("", status_code=202)
def create_job(payload: JobInput, db: DB, user: Editor):
    try:
        url = validate_url(payload.url)
    except CollectionError as exc:
        raise HTTPException(422, str(exc)) from None
    db.commit()
    db.execute(text("BEGIN IMMEDIATE"))
    existing = db.scalar(select(Job).where(Job.url == url, Job.country == payload.country,
                                           Job.status.in_(["queued", "running"])))
    if existing:
        db.commit()
        return job_dict(existing)
    pending = db.scalar(select(func.count()).select_from(Job).where(Job.status.in_(["queued", "running"])))
    if pending >= 100:
        db.rollback()
        raise HTTPException(429, "Local queue limit reached. Finish existing jobs before adding more.")
    job = Job(url=url, country=payload.country, actor_id=user.id)
    db.add(job)
    db.flush()
    audit(db, user.id, "collection.terms_confirmed_and_queued", "job", job.id)
    db.commit()
    return job_dict(job)