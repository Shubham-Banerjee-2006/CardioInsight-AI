# Google sign-in (OAuth 2.0 / OpenID Connect)

Flow: *Continue with Google* → `GET /api/auth/google/login` → Google consent → `GET /api/auth/google/callback` → backend exchanges the
code **server-side** with the client secret (PKCE S256) and verifies state, nonce, ID-token signature, issuer, audience and
expiry → account created/linked → session cookies set → redirect to `/dashboard`. The client secret never reaches the browser.

> **Which redirect URI?** Use the backend's callback route **as reached through your frontend domain**:
> `https://<your-vercel-domain>/api/auth/google/callback`. `vercel.json` proxies `/api/*` to Render, so the OAuth state cookie and
> the login cookies are set on the Vercel domain. **Do not register the `onrender.com` URL**: the state cookie would not be
> sent there and every login would fail with "session expired", and the login cookies would land on a domain the app does not use.
> The backend logs an error at start-up if the redirect host differs from `FRONTEND_URL`.

## 1. Google Cloud Console
1. <https://console.cloud.google.com/> → project selector → **New Project** (name: CardioInsight AI) → Create, then select it.
2. **APIs & Services → OAuth consent screen** (may appear as *Google Auth Platform*):
   * User type **External**. App name `CardioInsight AI`, support email, developer contact email.
   * Scopes: add `openid`, `.../auth/userinfo.email`, `.../auth/userinfo.profile` (these are non-sensitive; no verification review needed).
   * Publishing status **Testing** while developing. **Test users → Add users**: add every Google account that should be able to sign in (up to 100). Accounts not listed see "Error 403: access_denied".
   * When ready for the public: **Publish app → In production**. With only the three basic scopes this does not require Google's security review.
3. **Credentials → Create credentials → OAuth client ID → Web application**, name `CardioInsight web`.
   * **Authorized JavaScript origins** (origins only: no path, no trailing slash):
     `http://localhost:5173` and `https://<your-vercel-domain>`  (add your custom domain too if you use one).
     (This app uses a server-side code flow, so origins are not strictly exercised, but keep them correct.)
   * **Authorized redirect URIs** (exact match, scheme/host/port/path):
     `http://localhost:5173/api/auth/google/callback` and `https://<your-vercel-domain>/api/auth/google/callback`
   * **Create**; copy the **Client ID** and **Client secret**.
4. Google applies changes within minutes (occasionally up to a few hours).

## 2. Variables
```
GOOGLE_CLIENT_ID=<id>.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=<secret>
GOOGLE_REDIRECT_URI=http://localhost:5173/api/auth/google/callback      # production: https://<your-vercel-domain>/api/auth/google/callback
```
* **Local:** `backend/.env`; restart the backend; open the app at `http://localhost:5173` (not `127.0.0.1`: different origin/redirect URI).
* **Render:** Environment → the three variables (+ `FRONTEND_URL=https://<your-vercel-domain>`, `COOKIE_SECURE=true`).
* **Vercel:** nothing, but `frontend/vercel.json` must point at your Render service (see `deployment.md`).
If `GOOGLE_REDIRECT_URI` is blank the backend uses `FRONTEND_URL + /api/auth/google/callback`.

## 3. Behaviour
* New Google user → account created automatically (email verified, no password, role USER).
* Returning Google user → signed in. Same email as an existing **verified** password account → linked; same account, history intact.
* Same email as an existing **unverified** password account → linked, but that account's password is removed and its sessions revoked
  (blocks pre-registration takeover); the person can set a new password via *Forgot password*.
* Only Google accounts with a **verified** email can sign in. Disabled accounts are refused.
* The account chooser is always shown (`prompt=select_account`).

## 4. Errors shown on the login page
| Message | Cause / fix |
|---|---|
| Google sign-in was cancelled | User pressed Cancel at Google. |
| not configured on this server | `GOOGLE_CLIENT_ID/SECRET` empty on the backend. |
| session expired or was invalid | State cookie missing/expired (10 min) or tampered; also happens if the redirect URI host is not the frontend domain. |
| link expired or was already used | Authorization code expired/reused (Google `invalid_grant`). |
| misconfigured on this server | Google rejected the client id/secret (`invalid_client`). Check the values on Render. Details in the backend log. |
| could not be reached | Backend could not load Google's discovery document. |
| Google shows `redirect_uri_mismatch` | `GOOGLE_REDIRECT_URI` ≠ the URI registered in step 1.3 (character for character). |
| Google shows `access_denied` / 403 | Account not in **Test users** while in Testing mode. |
