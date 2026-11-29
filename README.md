# AD3N1X SDR — QuickCart

A free-first, human-approved sales development assistant for QuickCart.

## Architecture
- `api/`: FastAPI backend, public-business discovery, qualification and draft generation.
- `web/`: static dashboard.
- Gemini is optional. Without a key, qualification and drafts use local rule-based fallbacks.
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
Set `ADMIN_API_KEY`, `GEMINI_API_KEY` (optional), `ALLOWED_ORIGINS`, `BREVO_API_KEY`, `BREVO_FROM_EMAIL`, and `BREVO_FROM_NAME` in the API environment. The sender email must be verified in Brevo.

Open `web/index.html` in a browser. Set the API URL and admin key in Settings.

## Render
Create a Python Web Service from this repository:
- Root directory: `api`
- Build: `pip install -r requirements.txt`
- Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Plan: Free
- Environment: `ADMIN_API_KEY` (strong secret), `GEMINI_API_KEY` (optional), `ALLOWED_ORIGINS` (Vercel URL).

## Vercel
Import this repo as a project:
- Root directory: `web`
- Framework: Other
- Build command: empty
- Output directory: `.`
- After deployment, add the Vercel URL to Render's `ALLOWED_ORIGINS`.

## Notes
OpenStreetMap and Overpass are community services, not guaranteed commercial lead APIs. Respect their usage policies and rate limits. Public listings can be incomplete; verify every lead. This app does not scrape LinkedIn or private profiles, verify emails, send outreach, or automate contact. Follow applicable privacy, direct-marketing and opt-out rules.
