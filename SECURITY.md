# Security Policy

MediConnect is an academic engineering project (`v1.0.0-academic`, in preparation). It is not a production service, not a medical device and not approved for real patients. Run it locally with synthetic data only.

## Supported versions

| Version | Security fixes |
|---|---|
| `main` | Yes, on a best-effort basis |
| Anything else | No |

## Reporting a vulnerability

Please **do not open a public issue containing vulnerability details**, and never include credentials, tokens or personal or health data.

1. Open the repository's **Security** tab and choose **Report a vulnerability**.
2. If that button is not available, open an issue that says only that you would like a private way to report a security problem. Leave out the technical details.

Please include the affected component, the steps to reproduce it with synthetic data, and the impact. This is a student project, so no response time is guaranteed and there is no bug bounty.

## Rules for testing

- Test only your own local installation, with synthetic accounts and data.
- Do not test hosted services, databases, payment accounts or AI provider accounts that you do not own.
- If you find a credential anywhere, including in the Git history, do not use or test it. Report it privately.

## Handling secrets

- Keep secrets in git-ignored files (`backend/.env`, `backend/uat.env`, `mobile/android/key.properties`) or in a hosting provider's secret store. Example files contain placeholders only.
- Keep the Android signing keystore outside the repository.
- If a secret is exposed, revoke or rotate it first. Removing it from a file or from the Git history does not make it safe again.

## Known security status

A database credential was committed in the past. Its rotation, the rotation of the provider keys, and the remaining steps before any hosted deployment are tracked in [Owner actions before release](docs/uat/MEDICONNECT_OWNER_ACTIONS_BEFORE_RELEASE.md). The safeguards that were checked, and what was not checked, are in the [R03 security report](docs/uat/release-preparation/r03/R03_SECURITY_VERIFICATION_REPORT.md). That was a local regression check, not a penetration test.
