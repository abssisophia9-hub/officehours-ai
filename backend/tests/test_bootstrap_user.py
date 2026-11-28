"""Real logins only. Demo mode stays off for this test and is restored after it."""

import os
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["OFFICEHOURS_CLUSTERING_BACKEND"] = "lexical"

from app.database.session import Base, SessionLocal, engine
from app.models.auth import Course, CourseMembership, User
from app.services.auth_service import verify_password
from app.services.demo_mode import demo_mode
from scripts.bootstrap_user import ACCOUNTS, COURSES, IT_COMMAND, TERM, main

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bootstrap_user.py"


def setup_function():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def test_script_does_not_seed_demo_accounts():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "ensure_demo_accounts" not in text
    assert "seed_ml_demo" not in text
    assert "OFFICEHOURS_DEMO" not in text


def test_bootstrap_creates_both_people_and_roles_with_demo_off(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("OFFICEHOURS_DEMO", "false")
    upload = tmp_path / "peer_notes"
    monkeypatch.setattr("app.services.peer_notes_service.STORAGE_ROOT", upload)

    def refuse_demo_seed(*_args, **_kwargs):
        raise AssertionError("demo seed must not run")

    monkeypatch.setattr(
        "app.services.demo_accounts.ensure_demo_accounts",
        refuse_demo_seed,
    )
    monkeypatch.setattr(
        "app.services.ml_demo_seed.seed_ml_demo",
        refuse_demo_seed,
    )

    assert main([]) == 0
    captured = capsys.readouterr()
    assert demo_mode() is False
    assert os.environ["OFFICEHOURS_DEMO"] == "false"
    assert IT_COMMAND in captured.out
    assert upload.is_dir()
    assert os.access(upload, os.W_OK)
    assert f"upload directory: {upload}" in captured.out

    db = SessionLocal()
    try:
        users = {user.email: user for user in db.query(User).all()}
        assert set(users) == {spec["email"] for spec in ACCOUNTS}
        courses = {
            (course.code, course.term): course
            for course in db.query(Course).all()
        }
        assert set(courses) == {(code, TERM) for code in COURSES}
        for spec in ACCOUNTS:
            user = users[spec["email"]]
            assert user.display_name == spec["display_name"]
            assert verify_password(spec["password"], user.password_hash)
            assert spec["password"] in captured.out
            assert spec["email"] in captured.out
            for code, role in spec["roles"]:
                membership = (
                    db.query(CourseMembership)
                    .filter(
                        CourseMembership.user_id == user.id,
                        CourseMembership.course_id == courses[(code, TERM)].id,
                    )
                    .one()
                )
                assert membership.role == role
                assert f"{role} {code}" in captured.out
        assert db.query(CourseMembership).count() == 3
    finally:
        db.close()

    assert main([]) == 0
    db = SessionLocal()
    try:
        assert db.query(User).count() == 2
        assert db.query(Course).count() == 2
        assert db.query(CourseMembership).count() == 3
    finally:
        db.close()
