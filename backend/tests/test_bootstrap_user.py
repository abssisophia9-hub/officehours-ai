"""One real login, with demo mode off and no demo catalog."""

import os
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["OFFICEHOURS_CLUSTERING_BACKEND"] = "lexical"
os.environ["OFFICEHOURS_DEMO"] = "false"

from app.database.session import Base, SessionLocal, engine
from app.models.auth import Course, CourseMembership, User
from app.services.auth_service import verify_password
from app.services.demo_mode import demo_mode
from scripts.bootstrap_user import (
    COURSE_CODE,
    COURSE_TERM,
    EMAIL,
    IT_COMMAND,
    ROLE,
    bootstrap_user,
    main,
)

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bootstrap_user.py"
PASSWORD = "bootstrap-test-pass"


def setup_function():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    os.environ["OFFICEHOURS_DEMO"] = "false"


def test_script_does_not_reference_demo_seed():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "ensure_demo_accounts" not in text
    assert "seed_ml_demo" not in text
    assert "OFFICEHOURS_DEMO" not in text


def test_bootstrap_creates_abssi_and_one_enrollment(capsys, monkeypatch):
    monkeypatch.setenv("OFFICEHOURS_DEMO", "false")

    def refuse_demo_seed(*_args, **_kwargs):
        raise AssertionError("demo seed must not run")

    monkeypatch.setattr(
        "app.services.demo_accounts.ensure_demo_accounts",
        refuse_demo_seed,
        raising=False,
    )
    monkeypatch.setattr(
        "app.services.ml_demo_seed.seed_ml_demo",
        refuse_demo_seed,
        raising=False,
    )

    assert main(["--password", PASSWORD]) == 0
    captured = capsys.readouterr()
    assert PASSWORD not in captured.out
    assert PASSWORD not in captured.err
    assert IT_COMMAND in captured.out
    assert demo_mode() is False
    assert os.environ["OFFICEHOURS_DEMO"] == "false"

    db = SessionLocal()
    try:
        users = db.query(User).all()
        assert [user.email for user in users] == [EMAIL]
        assert verify_password(PASSWORD, users[0].password_hash)
        assert users[0].password_hash != PASSWORD
        courses = db.query(Course).all()
        assert len(courses) == 1
        assert courses[0].code == COURSE_CODE
        assert courses[0].term == COURSE_TERM
        memberships = db.query(CourseMembership).all()
        assert len(memberships) == 1
        assert memberships[0].user_id == users[0].id
        assert memberships[0].course_id == courses[0].id
        assert memberships[0].role == ROLE
    finally:
        db.close()

    assert bootstrap_user(PASSWORD) == "updated"
    db = SessionLocal()
    try:
        assert db.query(User).count() == 1
        assert db.query(Course).count() == 1
        assert db.query(CourseMembership).count() == 1
    finally:
        db.close()


def test_password_from_env_is_not_printed(capsys, monkeypatch):
    monkeypatch.setenv("OFFICEHOURS_DEMO", "false")
    monkeypatch.setenv("OFFICEHOURS_BOOTSTRAP_PASSWORD", "env-secret-pass")
    assert main([]) == 0
    captured = capsys.readouterr()
    assert "env-secret-pass" not in captured.out
    assert "env-secret-pass" not in captured.err
    assert IT_COMMAND in captured.out
    db = SessionLocal()
    try:
        user = db.query(User).one()
        assert user.email == EMAIL
        assert verify_password("env-secret-pass", user.password_hash)
        assert db.query(CourseMembership).count() == 1
    finally:
        db.close()


def test_missing_password_prints_the_command_and_creates_nothing(capsys, monkeypatch):
    monkeypatch.delenv("OFFICEHOURS_BOOTSTRAP_PASSWORD", raising=False)
    assert main([]) == 2
    captured = capsys.readouterr()
    assert captured.out.strip() == IT_COMMAND
    db = SessionLocal()
    try:
        assert db.query(User).count() == 0
    finally:
        db.close()
