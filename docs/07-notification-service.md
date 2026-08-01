# Module 07 — Notification Service

## Purpose

Sends a single email to the admin after each interview report is generated. The email contains the overall result and a direct link to the detailed report page. No other automated emails are sent in v0.

---

## Responsibilities

- Listen for a `report.ready` event emitted by `Module 05 — Evaluation Engine`.
- Retrieve the admin email, candidate name, result summary, and report URL from the session record.
- Render an email body (plain text + HTML fallback).
- Deliver the email via a configured SMTP transport.
- Record delivery status (sent / failed) in the database.
- Retry once on transient SMTP failure.

---

## Trigger

The notification is triggered by `Module 05` calling:

```
POST /internal/notify  { session_id }
```

or directly invoking the notification service function after writing the report to the database.

---

## Email Content

### Subject
```
[VoiceHR] Interview result — {candidate_name} ({language}) — {result}
```

Example:
```
[VoiceHR] Interview result — Jane Doe (English) — B2
```

### Body (HTML)

```
Hello,

The VoiceHR interview for {candidate_name} has been completed.

────────────────────────────────
Result:         {result}
Overall Score:  {overall_score} / 100
Confidence:     {confidence}
Language:       {language}
Duration:       {duration}
────────────────────────────────

View the full report and recording here:
{report_url}

This link does not expire.

—
VoiceHR
```

For `INCONCLUSIVE` sessions:

```
Result: Inconclusive
Reason: {inconclusive_reason}

The recording and partial transcript are available at the link above.
```

---

## SMTP Configuration

Configured via environment variables (`.env`):

| Variable | Description |
|---|---|
| `SMTP_HOST` | e.g., `smtp.gmail.com` |
| `SMTP_PORT` | e.g., `587` |
| `SMTP_USER` | Sending address |
| `SMTP_PASS` | App password or OAuth token |
| `SMTP_FROM` | Display name + address, e.g., `VoiceHR <noreply@example.com>` |
| `ADMIN_EMAIL` | Recipient address (single address in v0) |

### Recommended local SMTP options for development

| Option | Notes |
|---|---|
| [Mailpit](https://github.com/axllent/mailpit) | Local SMTP catcher with web UI, zero config |
| Gmail with App Password | Works out of the box; requires 2FA enabled |
| [Resend](https://resend.com) free tier | Simple API + SMTP relay, easy sandbox |

Mailpit is the recommended default for local development: all emails are captured and visible at `http://localhost:8025` without leaving the machine.

---

## Retry Logic

```
Send attempt 1
  → Success → mark delivered, done
  → SMTP error (transient 4xx or timeout):
      wait 30 s
      Send attempt 2
        → Success → mark delivered
        → Failure → mark failed, log error
```

Permanent errors (5xx) are not retried. The failure is logged with the SMTP response code.

---

## Database Update

After each send attempt, write to the `notifications` table:

```sql
INSERT INTO notifications (session_id, sent_at, status, error_message)
VALUES (?, ?, ?, ?);
```

| Column | Type | Notes |
|---|---|---|
| `session_id` | TEXT | FK to sessions |
| `sent_at` | DATETIME | UTC timestamp of attempt |
| `status` | TEXT | `"sent"` or `"failed"` |
| `error_message` | TEXT | SMTP error string, null on success |

---

## Timing Target

The email must be delivered within **3 minutes** of interview completion. Given that the Evaluation Engine targets < 3 minutes for report generation and notification is synchronous after that, the total pipeline must complete in < 3 minutes end-to-end.

---

## Dependencies

- `Module 05 — Evaluation Engine` (report.ready trigger)
- `Module 08 — Database & Storage` (session and notification records)
- `Module 09 — Auth / Link Management` (report token for constructing the URL)
- External: SMTP server or relay

---

## Out of Scope (v0)

- Candidate notification emails.
- Invitation emails sent automatically after link generation.
- Email templating engine (Handlebars, Mjml, etc.) — inline HTML is sufficient.
- Multiple admin recipients.
- Webhook delivery as an alternative to email.
