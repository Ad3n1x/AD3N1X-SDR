# AD3N1X SDR — Multi-source prospect intelligence

A free-first, human-approved sales development assistant that analyses any supplied company website and discovers organisations that may benefit from its offering.

## Architecture
- `api/`: FastAPI backend, multi-source online and local-business discovery, website enrichment, qualification and draft generation.
- `web/`: static dashboard.
- Gemini analyses the supplied offering and qualifies prospects. Without a key, only conservative rule-based screening is available.
- Exa (`EXA_API_KEY`) discovers online companies using the offering's ideal-customer profile.
- Geoapify (`GEOAPIFY_API_KEY`) discovers local businesses by category and radius. OpenStreetMap/Overpass remains the no-key local fallback.
- Discovered websites are inspected for publicly listed business contact details; source attribution is retained with each prospect.
- Prospect data is stored in the browser's localStorage. Export CSV backups.
- Brevo transactional email is supported through `POST /send-email`.
- Email drafts remain draft-only until a human reviews and marks them approved; sending is a separate, one-recipient-at-a-time action.
- No bulk sending, automated sequences, or WhatsApp sending.

## Local run
API:
```bash
cd api
python -m venv .venv
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```
Set `ADMIN_API_KEY`, `GEMINI_API_KEY`, `EXA_API_KEY`, `GEOAPIFY_API_KEY`, `ALLOWED_ORIGINS`, `BREVO_API_KEY`, `BREVO_FROM_EMAIL`, and `BREVO_FROM_NAME` in the API environment. Exa and Geoapify keys are optional but required for their respective enhanced discovery sources. The sender email must be verified in Brevo.

Open `web/index.html` in a browser. Set the API URL and admin key in Settings.

## Render
Create a Python Web Service from this repository:
- Root directory: `api`
- Build: `pip install -r requirements.txt`
- Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Plan: Free
- Environment: `ADMIN_API_KEY` (strong secret), `GEMINI_API_KEY`, `EXA_API_KEY`, `GEOAPIFY_API_KEY`, `MONGODB_URI`, `MONGODB_DATABASE`, `BREVO_API_KEY`, `BREVO_FROM_EMAIL`, `BREVO_FROM_NAME`, `ALLOWED_ORIGINS` (Vercel URL).

## Vercel
Import this repo as a project:
- Root directory: `web`
- Framework: Other
- Build command: empty
- Output directory: `.`
- After deployment, add the Vercel URL to Render's `ALLOWED_ORIGINS`.

## Notes
Geoapify and Exa have their own usage limits and pricing; check their current plans before scaling. OpenStreetMap and Overpass are community services, not guaranteed commercial lead APIs. Respect provider policies and rate limits. Public listings can be incomplete; verify every lead. The app does not scrape private profiles, does not claim that a listed contact is verified, and never sends automatically. Outreach remains an individual human-approved action. Follow applicable privacy, direct-marketing and opt-out rules.
