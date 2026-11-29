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

4. Open <http://localhost:8000/> to shorten a link. With the local SQLite database, you can shorten links without an account; with Supabase PostgreSQL, sign in first so each link is owned by an authenticated user. Supabase email confirmation may be required, depending on the project's Auth settings.

`.env` is ignored by Git. `.env.example` lists the settings the app expects. Set `SHORT_DOMAIN` to a hostname such as `https://go.example.com` after configuring that domain's DNS and pointing it at the deployed app. Locally, LinkLite displays `localhost` instead of `127.0.0.1`; this local address only works on the same computer. When PostgreSQL is configured without the Supabase public key, the app shows an Auth setup message instead of creating local-only accounts that cannot own Supabase links.

## Features

- Supabase Auth registration, login, and logout, with Django sessions for browser pages.
- Owner-scoped short links with generated or custom codes.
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
