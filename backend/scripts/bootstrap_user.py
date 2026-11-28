"""Create two real AUI logins and their course enrollments.

Does not seed demo accounts. From ``backend/``:

    venv/bin/python scripts/bootstrap_user.py

Login stores the lowercased addresses. Passwords are printed because the
operator asked for them in the terminal. Peer-note files use the same
directory as ``peer_notes_service.STORAGE_ROOT`` (``backend/data/peer_notes``).
Professor course-material uploads are extracted into the database and do not
use a separate folder.
"""

from __future__ import annotations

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

TERM = "Spring 2026"
COURSES = {
    "CSC 3374": "Adv. Distributed Programming Paradigms",
    "CSC 3326": "Database Systems",
}
# Fixed so IT can sign in after one run. Printed below; not read from the environment.
ACCOUNTS = (
    {
        "email": "s.abssi@aui.ma",
        "display_name": "Sophia Abssi",
        "password": "Sophia-Abssi-1",
        "roles": (
            ("CSC 3374", "student"),
            ("CSC 3326", "ta"),
        ),
    },
    {
        "email": "o.hourrane@aui.ma",
        "display_name": "Dr. Oumaima Hourrane",
        "password": "Hourrane-Office-1",
        "roles": (("CSC 3374", "professor"),),
    },
)
IT_COMMAND = "venv/bin/python scripts/bootstrap_user.py"


def ensure_upload_dir() -> Path:
    """Create the peer-notes upload directory and make it writable."""
    from app.services.peer_notes_service import STORAGE_ROOT

    path = Path(STORAGE_ROOT)
    path.mkdir(parents=True, exist_ok=True)
    os.chmod(path, 0o775)
    return path


def _course(db, code: str) -> Course:
    course = (
        db.query(Course)
        .filter(Course.code == code, Course.term == TERM)
        .one_or_none()
    )
    if course is None:
        course = Course(
            code=code,
            title=COURSES[code],
            term=TERM,
            is_active=True,
        )
        db.add(course)
        db.flush()
    return course


def _enroll(db, user: User, course: Course, role: str) -> None:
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
                role=role,
            )
        )
    elif membership.role != role:
        membership.role = role
        db.add(membership)


def bootstrap_users() -> list[str]:
    """Insert the two real logins and enrollments. Returns the lines to print."""
    Base.metadata.create_all(bind=engine)
    upload_dir = ensure_upload_dir()
    lines: list[str] = []
    db = SessionLocal()
    try:
        for spec in ACCOUNTS:
            user = db.query(User).filter(User.email == spec["email"]).one_or_none()
            if user is None:
                user = User(
                    email=spec["email"],
                    password_hash=hash_password(spec["password"]),
                    display_name=spec["display_name"],
                    is_active=True,
                )
                db.add(user)
                db.flush()
            else:
                user.password_hash = hash_password(spec["password"])
                user.display_name = spec["display_name"]
                user.is_active = True
                db.add(user)
            role_bits = []
            for code, role in spec["roles"]:
                course = _course(db, code)
                _enroll(db, user, course, role)
                role_bits.append(f"{role} {code} {course.title} ({TERM})")
            lines.append(
                f"{spec['email']} | {spec['display_name']} | {spec['password']} | "
                + "; ".join(role_bits)
            )
        db.commit()
    finally:
        db.close()
    lines.append(f"upload directory: {upload_dir}")
    return lines


def main(argv: list[str] | None = None) -> int:
    del argv
    for line in bootstrap_users():
        print(line)
    print(IT_COMMAND)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
