# Session Lifecycle Rules

## Status Enum
- `created`: Interview link generated.
- `consented`: Candidate consented to mic access and recording.
- `active`: Interview in progress.
- `completed`: Interview ended normally.
- `inconclusive`: Technical failure or insufficient data (<3 tasks or <180s speech).
- `expired`: Token TTL exceeded (7 days).

## Constraints
- Max 1 retry per session token.
- Expiry TTL: 7 days from creation.
