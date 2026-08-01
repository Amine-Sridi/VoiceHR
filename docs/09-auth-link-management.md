# Module 09 — Auth / Link Management

## Purpose

Manages the lifecycle of all access tokens in VoiceHR: interview tokens distributed to candidates and report tokens distributed to admins. Enforces link expiry, single-use constraints, and the one-retry policy.

---

## Responsibilities

- Generate cryptographically random, URL-safe tokens for interview links and report links.
- Validate incoming tokens on every API request that requires one.
- Enforce the 7-day TTL on interview links.
- Block access for completed, expired, or invalid tokens.
- Permit exactly one retry per session after an interruption, then block further retries.
- Expose a middleware layer usable by all route handlers.

---

## Token Types

| Token type | Used by | Embedded in |
|---|---|---|
| `interview_token` | Candidate | `/interview/{token}` |
| `report_token` | Admin | `/report/{token}` |

Both are 32-byte URL-safe random strings (Base64url, no padding), generated with `crypto.randomBytes(32)` (Node) or `secrets.token_urlsafe(32)` (Python).

Example token: `dGhpcyBpcyBhIHRlc3QgdG9rZW4gZm9yIFZvaWNlSFI`

---

## Interview Token Lifecycle

```
CREATED  (status: pending,      expires_at: now + 7 days)
   │
   ├─ opened by candidate → validate → status: in_progress
   │
   ├─ interview completes → status: completed   [terminal]
   │
   ├─ interruption + retry → status: in_progress (retry_used = 1)
   │
   ├─ interruption after retry used → status: interrupted [terminal — no more retries]
   │
   └─ expires_at < now → treated as expired      [terminal]
```

---

## Validation Rules

### Interview Token (`GET /api/sessions/{token}/status` and all `/api/sessions/{token}/*`)

| Condition | HTTP response | UI shown to candidate |
|---|---|---|
| Token not found in DB | `404 Not Found` | "This link is not valid." |
| `expires_at < now` | `200` with `status: "expired"` | "This link has expired." |
| `status = 'completed'` or `'evaluated'` | `200` with `status: "completed"` | "You have already completed this interview." |
| `status = 'interrupted'` and `retry_used = 1` | `200` with `status: "completed"` | "You have already completed this interview." |
| `status = 'interrupted'` and `retry_used = 0` | `200` with `status: "in_progress"` | Retry prompt shown |
| `status = 'pending'` or `'in_progress'` | `200` with actual status | Normal flow |

### Report Token (`GET /api/reports/{token}`)

| Condition | HTTP response |
|---|---|
| Token not found | `404 Not Found` |
| Valid token | `200` with report data |

Report tokens do not expire in v0.

---

## Middleware

A `requireValidInterviewToken` middleware is applied to all candidate-facing API routes:

```
GET  /api/sessions/:token/status     ← validation only, no middleware needed
PATCH /api/sessions/:token/consent   ← requireValidInterviewToken
PATCH /api/sessions/:token/start     ← requireValidInterviewToken
PATCH /api/sessions/:token/retry     ← requireValidInterviewToken + requireRetryEligible
PATCH /api/sessions/:token/complete  ← requireValidInterviewToken
```

`requireValidInterviewToken` behaviour:

```
1. Look up token in sessions table
2. If not found → 404
3. If expired (by TTL or status) → 403 { code: "EXPIRED" }
4. If completed → 403 { code: "ALREADY_COMPLETED" }
5. Otherwise → attach session to request context, call next()
```

`requireRetryEligible` (chained after `requireValidInterviewToken`):

```
1. If session.retry_used === 1 → 403 { code: "NO_RETRY_AVAILABLE" }
2. Otherwise → call next()
```

---

## Token Generation

```javascript
// Node.js
import { randomBytes } from 'crypto';

function generateToken() {
  return randomBytes(32).toString('base64url');
}
```

```python
# Python
import secrets

def generate_token() -> str:
    return secrets.token_urlsafe(32)
```

Tokens are generated at session creation time and stored immediately. They are never regenerated after creation.

---

## Link Construction

Interview link:
```
http://localhost:{PORT}/interview/{interview_token}
```

Report link:
```
http://localhost:{PORT}/report/{report_token}
```

`PORT` is read from the `PORT` environment variable (default: `3000`). The base URL is configurable via `BASE_URL` env var for cases where the app runs on a non-localhost address during local testing.

---

## Retry Flow

```
Candidate disconnects mid-interview
  → Module 03 emits session.error
  → PATCH /api/sessions/{token}/complete is NOT called
  → status remains 'in_progress' (or updated to 'interrupted')
  → retry_used is still 0

Candidate reopens link
  → GET /api/sessions/{token}/status → { status: "in_progress" }
  → UI shows Retry Prompt
  → Candidate clicks "Resume Interview"
  → PATCH /api/sessions/{token}/retry
  → server sets retry_used = 1, status = 'in_progress'
  → interview resumes

If candidate disconnects again
  → status set to 'interrupted', retry_used is already 1
  → Next validation → { status: "completed" } (treated as terminal)
  → Evaluation Engine processes whatever audio was captured
```

---

## Security Considerations

- Tokens are 256-bit random values — guessing or brute-forcing is computationally infeasible.
- No sequential IDs or candidate-identifiable information are embedded in tokens.
- Interview tokens and report tokens are stored in the database; both columns have a `UNIQUE` constraint.
- All token lookups are by exact match on an indexed column.
- No token is ever logged in plaintext in application logs.

---

## Dependencies

- `Module 08 — Database & Storage` (token storage and lookup)

---

## Out of Scope (v0)

- Admin authentication (login / session management).
- Token revocation before expiry.
- Token rotation.
- Multi-device or multi-tab protection for the candidate.
- OAuth or SSO integration.
