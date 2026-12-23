# Agent guidance

Follow [`.github/copilot-instructions.md`](.github/copilot-instructions.md) as
the source of truth for repository conventions. Read it before making changes;
do not duplicate its instructions here.

Project references:
- [Long-range roadmap](PROJECT_ROADMAP.md)
- [Production beta checklist](docs/STATUS_MVP.md#strava-public-beta-readiness)

## Hard boundaries
- Never provide Strava API data, raw or derived, to AI systems or ingest it as
  AI input.
- Keep guest mode usable without Strava authentication.
- Preserve the destructive “Disconnect Strava and delete my data” flow,
  including confirmation, deauthorization, and local deletion if Strava is
  unavailable.
- Make changes only in this personal repository; do not modify other
  repositories.
