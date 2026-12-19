# Security & privacy
Implemented and covered by tests: Argon2id hashing; JWT validation (expired/forged/alg=none rejected); refresh rotation + reuse detection; lockout after 5 failures/15 min and per-IP rate limits; CSRF; CORS allow-list; strict ownership checks; SQL-injection inertness (ORM, parametrised); security headers (CSP, HSTS in production, X-Frame-Options, nosniff, COOP); production config guard; password-change session revocation; account deletion cascade; audit log without FK to users and with hashed IPs.

Privacy by design: opt-in storage of assessments; unsaved results are never persisted; admins cannot read individual assessments, passwords or tokens; data export and permanent deletion are self-service. Secrets come only from environment variables; none are shipped. XSS: React escapes output and the API sends a restrictive CSP.

Not provided: legal review, DPDP/GDPR/HIPAA compliance certification, penetration testing, a shared-store rate limiter, MFA. The privacy policy, terms and disclaimer pages are templates for a lawyer to review.
