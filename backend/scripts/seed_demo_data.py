"""Seed synthetic accounts into the separate hosted demo database, once.

DO NOT run this against a remote database without the owner's separate approval for that run.

It refuses to connect unless ALL of these are true:
* the process environment has ENVIRONMENT=staging and DATABASE_NAME=mediconnect_demo (exact values), and MONGODB_URI;
* --seed-once mediconnect_demo is given, and --credentials-file is a new or matching file outside the repository;
* a non-local server also needs --owner-approved-remote, TLS, and a URI naming no other default database;
* ALLOW_REMOTE_DATABASE is not enabled, and this is not a CI job or a hosted service.

It then refuses to write unless every existing user was created by this script.

Safe to repeat: ids are fixed, records are only inserted when missing, and nothing is updated or deleted except this
script's own progress record. After one complete run it makes no further changes. An interrupted run can be continued
with the same credentials file.

No side effects: this script deliberately does not import the application. No .env file is loaded, and no e-mail, SMS,
push, Stripe or AI code can run. It creates users, doctor profiles and availability only, with no phone numbers,
reviews, payments or appointments.

Passwords are random and different for each account. Only their bcrypt hashes are stored in the database. The passwords
are written only to the credentials file, never to the output, the logs or Git. Keep that file private, move the
passwords to a password manager, and then delete the file.

Usage (from backend/, after approval; set the three variables without saving them in a file or the shell history):
    python -m scripts.seed_demo_data --seed-once mediconnect_demo --credentials-file <private path> --owner-approved-remote
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

import bcrypt
from bson import ObjectId
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from pymongo.uri_parser import parse_uri

ENVIRONMENT = "staging"
DATABASE = "mediconnect_demo"
SEED_ID = "mediconnect-demo-v1"
MARKER_COLLECTION = "demo_seed_runs"
REPOSITORY = Path(__file__).resolve().parents[2]
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
SRI_LANKA = timezone(timedelta(hours=5, minutes=30))
AVAILABLE_DAYS = 14

DOCTORS = {
    "demo.doctor.cardiology": ("Dr. Demo Cardiology", "Cardiology", "Colombo", 2500.0, 12, "APPROVED"),
    "demo.doctor.general": ("Dr. Demo General", "General Practice", "Colombo", 1500.0, 8, "APPROVED"),
    "demo.doctor.pending": ("Dr. Demo Pending", "Dermatology", "Kandy", 2000.0, 5, "PENDING"),
}
PEOPLE = {
    "demo.patient.one": ("Demo Patient One", "PATIENT"),
    "demo.patient.two": ("Demo Patient Two", "PATIENT"),
    "demo.admin": ("Demo Admin", "ADMIN"),
    **{key: (row[0], "DOCTOR") for key, row in DOCTORS.items()},
}
ACCOUNTS = {f"{key}@example.com": key for key in PEOPLE}


class SeedRefused(Exception):
    """A safety rule was not met. Messages never contain the URI, host names, file contents or passwords."""


def fixed_id(*parts: str) -> ObjectId:
    return ObjectId(hashlib.sha256("|".join((SEED_ID, *parts)).encode()).hexdigest()[:24])


def check_environment(env: Mapping[str, str], seed_once: Optional[str], owner_approved_remote: bool) -> str:
    """Return the URI only when every rule is met. Makes no connection and, for remote servers, no DNS lookup."""
    if env.get("ENVIRONMENT") != ENVIRONMENT:
        raise SeedRefused(f"ENVIRONMENT must be exactly '{ENVIRONMENT}'.")
    if env.get("DATABASE_NAME") != DATABASE:
        raise SeedRefused(f"DATABASE_NAME must be exactly '{DATABASE}'.")
    if seed_once != DATABASE:
        raise SeedRefused(f"--seed-once {DATABASE} is required.")
    if (env.get("ALLOW_REMOTE_DATABASE") or "").strip().lower() not in ("", "0", "false", "no", "off"):
        raise SeedRefused("ALLOW_REMOTE_DATABASE must not be enabled.")
    if any((env.get(name) or "").strip() for name in ("CI", "GITHUB_ACTIONS", "RENDER", "VERCEL")):
        raise SeedRefused("This script does not run in CI or on a hosting service.")
    uri = (env.get("MONGODB_URI") or "").strip()
    if not uri:
        raise SeedRefused("MONGODB_URI is missing from the process environment.")
    try:
        if uri.startswith("mongodb+srv://"):
            # Parsed in the plain form, so checking the URI never makes a DNS lookup. TLS is on by default for +srv.
            parsed = parse_uri("mongodb://" + uri[len("mongodb+srv://"):], validate=True, warn=False)
            srv = True
        else:
            parsed, srv = parse_uri(uri, validate=True, warn=False), False
    except Exception:  # parser messages can repeat parts of the URI
        raise SeedRefused("MONGODB_URI is not valid.") from None
    hosts = {str(host).strip("[]").lower() for host, _ in parsed["nodelist"]}
    if parsed.get("database") not in (None, "", DATABASE):
        raise SeedRefused(f"The URI must not name a database other than '{DATABASE}'.")
    if not srv and hosts <= LOCAL_HOSTS:
        return uri
    if not owner_approved_remote:
        raise SeedRefused("A remote database needs the owner's separate approval and --owner-approved-remote.")
    options = {str(k).lower(): v for k, v in dict(parsed["options"]).items()}
    tls = options.get("tls", options.get("ssl", srv))
    insecure = any(options.get(name) for name in ("tlsinsecure", "tlsallowinvalidcertificates",
                                                  "tlsallowinvalidhostnames", "ssl_cert_reqs"))
    if tls is not True or insecure:
        raise SeedRefused("A remote connection must use TLS with certificate checks enabled.")
    return uri


def credentials_path(raw: str) -> Path:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise SeedRefused("--credentials-file must be an absolute path.")
    if path.is_symlink():
        raise SeedRefused("--credentials-file must not be a link.")
    path = path.resolve()
    if path == REPOSITORY or REPOSITORY in path.parents:
        raise SeedRefused("--credentials-file must be outside the repository.")
    if any((parent / ".git").exists() for parent in path.parents):
        raise SeedRefused("--credentials-file must not be inside any Git repository.")
    if not path.parent.is_dir():
        raise SeedRefused("The folder for --credentials-file must already exist.")
    return path


def new_password() -> str:
    """Random (24 characters from token_urlsafe) with one of each required character type added."""
    return f"{secrets.token_urlsafe(18)}Aa7!"


def load_credentials(path: Path) -> Dict[str, str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        accounts = data["accounts"]
        if data["seed"] != SEED_ID or set(accounts) != set(ACCOUNTS):
            raise ValueError
        if any(not isinstance(p, str) or len(p) < 20 for p in accounts.values()):
            raise ValueError
        if len(set(accounts.values())) != len(accounts):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise SeedRefused("The existing credentials file does not belong to this seed; it was not changed.") from None
    return accounts


def create_credentials(path: Path) -> Dict[str, str]:
    accounts = {email: new_password() for email in ACCOUNTS}
    try:
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError:
        raise SeedRefused("The credentials file could not be created; nothing was seeded.") from None
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        json.dump({"seed": SEED_ID, "database": DATABASE, "accounts": accounts}, out, indent=2)
        out.flush()
        os.fsync(out.fileno())
    return accounts


def _insert_missing(collection, document: Dict[str, Any]) -> int:
    """Insert once. ``$setOnInsert`` means an existing document is never changed."""
    body = {k: v for k, v in document.items() if k != "_id"}
    result = collection.update_one({"_id": document["_id"]}, {"$setOnInsert": body}, upsert=True)
    return int(result.upserted_id is not None)


def check_accounts(db, passwords: Optional[Mapping[str, str]]) -> None:
    """Refuse a database that holds anyone else's users, or accounts whose passwords would be unknown."""
    ids = {fixed_id("user", key): email for email, key in ACCOUNTS.items()}
    if db["users"].find_one({"_id": {"$nin": list(ids)}}, {"_id": 1}):
        raise SeedRefused("The database already contains users that this script did not create. Nothing was changed.")
    for user in db["users"].find({"_id": {"$in": list(ids)}}, {"email": 1, "passwordHash": 1}):
        email = ids[user["_id"]]
        if user.get("email") != email:
            raise SeedRefused("An existing demo account does not match this seed. Nothing was changed.")
        if passwords is None:
            raise SeedRefused("Demo accounts already exist: continue with the original credentials file.")
        try:
            matches = bcrypt.checkpw(passwords[email].encode(), (user.get("passwordHash") or "").encode())
        except ValueError:
            matches = False
        if not matches:
            raise SeedRefused("The credentials file does not match the existing demo accounts. Nothing was changed.")


def seed_database(db, path: Path, *, expected_name: str = DATABASE, now: Optional[datetime] = None) -> Dict[str, Any]:
    if db.name != expected_name:
        raise SeedRefused("Unexpected database name. Nothing was changed.")
    now = now or datetime.now(timezone.utc)
    marker = db[MARKER_COLLECTION].find_one({"_id": SEED_ID})
    if marker and marker.get("status") == "complete":
        return {"alreadyComplete": True, "created": 0}

    # Every check that can refuse runs before the credentials file or any record is created.
    passwords = load_credentials(path) if path.exists() else None
    check_accounts(db, passwords)
    if passwords is None:
        if marker:
            raise SeedRefused("An earlier run was interrupted: continue with its credentials file.")
        passwords = create_credentials(path)

    first_day = now.astimezone(SRI_LANKA).date() + timedelta(days=1)
    _insert_missing(db[MARKER_COLLECTION], {"_id": SEED_ID, "status": "started", "firstDay": first_day.isoformat(),
                                            "startedAt": now})
    # A continued run uses the dates of the first run, so it never adds extra days.
    first_day = date.fromisoformat(db[MARKER_COLLECTION].find_one({"_id": SEED_ID})["firstDay"])

    created = 0
    for email, key in ACCOUNTS.items():
        name, role = PEOPLE[key]
        uid = fixed_id("user", key)
        if not db["users"].find_one({"_id": uid}, {"_id": 1}):
            created += _insert_missing(db["users"], {
                "_id": uid, "fullName": name, "email": email, "phone": None,
                "passwordHash": bcrypt.hashpw(passwords[email].encode(), bcrypt.gensalt()).decode(),
                "role": role, "emailVerified": True, "accountStatus": "ACTIVE", "authProviders": ["LOCAL"],
                "syntheticDemo": True, "createdAt": now, "updatedAt": now,
            })
    for key, (_, specialty, city, fee, years, status) in DOCTORS.items():
        uid, pid = fixed_id("user", key), fixed_id("profile", key)
        doctor_id = key.replace(".", "-").upper()
        created += _insert_missing(db["doctor_profiles"], {
            "_id": pid, "userId": str(uid), "doctorId": doctor_id,
            "medicalRegistrationNumber": f"SYNTHETIC-{doctor_id}", "specialty": specialty,
            "qualifications": "Synthetic demo profile (not a real doctor)",
            "hospitalOrClinic": f"Demo {city} Clinic (synthetic)", "city": city, "experienceYears": years,
            "consultationFee": fee, "bio": "Synthetic profile for the academic demonstration. Not a real doctor.",
            "verificationStatus": status, "submittedAt": now, "verifiedAt": now if status == "APPROVED" else None,
            "syntheticDemo": True, "createdAt": now, "updatedAt": now,
        })
        if status != "APPROVED":
            continue
        for offset in range(AVAILABLE_DAYS):
            day = (first_day + timedelta(days=offset)).isoformat()
            for start, end in (("09:00", "12:00"), ("14:00", "17:00")):
                created += _insert_missing(db["doctor_availabilities"], {
                    "_id": fixed_id("availability", key, day, start), "doctorUserId": str(uid),
                    "doctorProfileId": str(pid), "date": day, "startTime": start, "endTime": end,
                    "slotDurationMinutes": 30, "isActive": True, "syntheticDemo": True,
                    "createdAt": now, "updatedAt": now,
                })
    db[MARKER_COLLECTION].update_one({"_id": SEED_ID}, {"$set": {"status": "complete", "completedAt": now}})
    return {"alreadyComplete": False, "created": created}


def main(argv: Optional[List[str]] = None, env: Optional[Mapping[str, str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Seed the separate MediConnect demo database once.")
    parser.add_argument("--seed-once", metavar="DATABASE")
    parser.add_argument("--credentials-file", required=True)
    parser.add_argument("--owner-approved-remote", action="store_true")
    args = parser.parse_args(argv)
    client = None
    try:
        uri = check_environment(os.environ if env is None else env, args.seed_once, args.owner_approved_remote)
        path = credentials_path(args.credentials_file)
        client = MongoClient(uri, serverSelectionTimeoutMS=10000, connectTimeoutMS=10000, tz_aware=True)
        result = seed_database(client[DATABASE], path)
    except SeedRefused as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 2
    except PyMongoError as exc:  # only the error type: driver messages can contain host names
        print(f"Database error ({type(exc).__name__}). The same command can be run again safely.", file=sys.stderr)
        return 1
    finally:
        if client is not None:
            client.close()
    if result["alreadyComplete"]:
        print("The demo data was already seeded. Nothing was changed.")
    else:
        print(f"Demo data is ready: {len(ACCOUNTS)} synthetic accounts; {result['created']} records created in this run.")
        print("The passwords are only in the credentials file. Move them to a password manager, then delete the file.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
