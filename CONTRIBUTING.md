# Contributing to MediConnect

MediConnect is an academic project. Bug reports and suggestions are welcome as issues.

**Before you send code:** the repository has no licence yet, so all rights are reserved by the author. Please open an issue and agree on the change before you start a pull request.

## Setup

Follow the [developer setup guide](docs/DEVELOPER_SETUP.md). Use a local MongoDB and synthetic data only, and never connect a development setup to a shared or remote database.

## Workflow

1. Create a branch from `main`. Do not push to `main` directly.
2. Keep each pull request to one focused change, and say what you tested.
3. Run the checks for the parts you changed:

| Part | Checks |
|---|---|
| `backend/` | `python -m pytest -q` (uses a local database whose name ends in `_test`) |
| `mobile/` | `flutter analyze` and `flutter test` |
| `admin-web/` | `npm run typecheck`, `npm run lint`, `npm test` and `npm run build` |

4. **Merge only after every check that applies has passed on the pull request's latest commit.** The workflows run only when their own folder changes, so a documentation-only pull request has no checks. That is not the same as a pass.

## Rules that always apply

- **Human control:** AI output must never confirm a booking, take or refund a payment, prescribe, sign a note, approve an application or act on an account.
- **Trusted data only:** never show invented doctors, ratings, fees, slots or health information. If data is missing, say so.
- **AI tools:** every tool needs a role allow-list and validated arguments. A tool that changes data needs server-side confirmation.
- **Emergency triage** stays first for patient messages. Changes to it need tests for both missed and false emergencies, and clinical review before any real use.
- **Privacy:** no real patient data, photographs or personal e-mail addresses in code, tests, screenshots or issues. Use `example.com` addresses in tests.
- **Secrets:** never commit credentials, `.env` files or signing files. See the [security policy](SECURITY.md).
- **Tests:** add a regression test with each fix, and do not weaken an assertion to make a test pass. Use relative dates in tests, because fixed dates expire.
- **Claims:** do not claim clinical validation, production readiness or accuracy figures without evidence.
