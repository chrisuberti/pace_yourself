# Pace Yourself

Cycling performance optimization with Streamlit, Strava integration, and physics-based pacing simulation.

## React Design Previews (New Frontend)
The selected rebuild stack is React + TypeScript with Vite, with FastAPI planned
around the existing Python engine. **Design approval comes first:** `frontend/`
currently contains three working, interactive mockups, not an API-connected
replacement for Streamlit.

With Node.js 22.12+:
```bash
cd frontend
npm ci
npm run dev
```
Open the printed local URL and switch between **Route Studio**, **Field Notes**,
and **Course Room**. Direct links use `#studio`, `#fieldnotes`, and `#courseroom`.
Try selecting map/profile markers, changing a demo course or rider, inspecting
stale-plan behavior, and exporting a clearly labeled synthetic CSV.

```bash
npm run build  # TypeScript checks and production frontend bundle
npm test       # Focused fixture/state/export tests
```

All routes, maps, targets, and timings in these examples are synthetic.
The previews do not read `.env`, connect to Strava, call the Python optimizer,
or save accounts/results. Rider editing scales demonstration targets, not a
physics prediction. The app uses original SVG maps with no external map tiles,
fonts, analytics, or runtime network calls beyond the local Vite server.

## Current Runtime (Canonical)
- Entry point: `main.py`
- App shell: `pages_vibe/01_Race_Lab.py`
- Active tabs:
  - `pages_vibe/tabs/tab_course.py`
  - `pages_vibe/tabs/tab_segmentation.py`
  - `pages_vibe/tabs/tab_rider.py`
  - `pages_vibe/tabs/tab_optimization.py`

Legacy files under `archive/` are reference-only and are being deprecated in staged cleanup sprints.

## MVP Scope (3-4 Weeks)
- Course load/import and segmentation
- Starter courses usable before authentication: real OSM-based GPS/elevation
  tracks selected from verified public route references and open terrain DEMs
- Rider setup
- Constant vs variable pacing comparison
- Database-backed course persistence
- Strava OAuth/API data flow

Strava connection is optional for the core workflow. Guest users can load the
shared course library or upload a CSV, apply the prefilled segmentation settings,
and optimize with the prefilled or manually edited rider profile. Fetching new
Strava segments and importing athlete data require authentication.

## Rider-First Race Plans
Results combine plain-language riding advice with a course map and a numbered
power/elevation profile. Use **Explore a course moment** to highlight the same
section on both graphics and see its target watts relative to CP. The plan
recommends the faster detailed simulation; a slower variable strategy is not
presented as a time saving.

Previous results retain their saved course/rider context after inputs change.
Re-optimize explicitly to replace them. Model assumptions, detailed energy/time
comparisons, and current/stale-labeled CSV export remain below the main plan.
The CSV identifies its strategy and follows the recommended plan.
Virtual routes are labeled schematic; simulations without GPS use the distance
profile instead. Map clicking is not required: the selector supports keyboard
and touch. The UI supports light and dark themes.

The top workflow cards are both status summaries and navigation. Opening a later
step fills any missing local starter-course, terrain-segmentation, and rider
defaults. Optimize remains explicit: clicking its card or the rider's primary
action starts optimization immediately. Course selections load in place for map
and elevation review. Strava connection state and login stay visible in the
header; privacy and destructive account actions live in the page footer.

## Setup
1. Create and activate the project virtual environment:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
2. Install dependencies:
   ```bash
   .venv/bin/pip install -r requirements.txt
   ```
3. Start PostgreSQL (or use an existing server) and copy the environment template:
   ```bash
   docker compose up -d db
   cp .env.example .env
   ```
   Set these values in `.env`; the example database URL matches Docker Compose:
   ```bash
   ROUTE_PATH=data/sample_routes
   DATABASE_URL=postgresql://pace:pace@localhost:5432/pace_yourself
   TOKEN_ENCRYPTION_KEY=your_fernet_key
   STRAVA_CLIENT_ID=your_client_id
   STRAVA_CLIENT_SECRET=your_client_secret
   STRAVA_REDIRECT_URI=http://localhost:8501
   ```
   Generate `TOKEN_ENCRYPTION_KEY` with
   `.venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
   Register the redirect URI's domain as the Strava app's Authorization Callback
   Domain. Never commit `.env`, Streamlit secrets, or local databases.
4. Run app:
   ```bash
   .venv/bin/python -m streamlit run main.py
   ```

## Development and Validation
With `.venv` activated, install development dependencies and run the suite:
```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest tests/ -q
```
The supported runtime uses pandas 2.x (`>=2.3,<3`) and Streamlit 1.52.x.
Major pandas upgrades and Streamlit minor upgrades require a compatibility pass
over segmentation and the AppTest widget/form contracts before widening these
ranges.
Database integration tests require an isolated, disposable PostgreSQL database:
```bash
createdb pace_yourself_test
PACE_TEST_DATABASE_URL=postgresql:///pace_yourself_test .venv/bin/python -m pytest tests/ -q
```
Never point integration tests at production. GitHub Actions runs the suite
against a fresh PostgreSQL service for pull requests to `main` or `master`.

## Deployment Status
`Dockerfile` and `render.yaml` provide container and Render deployment scaffolding.
Auth, private rider data, private Strava-derived courses/segmentations, shared
non-Strava courses, and private results use PostgreSQL. Ownership is enforced
with application-user foreign keys. The MVP supports a fresh PostgreSQL
deployment; importing an external legacy SQLite database is not supported for
the initial launch. The production smoke test remains the final release gate.
See `docs/STATUS_MVP.md` for status.

### Render MVP deployment
1. Create the service from `render.yaml`. Keep `numInstances: 1`; OAuth state is
   process-local for the MVP.
2. Set `TOKEN_ENCRYPTION_KEY`, `STRAVA_CLIENT_ID`, `STRAVA_CLIENT_SECRET`, the
   final HTTPS `STRAVA_REDIRECT_URI`, and `APP_SUPPORT_URL` in Render. Do not
   reuse development credentials or commit secret values.
3. Register the deployed hostname as the Strava Authorization Callback Domain.
4. Deploy, confirm `/_stcore/health` returns success, then test both guest mode
   and an authenticated Course -> Segment -> Rider -> Optimize run.
5. Enable PostgreSQL backups before inviting users.
6. Keep Strava-fetched courses private. Do not publish or export one athlete's
   Strava data to another user without written Strava approval.
7. Test **Disconnect Strava and delete my data**, including its local-delete
   fallback when Strava is unavailable.

## Documentation Map
- Master MVP workplan and status: `docs/STATUS_MVP.md`
- Condensed architecture: `docs/ARCHITECTURE.md`
- Long-range strategy: `PROJECT_ROADMAP.md`

## Notes
- Notebooks in `notebooks/` are retained for experimentation/validation.
- Production behavior should live in `app/` and `pages_vibe/`.
