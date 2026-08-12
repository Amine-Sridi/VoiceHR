VoiceHR v0 — Product Requirements Document
Deadline: Friday, August 13, 2026
Deliverable: Local end-to-end MVP
Agent Name: Sarah

1.	Product Goal
VoiceHR conducts short voice interviews to assess whether a candidate can communicate fluently in English or French.

After each interview, VoiceHR produces:
-	A language score and result.
-	A concise recruiter report.
-	The interview recording.
-	A speaker-labelled transcript.
-	A detailed report link sent to the admin by email.
-	VoiceHR supports recruitment decisions. It does not automatically accept or reject candidates.

2.	v0 User Flow
a.	The admin enters the candidate’s name, email, and assessment language.
b.	VoiceHR generates a private interview link.
c.	The admin sends the link manually to the candidate.
d.	The candidate opens the link whenever convenient.
e.	The candidate accepts the recording notice.
f.	VoiceHR tests microphone access.
g.	Sarah conducts a 10–12 minute interview.
h.	VoiceHR records and transcribes the interview.
i.	A separate evaluator generates the report.
j.	The admin receives the result and detailed report link by email.

The interview link expires after seven days. The candidate gets one retry after a technical interruption.

3.	Required Interfaces
a.	Admin invite page
-	Candidate name.
-	Candidate email.
-	Language: English or French.
-	“Generate interview link” button.
-	Copy-link button.

b.	Candidate interview page
-	The page contains:
-	Candidate name and selected language.
-	Recording and privacy notice.
-	Consent checkbox.
-	Microphone test.
-	Start interview button.
-	Current question and interview progress.
-	End and completion states.

c.	Detailed report page
-	Final result and overall score.
-	Five assessment scores.
-	Strengths and concerns.
-	Timestamped evidence.
-	Recording player.
-	Full transcript.
-	Interview duration and candidate speaking time.
-	No other dashboard is required.

4.	Interview Structure
Sarah uses the same 4 tasks for every candidate. English and French versions must be equivalent.
a.	Introduction: Current work, studies, or experience.
b.	Past experience: Describe a challenge, actions taken, and the result.
c.	Opinion: Explain and defend a position.
d.	Reformulation: Summarize a message using different words.

Sarah may ask a maximum of two follow-up questions during the interview. Follow-ups are used only when an answer is too short or unclear.

5.	Language Assessment & Report
VoiceHR provides a B2-style estimate, not an official language certification.

Dimension		Weight
Interaction and comprehension		25%
Fluency and coherence		25%
Grammar and language control		20%
Vocabulary and range		15%
Pronunciation and intelligibility		15%

6.	Detailed report
a.	Overall result.
b.	Confidence: Low, Medium, or High.
c.	Five dimension scores.
d.	Timestamped supporting evidence.
e.	Interview duration.
f.	Candidate speaking duration.
g.	Word count.
h.	Recording and transcript.

The candidate sees only an interview-completed message. VoiceHR does not show the recruitment result to the candidate.

7.	Technical Requirements
Build a local web application with:
-	A simple frontend.
-	A local server.
-	A SQLite database.
-	Local storage for recordings and transcripts.

No AI provider is mandatory. Choose the voice, transcription, speech-analysis, and report models.

The selected voice solution must support:
-	English and French.
-	Real-time conversation.
-	Candidate interruptions.
-	Recording.
-	Speaker-labelled transcripts.
-	Timestamps.
-	Stable session identifiers.

ElevenLabs may be tested first because credits are currently available.


8.	Success Criteria
The v0 is complete when:
-	The admin can generate English and French interview links.
-	Expired, invalid, and completed links cannot start another interview.
-	The candidate can test the microphone and complete all 4 tasks.
-	A disconnected candidate can retry once.
-	Every valid interview produces a recording and transcript.
-	Insufficient interviews return Inconclusive.
-	The report follows the required structure.
-	The admin receives the report email within three minutes.
-	Automated results match human reviewer labels in at least 80% of test cases.
If accuracy is below 80%, the demo remains valid, but VoiceHR is not ready for real candidates.

9.	Non-Goals
The v0 does not include:
-	Deployment or production hosting.
-	Calendly or scheduling.
-	Google Meet or Google Workspace.
-	Automated invitation emails.
-	Video interviews.
-	ATS integration.
-	Candidate identity verification.
-	Anti-cheating systems.
-	Multiple companies or admin roles.
-	Analytics dashboards.
-	Job-skill evaluation.
-	Automatic candidate rejection.
