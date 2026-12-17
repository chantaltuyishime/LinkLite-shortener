# LinkLite URL Shortener

LinkLite turns long URLs into short links, records each visit, and shows click totals and daily activity. Django serves the web pages and API. Supabase provides PostgreSQL and user authentication.

## Start the local app

1. Activate the project virtual environment in PowerShell:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```

2. In `.env`, set `SUPABASE_DB_PASSWORD` and `SUPABASE_ANON_KEY`. `SUPABASE_URL` is the project URL. Use the project's public anon/publishable key for `SUPABASE_ANON_KEY`; never put a service-role key in the browser or commit `.env`.

3. Apply any pending Django schema changes and start the server:

   ```powershell
   python manage.py migrate
   python manage.py runserver
   ```

4. Open <http://localhost:8000/> to shorten a link. Anyone can create a guest short link without signing in; guest links are not listed in an account dashboard. Sign in to manage account-owned links. To let new users sign in immediately, disable **Confirm email** in the Supabase Dashboard under **Authentication → Providers → Email**. Email/password authentication still requires a valid email address.

`.env` is ignored by Git. `.env.example` lists the settings the app expects. Set `SHORT_DOMAIN` to a hostname such as `https://go.example.com` after configuring that domain's DNS and pointing it at the deployed app. Locally, LinkLite displays `localhost` instead of `127.0.0.1`; this local address only works on the same computer. When PostgreSQL is configured without the Supabase public key, the app shows an Auth setup message instead of creating local-only accounts that cannot own Supabase links.

## Deploy to Vercel

Vercel detects this Django project from `manage.py` and its WSGI setting. Import the GitHub repository as a new Vercel project and keep the detected Python/Django settings. Vercel collects the static files during the build using `STATIC_ROOT`.

Before deploying, add these environment variables in the Vercel project's Settings:

- `DJANGO_SECRET_KEY`: a newly generated, private Django secret key.
- `SUPABASE_DB_HOST`, `SUPABASE_DB_NAME`, `SUPABASE_DB_USER`, `SUPABASE_DB_PASSWORD`, and `SUPABASE_DB_PORT`: valid Supabase PostgreSQL connection details.
- `SUPABASE_URL` and `SUPABASE_ANON_KEY`: the Supabase project URL and public anon/publishable key.
- `ALLOWED_HOSTS`: your Vercel project hostname and any custom hostname, comma-separated.
- `CSRF_TRUSTED_ORIGINS`: full HTTPS origins for any custom domains, comma-separated.
- `SHORT_DOMAIN` (optional): the full public short-link base URL, such as `https://go.example.com`.

The app forces `DEBUG=False` on Vercel and adds its deployment hostname to `ALLOWED_HOSTS`. Do not use SQLite for deployment because Vercel's function filesystem is temporary; use PostgreSQL. Verify the Supabase connection settings before deploying. Apply pending migrations to that database once with `python manage.py migrate`. For local migration work using Vercel variables, install the Vercel CLI and run `vercel env pull .env.local`; `.env.local` is excluded from Git.

## Features

- Supabase Auth registration, login, and logout, with Django sessions for browser pages.
- Guest short links without an account, plus account-scoped links with generated or custom codes.
- Destination URL and short-code validation, plus a database uniqueness constraint.
- Public short URLs that record a click before redirecting.
- Dashboard search, sorting, pagination, total link and click counts, and copy buttons.
- Link detail pages with daily click charts.
- REST API for listing, creating, editing, deleting, and viewing analytics for a user's links.
- PostgreSQL UUID ownership linked to `auth.users`, with row-level security policies for direct authenticated access.

## API

The API is under `/api/links/` and requires a signed-in Django session or a Supabase access token in `Authorization: Bearer <token>`.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET, POST | `/api/links/` | List or create links |
| GET, PATCH, DELETE | `/api/links/<id>/` | Read, update, or delete an owned link |
| GET | `/api/links/<id>/analytics/` | Get total and daily clicks |

Short links redirect at `/<code>`.

## Database setup

Django migrations create the application and framework tables. The link ownership migration stores owner IDs as UUIDs, and the Supabase migration adds the foreign key to `auth.users`, the owner index, and row-level security policies. `supabase_setup.sql` contains the equivalent idempotent SQL for reference or manual setup.
