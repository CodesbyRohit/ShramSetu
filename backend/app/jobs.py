"""Job discovery, the worker's opt-in interest, and a fictional employer's own listings.

A listing has no free text, so nobody can put a phone number or a name into one. An
employer learns only a reference and which of the job's trades the worker confirmed.
"""

import secrets
import uuid
from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import ledger, matching
from app.db import get_db
from app.errors import AppError
from app.extraction import MAX_DAILY_WAGE_PAISE
from app.models import Employer, Job, JobInterest, ProfileClaim, now
from app.security import Principal, audit, require_employer, require_worker

router = APIRouter(tags=["jobs"])
# Change this whenever the words shown before expressing interest change what is shared.
INTEREST_CONSENT_VERSION = "2026-12-31.1"
MAX_JOBS_PER_EMPLOYER = 50


def _one_of(allowed: tuple[str, ...]):
    def check(value: str) -> str:
        if value not in allowed:
            raise ValueError("not in the list")
        return value
    return AfterValidator(check)


Trade = Annotated[str, _one_of(matching.TRADES)]
Locality = Annotated[str, _one_of(matching.JOB_LOCALITIES)]
FilterLocality = Annotated[str, _one_of((matching.CITY, *matching.JOB_LOCALITIES))]
Pay = Annotated[int, Field(strict=True, gt=0, le=MAX_DAILY_WAGE_PAISE)]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchIn(In):
    """The worker's explicit choices for this search. Not stored."""

    trade: Trade | None = None
    locality: FilterLocality | None = None
    min_daily_pay_paise: Pay | None = None


class InterestIn(In):
    share: Literal[True]
    consent_version: str
    job_version: int = Field(strict=True)


class JobIn(In):
    skills: list[Trade] = Field(min_length=1, max_length=3)
    locality: Locality
    daily_pay_paise: Pay = Field(multiple_of=ledger.RATE_STEP_PAISE)
    starts_on: date
    duration_days: int = Field(strict=True, ge=1, le=180)


class JobOut(BaseModel):
    id: uuid.UUID
    version: int
    employer_name: str
    demo: bool
    skills: list[str]
    locality: str
    daily_pay_paise: int
    starts_on: date
    duration_days: int
    status: Literal["open", "closed", "ended"]


class InterestOut(BaseModel):
    job: JobOut
    reference: str
    shared_skills: list[str]
    expressed_at: datetime
    visible_to_employer: bool  # False once the job is closed, over, or changed


class MatchOut(BaseModel):
    job: JobOut
    matched_skills: list[str]
    locality_match: matching.LocalityMatch
    interest: InterestOut | None


class SearchOut(BaseModel):
    skills_used: list[str]
    skill_basis: Literal["profile", "chosen"]
    locality_used: str | None
    locality_basis: Literal["profile", "chosen"]
    missing: list[Literal["skills", "locality"]]
    results: list[MatchOut]
    localities: list[str]
    trades: list[str]
    consent_version: str


class EmployerInterestOut(BaseModel):
    reference: str
    shared_skills: list[str]
    expressed_at: datetime


class EmployerJobOut(JobOut):
    interests: list[EmployerInterestOut]


class EmployerJobsOut(BaseModel):
    jobs: list[EmployerJobOut]
    localities: list[str]
    trades: list[str]


def listing(job: Job) -> matching.Listing:
    return matching.Listing(
        job.id, tuple(job.skills), job.locality, job.daily_pay_paise, job.starts_on, job.duration_days,
        job.status == "open",
    )


def job_out(job: Job, employer: Employer) -> JobOut:
    status = job.status
    if status == "open" and listing(job).ends_on() < ledger.today():
        status = "ended"
    return JobOut(
        id=job.id, version=job.version, employer_name=employer.name, demo=employer.is_demo, skills=job.skills,
        locality=job.locality, daily_pay_paise=job.daily_pay_paise, starts_on=job.starts_on,
        duration_days=job.duration_days, status=status,
    )


def is_visible(interest: JobInterest, job: JobOut) -> bool:
    """The worker agreed to show interest in the job as it was. A changed job needs a new yes."""
    return interest.withdrawn_at is None and job.status == "open" and interest.job_version == job.version


def interest_out(interest: JobInterest, job: JobOut) -> InterestOut:
    return InterestOut(
        job=job, reference=interest.reference, shared_skills=interest.shared_skills,
        expressed_at=interest.consented_at, visible_to_employer=is_visible(interest, job),
    )


def confirmed(db: Session, worker_id: uuid.UUID) -> tuple[set[str], str | None]:
    """The only two profile facts matching reads: trades and place. Not name, pay or experience."""
    claims = dict(db.execute(select(ProfileClaim.field, ProfileClaim.value).where(
        ProfileClaim.worker_id == worker_id, ProfileClaim.superseded_at.is_(None),
        ProfileClaim.field.in_(("skills", "location")),
    )).all())
    skills = {s["code"] for s in claims.get("skills") or []} & set(matching.TRADES)
    return skills, matching.canonical_locality(claims.get("location"))


def my_interests(db: Session, worker_id: uuid.UUID) -> list[InterestOut]:
    rows = db.execute(
        select(JobInterest, Job, Employer).join(Job, JobInterest.job_id == Job.id)
        .join(Employer, Job.employer_id == Employer.id)
        .where(JobInterest.worker_id == worker_id, JobInterest.withdrawn_at.is_(None))
        .order_by(JobInterest.consented_at.desc(), JobInterest.id)
    ).all()
    return [interest_out(i, job_out(j, e)) for i, j, e in rows]


@router.post("/worker/jobs/search")
def search(body: SearchIn, who: Principal = Depends(require_worker), db: Session = Depends(get_db)) -> SearchOut:
    """POST so that a worker's choices never appear in a URL or a server's access log."""
    own_skills, own_locality = confirmed(db, who.id)
    skills = {body.trade} if body.trade else own_skills
    locality = body.locality or own_locality
    rows = {j.id: (j, e) for j, e in db.execute(
        select(Job, Employer).join(Employer, Job.employer_id == Employer.id).where(Job.status == "open")
    ).all()}
    found = matching.find(
        [listing(j) for j, _ in rows.values()], skills=skills, locality=locality, today=ledger.today(),
        only_locality=body.locality is not None, min_daily_pay_paise=body.min_daily_pay_paise,
    )
    interests = {i.job.id: i for i in my_interests(db, who.id)}
    missing = [name for name, value in (("skills", skills), ("locality", locality)) if not value]
    return SearchOut(
        skills_used=sorted(skills), skill_basis="chosen" if body.trade else "profile",
        locality_used=locality, locality_basis="chosen" if body.locality else "profile", missing=missing,
        results=[MatchOut(
            job=job_out(*rows[m.listing.id]), matched_skills=list(m.matched_skills), locality_match=m.locality,
            interest=interests.get(m.listing.id),
        ) for m in found],
        localities=[matching.CITY, *matching.JOB_LOCALITIES], trades=list(matching.TRADES),
        consent_version=INTEREST_CONSENT_VERSION,
    )


@router.get("/worker/interests")
def interests(who: Principal = Depends(require_worker), db: Session = Depends(get_db)) -> list[InterestOut]:
    """Every active interest, including closed or filtered-out jobs, so it can always be withdrawn."""
    return my_interests(db, who.id)


@router.post("/worker/jobs/{job_id}/interest", status_code=201)
def express_interest(
    job_id: uuid.UUID, body: InterestIn, response: Response,
    who: Principal = Depends(require_worker), db: Session = Depends(get_db),
) -> InterestOut:
    job = db.scalar(select(Job).where(Job.id == job_id).with_for_update())
    if job is None:
        raise AppError(404, "not_found", "Job not found.")
    out = job_out(job, db.get_one(Employer, job.employer_id))
    if out.status != "open":
        raise AppError(409, "job_closed", "This job is no longer open.")
    if body.job_version != job.version:
        raise AppError(409, "job_changed", "The job changed. Read it again.")
    if body.consent_version != INTEREST_CONSENT_VERSION:
        raise AppError(409, "consent_outdated", "The consent text changed. Show it again.")
    interest = db.scalar(select(JobInterest).where(JobInterest.job_id == job_id, JobInterest.worker_id == who.id))
    if interest and is_visible(interest, out):
        response.status_code = 200  # already said yes: nothing new is shared
        return interest_out(interest, out)
    interest = interest or JobInterest(job_id=job_id, worker_id=who.id)
    interest.reference = secrets.token_hex(3).upper()
    interest.shared_skills = sorted(confirmed(db, who.id)[0] & set(job.skills))
    interest.job_version, interest.consent_version = job.version, body.consent_version
    interest.consented_at, interest.withdrawn_at = now(), None
    db.add(interest)
    audit(db, who, who.id, "interest_expressed", job_id=str(job_id), consent_version=body.consent_version)
    db.commit()
    return interest_out(interest, out)


@router.delete("/worker/jobs/{job_id}/interest", status_code=204)
def withdraw_interest(job_id: uuid.UUID, who: Principal = Depends(require_worker), db: Session = Depends(get_db)):
    interest = db.scalar(select(JobInterest).where(
        JobInterest.job_id == job_id, JobInterest.worker_id == who.id,
    ).with_for_update())
    if interest is None:
        raise AppError(404, "not_found", "Nothing to withdraw.")
    if interest.withdrawn_at is None:
        interest.withdrawn_at = now()
        audit(db, who, who.id, "interest_withdrawn", job_id=str(job_id))
    db.commit()


# --- the employer's own listings ----------------------------------------------------------


def employer_job(db: Session, job: Job, employer: Employer, who: Principal) -> EmployerJobOut:
    out = job_out(job, employer)
    rows = db.scalars(select(JobInterest).where(JobInterest.job_id == job.id)
                      .order_by(JobInterest.consented_at, JobInterest.id)).all()
    seen = [i for i in rows if is_visible(i, out)]
    for i in seen:
        audit(db, who, i.worker_id, "interest_viewed", job_id=str(job.id))
    return EmployerJobOut(**out.model_dump(), interests=[EmployerInterestOut(
        reference=i.reference, shared_skills=i.shared_skills, expressed_at=i.consented_at) for i in seen])


def own_job(db: Session, who: Principal, job_id: uuid.UUID) -> Job:
    job = db.scalar(select(Job).where(Job.id == job_id, Job.employer_id == who.id).with_for_update())
    if job is None:
        raise AppError(404, "not_found", "Job not found.")
    return job


def check_dates(body: JobIn) -> None:
    today = ledger.today()
    if not (body.starts_on <= today + timedelta(days=90)
            and body.starts_on + timedelta(days=body.duration_days - 1) >= today):
        raise AppError(422, "invalid_request", "Work must not be over, and must start within 90 days.")


def values(body: JobIn) -> dict:
    return body.model_dump() | {"skills": sorted(set(body.skills))}


@router.get("/employer/jobs")
def own_jobs(who: Principal = Depends(require_employer), db: Session = Depends(get_db)) -> EmployerJobsOut:
    employer = db.get_one(Employer, who.id)
    rows = db.scalars(select(Job).where(Job.employer_id == who.id).order_by(Job.created_at.desc(), Job.id)).all()
    jobs = [employer_job(db, j, employer, who) for j in rows]
    db.commit()  # the audit rows
    return EmployerJobsOut(jobs=jobs, localities=list(matching.JOB_LOCALITIES), trades=list(matching.TRADES))


@router.post("/employer/jobs", status_code=201)
def create_job(body: JobIn, who: Principal = Depends(require_employer), db: Session = Depends(get_db)) -> JobOut:
    check_dates(body)
    if db.scalar(select(func.count()).select_from(Job).where(Job.employer_id == who.id)) >= MAX_JOBS_PER_EMPLOYER:
        raise AppError(409, "too_many", "Too many listings.")
    job = Job(id=uuid.uuid4(), employer_id=who.id, **values(body))
    db.add(job)
    db.commit()
    return job_out(job, db.get_one(Employer, who.id))


@router.put("/employer/jobs/{job_id}")
def edit_job(
    job_id: uuid.UUID, body: JobIn, who: Principal = Depends(require_employer), db: Session = Depends(get_db),
) -> JobOut:
    job = own_job(db, who, job_id)
    if job.status != "open":
        raise AppError(409, "job_closed", "A closed job cannot be edited.")
    check_dates(body)
    changed = {k: v for k, v in values(body).items() if getattr(job, k) != v}
    if changed:
        for key, value in changed.items():
            setattr(job, key, value)
        job.version += 1  # hides earlier interest until the worker says yes again
    db.commit()
    return job_out(job, db.get_one(Employer, who.id))


@router.post("/employer/jobs/{job_id}/close")
def close_job(job_id: uuid.UUID, who: Principal = Depends(require_employer), db: Session = Depends(get_db)) -> JobOut:
    job = own_job(db, who, job_id)
    job.status = "closed"
    db.commit()
    return job_out(job, db.get_one(Employer, who.id))
