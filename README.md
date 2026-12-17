# LinkLite URL Shortener

LinkLite turns long URLs into short links, records each visit, and shows click totals and daily activity. The Vercel frontend is a static single-page app; the Render-hosted Django service exposes the API and redirects; Supabase provides PostgreSQL and Auth in production. Local SQLite accounts use Django authentication.

## Start the local app

1. Activate the project virtual environment in PowerShell:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```

2. Set `USE_SQLITE=1` in `.env` for local SQLite development, even when your `.env` also has Supabase settings. Local accounts are saved in Django's database and sign in immediately without confirmation emails. To use Supabase PostgreSQL, set `USE_SQLITE=0` or leave it blank and configure `SUPABASE_DB_HOST`, `SUPABASE_DB_PASSWORD`, `SUPABASE_URL`, and the project's public anon/publishable `SUPABASE_ANON_KEY`. Never put a service-role key in the browser or commit `.env`.

3. Apply any pending Django schema changes and start the server:

   ```powershell
   python manage.py migrate
   python manage.py runserver
   ```

4. Open <http://localhost:8000/> to shorten a link. Anyone can create a guest short link without signing in; guest links are not listed in an account dashboard. Local accounts are saved directly to Django's database with hashed passwords and are signed in immediately. PostgreSQL deployments use Supabase Auth and its configured email-confirmation policy.

`.env` is ignored by Git. `.env.example` lists the settings the app expects. Set `SHORT_DOMAIN` to a hostname such as `https://go.example.com` after configuring its DNS to point to the Render service. Locally, LinkLite displays `localhost` instead of `127.0.0.1`; this local address only works on the same computer. When PostgreSQL is configured without the Supabase public key, the API reports an Auth configuration error.

## Run the split frontend locally

Install Node.js LTS, set `USE_SQLITE=1` in `.env`, and start Django at `http://127.0.0.1:8000/`. In another PowerShell terminal:

```powershell
$env:LINKLITE_API_BASE_URL = "http://127.0.0.1:8000"
npm run build:frontend
python -m http.server 5173 --directory frontend/dist
```

Open <http://127.0.0.1:5173/>. Local CORS and CSRF trusted-origin defaults allow the frontend dev server's localhost origins.

## Deploy the frontend to Vercel and API to Render

1. Create a Render Web Service from this repository and use the included `render.yaml` Blueprint. Configure its prompted private database/Auth values in Render's environment settings:
   - Supabase PostgreSQL: `SUPABASE_DB_HOST`, `SUPABASE_DB_USER`, `SUPABASE_DB_PASSWORD`; the blueprint sets the database name and port.
   - Supabase Auth: `SUPABASE_URL` and `SUPABASE_ANON_KEY` (public anon/publishable key only).
   - `CORS_ALLOWED_ORIGINS`: the exact Vercel origin, for example `https://your-project.vercel.app`, plus any custom frontend origin, comma-separated.
   - `CSRF_TRUSTED_ORIGINS`: the same full HTTPS frontend origins, comma-separated.
   - `SHORT_DOMAIN` is optional; use the full public short-link base URL. Without it, short links use the Render host. If you use a custom short-link hostname, add that hostname to the Render `ALLOWED_HOSTS` environment variable as well.
2. Wait for the Render service to finish deploying and its `/api/config/` health check to pass. The start command applies Django migrations before Gunicorn starts.
3. Import the same GitHub repository as a Vercel project. Set `LINKLITE_API_BASE_URL` to the Render service origin, such as `https://linklite-api.onrender.com`, and deploy. The included `vercel.json` builds and serves the static frontend; it does not deploy Django on Vercel.
4. Verify the Vercel homepage, guest shortening, account registration/login, dashboard, and click analytics. The short-link host is separate: configure `SHORT_DOMAIN` and its DNS to point to Render if you want short URLs on a custom domain.

Keep all database passwords and the Django secret key on Render. The browser only needs the public Render API URL; Supabase credentials stay on the backend. Do not paste credentials or one-time codes into chat or commit them. The old all-in-one Vercel deployment is not used by this split configuration.

## Features

- Local Django account registration and login with hashed passwords; Supabase Auth for PostgreSQL deployments.
- Guest short links without an account, plus account-scoped links with generated or custom codes.
- Destination URL and short-code validation, plus a database uniqueness constraint.
- Public short URLs that record a click before redirecting.
- Dashboard search, sorting, pagination, total link and click counts, and copy buttons.
- Link detail pages with daily click charts.
- JSON API for auth, profile, guest shortening, dashboard data, and listing, creating, editing, deleting, and viewing analytics for account links.
- PostgreSQL UUID ownership linked to `auth.users`, with row-level security policies for direct authenticated access.

## API

The API is under `/api/`. Account routes require a Django session or a Supabase access token in `Authorization: Bearer <token>`.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/config/` | Public short-link base URL |
| GET | `/api/csrf/` | Start a CSRF-protected local session |
| POST | `/api/auth/register/` | Register a local or Supabase Auth account |
| POST | `/api/auth/login/` | Sign in and return user/session data |
| POST | `/api/auth/refresh/` | Refresh Supabase access/refresh tokens |
| POST | `/api/auth/logout/` | Sign out |
| GET | `/api/auth/me/` | Current account |
| POST | `/api/shorten/` | Create guest or account-owned link |
| GET | `/api/dashboard/` | Paginated account links, search, sort, totals |
| GET, POST | `/api/links/` | List or create links |
| GET, PATCH, DELETE | `/api/links/<id>/` | Read, update, or delete an owned link |
| GET | `/api/links/<id>/analytics/` | Get total and daily clicks |

Short links redirect at `/<code>`.

## Database setup

Django migrations create the application and framework tables. The link ownership migration stores owner IDs as UUIDs, and the Supabase migration adds the foreign key to `auth.users`, the owner index, and row-level security policies. `supabase_setup.sql` contains the equivalent idempotent SQL for reference or manual setup.
