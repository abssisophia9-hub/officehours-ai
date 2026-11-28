"""Create one real AUI login and one course enrollment.

This does not seed demo accounts. From ``backend/``:

    OFFICEHOURS_BOOTSTRAP_PASSWORD='<password>' venv/bin/python scripts/bootstrap_user.py

The password is read from ``--password`` or ``OFFICEHOURS_BOOTSTRAP_PASSWORD``.
It is never printed. Login looks up the lowercased address ``s.abssi@aui.ma``.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DATABASE_URL", "sqlite:///./officehours.db")
os.environ.setdefault("OFFICEHOURS_CLUSTERING_BACKEND", "lexical")

from app.database.session import Base, SessionLocal, engine
from app.models.auth import Course, CourseMembership, User
from app.services.auth_service import hash_password

EMAIL = "s.abssi@aui.ma"
DISPLAY_NAME = "S. Abssi"
COURSE_CODE = "CSC 3374"
COURSE_TITLE = "Adv. Distributed Programming Paradigms"
COURSE_TERM = "Spring 2026"
ROLE = "student"
IT_COMMAND = (
    "OFFICEHOURS_BOOTSTRAP_PASSWORD='<password>' "
    "venv/bin/python scripts/bootstrap_user.py"
)
MIN_PASSWORD_LENGTH = 8


def bootstrap_user(password: str) -> str:
    """Insert S.Abssi@aui.ma and one course enrollment. Returns ``created`` or ``updated``."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == EMAIL).one_or_none()
        created = user is None
        if user is None:
            user = User(
                email=EMAIL,
                password_hash=hash_password(password),
                display_name=DISPLAY_NAME,
                is_active=True,
            )
            db.add(user)
            db.flush()
        else:
            user.password_hash = hash_password(password)
            user.display_name = DISPLAY_NAME
            user.is_active = True
            db.add(user)

        course = (
            db.query(Course)
            .filter(Course.code == COURSE_CODE, Course.term == COURSE_TERM)
            .one_or_none()
        )
        if course is None:
            course = Course(
                code=COURSE_CODE,
                title=COURSE_TITLE,
                term=COURSE_TERM,
                is_active=True,
            )
            db.add(course)
            db.flush()

        membership = (
            db.query(CourseMembership)
            .filter(
                CourseMembership.course_id == course.id,
                CourseMembership.user_id == user.id,
            )
            .one_or_none()
        )
        if membership is None:
            db.add(
                CourseMembership(
                    course_id=course.id,
                    user_id=user.id,
                    role=ROLE,
                )
            )
        db.commit()
        return "created" if created else "updated"
    finally:
        db.close()


def _password_from(args: argparse.Namespace) -> str:
    if args.password is not None:
        return args.password
    return os.environ.get("OFFICEHOURS_BOOTSTRAP_PASSWORD", "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Create S.Abssi@aui.ma and one CSC 3374 enrollment. "
            "Does not seed demo accounts."
        ),
        epilog=f"From backend/:\n  {IT_COMMAND}",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--password",
        default=None,
        help="Account password. Defaults to OFFICEHOURS_BOOTSTRAP_PASSWORD. Never printed.",
    )
    args = parser.parse_args(argv)
    password = _password_from(args)
    if not password:
        print(IT_COMMAND)
        return 2
    try:
        status = bootstrap_user(password)
    except ValueError as exc:
        print(exc)
        print(IT_COMMAND)
        return 2
    print(f"{status} {EMAIL} enrolled in {COURSE_CODE} as {ROLE}.")
    print(IT_COMMAND)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
