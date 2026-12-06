# NetPulse Security Assessment

## Scope

FastAPI + SQLAlchemy + SQLite backend and React frontend. This assessment covers the implemented Hands-on 9 controls and does not claim production security readiness.

## Classification

| Area | Status | Evidence |
|---|---|---|
| Authentication | Confirmed gap addressed | Argon2 password verification, HS256 JWT, active-user lookup, `/auth/login` and `/auth/me` |
| Authorization | Protected | Read routes require authentication; device registration and status updates require `admin` |
| Validation | Protected | Pydantic request schemas constrain usernames, passwords, devices and status values |
| SQL queries | Already protected | SQLAlchemy parameter binding and repository methods retain parameterized queries |
| XSS | Already protected | React text interpolation and table rendering avoid unsafe HTML; no `dangerouslySetInnerHTML` |
| Error handling | Protected | Generic login/token errors, 401/403 behavior, domain exception handlers and safe validation responses |
| Secrets | Protected locally | JWT secret and demo passwords loaded from ignored `.env`; no passwords or hashes in responses/logs |
| Logging | Protected | Existing structured logging redacts sensitive fields and avoids request bodies |
| CORS | Restricted | Localhost and 127.0.0.1 port 5173, required Authorization/Content-Type/X-Request-ID headers, required methods |
| Security headers | Protected | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` |

## Verified

- Backend suite: 86 passing tests with the existing Starlette/httpx warning.
- Frontend production build: successful.
- Live seeding: first run inserted 2 users; second run skipped 2 users.
- JWT rejects malformed, expired and tampered credentials; inactive users cannot log in.
- Viewer reads are allowed and viewer writes return 403.
- Password hashes are never included in API schemas or responses.

## Residual limitations

- Local HTTP is not HTTPS.
- No MFA or password reset flow.
- Access tokens are memory-only and no refresh tokens are implemented.
- No server-side token revocation or logout invalidation.
- Production rate limiting is not implemented.
- Browser refresh requires login because React intentionally does not persist the JWT.
- Production deployment requires managed secret storage and HTTPS termination.
