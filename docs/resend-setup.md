# Email delivery with Resend

CardioInsight AI sends verification and password-reset emails through the **Resend REST API** (backend only). The API key
never reaches the frontend. If `RESEND_API_KEY` is empty the app falls back to SMTP (if `SMTP_HOST` is set), and otherwise to a
development console that **prints the email in the backend log and tells the user nothing was sent**.

## 1. Create the Resend account and API key
1. Sign up at <https://resend.com>.
2. **API Keys → Create API Key**, permission **Sending access**. Copy the `re_...` value (shown once).

## 2. Verify a sending domain (required for real users)
**This is the most common reason "no email arrives".** Until you verify a domain, Resend only lets you send to *your own*
account email (using `onboarding@resend.dev`). Every other recipient is rejected (HTTP 403), and CardioInsight AI will then
correctly report that the email could not be sent.
1. **Domains → Add Domain** (e.g. `yourdomain.com`; a subdomain such as `mail.yourdomain.com` is fine).
2. Add the DNS records Resend shows (SPF/MX and DKIM) at your DNS provider; click **Verify**. Wait for status *Verified*.
3. Choose the sender: `EMAIL_FROM=CardioInsight AI <no-reply@yourdomain.com>` (must be on the verified domain).
You need to own a domain for this. There is no way around that for sending to arbitrary users.

## 3. Variables
| Variable | Example | Notes |
|---|---|---|
| `RESEND_API_KEY` | `re_xxxxxxxx` | Backend only. Secret. |
| `EMAIL_FROM` | `CardioInsight AI <no-reply@yourdomain.com>` | Must be on a verified domain. |
| `FRONTEND_URL` | `https://your-app.vercel.app` | Used to build the links inside the emails. |
| `REQUIRE_EMAIL_VERIFICATION` | `false` | `true` blocks sign-in until verified (a public resend button then appears on the login page). |

## 4. Where to set them
* **Local:** `backend/.env` (copy from `backend/.env.example`). Restart the backend.
* **Render:** service **cardioinsight-api → Environment** → add `RESEND_API_KEY`, `EMAIL_FROM`, `FRONTEND_URL` → *Save* (it redeploys).
* **Vercel:** nothing. The frontend needs no email variables.

## 5. How it behaves
* A message counts as **sent** only when Resend answers 2xx with a message id. Anything else (bad key, unverified domain,
  rate limit, timeout, 5xx) is reported as a failure to the user ("We could not send the verification email...").
  Transient errors (429/5xx/timeouts) are retried once with the same idempotency key, so a retry cannot double-send.
* Registration never fails because email failed: the account is created and the UI says the email could not be sent, with a
  *Resend verification email* button on the dashboard.
* A failed send does **not** invalidate the link from an earlier email and does **not** start the 60 s cooldown.
* Links: 24 h expiry, single use, 384-bit random, stored only as SHA-256 hashes. Expired / already-used / invalid links each show a distinct message.
* "Sent" means *accepted by Resend*. Inbox placement and spam filtering are outside the app's control; SPF/DKIM from step 2 matter.
* Operators see failures in the backend log (`resend delivery failed ... HTTP 403: ...`). API keys, full recipient addresses and links are never logged in production. The admin *System health* panel shows the active provider.

## 6. Verify it yourself (real delivery)
1. Set the variables, restart, open the app, register with an address you control.
2. The toast should read "We sent a verification link to your email." and the email should arrive. Click the button.
3. The dashboard badge changes to *Verified*. Check **Resend → Emails** for the delivery log if nothing arrives.
