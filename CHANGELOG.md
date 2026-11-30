# Changelog

Notable changes to MediConnect, newest first. Test counts are the results recorded for that phase. They are not added together.

## [Unreleased]: preparing `v1.0.0-academic`

Nothing has been published yet: there is no tag and no GitHub Release. An academic demonstration only; not clinically validated and not production-ready.

### Added
- Security policy, contributing guide, this changelog, citation file and social preview image.
- Accurate README, developer setup guide, architecture overview and reviewed screenshots (R04, PR #32).
- Layout tests for the welcome and login screens in English, Sinhala and Tamil (PR #33).

### Fixed
- Text overflow on the welcome and login screens in longer languages such as Tamil (PR #33).
- The setup commands no longer overwrite an existing `backend/.env`.
- The documented number of AI tools now matches the code.

## Development milestones

### R03: final system verification (2026-11-28, PR #31)
- **Fixed:**
  - invented doctor ratings and a "Top Ranked Specialist" banner;
  - prescription wording that claimed checks which do not exist;
  - placeholder credential documents offered in release builds;
  - educational questions treated as emergencies.
- **Recorded result:** 1,477 automated tests passed (backend 1,064, Flutter 362, admin web 51). Of the 38 components, 29 were verified locally and 9 partially.

### R02: profile pictures and profile data (2026-11-28, PRs #29 and #30)
- **Added:** encrypted profile pictures for patients and doctors, with metadata removed and role-based visibility.
- **Fixed:** invented patient profile data, navigation overflow, dark-mode readability, a fraud-check limit that skipped accounts, and a race between parallel picture uploads.

### R01: branding (2026-11-28, PR #28)
- **Added:** MediConnect logo, launcher icons and splash screen.

### A05: fraud signals and customer support (2026-11-28, PR #27)
- **Added:** fraud signals for human review with no automatic action, and support tickets with replies sent by an administrator.

### A04: prescription assistant (2026-11-27, PR #26)
- **Changed:** clinician-controlled prescriptions and renewals, with nothing pre-filled.

### A01–A03: AI, reminders, booking and payments (2026-11-26 to 2026-11-27, PR #25)
- **Added:** bounded AI provider layer, medicine package image analysis, in-app reminders and notifications, and AI-assisted booking with Stripe test mode.

### Phases 01–05: stabilisation
- **Changed:** AI entry points, booking and payments, doctor and admin systems, security, encryption at rest and scheduling.

Full history: [final engineering summary](docs/uat/MEDICONNECT_FINAL_ENGINEERING_SUMMARY.md) and [master bug tracker](docs/uat/MEDICONNECT_FINAL_MASTER_BUG_TRACKER.md).
