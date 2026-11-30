"""Safety tests for the demo seeder. They use only a local ``*_demoseed_test`` database and never a remote server."""
import json
import os
import pathlib
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import bcrypt
import pytest
from fastapi.testclient import TestClient
from pymongo.errors import ServerSelectionTimeoutError

from app.config.database import DatabaseManager
from app.main import app
from app.utils.rate_limiter import auth_login_limiter
from scripts import seed_demo_data as seed

BACKEND = pathlib.Path(__file__).resolve().parents[1]
LOCAL = "mongodb://127.0.0.1:27017"
REMOTE = "mongodb+srv://demo_user:not-a-real-password@cluster0.example.net/"
GOOD = {"ENVIRONMENT": "staging", "DATABASE_NAME": "mediconnect_demo", "MONGODB_URI": LOCAL}
NAME = os.environ["DATABASE_NAME"][: -len("_test")] + "_demoseed_test"


@pytest.fixture
def demo_db():
    client = DatabaseManager.get_client()
    assert NAME.endswith("_demoseed_test")
    client.drop_database(NAME)  # this module's own local database (conftest guarantees a local server)
    yield client[NAME]
    client.drop_database(NAME)


@pytest.fixture
def no_connection(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the seeder must refuse before it connects")
    monkeypatch.setattr(seed, "MongoClient", refuse)


def _run(db, path, **kwargs):
    return seed.seed_database(db, path, expected_name=NAME, **kwargs)


def _snapshot(db):
    return {name: sorted(map(repr, db[name].find())) for name in sorted(db.list_collection_names())}


@pytest.mark.parametrize("change", [
    {"ENVIRONMENT": None}, {"ENVIRONMENT": "production"}, {"ENVIRONMENT": "development"}, {"ENVIRONMENT": "Staging"},
    {"DATABASE_NAME": None}, {"DATABASE_NAME": "mediconnect"}, {"DATABASE_NAME": "mediconnect_demo2"},
    {"MONGODB_URI": None}, {"MONGODB_URI": "not-a-uri"}, {"MONGODB_URI": LOCAL + "/mediconnect"},
    {"MONGODB_URI": REMOTE}, {"ALLOW_REMOTE_DATABASE": "true"}, {"CI": "true"}, {"GITHUB_ACTIONS": "true"},
    {"RENDER": "true"}, {"VERCEL": "1"},
])
def test_wrong_environment_is_refused_before_connecting(no_connection, tmp_path, capsys, change):
    env = {k: v for k, v in {**GOOD, **change}.items() if v is not None}
    target = tmp_path / "credentials.json"
    assert seed.main(["--seed-once", "mediconnect_demo", "--credentials-file", str(target)], env) == 2
    printed = "".join(capsys.readouterr())
    assert "not-a-real-password" not in printed and "example.net" not in printed
    assert not target.exists()


@pytest.mark.parametrize("flag", [[], ["--seed-once", "mediconnect"]])
def test_the_explicit_one_time_flag_is_required(no_connection, tmp_path, flag):
    assert seed.main([*flag, "--credentials-file", str(tmp_path / "c.json")], GOOD) == 2


def test_remote_database_needs_approval_tls_and_no_other_database():
    def check(uri, approved=True):
        return seed.check_environment({**GOOD, "MONGODB_URI": uri}, "mediconnect_demo", approved)

    assert check(REMOTE) == REMOTE
    assert check(REMOTE + "mediconnect_demo?retryWrites=true&w=majority")
    plain = "mongodb://u:p@db.example.net:27017/"
    assert check(plain + "?tls=true")
    for uri, approved in ((REMOTE, False), (plain + "?tls=true", False), (plain, True), (plain + "?tls=false", True),
                          (REMOTE + "?tls=false", True), (REMOTE + "?tlsAllowInvalidCertificates=true", True),
                          (REMOTE + "?tlsInsecure=true", True), (REMOTE + "other_database", True),
                          ("mongodb://localhost.example.net:27017/", False),
                          ("mongodb://127.0.0.1:27017,db.example.net:27017/", False)):
        with pytest.raises(seed.SeedRefused) as refused:
            check(uri, approved)
        assert "example.net" not in str(refused.value)


def test_credentials_file_must_be_private_and_outside_git(tmp_path):
    (tmp_path / "other" / ".git").mkdir(parents=True)
    for bad in ("relative.json", str(seed.REPOSITORY / "credentials.json"), str(BACKEND / "uat.env"),
                str(tmp_path / "other" / "c.json"), str(tmp_path / "missing" / "c.json")):
        with pytest.raises(seed.SeedRefused):
            seed.credentials_path(bad)
    assert seed.credentials_path(str(tmp_path / "c.json")) == (tmp_path / "c.json").resolve()


def test_seeds_only_synthetic_data_with_different_random_passwords(demo_db, tmp_path):
    path = tmp_path / "credentials.json"
    result = _run(demo_db, path)
    assert result == {"alreadyComplete": False, "created": 6 + 3 + 2 * 14 * 2}
    # Nothing that could cause a message, payment or AI call is created.
    assert set(demo_db.list_collection_names()) == {"users", "doctor_profiles", "doctor_availabilities", "demo_seed_runs"}
    users = list(demo_db["users"].find())
    assert all(u["email"].endswith("@example.com") and u["phone"] is None and u["syntheticDemo"] for u in users)
    assert sorted(u["role"] for u in users) == ["ADMIN", "DOCTOR", "DOCTOR", "DOCTOR", "PATIENT", "PATIENT"]

    passwords = json.loads(path.read_text(encoding="utf-8"))["accounts"]
    assert len(set(passwords.values())) == 6 and all(len(p) >= 24 for p in passwords.values())
    assert all(bcrypt.checkpw(passwords[u["email"]].encode(), u["passwordHash"].encode()) for u in users)
    stored = repr(_snapshot(demo_db))
    assert not any(p in stored for p in passwords.values())
    if os.name == "posix":
        assert path.stat().st_mode & 0o077 == 0


def test_a_completed_seed_never_changes_anything_again(demo_db, tmp_path):
    _run(demo_db, tmp_path / "first.json")
    demo_db["users"].update_one({"email": "demo.patient.one@example.com"}, {"$set": {"fullName": "Changed later"}})
    before = _snapshot(demo_db)
    later = datetime.now(timezone.utc) + timedelta(days=30)
    for path in (tmp_path / "first.json", tmp_path / "second.json"):
        assert _run(demo_db, path, now=later) == {"alreadyComplete": True, "created": 0}
    assert _snapshot(demo_db) == before
    assert not (tmp_path / "second.json").exists()


def test_an_interrupted_seed_continues_without_duplicates_or_new_passwords(demo_db, tmp_path, monkeypatch):
    path, real, calls = tmp_path / "credentials.json", seed._insert_missing, []

    def interrupted(collection, document):
        calls.append(1)
        if len(calls) == 12:
            raise ServerSelectionTimeoutError("connection lost")
        return real(collection, document)

    monkeypatch.setattr(seed, "_insert_missing", interrupted)
    with pytest.raises(ServerSelectionTimeoutError):
        _run(demo_db, path)
    monkeypatch.setattr(seed, "_insert_missing", real)
    original, days = path.read_text(encoding="utf-8"), demo_db["doctor_availabilities"].distinct("date")
    assert days and demo_db["demo_seed_runs"].find_one()["status"] == "started"

    with pytest.raises(seed.SeedRefused):  # another file would leave accounts with unknown passwords
        _run(demo_db, tmp_path / "other.json")
    assert not (tmp_path / "other.json").exists()

    wrong = json.loads(original)
    wrong["accounts"] = {email: seed.new_password() for email in wrong["accounts"]}
    (tmp_path / "wrong.json").write_text(json.dumps(wrong), encoding="utf-8")
    with pytest.raises(seed.SeedRefused):
        _run(demo_db, tmp_path / "wrong.json")

    _run(demo_db, path, now=datetime.now(timezone.utc) + timedelta(days=3))
    assert path.read_text(encoding="utf-8") == original
    assert demo_db["users"].count_documents({}) == 6
    assert demo_db["doctor_availabilities"].count_documents({}) == 56
    assert len(demo_db["doctor_availabilities"].distinct("date")) == 14
    assert demo_db["demo_seed_runs"].find_one()["status"] == "complete"


def test_a_database_with_other_users_or_another_name_is_untouched(demo_db, tmp_path):
    path = tmp_path / "credentials.json"
    demo_db["users"].insert_one({"email": "someone@example.org", "fullName": "Existing user"})
    before = _snapshot(demo_db)
    with pytest.raises(seed.SeedRefused):
        _run(demo_db, path)
    with pytest.raises(seed.SeedRefused):
        seed.seed_database(demo_db, path)  # its name is not mediconnect_demo
    assert _snapshot(demo_db) == before
    assert not path.exists()


def test_an_unrelated_existing_file_is_never_overwritten(demo_db, tmp_path):
    path = tmp_path / "notes.json"
    path.write_text('{"important": true}', encoding="utf-8")
    with pytest.raises(seed.SeedRefused):
        _run(demo_db, path)
    assert path.read_text(encoding="utf-8") == '{"important": true}'
    assert demo_db.list_collection_names() == []


def test_output_never_contains_passwords_or_connection_details(demo_db, tmp_path, monkeypatch, capsys):
    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __getitem__(self, name):
            assert name == "mediconnect_demo"
            return demo_db

        def close(self):
            pass

    path, real = tmp_path / "credentials.json", seed.seed_database
    monkeypatch.setattr(seed, "MongoClient", FakeClient)
    monkeypatch.setattr(seed, "seed_database", lambda db, p: real(db, p, expected_name=NAME))
    args = ["--seed-once", "mediconnect_demo", "--credentials-file", str(path), "--owner-approved-remote"]
    env = {**GOOD, "MONGODB_URI": REMOTE}
    assert seed.main(args, env) == 0
    assert seed.main(args, env) == 0

    def fail(*a, **k):
        raise ServerSelectionTimeoutError("cluster0.example.net: not-a-real-password")
    monkeypatch.setattr(seed, "seed_database", fail)
    assert seed.main(args, env) == 1
    printed = "".join(capsys.readouterr())
    secrets_ = list(json.loads(path.read_text(encoding="utf-8"))["accounts"].values())
    assert not any(value in printed for value in [*secrets_, "not-a-real-password", "example.net"])


def test_seeded_accounts_can_sign_in_through_the_real_api(demo_db, tmp_path, monkeypatch):
    path = tmp_path / "credentials.json"
    _run(demo_db, path)
    passwords = json.loads(path.read_text(encoding="utf-8"))["accounts"]
    monkeypatch.setattr(DatabaseManager, "_db", demo_db)
    auth_login_limiter.reset()
    client = TestClient(app)
    for email in ("demo.patient.one@example.com", "demo.doctor.cardiology@example.com", "demo.admin@example.com"):
        response = client.post("/api/auth/login", json={"email": email, "password": passwords[email]})
        assert response.status_code == 200, (email, response.status_code)
    wrong = client.post("/api/auth/login", json={"email": "demo.admin@example.com",
                                                 "password": passwords["demo.patient.one@example.com"]})
    assert wrong.status_code == 401


def test_the_seeder_loads_no_application_or_provider_code():
    code = ("import sys, scripts.seed_demo_data\n"
            "bad = {'app', 'dotenv', 'stripe', 'firebase_admin', 'requests', 'smtplib', 'google', 'openai'}\n"
            "print(sorted(bad & {name.split('.')[0] for name in sys.modules}))")
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, timeout=60)
    assert out.stdout.strip() == "[]", out.stdout + out.stderr[-500:]
