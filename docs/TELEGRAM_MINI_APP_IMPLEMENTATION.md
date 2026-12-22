# Telegram Mini App — implementation notes

## Architecture

- The existing Uimate HTML/CSS/JavaScript frontend is the single shared UI. Telegram does not use a parallel dashboard page.
- Telegram Serverless hosts the static contents of the `web/` directory. FastAPI remains the canonical API, authentication backend, and data source.
- SQLite remains the canonical database. No LMS data is copied into Telegram Serverless storage.
- The shared frontend loads `telegram-runtime.js` before `app.js`. The runtime detects Telegram, verifies the raw `Telegram.WebApp.initData` through FastAPI, and keeps the returned short-lived Bearer token in memory only.
- In a normal browser, the existing cookie-based API behavior remains unchanged.
- In Telegram, API requests target the configured `uimate-api-base` origin, omit cookies, and send the Bearer token.
- The backend verifies the Telegram initData HMAC and freshness. It never trusts `initDataUnsafe`.
- An already-authenticated Uimate website session creates a short-lived, one-time linking code at `POST /api/telegram/link-code`. The user enters it in the Mini App once.
- Sync progress uses polling in Telegram because EventSource cannot attach the custom Authorization header used here.
- Service Worker registration is disabled in Telegram mode to avoid stale/cross-origin application caching.

## Static hosting

Configure the Telegram Serverless project to publish the existing frontend directory:

```json
{
  "$schema": "./node_modules/@tgcloud/cli/schema/tgcloud.json",
  "static": {
    "source": "web",
    "headers": [
      {
        "path": "/*",
        "set": {
          "Referrer-Policy": "no-referrer",
          "X-Content-Type-Options": "nosniff"
        }
      },
      {
        "path": "/index.html",
        "set": {
          "Cache-Control": "no-cache"
        }
      },
      {
        "path": "/static/js/*",
        "set": {
          "Cache-Control": "no-cache"
        }
      }
    ]
  }
}
```

Do not run a build step or introduce a second frontend framework for this arrangement.

The HTML uses root-relative asset paths such as `/static/js/app.js`, so the static host must publish `web/` as the site root.

The local CLI project is already linked to Serverless app `app8931423726`. After confirming `npx tgcloud status` shows the expected static source, deploy **only** the static directory with `npx tgcloud push web/`. This targeted push avoids publishing the CLI's locally scaffolded starter handler/schema; do not use an unqualified full-project push for this static-only integration. The CLI prints the hosted URL after deployment.


Static response headers are configured in `tgcloud.jsonc`: use `Referrer-Policy: no-referrer` and `X-Content-Type-Options: nosniff` globally, and disable caching for `/index.html` and `/static/js/*` so Telegram users receive runtime updates. Do not add `X-Frame-Options` or a restrictive `frame-ancestors` policy: Telegram Web may render the Mini App in an iframe.


## First-run account linking

1. Sign in to Uimate in a normal browser at `https://uimate.ir`.
2. Open `https://uimate.ir/telegram-connect` and generate the one-time code.
3. Return to the Uimate Mini App in Telegram and enter the code in the shared frontend's authentication gate.
4. On later launches, fresh Telegram initData is exchanged for a new access token automatically.

The linking code is a bearer secret: do not share it or put it in logs, analytics, URLs, or support messages.

## Deployment configuration

Set the following secret in the FastAPI hosting environment:

- `TELEGRAM_BOT_TOKEN`: the token of the bot that owns this Mini App. Store it only in the hosting provider's secret/environment settings; never commit it.

Set `LMS_CORS_ORIGINS` on the FastAPI host to include the exact HTTPS origin assigned to the Telegram Serverless static app. Keep the existing allowed origins and add the Serverless origin; do not use a wildcard with credentials enabled. The linked Serverless app ID observed during local CLI setup is `app8931423726`, so its expected origin is `https://app8931423726.tgcloud.ai` (confirm the exact URL printed by `tgcloud push` before saving the environment variable).

Set the frontend API origin in `web/index.html` using the `uimate-api-base` meta tag. The current production API origin is `https://uimate.ir`.

Then configure the bot's Main Mini App or menu button to use the HTTPS URL assigned to the Telegram Serverless static app. Do not point the bot back to the legacy FastAPI `/telegram-app` page.

## Telegram-native UI integration

The shared runtime now integrates the Telegram WebApp presentation APIs:

- Telegram color scheme and theme parameters are observed through `themeChanged`. An explicitly selected Uimate manual theme remains authoritative; system theme mode follows Telegram.
- Safe-area and content-safe-area inset values are exposed as CSS custom properties (`--tg-safe-top`, `--tg-safe-bottom`, `--tg-content-safe-top`, and `--tg-content-safe-bottom`) and refreshed when Telegram reports viewport/inset changes.
- Telegram BackButton is shown on non-root hash routes and returns the shared frontend to its root route. At the root, Telegram's native BackButton is hidden.

These behaviors still require visual verification in current iOS and Android Telegram clients before release.

## Telegram proxy navigation authentication

A normal browser navigation cannot attach the Mini App's in-memory Bearer token. The Mini App therefore intercepts first-party LMS proxy page links and requests a short-lived navigation ticket from FastAPI.

- Ticket creation requires a valid Bearer session whose server-side `user_agent` is exactly `Telegram Mini App`.
- Only LMS URLs accepted by the existing proxy host allowlist can be ticketed. The validator also rejects embedded URL credentials and nonstandard ports (only the normal HTTP/HTTPS ports are accepted).
- The random ticket is stored as a hash, expires after 60 seconds, and is consumed once inside a database transaction.
- The ticket is carried in the navigation URL fragment, which is not sent in HTTP requests or Referer headers; the intermediary page removes it from browser history before exchanging it.
- After successful exchange, the stored LMS target URL is blanked in the same transaction so it is not retained with the consumed ticket.
- Ticket exchange creates a separate random proxy credential, stores only its hash, and sets an HttpOnly, SameSite=Lax cookie scoped to `/api/jaam-proxy`.
- The proxy credential expires server-side after 15 minutes. It is revoked on Telegram logout, relink, and unlink.
- The original 24-hour Mini App Bearer token is never placed in a URL or cookie.

This supports ordinary first-click navigation to LMS proxy pages and subsequent links/assets served under the proxy path. It does not yet establish compatibility with every LMS form submission, popup, or JavaScript-driven navigation pattern; those need verification in the actual Telegram client. Production must use HTTPS and set `LMS_COOKIE_SECURE=1`.

## Security boundaries

- Never authenticate from `initDataUnsafe`; account-linking codes are entered manually and are never placed in Telegram start parameters or URLs.
- The server verifies the HMAC and a ten-minute freshness window on every launch.
- Link codes are stored as SHA-256 hashes, expire after ten minutes, and are consumed atomically.
- One Telegram identity maps to at most one Uimate account, and one Uimate account maps to at most one Telegram identity.
- The Mini App access token expires after 24 hours, is not written to localStorage or sessionStorage, and is rotated on each new launch.
- Telegram logout revokes the Telegram Bearer session without clearing the browser's website cookie or tearing down the user's shared LMS assistant.
- Do not re-enable legacy shared-chat notification jobs. Notifications require an explicit per-user delivery design and opt-in.

## Current MVP scope

Included in this integration step:
- Shared Uimate frontend as the Telegram static app.
- Telegram initData authentication and first-run linking gate.
- Bearer-authenticated API calls from the shared frontend.
- Cookie authentication retained for normal website sessions.
- Telegram sync polling and Service Worker exclusion.

Still requiring verification before public launch:
- Exact Serverless static-app origin and FastAPI CORS configuration.
- Any direct-download or LMS proxy workflows that navigate outside the API helper.
- Full end-to-end testing inside the actual Telegram client.
- Bot Main Mini App/menu configuration.
- Production environment secret configuration.
