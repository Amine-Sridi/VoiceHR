# Frontend

Three plain HTML + vanilla JS pages. No framework, no build step. Served as static files by FastAPI from the `/frontend` directory.

---

## Pages Overview

| Page | URL | Who Uses It |
|---|---|---|
| `admin.html` | `http://localhost:8000/admin` | Admin only (local access) |
| `interview.html` | `http://localhost:8000/interview?token={UUID}` | Candidate (any device) |
| `report.html` | `http://localhost:8000/report?token={REPORT_UUID}` | Admin only (direct link) |

---

## admin.html — Invite Page

### Purpose
Admin generates interview links and copies them to send to candidates.

### URL
`http://localhost:8000/admin` — no login required (local-only access is the security model)

### UI Elements
- Text input: Candidate Name
- Email input: Candidate Email
- Select dropdown: Language — English / French
- Button: "Generate Interview Link"
- Output area: copyable link + 7-day expiry notice
- Copy-to-clipboard button

### JS Logic

```javascript
async function generateLink() {
  const payload = {
    candidate_name: document.getElementById('name').value,
    candidate_email: document.getElementById('email').value,
    language: document.getElementById('language').value
  };

  const res = await fetch('/api/invite', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });

  if (!res.ok) {
    const err = await res.json();
    showError(err.detail);
    return;
  }

  const data = await res.json();
  showLink(data.link, data.expires_at);
}
```

### Validation
- All three fields required before enabling the button
- Email validated client-side with `type="email"` input
- Server returns 422 with field-level errors for invalid input (Pydantic)

---

## interview.html — Candidate Page

### Purpose
The candidate's complete interview experience: from consent to post-interview confirmation.

### URL
`http://localhost:8000/interview?token={UUID}` — token read from `URLSearchParams`

### Key Change from Vapi Version
There is no Vapi SDK. Audio is streamed directly over a **native browser WebSocket**. The browser captures mic audio, sends it to FastAPI, and receives TTS audio chunks back — all over one WebSocket connection managed by Pipecat on the server side.

### Flow (5 steps, shown one at a time)

#### Step 1 — Token Validation
On page load, immediately call `GET /api/interview/{token}`.

- If `404` → show: "This link is invalid."
- If `410` → show: "This interview link has expired."
- If `409` → show: "This interview has already been completed."
- If `200` → store `{ candidate_name, language }`, proceed to Step 2

#### Step 2 — Consent Screen
Show:
- Candidate's name and selected language
- Notice: "This interview will be recorded for evaluation purposes."
- Checkbox: "I agree to be recorded."
- Button: "Continue" (disabled until checkbox checked)

#### Step 3 — Mic Test
```javascript
async function testMic() {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const ctx = new AudioContext();
  const analyser = ctx.createAnalyser();
  const source = ctx.createMediaStreamSource(stream);
  source.connect(analyser);
  // Animate level bar using analyser.getByteFrequencyData()
}
```
- Show animated audio level bar
- Button: "Mic is working — Start Interview"
- If `getUserMedia` fails → show troubleshooting message (check browser permissions)

#### Step 4 — Interview

```javascript
let ws;
let mediaRecorder;

async function startInterview() {
  // Tell server to mark interview as active
  const res = await fetch(`/api/interview/${token}/start`, { method: 'POST' });
  const { ws_url } = await res.json();

  // Open WebSocket to Pipecat pipeline
  ws = new WebSocket(ws_url);
  ws.binaryType = 'arraybuffer';

   // Stream mic audio to server after the WebSocket handshake
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  mediaRecorder = new MediaRecorder(stream, { mimeType: 'audio/webm' });
  mediaRecorder.ondataavailable = (e) => {
    if (ws.readyState === WebSocket.OPEN) ws.send(e.data);
  };
  mediaRecorder.start(250);  // send chunks every 250ms

  // Play TTS audio received from server (Sarah's voice)
  const audioCtx = new AudioContext();
  ws.onmessage = async (e) => {
    if (e.data instanceof ArrayBuffer) {
      const buffer = await audioCtx.decodeAudioData(e.data);
      const source = audioCtx.createBufferSource();
      source.buffer = buffer;
      source.connect(audioCtx.destination);
      source.start();
    }
  };

  ws.onclose = handleInterviewEnd;
  ws.onerror = handleError;
}
```

- Show elapsed timer (MM:SS)
- Show status label: "Sarah is speaking..." / "Your turn..."
- No stop button — Sarah ends the interview naturally after Task 4

#### Step 5 — End Screen
Triggered by `ws.onclose`:

```javascript
function handleInterviewEnd() {
  mediaRecorder.stop();
  showThankYouScreen();
  // Server-side processing starts automatically when WebSocket closes
}

function handleError(event) {
  if (retryCount < 1) {
    retryCount++;
    showRetryScreen();
  } else {
    showErrorScreen("Connection lost. Please contact the recruitment team.");
  }
}
```

- "Thank you! Your interview is complete."
- "The recruitment team will be in touch."
- No score shown to candidate

### Retry Logic
- If WebSocket drops mid-interview and `retry_count < 1` → show "Reconnect" button
- On retry: call `startInterview()` again (same token)
- Second drop or third attempt → show permanent error screen
- Server blocks retries beyond `retry_count == 1` (returns 409 on `/start`)

---

## report.html — Admin Report Page

### Purpose
Displays the full evaluation report for a completed interview. Candidate never sees this page.

### URL
`http://localhost:8000/report?token={REPORT_UUID}` — accessed directly or via admin email link

### Data Loading
```javascript
const reportToken = new URLSearchParams(window.location.search).get('token');
const res = await fetch(`/api/report/${reportToken}`);
if (!res.ok) { showError("Report not found."); return; }
const report = await res.json();
renderReport(report);
```

### Sections (rendered in order)

#### Header
- Candidate name
- Language (English / French badge)
- Interview date and duration

#### Result Block
- Overall score (large, 0–100)
- CEFR level badge: A2 / B1 / B2 / C1 (color-coded)
- Confidence badge: Low / Medium / High
- "Inconclusive" banner if `report.inconclusive === true`

#### Dimension Score Bars
Pure CSS — no chart library. Each bar is a `<div>` with `width: {score}%`.

```html
<div class="dimension">
  <span class="label">Fluency & Coherence</span>
  <div class="bar-track">
    <div class="bar" style="width: 72%"></div>
  </div>
  <span class="value">72</span>
</div>
```

Color gradient: red (0–49) → amber (50–64) → green (65–100)

#### Strengths & Concerns
Green/amber bullet lists. Each item includes timestamp.

#### Evidence Table

| Timestamp | Quote | Dimension | Assessor Note |
|---|---|---|---|
| 02:14 | "I managed the project single-handedly..." | Vocabulary | Strong lexical range demonstrated |

#### Stats Row
- Interview duration · Candidate speaking time · Word count

#### Audio Player
```html
<audio controls src="/recordings/{interview_id}.wav"></audio>
```
Note: file format is `.wav` (saved by Pipecat locally). Hidden if audio is missing.

#### Full Transcript
Scrollable, speaker-labelled, timestamped.

```
[00:00] Sarah: To begin, could you tell me a little about yourself?
[00:08] Candidate: Yes, of course. I currently work as a project manager...
```

---

## Shared Conventions

- No external CSS frameworks. Inline `<style>` blocks per page.
- All API calls use `fetch()` with `async/await`.
- Errors displayed inline (not `alert()`).
- Loading states shown while fetching (spinner or "Loading..." text).
- All pages are mobile-responsive (candidate may use phone).
