# AI Inbox Ops Manager Monorepo

A monorepo that powers the **AI Inbox Ops Manager** platform. It contains:

- **backend/** – FastAPI application with PostgreSQL scaffolding
- **frontend/** – Next.js 14 App Router dashboard with Tailwind CSS
- **infrastructure/** – Dockerfiles and docker-compose stubs for local orchestration

## Prerequisites

- Python 3.11+
- Node.js 20+
- npm 10+
- PostgreSQL 14+ (for local development)
- Docker & Docker Compose (optional, for containerized setup)

## Backend (FastAPI)

1. Create and activate a virtual environment:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. Install dependencies:

   ```bash
   pip install -r backend/requirements.txt
   ```

3. Configure environment variables:

   ```bash
   cp .env.example .env
   # update values as needed
   ```

4. Apply database migrations (requires PostgreSQL running locally):

   ```bash
   # run from the backend/ directory
   cd backend
   ../.venv/bin/alembic upgrade head
   ```

   To re-run migrations after model changes, generate a new revision and upgrade:

   ```bash
   cd backend
   ../.venv/bin/alembic revision -m "describe change" --autogenerate
   ../.venv/bin/alembic upgrade head
   ```

5. (Optional) Seed development data:

   ```bash
   cd backend
   ../.venv/bin/python -m scripts.seed_data
   ```

6. Start the development server:

   ```bash
   uvicorn main:app --app-dir backend --reload
   ```

   The API will be available at http://127.0.0.1:8000

## Frontend (Next.js)

1. Install dependencies:

   ```bash
   cd frontend
   npm install
   ```

2. Configure environment variables:

   ```bash
   cp .env.local.example .env.local
   # update values as needed
   ```

3. Configure environment variables (optional):

   ```bash
   cp .env.local.example .env.local
   # set NEXT_PUBLIC_API_URL if backend runs on a different host/port
   ```

4. Start the development server:

   ```bash
   npm run dev
   ```

   The dashboard will be accessible at http://localhost:3000

## Operations

### Metrics endpoint

- The FastAPI backend exposes Prometheus-compatible metrics at `GET /metrics` (no auth required).
- Key series emitted:
  - `ai_inbox_ingestion_runs_total{run_source="manual|autosync",status="success|partial|error"}`
  - `ai_inbox_ingestion_duration_ms_histogram` (bucketed run durations)
  - `ai_inbox_gmail_errors_total{error_code=...}`
  - `ai_inbox_drafts_generated_total`
  - `ai_inbox_replies_sent_total`
- Scrape the endpoint with a Prometheus server or inspect locally: `curl http://localhost:8000/metrics | grep ai_inbox`.
- Metrics are updated inside the ingestion, Gmail, draft, and reply workflows so the gauges reflect real operator activity.

### Admin APIs & console

- Admin-only REST endpoints:
  - `GET /api/v1/admin/users` returns high-level stats per user (email totals, important counts, last sync time).
  - `GET /api/v1/admin/ingestion-runs?limit=50&offset=0` lists ingestion runs across the tenant with pagination.
- These routes require the authenticated user to have `is_admin=true`; non-admins receive HTTP 403.
- The Next.js app ships two admin screens:
  - `/admin/dashboard` – KPIs (total users/emails, recent ingestion errors) plus a table of latest runs.
  - `/admin/users` – sortable directory of users with Gmail linkage state and sync recency.
- Navigation to these pages only appears for admins, but you can still deep link directly if the account is eligible.

### Designating administrators

- The `users` table now includes a boolean `is_admin` column (default `false`).
- Grant admin access with a one-off SQL update, e.g.:

  ```sql
  UPDATE users SET is_admin = TRUE WHERE email = 'operator@example.com';
  ```

  Revoke by setting the flag back to `FALSE`.
- After toggling the flag, the user may need to re-authenticate so the frontend context picks up the new role.

### Data model overview

The database currently tracks two core entities:

| Table | Purpose |
| ----- | ------- |
| `users` | Stores inbox operators with unique emails and credential hashes. |
| `email_messages` | Persists Gmail message metadata, text, HTML, labels, and delivery timestamps linked to a user. |

These models underpin the upcoming Gmail ingestion flow:

1. OAuth/Gmail API connectors will ingest messages for each authenticated user.
2. Parsed Gmail payloads will be normalized into the `email_messages` table, preserving labels and body variants.
3. Future processing pipelines (classification, automation triggers) will query these tables to drive operational dashboards and actions.

### Gmail Ingestion Lifecycle

1. **Operator triggers a sync.** Clicking **Sync Inbox** in the dashboard calls `POST /api/v1/gmail/sync` with the authenticated user's session. The request ID middleware assigns a `correlation_id` that will follow the entire run.
2. **The API creates an ingestion run.** `EmailIngestionService.sync_user_mailbox` persists an `IngestionRun` row with `started_at`, `status="success"`, and the same `correlation_id` before any Gmail calls are made.
3. **GmailService talks to Google with retries.**
   - Refreshes (or obtains) an access token using the stored, encrypted Gmail refresh token.
   - Lists recent message IDs via the Gmail REST API.
   - Fetches each message, using `_send_request_with_retry` to apply exponential backoff (`0.5s → 1s → 2s`) for `NETWORK_ERROR` and `TRANSIENT_ERROR` responses surfaced through the `GmailError` taxonomy.
4. **EmailIngestionService processes each payload.** For every message it:
   - Decrypts/encrypts bodies transparently so data remains protected at rest.
   - Runs `AIService` classification, normalises the category (`INVOICE`, `CUSTOMER_SUPPORT`, `LEAD`, `ADMIN`, `PERSONAL`), and sets the `is_important` flag.
   - Upserts the `EmailMessage` row, keeping thread metadata and timestamps current.
   - Tracks `ingested_count`, `important_count`, and flips the run status to `partial` if any fetch fails after retries.
5. **Run metrics feed observability.** At completion (success or failure) the run records `finished_at`, `duration_ms`, final `status`, and any `error_message`. The response body includes `run_id` and `correlation_id`, while `/api/v1/me/stats` and `/api/v1/me/ingestion-runs` read directly from the same persisted data.

#### Stats & Insights

- `GET /api/v1/emails/stats` – system-wide snapshot for dashboards and smoke checks.
- `GET /api/v1/me/stats` – authenticated user's metrics used by the "Insights" panel.

`/api/v1/me/stats` returns:

- Counts per AI category (`INVOICE`, `CUSTOMER_SUPPORT`, `LEAD`, `ADMIN`, `PERSONAL`).
- `total_emails`, `important_count`, `emails_last_24h`, and `draft_count`.

Values are computed from `EmailMessage.ai_category`, `EmailMessage.is_important`, and associated drafts, guaranteeing the dashboard stays in sync with the latest ingestion run.

#### Gmail Reliability & Retry Behavior

- Gmail responses are mapped to the `GmailError` enum (`INVALID_GRANT`, `RATE_LIMIT`, `QUOTA_EXCEEDED`, `NETWORK_ERROR`, `TRANSIENT_ERROR`, `PERMANENT_ERROR`).
- Network and transient errors automatically retry with exponential backoff; other failures short-circuit so operators get immediate feedback.
- The sync endpoint surfaces structured errors to clients:

  | Code | HTTP | Meaning | Suggested action |
  | ---- | ---- | ------- | ---------------- |
  | `gmail_not_linked` | 400 | Gmail OAuth has not been completed. | Use **Connect Gmail** to establish the link. |
  | `gmail_reauth_required` | 401 | Refresh token revoked/expired (`invalid_grant`). | Re-run the OAuth flow to refresh tokens. |
  | `gmail_rate_limited` | 429 | Gmail quota or rate limit hit. | Wait and retry after the cooling-off period. |
  | `gmail_transient_error` | 503 | Temporary Gmail outage or network blip. | Retry shortly; the service will usually recover. |
  | `gmail_unknown_error` | 502 | Unexpected Gmail response. | Retry; escalate with the correlation ID if it persists. |
  | `server_error` | 500 | Internal failure before contacting Gmail. | Retry; raise a ticket if it repeats. |

Every response embeds the `correlation_id`, allowing support and SREs to cross-reference structured logs and the matching `IngestionRun` row.

#### Ingestion History

- `IngestionRun` stores `user_id`, timestamps, status (`success`, `partial`, `error`), counts (`ingested_count`, `important_count`, `draft_count_created`), `duration_ms`, `error_message`, and `correlation_id`.
- `GET /api/v1/me/ingestion-runs` returns the latest runs (paginated, newest first) for the signed-in user.
- `GET /api/v1/me/ingestion-runs/{id}` returns full details, including any error message, making it easy to debug partial runs or confirm retry behaviour.

Use these endpoints together with `/api/v1/me/stats` to build health checks, alerting rules, or historical analytics.

### Background Gmail Autosync

The platform can keep inboxes fresh without manual clicks via a background scheduler:

1. **SyncSchedule model** – each user has at most one schedule row with `frequency_minutes` (default 15) and `last_scheduled_at`. Frequency `0` disables autosync.
2. **Scheduler loop** – on FastAPI startup (when `AUTOSYNC_ENABLED=true`), an asyncio task wakes every `AUTOSYNC_POLL_INTERVAL_SECONDS` (default 60s), finds schedules whose `last_scheduled_at + frequency` is due, and enqueues ingestion.
3. **Concurrency lock** – `IngestionLock` holds a per-user lease (default TTL 5 minutes via `AUTOSYNC_LOCK_TTL_SECONDS`). If a lock exists the run is skipped, preventing overlapping manual/autosync syncs.
4. **Ingestion execution** – once a lock is acquired, `EmailIngestionService.sync_user_mailbox` runs with `run_source="autosync"` and links the corresponding `schedule_id`. Structured logs include `correlation_id`, `run_id`, and `schedule_id` for observability.
5. **Schedule persistence** – regardless of run outcome, `last_scheduled_at` is updated so retries follow the configured cadence.

#### Sync Settings (Dashboard)

- The **Sync Settings** card lets operators toggle autosync and choose a cadence (5–60 minutes). Changes call `PUT /api/v1/me/sync-schedule`.
- The panel shows the most recent scheduled timestamp and the next projected run based on server data.
- Disabling autosync stores `frequency_minutes=0`, which removes runs from the scheduler until re-enabled.

#### Reliability & Limits

- Autosync honours the Gmail error taxonomy: transient/rate-limit errors are logged and surfaced in `IngestionRun` history with `run_source="autosync"`.
- Locks guarantee at most one active ingestion per user even if manual and background syncs collide.
- Tweak scheduling through env vars:
  - `AUTOSYNC_ENABLED`, `AUTOSYNC_POLL_INTERVAL_SECONDS`
  - `AUTOSYNC_DEFAULT_FREQUENCY_MINUTES`, `AUTOSYNC_MIN_FREQUENCY_MINUTES`, `AUTOSYNC_MAX_FREQUENCY_MINUTES`
  - `AUTOSYNC_LOCK_TTL_SECONDS`
- Scheduler safeguards:
  - `AUTOSYNC_MAX_USERS_PER_TICK` caps how many users run per loop (defaults to 50).
  - `AUTOSYNC_FAILURE_WINDOW` skips users with repeated autosync failures so support can intervene first.

> **Prod tip:** Set `AUTOSYNC_ENABLED=false` on secondary replicas or during incident response to avoid duplicate ingestion. Increase `AUTOSYNC_POLL_SECONDS` and reduce `AUTOSYNC_MAX_USERS_PER_TICK` if Gmail quotas are tight.

#### Smoke Test Checklist

1. Start the stack: `docker compose -f infrastructure/docker-compose.yml up --build`.
2. Register/login, connect Gmail, and ensure a manual sync succeeds.
3. Visit **Sync Settings**, enable autosync (e.g., 5 minutes), and save.
4. Wait for the interval (or temporarily lower `AUTOSYNC_POLL_INTERVAL_SECONDS` in `.env`) and monitor logs for `run_source="autosync"` entries.
5. Confirm `/api/v1/me/ingestion-runs` shows new runs with the autosync badge in the dashboard history.
6. Trigger a manual sync to ensure locks allow sequential runs but avoid overlap (only one active ingestion at any given time).

### Running backend tests

Build the backend image once (needed if dependencies changed):

```bash
docker compose -f infrastructure/docker-compose.yml build backend
```

Run the full backend suite inside the container:

```bash
docker compose -f infrastructure/docker-compose.yml run --rm backend pytest
```

Run only the autosync tests:

```bash
docker compose -f infrastructure/docker-compose.yml run --rm backend pytest backend/tests/test_autosync.py
```

When adjusting frequency, the scheduler resets `last_scheduled_at` so the next run fires immediately after the change, making it easy to validate settings during QA.


### Local development with Docker Compose

The project ships with Docker Compose definitions to run the full stack locally.

1. Copy the example env file and fill in secrets:

   ```bash
   cp .env.example .env
   # Fill in JWT, Fernet, Google OAuth, and OpenAI keys as needed.
   ```

2. Start the stack:

   ```bash
   docker compose -f infrastructure/docker-compose.yml up --build
   ```

   This launches PostgreSQL, the FastAPI backend (port 8000), and the Next.js frontend (port 3000).

3. Apply database migrations inside the backend container:

   ```bash
   docker compose -f infrastructure/docker-compose.yml run --rm backend \
     sh -c "cd backend && alembic upgrade head"
   ```

4. (Optional) Seed demo data:

   ```bash
   docker compose -f infrastructure/docker-compose.yml run --rm backend \
     sh -c "cd backend && python -m scripts.seed_data"
   ```

5. Visit http://localhost:3000 to access the dashboard.

### Frontend backend dependency

The Next.js dashboard calls the email stats endpoint. Configure the API location with `NEXT_PUBLIC_API_URL` (defaults to `http://localhost:8000`), then reload the frontend to fetch live counts.

### Gmail OAuth Integration

Real Google OAuth2 support is implemented for Gmail account linking:

#### User Model
- New nullable fields on `users`:
  - `gmail_email` – the linked Gmail address
  - `gmail_refresh_token` – stored for token refresh without re-authentication

#### OAuth Service (`GoogleOAuthService`)
- Implements real HTTP exchanges with Google OAuth endpoints
- Scopes: `gmail.modify` (for future message operations) + `userinfo.email` (to fetch Gmail address)
- Methods:
  - `get_authorization_url(state)` – builds Google consent URL
  - `exchange_code_for_tokens(code)` – exchanges auth code for access/refresh tokens via `https://oauth2.googleapis.com/token`
  - `refresh_access_token(refresh_token)` – refreshes expired access tokens
  - `fetch_user_email(access_token)` – fetches Gmail address from Google userinfo endpoint

#### OAuth Endpoints
- `GET /api/v1/oauth/google/login?state=<optional>`
  - Requires `Authorization: Bearer <token>` header.
  - Returns: `{"authorization_url": "<Google consent URL>"}` which the frontend can use to redirect the user.

- `GET /api/v1/oauth/google/callback?code=<code>&state=<state>`
  - Requires `Authorization: Bearer <token>` header (the frontend exchanges the code server-side).
  - Exchanges the authorization code for tokens.
  - Fetches the user's Gmail address.
  - Persists `gmail_email` and `gmail_refresh_token` to the authenticated user.
  - Returns: `{"status": "linked", "gmail_email": "<email>", "has_refresh_token": true/false}`

#### Setup & Testing

1. **Create a Google Cloud OAuth client:**
   - Go to [Google Cloud Console](https://console.cloud.google.com)
   - Create a new OAuth 2.0 Web Application credential
   - Add redirect URI: `http://localhost:8000/api/v1/oauth/google/callback` (dev) or your production domain

2. **Configure environment:**
   ```bash
   # backend/.env
   GOOGLE_CLIENT_ID=<your-client-id>
   GOOGLE_CLIENT_SECRET=<your-client-secret>
   GOOGLE_OAUTH_REDIRECT_URI=http://localhost:8000/api/v1/oauth/google/callback
   ```

3. **Test the flow:**
   ```bash
   # Get authorization URL
   curl "http://localhost:8000/api/v1/oauth/google/login?state=test"
   
   # After user approves, Google redirects to callback with code
   # (In production, frontend handles this redirect)
   curl "http://localhost:8000/api/v1/oauth/google/callback?code=<code>&state=test"
   ```

4. **Verify persistence:**
   ```bash
   # Check database
   docker compose -f infrastructure/docker-compose.yml exec db psql -U postgres -d ai_inbox_ops_manager -c "SELECT email, gmail_email, gmail_refresh_token FROM users;"
   ```

#### Security Notes
- **Never use production Gmail accounts during development.** Use test accounts only.
- Refresh tokens are stored in the database; ensure proper encryption in production.
- The callback currently links to the first user as a placeholder; implement JWT auth to identify the actual user.

### App authentication (JWT)

API access now requires a short-lived JWT obtained via the built-in auth routes:

```bash
# Register a user
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"changeme"}'

# Login to retrieve a JWT (form-encoded as required by OAuth2PasswordRequestForm)
ACCESS_TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=test@example.com&password=changeme" | jq -r '.access_token')

# Fetch the authenticated profile
curl -H "Authorization: Bearer ${ACCESS_TOKEN}" http://localhost:8000/api/v1/auth/me
```

Use this token when calling Gmail endpoints to link accounts or trigger ingestion.

Example production-style JWT env configuration:

```bash
# .env (do not commit this file)
JWT_SECRET_KEY=$(openssl rand -base64 64)
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30
JWT_REFRESH_TOKEN_EXPIRE_DAYS=7
```

> **Refresh tokens:** A long-lived refresh token flow is recommended for production deployments (planned TODO). Store refresh tokens securely (encrypted at rest, tied to device/session metadata) and rotate when compromised.

### Frontend auth (development level)

The Next.js frontend offers a minimal auth experience suitable for local testing:

- Pages: `/auth/register` and `/auth/login` allow users to create an account and obtain a JWT.
- Tokens are stored in `localStorage` via a lightweight `AuthProvider` context (⚠️ for dev only; migrate to httpOnly cookies or secure storage before production).
- The header displays the current authentication state and exposes a logout button.
- Dashboard API calls automatically include the bearer token so stats and Gmail sync operate per-user.

Workflow:

1. Visit `/auth/register` (or `/auth/login` if you already have an account).
2. After login, you’ll be redirected to `/` with your stats scoped to the authenticated user.
3. Use Gmail linking/sync from the dashboard context; all requests include your JWT automatically.

### AI classification

The ingestion pipeline assigns an `ai_category` to each Gmail message. Categories feed the dashboard metrics and map to:

- `INVOICE` – Billing or payment-related threads that typically require finance follow-up.
- `CUSTOMER_SUPPORT` – Active support conversations that need operator attention.
- `LEAD` – Potential business opportunities and inbound sales leads.
- `ADMIN` – Internal coordination, operations, HR, and other administrative traffic.
- `PERSONAL` – Non-work or miscellaneous conversations flagged for awareness only.

**Classification modes:**

1. **LLM-based (recommended)**: When `OPENAI_API_KEY` is configured, the system uses OpenAI's API with a deterministic prompt (temperature=0) to classify emails. This provides nuanced, context-aware classification.
2. **Heuristic fallback**: If the LLM is unavailable, misconfigured, or fails, the system automatically falls back to keyword-based heuristics.

**Setup for LLM classification:**

1. Obtain an OpenAI API key from [platform.openai.com](https://platform.openai.com).
2. Set in `.env`:
   ```bash
   OPENAI_API_KEY=sk-...
   AI_MODEL_NAME=gpt-4o-mini  # or gpt-4-turbo, gpt-3.5-turbo
   ```
3. Install the OpenAI package:
   ```bash
   pip install openai
   ```

**Example classification prompt:**

```
System: You are an email classification assistant. Classify the given email into exactly one of these categories:
- action_required: Email requires immediate action or response (urgent, time-sensitive, or blocking)
- awaiting_reply: Email is waiting for a response or follow-up from the user
- auto_handled: Email is low-priority, promotional, or can be auto-archived (newsletters, marketing, unsubscribe)
- triage: Default category for emails that don't fit the above

Respond with ONLY the category name, nothing else.

User: Subject: Urgent: Server Down
Body: Our production server is down. Need immediate action.

Response: action_required
```

**Performance notes:**

- **LLM latency**: ~500ms–2s per email (depends on model and API load).
- **Token cost**: ~100–200 tokens per email with gpt-4o-mini (~$0.0001–0.0002 per email).
- **Heuristic latency**: <1ms per email (negligible).
- **Fallback behavior**: Any LLM failure (timeout, API error, invalid output) triggers heuristic classification automatically with a warning log.

Existing records are reclassified on every sync so refinements take effect immediately.

Manual test:

```bash
# After linking Gmail in the UI…
curl -H "Authorization: Bearer ${ACCESS_TOKEN}" -X POST http://localhost:8000/api/v1/gmail/sync

curl -H "Authorization: Bearer ${ACCESS_TOKEN}" http://localhost:8000/api/v1/emails/stats
```

Expect the counts to include categories beyond `triage` once real mailbox content is ingested.

### Gmail ingestion pipeline & history

With Gmail linked, you can pull real messages into the local database:

- Endpoint: `POST /api/v1/gmail/sync`
  - Preconditions: at least one user exists and has completed the Gmail OAuth flow above (so `gmail_refresh_token` is saved).
  - Behaviour: refreshes the user's Gmail access token, fetches recent `INBOX` messages via the Gmail REST API, and upserts them into the `email_messages` table with the latest AI classification and importance flags.
- Response: `{"status":"ok","ingested":<count>,"classified":<count>,"user_id":<id>,"run_id":<ingestion_run_id>}`

Every sync persists an `IngestionRun` record capturing start/finish times, counts, errors, and the correlation ID used for logging. The dashboard "Sync History" section calls `GET /api/v1/me/ingestion-runs` and `GET /api/v1/me/ingestion-runs/{id}` to surface this telemetry for operators.

Example usage:

```bash
curl -H "Authorization: Bearer ${ACCESS_TOKEN}" -X POST http://localhost:8000/api/v1/gmail/sync

curl -H "Authorization: Bearer ${ACCESS_TOKEN}" http://localhost:8000/api/v1/emails/stats
```

The stats endpoint (and dashboard) will reflect the newly ingested Gmail messages.

#### Gmail sync error behaviour

`POST /api/v1/gmail/sync` returns structured error payloads to help operators react quickly and support teams trace failures. Each error response includes a machine-friendly `code`, human-readable `detail`, and the originating `correlation_id` (mirrors structured logs and the saved `IngestionRun`).

| Code | HTTP | Meaning | Suggested action |
| ---- | ---- | ------- | ---------------- |
| `gmail_not_linked` | 400 | User never completed Gmail OAuth. | Open the dashboard and press **Connect Gmail**. |
| `gmail_reauth_required` | 401 | Refresh token revoked or expired (`invalid_grant`). | Reconnect Gmail using the OAuth flow. |
| `gmail_rate_limited` | 429 | Gmail quota or rate limit reached. | Wait a few minutes before retrying. |
| `gmail_transient_error` | 503 | Temporary Gmail outage or network failure. | Retry later; issue is typically short-lived. |
| `gmail_unknown_error` | 502 | Unexpected Gmail response. | Retry, then escalate with the correlation ID if it persists. |
| `server_error` | 500 | Internal error before reaching Gmail. | Retry; if persistent, raise a ticket with the correlation ID. |

Example response:

```json
{
  "detail": "Gmail is temporarily unavailable. Please try again shortly.",
  "code": "gmail_transient_error",
  "correlation_id": "9135c6b4-74d2-4b9e-9ee6-0c8e57b2b4dd"
}
```

When raising incidents, include the `correlation_id` so backend logs and ingestion run records can be inspected quickly.

> **Security note:** Only use test Google accounts in development. Never commit client secrets, refresh tokens, or logs that may contain sensitive data. For production, add encryption at rest for stored refresh tokens and replace the placeholder "first user" lookup with authenticated user context.

### Email browsing and detail views

The frontend provides a full email browsing experience:

- **Email list by category** (`/emails/[category]`): Browse emails filtered by `ai_category` (e.g., `/emails/action_required`). Cards show subject, snippet, timestamp, and category badge.
- **Email detail** (`/emails/detail/[id]`): Full email view with subject, body (HTML or plain text), labels, and classification tag. Includes a placeholder for "Generate draft reply" (TODO).
- **Dashboard integration**: Click any category card on the stats dashboard to jump to that category's email list.

Backend endpoints:

- `GET /api/v1/emails?category=<category>&limit=20&offset=0` – List emails for authenticated user, optionally filtered by category.
- `GET /api/v1/emails/{id}` – Fetch full email details (requires ownership).

### Reply draft generation

Users can generate AI-written reply drafts for any email and edit/save them before sending.

**Workflow:**

1. Open an email detail page (`/emails/detail/{id}`).
2. Click "Generate Draft Reply" button.
3. LLM generates a concise, professional reply based on the original email.
4. Edit the draft text in the textarea.
5. Click "Save Draft" to persist changes.
6. Click "Send Reply" to push the response to Gmail. The system uses the stored Gmail refresh token to obtain an access token, constructs an RFC 2822 message with appropriate `In-Reply-To` / `References` headers, and dispatches it using the Gmail API.

**Backend endpoints:**

- `POST /api/v1/emails/{id}/drafts/generate` – Generate a new draft or regenerate an existing one.
- `GET /api/v1/emails/drafts/{draft_id}` – Fetch a draft by ID.
- `PUT /api/v1/emails/drafts/{draft_id}` – Update draft text.
- `POST /api/v1/emails/drafts/{draft_id}/send` – Send draft as reply via Gmail (requires linked Gmail account).

**Draft generation:**

- Uses OpenAI API (same as email classification).
- Prompt: "Generate a concise, courteous reply to the given email. 2–4 sentences, professional but friendly."
- Temperature: 0.7 (slightly higher than classification for more natural replies).
- Latency: ~500ms–2s per draft.
- Token cost: ~150–250 tokens per draft (~$0.00015–0.00025 with gpt-4o-mini).

**Database:**

- `email_drafts` table: id, user_id, email_message_id (FK), draft_text, created_at, updated_at.
- Drafts are user-scoped; only the owner can view/edit/send.
- Drafts are deleted when the associated email is deleted (cascade).

### Privacy & security controls

#### Data export API

- `POST /api/v1/me/export` returns a JSON snapshot of the authenticated user's profile, Gmail metadata, drafts, and ingestion history.
- Export requests are logged via the `AuditLog` table (`DATA_EXPORT`).
- **TODO:** require a recent re-authentication challenge before allowing export in production.

#### Right-to-delete API

- `DELETE /api/v1/me/delete` removes the authenticated user, associated Gmail linkage, drafts, emails, ingestion runs, schedules, and locks in a single transaction.
- The deletion is recorded via `AuditAction.DATA_DELETE` with the user's email metadata.
- **TODO:** enforce fresh re-authentication before processing deletion.

#### Audit logging

- The `audit_logs` table captures critical user actions (login/logout, Gmail linking, manual/autosync ingestion, draft generation/sending, data export/delete) with structured JSON metadata.
- Each audit entry stores `correlation_id` so events can be traced through logs and request context.
- Use the helper `app.services.audit_service.log_action` to record new events consistently.

#### Encryption key rotation script

- Rotate Fernet encryption keys with:

  ```bash
  cd backend
  python -m scripts.rotate_encryption_key --new-key <base64-fernet-key>
  ```

- Optional flags:
  - `--old-key <key>` – override the current key if `settings.ENCRYPTION_KEY` is not the live key.
  - `--dry-run` – decrypt and re-encrypt in memory but roll back instead of committing changes (useful for smoke tests).
  - `--log-level DEBUG` – enable verbose output.
- Always take the application offline (or ensure no new records are written) while rotation runs, and update `ENCRYPTION_KEY` immediately after a successful commit.
- Failures raise `RotationError` and roll back the transaction; inspect logs for the offending record ID.

### Email content encryption

- Gmail refresh tokens and email bodies are encrypted at rest using the same Fernet key (`ENCRYPTION_KEY`).
- `EmailMessage` stores `encrypted_body_text` / `encrypted_body_html` columns; application code decrypts transparently when rendering.
- Subject lines and snippets remain in plaintext to support dashboard queries and previews without full decryption.
- Use the rotation script documented above to re-encrypt stored data whenever the Fernet key changes.

### Refresh token encryption

Gmail refresh tokens are encrypted at rest using Fernet symmetric encryption. This ensures that even if the database is compromised, the tokens cannot be used directly without the encryption key.

**Setup:**

1. Generate an encryption key:
   ```bash
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
2. Set `ENCRYPTION_KEY` in `.env`:
   ```bash
   ENCRYPTION_KEY=<generated-key>
   ```

**How it works:**

- When a user links Gmail, the refresh token is encrypted before being stored in the database.
- When the service needs to refresh the access token, it decrypts the stored token in memory, uses it, and discards the plaintext.
- If the encryption key is missing or invalid, operations fail gracefully with clear error messages.

**Security notes:**

- The encryption key must be kept secure and never committed to source control.
- Rotate the key periodically in production (see rotation script above).
- Use a strong, randomly generated key (Fernet keys are 32 bytes of URL-safe base64).

## Infrastructure

To build and run the stack with Docker Compose:

```bash
cd infrastructure
docker compose up --build
```

This spins up the backend, frontend, and a PostgreSQL database using stub configurations suitable for local development.

### Container workflow (recommended for end-to-end testing)

All commands below are executed from the repository root.

#### Start services

```bash
docker compose -f infrastructure/docker-compose.yml up -d --build
```

This launches three containers:

- `db` (PostgreSQL 16, exposed on localhost:5432)
- `backend` (FastAPI, exposed on localhost:8000)
- `frontend` (Next.js dev server, exposed on localhost:3000)

#### Stop and clean up

```bash
docker compose -f infrastructure/docker-compose.yml down
```

Add `--volumes` if you want to remove the PostgreSQL data volume as well.

#### Run Alembic migrations inside the backend container

```bash
docker compose -f infrastructure/docker-compose.yml run --rm backend alembic upgrade head
```

#### Seed demo data inside the backend container

```bash
docker compose -f infrastructure/docker-compose.yml run --rm backend python scripts/seed_data.py
```

#### Verify the stats endpoint from the host

```bash
curl -s http://localhost:8000/api/v1/emails/stats
```

Example response (captured after running the seed script):

```json
{
  "action_required": 1,
  "awaiting_reply": 1,
  "auto_handled": 1,
  "triage": 2,
  "total": 5
}
```

#### Frontend configuration notes

- `backend/.env` must set `POSTGRES_HOST=db` when the backend runs in Docker so it can reach the PostgreSQL container.
- The frontend uses `process.env.NEXT_PUBLIC_API_URL` (default `http://localhost:8000`) to call the backend stats endpoint. Adjust this variable in `frontend/.env.local` if the backend is exposed elsewhere.

## Project Structure

```
ai-inbox-ops-manager/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── db/
│   │   └── models/
│   ├── main.py
│   ├── requirements.txt
│   └── tests/
├── frontend/
│   ├── app/
│   ├── public/
│   ├── styles/
│   └── package.json
├── infrastructure/
│   ├── backend/
│   ├── frontend/
│   └── docker-compose.yml
└── README.md
```

Happy building!


Temperory Style updates 
def css jab :
heighter kayron 
print if value : 15 
elif : 
value > 15 
print : "This is an invalid argument""
byterta 
else : pass


Test_encryption 


Letsrt : 
jertmant nbjbj 
pymongo referterisation 


pymongo deknkb