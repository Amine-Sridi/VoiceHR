# Module 01 — Admin Invite Page

## Purpose

Provides the only entry point for creating a new interview session. The admin supplies candidate details and receives a private, time-limited interview link to forward manually.

---

## Responsibilities

- Render an input form to collect candidate name, email address, and assessment language.
- On submission, call the backend to create a new interview session and return a signed interview link.
- Display the generated link with a one-click copy button.
- Validate all fields client-side before submission.

---

## UI Components

| Component | Description |
|---|---|
| Candidate Name field | Free-text input, required, max 120 chars |
| Candidate Email field | Email input, required, basic format validation |
| Language selector | Radio or dropdown — `English` / `French` |
| Generate Interview Link button | Triggers session creation; disabled while request is in flight |
| Link display area | Shows the full interview URL after creation |
| Copy Link button | Copies the URL to clipboard; shows brief "Copied ✓" feedback |

---

## Interactions

```
Admin fills form → clicks "Generate Interview Link"
  → POST /api/sessions
  → Backend creates session record, returns { session_id, interview_url, expires_at }
  → Link display area reveals the URL
  → Copy button becomes active
```

The form resets after a successful link is generated so the admin can create another session without a page reload.

---

## API Contract

**POST** `/api/sessions`

Request body:
```json
{
  "candidate_name": "string",
  "candidate_email": "string",
  "language": "en" | "fr"
}
```

Response `201 Created`:
```json
{
  "session_id": "uuid",
  "interview_url": "http://localhost:PORT/interview/{token}",
  "expires_at": "ISO-8601 datetime"
}
```

Error responses: `400 Bad Request` for missing/invalid fields.

---

## Validation Rules

- All three fields are required.
- Email must match a standard RFC-5322 pattern.
- Language must be exactly `en` or `fr`.
- Errors are shown inline beneath the relevant field; the button stays disabled until all errors are resolved.

---

## State Machine

```
IDLE → SUBMITTING → SUCCESS
                  ↘ ERROR → IDLE
```

- **IDLE**: form is editable, button enabled (when valid).
- **SUBMITTING**: button shows spinner, inputs locked.
- **SUCCESS**: link area displayed, form cleared.
- **ERROR**: inline error message shown, form re-enabled.

---

## Dependencies

- `Module 08 — Database & Storage` (session write)
- `Module 09 — Auth / Link Management` (token generation)

---

## Out of Scope (v0)

- Sending the invitation email automatically.
- Scheduling or Calendly integration.
- Bulk candidate import.
- Admin authentication / login wall.
