# Telegram Mini App — implementation notes

## Architecture

- The existing FastAPI application remains the single backend and canonical data source.
- The Mini App is served by the same FastAPI origin at `/telegram-app`; no separate frontend framework or database is introduced.
- The Telegram web client sends the raw `Telegram.WebApp.initData` string to FastAPI. The backend verifies its HMAC using `TELEGRAM_BOT_TOKEN`, checks `auth_date`, and never trusts `initDataUnsafe`.
- An already-authenticated Uimate website session creates a short-lived, one-time linking code at `POST /api/telegram/link-code`. The user enters it in the Mini App once.
- The verified Telegram numeric user ID is mapped to one Uimate user in `telegram_accounts`. Subsequent launches authenticate with fresh Telegram initData and do not require another code.
- FastAPI issues a short-lived-in-practice Bearer session stored as a hashed token in the existing `web_sessions` table. The client keeps it in memory only. On the next launch, fresh Telegram initData is exchanged for a new token; the previous Telegram Mini App token is revoked.
- Existing cookie-based website sessions continue to work. Shared user dependencies now accept either the existing cookie or an Authorization Bearer token.
- Sync progress uses polling from the Mini App because EventSource cannot attach the custom Authorization header used here.

## First-run account linking

1. Sign in to Uimate in a normal browser.
2. Open **سایر صفحات → اتصال تلگرام**, or navigate to `/telegram-connect`.
3. Generate the one-time code. It expires after ten minutes and can be used once.
4. Open the Uimate Mini App from the Telegram bot and enter the code.
5. On later launches, Telegram identity is verified and the app signs in automatically.

The linking code is a bearer secret: do not share it or put it in logs, analytics, URLs, or support messages.

## Deployment configuration

Set the following secret in the FastAPI hosting environment:

- `TELEGRAM_BOT_TOKEN`: the token of the bot that owns this Mini App. Store it only in the hosting provider's secret/environment settings; never commit it.

Then configure the bot's Main Mini App or menu button with this HTTPS URL:

- `https://uimate.ir/telegram-app`

The BotFather setup is a manual Telegram-side step. Do not enable public launch until the production environment has the bot token and HTTPS configuration.

## Security boundaries

- Never authenticate from `initDataUnsafe`; account-linking codes are entered manually and are never placed in Telegram start parameters or URLs.
- The server verifies the HMAC and a ten-minute freshness window on every launch.
- Link codes are stored as SHA-256 hashes, expire after ten minutes, and are consumed atomically.
- One Telegram identity maps to at most one Uimate account, and one Uimate account maps to at most one Telegram identity.
- The Mini App token expires after 24 hours, is not written to localStorage or sessionStorage, and is rotated on each new launch.
- Unlinking removes the Telegram identity mapping. Existing sessions should be revoked separately if the user suspects compromise.
- Do not re-enable the legacy shared-chat notification jobs. Notifications require an explicit per-user delivery design and opt-in.

## Current MVP scope

Included:
- Telegram initData verification.
- One-time linking from an authenticated Uimate website session.
- Re-authentication on later launches.
- Bearer support across existing user APIs.
- Dashboard counts, upcoming assignments/events, and sync start/status polling.

Not yet included:
- Telegram bot menu/Main Mini App setup.
- Per-user Telegram notifications and preferences.
- Full navigation parity with the website.
- Production rollout and end-to-end testing inside Telegram.
