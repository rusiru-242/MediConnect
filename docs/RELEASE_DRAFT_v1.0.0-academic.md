# Draft GitHub Release: MediConnect v1.0.0-academic

**Status: draft text only. Nothing has been published, and no tag exists.** Copy the text below into a GitHub draft only when every item in the checklist is done.

## Before publishing

- [ ] The provider keys (Gemini, OpenAI and Stripe test) have been rotated. The owner reports that the exposed database password was changed on 2026-11-30; this was not checked independently. Reviewing the database access logs and network rules is also still open.
- [ ] The backend and the admin web are hosted over HTTPS and checked with synthetic data.
- [ ] The release APK is built with the hosted HTTPS backend address, signed with the owner's keystore, its signature verified, and tested on a device. **No such APK exists yet.** The emulator-only debug APK and older local builds must not be attached.
- [ ] The APK's SHA-256 checksum, calculated from the exact file to be uploaded, is filled in below.
- [ ] All checks that apply have passed on the release commit.
- [ ] The owner has explicitly approved publishing.

## Release text

**Title:** MediConnect v1.0.0-academic
**Tag:** `v1.0.0-academic` (create it only at publication). Mark the release as a **pre-release**.

> **Academic demonstration.** Not clinically validated, not a medical device, not for real patients and not production-ready. Synthetic data and Stripe test mode only.
>
> MediConnect is a full-stack healthcare platform: a Flutter app for patients and doctors, a React admin web app, and a FastAPI backend with MongoDB. Its hybrid agentic AI layer has **38 AI-assisted, automation and shared infrastructure components**: **7** have an optional, bounded LLM path and **31** are deterministic. People stay in control of bookings, payments, prescriptions, refunds and account actions.
>
> **Recorded engineering verification (R03, local environment, 2026-11-28):** 1,477 automated tests passed; 29 components verified locally and 9 partially. These are local engineering results, not clinical validation, and they were recorded before later changes.
>
> **Known limitations:** no clinical or pharmacist review; push, e-mail and SMS not configured; no iOS run. See the README for the full list.
>
> | File | SHA-256 |
> |---|---|
> | `MediConnect-v1.0.0-release.apk` | _Pending: the APK has not been built_ |

Detailed notes: [R04 release notes](uat/release-preparation/r04/R04_RELEASE_NOTES.md) and the [changelog](../CHANGELOG.md).
