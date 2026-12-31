"""Synthetic listings around Mumbai. Invented employers, pay and dates: not market data."""

import secrets
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import ledger
from app.models import Employer, Job
from app.security import digest

HOME = "डेमो होम सर्विसेज़ (Demo Home Services, synthetic)"
WORKS = "डेमो इंटीरियर्स (Demo Interiors, synthetic)"

# employer (None = the sign-in demo employer), trades, locality, rupees a day, starts in, days
LISTINGS = [
    (None, ["mason", "plasterer"], "अंधेरी", 900, 3, 20),
    (None, ["mason", "tiler"], "ठाणे", 950, 5, 30),
    (None, ["helper"], "कुर्ला", 600, 2, 15),
    (None, ["painter"], "घाटकोपर", 850, 4, 10),
    (WORKS, ["carpenter"], "बांद्रा", 1100, 7, 25),
    (WORKS, ["electrician"], "मालाड", 1000, 1, 12),
    (WORKS, ["plumber"], "बोरीवली", 950, 6, 8),
    (WORKS, ["mason"], "नवी मुंबई", 900, 10, 45),
    (WORKS, ["tiler", "plasterer"], "दादर", 800, 3, 14),
    (HOME, ["cook"], "अंधेरी", 700, 1, 60),
    (HOME, ["cleaner", "cook"], "अंधेरी", 650, 2, 90),
    (HOME, ["cleaner"], "धारावी", 550, 2, 30),
    (HOME, ["driver"], "पनवेल", 900, 8, 30),
    (HOME, ["gardener"], "कल्याण", 600, 5, 20),
]


def _employer(db: Session, name: str) -> Employer:
    """A name only: the access code is random and never shown, so nobody can sign in."""
    found = db.scalar(select(Employer).where(Employer.name == name))
    if found is None:
        found = Employer(id=uuid.uuid4(), name=name, access_code_hash=digest(secrets.token_urlsafe(32)), is_demo=True)
        db.add(found)
        db.flush()
    return found


def seed_jobs(db: Session, demo: Employer) -> None:
    """Safe to run again: adds what is missing and moves finished demo dates forward."""
    today = ledger.today()
    for index, (name, skills, locality, rupees, starts_in, days) in enumerate(LISTINGS):
        job_id = uuid.uuid5(uuid.NAMESPACE_URL, f"shramsetu-demo-job-{index}")
        job = db.get(Job, job_id)
        starts_on = today + timedelta(days=starts_in)
        if job is None:
            employer = demo if name is None else _employer(db, name)
            db.add(Job(
                id=job_id, employer_id=employer.id, skills=sorted(skills), locality=locality,
                daily_pay_paise=rupees * 100, starts_on=starts_on, duration_days=days,
            ))
        elif job.starts_on + timedelta(days=job.duration_days - 1) < today:
            job.starts_on, job.version = starts_on, job.version + 1
