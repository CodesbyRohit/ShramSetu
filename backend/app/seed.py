"""Create the synthetic demo employer. Usage: python -m app.seed

Uses DEMO_EMPLOYER_CODE if set, otherwise makes a random access code. The code is
printed once and only its hash is stored.
"""

import os
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_engine
from app.demo_jobs import seed_jobs
from app.models import Employer
from app.security import digest

NAME = "डेमो बिल्डर्स (Demo Builders, synthetic)"


def seed(db: Session, code: str | None = None) -> str:
    code = code or secrets.token_urlsafe(12)
    if len(code) < 16:
        raise SystemExit("DEMO_EMPLOYER_CODE must be at least 16 characters")
    employer = db.scalar(select(Employer).where(Employer.name == NAME)) or Employer(name=NAME, is_demo=True)
    employer.access_code_hash = digest(code)
    db.add(employer)
    db.flush()
    seed_jobs(db, employer)
    db.commit()
    return code


if __name__ == "__main__":
    with Session(get_engine()) as session:
        print("Demo employer access code:", seed(session, os.environ.get("DEMO_EMPLOYER_CODE")))
