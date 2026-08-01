# VoiceHR Agent Context & Rules

## Application Purpose
VoiceHR is an automated voice interview and evaluation system. It conducts 4-task audio interviews (in English or French), transcribes candidate responses, evaluates performance across 5 linguistic dimensions, and delivers detailed recruiter reports.

## Key Rules & Constraints
- **Session Lifecycle**: Created -> Consented -> Active -> Completed / Inconclusive / Expired.
- **Languages Supported**: English (EN), French (FR).
- **Token Formats**: 32-byte base64url URL tokens for interview links and report links.
- **Scoring Dimensions**: 1. Interaction & Comprehension, 2. Fluency, 3. Grammar, 4. Vocabulary, 5. Pronunciation.
- **Inconclusive Conditions**: < 3 completed tasks or < 180s candidate speech.
- **SLA**: Recruiter evaluation report generated within 3 minutes of interview completion.
