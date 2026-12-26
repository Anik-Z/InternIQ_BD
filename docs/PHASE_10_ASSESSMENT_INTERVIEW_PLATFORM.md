# Phase 10 — Assessment & Interview Platform

Phase 10 turns the existing practice tools into an assessment and interview
platform for students, recruiters and admins:

- Online coding assessments (Python function challenges executed against
  hidden test cases in a restricted local runner, with a static fallback when
  execution is disabled).
- MCQ and technical (short-answer) tests.
- AI mock interviews with optional voice input/output in the browser.
- Interview evaluation reports (dimension scores, per-question feedback,
  delivery metrics, strengths, improvement areas, next steps and resources).
- Recruiter assessment creation and candidate attempt review.

The prototype it builds on: FastAPI + SQLAlchemy + Alembic backend and the
Next.js 15 / React 19 student dashboard, admin console and recruiter portal.
All scoring is deterministic and provider-free by default. The optional
OpenAI-compatible provider (`AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL`) is used
only for an optional coaching note in interview reports. Scores, rubric
results, question structure and pass/fail decisions never depend on the LLM.
When no provider is configured, or a provider call fails, the deterministic
text is returned.

> Status: implementation plan and delivered contract. Verification results are
> recorded at the bottom of this document.

## 1. Scope

### In scope

1. Recruiter-created assessments containing any mix of `mcq`, `technical` and
   `coding` questions, published to students as open assessments or linked to
   one of the recruiter's listings.
2. Student assessment attempts with hidden answer keys/test cases before
   submission, deterministic auto-grading, per-question feedback, pass/fail
   calculations and attempt history.
3. Online Python coding questions graded by running the submitted function
   against hidden test cases with time and AST restrictions.
4. AI mock interview sessions for HR, Behavioral, Business and Technical
   interviews, answered by text or by browser voice input (Web Speech API),
   with optional spoken question playback.
5. Structured interview evaluation reports with deterministic dimensions
   (role relevance, depth, structure, clarity/delivery), strengths,
   improvement areas, next steps, delivery metrics and recommended approved
   resources.
6. Recruiter attempt review and notifications when a candidate completes an
   assigned assessment.
7. Migration `0008_assessment_interview_platform`, pytest coverage, student
   and recruiter UI, and documentation updates.

### Out of scope / limitations

- Code execution is Python-only and is not a hardened container sandbox. It
  uses AST validation, a restricted builtins table, a low recursion limit,
  subprocess isolation, a temporary working directory and a short timeout.
  Production should either keep `CODE_RUNNER_ENABLED=false` (static fallback)
  or run the API in a dedicated sandboxed worker/container. See Security.
- Voice input/output depends on browser support (Chrome/Edge Web Speech API)
  and on the browser's speech recognition service where applicable. Audio is
  never uploaded to or stored by InternIQ BD; only the transcript text and
  timing metadata are saved. A typed fallback is always available.
- Assessments are practice/recruiter screening aids; they are not accredited
  certifications or proctored exams. There is no webcam proctoring, identity
  verification, plagiarism detection or code similarity checking.
- Subjective interview answers are scored by a transparent keyword/structure
  heuristic, not factual verification.
- Payments/invoices remain unimplemented.
- Recruiter-created assessments cannot be deleted (archive instead), and
  questions cannot be changed after a candidate has started an attempt.

## 2. Data model

Migration `0008_assessment_interview_platform` (revises
`0007_career_development`). New tables only; no changes to existing tables.

### `assessments` (recruiter-created assessment definition)

| Column | Type | Notes |
|---|---|---|
| `id` | String(36) PK | UUID |
| `created_by_user_id` | FK users.id CASCADE, indexed | recruiter owner |
| `company_id` | FK companies.id SET NULL, indexed | company at creation time |
| `internship_id` | FK internships.id SET NULL, indexed | optional listing link |
| `title` | String(220) | |
| `description` | Text | |
| `assessment_type` | String(20) | `mcq`, `technical`, `coding` or `mixed` |
| `difficulty` | String(20) | `beginner`, `intermediate`, `advanced` |
| `duration_minutes` | Integer | 5–240, default 30 |
| `pass_score` | Integer | 0–100, default 60 |
| `max_attempts` | Integer | 1–5, default 1 |
| `skills` | JSON list | skills covered |
| `status` | String(20), indexed | `draft`, `published`, `archived` |
| `created_at`, `updated_at` | DateTime(tz) | |

### `assessment_questions`

| Column | Type | Notes |
|---|---|---|
| `id` | String(36) PK | |
| `assessment_id` | FK assessments.id CASCADE, indexed | |
| `order_index` | Integer | 1-based display order |
| `question_type` | String(20) | `mcq`, `technical`, `coding` |
| `prompt` | Text | |
| `points` | Integer | 1–100 per question |
| `options` | JSON list | MCQ options (2–6), empty otherwise |
| `correct_option` | Integer nullable | 0-based index, MCQ only |
| `expected_keywords` | JSON list | technical rubric keywords |
| `model_answer` | Text | technical guidance / MCQ explanation after completion |
| `starter_code` | Text | coding starter snippet |
| `language` | String(20) | `python` (only supported runner) |
| `function_name` | String(80) | coding entry point |
| `test_cases` | JSON list | `[{"args": [...], "expected": ...}]`, hidden |
| `created_at` | DateTime(tz) | |

### `assessment_attempts`

| Column | Type | Notes |
|---|---|---|
| `id` | String(36) PK | |
| `assessment_id` | FK assessments.id CASCADE, indexed | |
| `user_id` | FK users.id CASCADE, indexed | candidate |
| `application_id` | FK applications.id SET NULL, indexed | set when linked to a listing the candidate applied to |
| `status` | String(20), indexed | `in_progress`, `completed` |
| `answers` | JSON list | normalized submitted answers (after submission) |
| `result` | JSON dict | full evaluation report |
| `score`, `max_score` | Integer | |
| `passed` | Boolean nullable | |
| `started_at`, `expires_at`, `submitted_at`, `created_at` | DateTime(tz) | |

### `interview_sessions` (Phase 10 AI mock interviews)

| Column | Type | Notes |
|---|---|---|
| `id` | String(36) PK | |
| `user_id` | FK users.id CASCADE, indexed | |
| `internship_id` | FK internships.id SET NULL | optional context |
| `role_title`, `interview_type`, `difficulty`, `mode` | String | mode `text` or `voice` |
| `questions` | JSON list | prompts, kind, guidance, expected keywords, time limit |
| `answers` | JSON list | `{question_index, answer, input_mode, duration_seconds, saved_at}` |
| `status` | String(20), indexed | `in_progress`, `completed` |
| `score` | Integer nullable | overall score 0–100 |
| `report` | JSON dict | full evaluation report after completion |
| `source` | String(40) | `deterministic_rubric` or `llm_enriched` |
| `created_at`, `completed_at`, `updated_at` | DateTime(tz) | |

### Migration notes

- All table/index creation is guarded through `inspect(bind)` so databases
  where `0001_initial_schema` already created the models' tables upgrade
  cleanly.
- `downgrade()` drops `assessment_attempts`, `assessment_questions`,
  `interview_sessions` and `assessments` (children first) when present.
- Existing Phase 3 `mock_interviews` and Phase 8 `interview_schedules` tables
  are left unchanged. Phase 10 adds a new `/api/v1/ai-interviews` namespace.

## 3. Recruiter assessment creation

All endpoints require an authenticated recruiter whose company is verified
and active. Company ownership is enforced on every read/write; another
company's assessment returns 404. Mutations are not admin audit events, but
assessments are linked to the owning company and recruiter.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/recruiter/assessments` | List own company assessments with question and attempt counts |
| POST | `/api/v1/recruiter/assessments` | Create a draft assessment with questions |
| GET | `/api/v1/recruiter/assessments/{id}` | Full detail including answer keys/test cases |
| PATCH | `/api/v1/recruiter/assessments/{id}` | Update metadata, status and (only before any attempt) questions |
| GET | `/api/v1/recruiter/assessments/{id}/attempts` | Candidate attempts for own assessment |
| GET | `/api/v1/recruiter/assessments/{id}/attempts/{attempt_id}` | One attempt with answers and report |

Validation (HTTP 400/422):

- 1–30 questions; at most 10 coding questions.
- `assessment_type` other than `mixed` requires every question to match it.
- MCQ: 2–6 unique non-empty options, `correct_option` in range. Points 1–100.
- Technical: 1–15 unique non-empty `expected_keywords`.
- Coding: `language` must be `python`; `function_name` must be a plain Python
  identifier without double underscores; 1–10 test cases, each
  `{"args": [...], "expected": <json>}` serializable within a size cap.
- `internship_id`, if supplied, must belong to the recruiter's company.
- `questions` replacement returns 409 once any attempt exists.

Publishing (`PATCH status=published`) makes the assessment visible per the
eligibility rules below. Archiving hides it from students while keeping
existing attempts readable by the recruiter. There is no delete endpoint.

## 4. Student assessments (MCQ, technical, coding)

Eligibility: an assessment must be `published`. If `internship_id` is set,
the student must have a non-withdrawn application for that listing; otherwise
the assessment is open to all authenticated students. Eligibility failures on
detail/start return 403; unknown/unpublished/archived return 404.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/assessments` | List eligible published assessments and own attempt state |
| GET | `/api/v1/assessments/{assessment_id}` | Public assessment detail and public questions |
| POST | `/api/v1/assessments/{assessment_id}/attempts` | Start or resume an in-progress attempt (201 new / 200 resumed) |
| GET | `/api/v1/assessments/attempts` | Own attempts (newest first) |
| GET | `/api/v1/assessments/attempts/{attempt_id}` | Own attempt detail (public questions while in progress; report after submission) |
| POST | `/api/v1/assessments/attempts/{attempt_id}/submit` | Submit all answers and receive the graded report |

### Public question shape (before submission)

```json
{
  "id": "...", "order": 1, "question_type": "coding", "prompt": "...",
  "points": 20, "options": [], "starter_code": "def sum_even(nums): ...",
  "language": "python", "function_name": "sum_even"
}
```

`correct_option`, `expected_keywords`, `model_answer` and `test_cases` are
never returned before submission. After submission the report reveals the
correct option, model answer/guidance and test summary counts for review.

### Attempt rules

- Attempts do not consume the monthly AI plan quota.
- Starting while an in-progress attempt exists returns that attempt.
- Starting after `max_attempts` completed attempts returns 409.
- `expires_at` is `started_at + duration_minutes`. Submission after the time
  limit is graded but flagged `time_limit_exceeded: true` (no silent
  auto-submit or data loss).
- Submit body: `{"answers": [{"question_id", "selected_option"?, "answer"?, "code"?}]}`.
  Every question must appear exactly once; MCQ requires a valid option index;
  technical requires `answer`; coding requires `code`. Missing/duplicate or
  unknown question IDs return 400. An already completed attempt returns 409.
- Submitting notifies the assessment creator (in-app/email via the Phase 8
  notification service, logged in development when SMTP is blank).
- `AIUsageLog` records a `recruiter_assessment` feature row with character
  counts only (never answer text) for aggregate admin usage.

### Grading (deterministic)

- **MCQ:** full points when `selected_option == correct_option`, otherwise 0.
- **Technical:** `round(points * (0.75 * keyword_coverage + 0.25 * depth))`,
  where keyword coverage is the share of expected keywords found in the
  normalized answer (case-insensitive, punctuation-normalized phrase match)
  and depth is `min(1, word_count / 20)`.
- **Coding:** `round(points * passed_tests / total_tests)` using the local
  Python runner against hidden test cases. Feedback reports only counts and a
  sanitized error category/timeout flag — never hidden test inputs or expected
  values. When `CODE_RUNNER_ENABLED=false`, a static fallback checks syntax,
  required function definition, non-trivial body, `return` usage and
  control/comprehension constructs; scoring is awarded proportionally and the
  report labels the mode as `static`.
- Attempt result: `score`, `max_score`, `percent` ("round(score/max*100)"),
  `passed` (`percent >= pass_score`), `level`
  (`strong >= 85`, `passed >= pass_score`, else `needs_practice`), `summary`,
  `time_spent_seconds`, `time_limit_exceeded`, `breakdown` (one entry per
  question with prompt, awarded/points, feedback and post-submission review
  data) and `evaluation_type: "deterministic_rubric"`.

## 5. AI mock interviews with voice support

Endpoints under `/api/v1/ai-interviews` (student-owned):

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/ai-interviews` | Start a session; consumes one `mock_interview` quota unit |
| GET | `/api/v1/ai-interviews` | List own sessions with status/score |
| GET | `/api/v1/ai-interviews/{id}` | Own session detail (questions, saved answers, report) |
| POST | `/api/v1/ai-interviews/{id}/answers` | Save/replace one answer by question index |
| POST | `/api/v1/ai-interviews/{id}/complete` | Grade all answers and return the report |
| GET | `/api/v1/ai-interviews/{id}/report` | Return the completed report (409 if not completed) |

Start body: `{role_title, interview_type, difficulty, mode, question_count, internship_id?}`

- `interview_type`: `HR`, `Behavioral`, `Business`, `Technical`.
- `difficulty`: `beginner`, `intermediate`, `advanced`.
- `mode`: `text` or `voice` (voice is a UI capture mode; the API stores text).
- `question_count`: 3–8.
- Unknown `internship_id` returns 404 before quota is consumed.
- Quota: shares the existing monthly `mock_interview` entitlement with legacy
  `/api/v1/interviews/start` (Free 2, Plus 12, Pro 60). Exhausted quota
  returns 402 `PLAN_LIMIT_REACHED`. Failed validation does not consume quota.

Question generation is deterministic from role, type, difficulty, count and
resolved skills (listing skills for the optional internship, otherwise role
presets from the career-development service, otherwise generic skills). The
session stores expected keywords and a short answering guidance hint; the
pre-completion API exposes prompt, kind, guidance and time limit only.

Saving answers:

- `{question_index, answer, input_mode ("text"|"voice"), duration_seconds?}`.
- Empty answers are rejected (422), a completed session returns 409, an
  unknown index returns 404, and sessions owned by another user return 404.
- Answers can be replaced until completion. `duration_seconds` is client-
  reported speaking time used only for delivery metrics; it is not trusted for
  scoring correctness.

Completion requires all questions to have a non-empty saved answer (400 lists
missing question numbers; 409 if already completed).

### Deterministic interview rubric

Per question (0–100 each dimension, transparent weights):

- **relevance (35% overall):** share of expected keywords/concepts matched in
  normalized answer text.
- **depth (25%):** answer length/evidence (`min(100, round(words / 40 * 100))`).
- **structure (20%):** STAR-style signals (context, personal action, result,
  reasoning/signposting) detected with transparent patterns.
- **clarity/delivery (20%):** penalizes very short answers, overly long
  sentences and filler words; when a voice answer includes a duration, a
  words-per-minute band (roughly 80–180 wpm optimal) adjusts the score.

Overall score is the weighted dimension average; per-question score uses the
same weights. `readiness_level`: `strong >= 80`, `developing >= 60`, else
`needs_practice`, with a matching recommendation sentence. Reports include
strengths, improvement areas, next steps, top missing keywords, recommended
approved resources accessible on the student's plan, and delivery metrics
(`voice_answers`, `total_speaking_seconds`, `average_words_per_minute`,
`audio_stored: false`).

Optional LLM: when a provider is configured, only the aggregate rubric scores,
role/type, and missing keyword list are sent to produce a short coach note
(no raw answers are sent). The note replaces `coach_note` and sets
`source: "llm_enriched"`; all scores and feedback text remain deterministic.
Provider errors fall back silently.

Voice privacy: the UI uses the browser Web Speech API for speech-to-text and
`synthesis` for optional spoken prompts. InternIQ BD stores transcript text
and timing only. Where the browser uses a vendor speech service, audio may be
processed by that vendor; the UI discloses this and always offers typed entry.

## 6. Interview evaluation reports

Every completed interview session stores and returns one report object:

```json
{
  "session_id": "...", "status": "completed", "role_title": "...",
  "interview_type": "Technical", "difficulty": "intermediate", "mode": "voice",
  "overall_score": 74, "readiness_level": "developing",
  "recommendation": "...", "coach_note": "...",
  "dimensions": [{"name": "relevance", "label": "Role relevance", "score": 68, "feedback": "..."}],
  "question_feedback": [{
    "question_index": 0, "prompt": "...", "kind": "technical", "score": 72,
    "answer_excerpt": "...", "matched_keywords": ["python"], "missing_keywords": ["example"],
    "feedback": "...", "sample_answer": "..."
  }],
  "strengths": ["..."], "improvement_areas": ["..."], "next_steps": ["..."],
  "delivery": {"voice_answers": 3, "text_answers": 1, "total_speaking_seconds": 64.0,
               "average_words_per_minute": 121, "audio_stored": false, "note": "..."},
  "recommended_resources": [{"id": "...", "title": "...", "source_url": "...", "access_level": "free"}],
  "source": "deterministic_rubric",
  "evaluation_type": "deterministic_rubric",
  "disclaimer": "Practice feedback only; not a hiring decision or guarantee.",
  "generated_at": "..."
}
```

Reports are private to the student. Recruiters do not see AI mock interview
reports; they see their own assessments' attempts and results.

## 7. Frontend (prototype integration)

- Student navigation adds **AI interviews** (`Mic`) and **Assessment centre**
  (`ClipboardList`).
- `apps/web/app/AiInterviews.tsx`:
  - setup form (role, type, difficulty, mode, question count, optional linked
    internship), quota/notice.
  - active session: per-question prompt, guidance, "Read aloud" (TTS),
    textarea, "Speak answer" (speech-to-text with mic state and timing),
    per-question save, complete button.
  - report view: overall score, readiness, recommendation, coach note,
    dimension bars, delivery stats, strengths, improvement areas, next steps,
    per-question feedback with matched/missing keywords and guidance,
    recommended resources and disclaimer.
  - history list with opening completed reports and resuming in-progress
    sessions. Voice controls degrade to a clear message + typed entry when
    unsupported.
- `apps/web/app/AssessmentCentre.tsx`:
  - available assessments with eligibility, attempts used, duration, type,
    pass score; start/resume attempt.
  - attempt form renders MCQ radios, technical textareas and Python code
    editors with starter code; live countdown; submit.
  - result panel with score, pass/fail, per-question breakdown, review data and
    attempt history.
- `apps/web/app/company/RecruiterAssessments.tsx` embedded in `/company`:
  - assessment builder for MCQ, technical and coding questions (options and
    correct option, expected keywords/model answer, function name/starter
    code/test cases JSON), save draft / publish, edit before attempts,
    archive/publish, attempt list and attempt report viewer.
- Existing Phase 3 **Practice studio** legacy interview endpoints remain
  available; Phase 10 lives under **AI interviews** and shares the
  `mock_interview` quota.

## 8. Code runner and security

`apps/api/app/code_runner.py`:

- AST validation permits a Python subset needed for interview solutions
  (functions, loops, conditionals, assignments, comprehensions, containers,
  calls, basic exceptions, safe built-in methods) and rejects imports,
  dunder names, attribute access outside an allowlist of safe built-in
  methods, and forbidden built-ins (`open`, `exec`, `eval`, `compile`,
  `input`, `getattr`, `type`, `globals`, etc.).
- The solution runs in a child Python process with `-I -S`, a minimal
  environment, a fresh temporary working directory, a restricted builtins
  mapping, a low recursion limit and a timeout (`CODE_RUNNER_TIMEOUT_SECONDS`,
  default 4s, clamped 1–10s).
- Test inputs/expected values are hidden from feedback; only pass counts and
  sanitized error categories are returned.
- `CODE_RUNNER_ENABLED` defaults to enabled outside production and disabled
  in production (`APP_ENV=production|prod`) unless explicitly enabled. When
  disabled, coding questions use the transparent static fallback. This is a
  prototype guard, not a replacement for container isolation; see
  `docs/SECURITY.md`.

Access control:

- All assessment/interview routes require authentication.
- Students can only read/modify their own attempts and interview sessions;
  foreign IDs return 404.
- Recruiters can only read/modify assessments and attempts owned by their
  company; students and other roles receive 403/404 as appropriate.
- Admin routes are unchanged in Phase 10.
- Request body limit applies (default 1 MB); code fields are capped at 20,000
  characters.

## 9. Tests

`apps/api/tests/test_phase10.py` (six test functions covering the scenarios below):

1. Recruiter assessment CRUD, validation and MCQ/technical/coding grading
   (including resubmission conflict and max-attempts enforcement, hidden keys
   before submission).
2. Code runner safety and behaviour (correct/wrong solution, import/dunder
   rejection, timeout, static fallback when disabled).
3. Listing-linked assessment eligibility, ownership isolation, question edit
   lock after attempts, attempt visibility for the owning recruiter and
   student notification/attempt report.
4. AI mock interview end-to-end: quota sharing with legacy
   `/interviews/start`, answer saves, missing-answer validation, deterministic
   report, stronger vs weaker answers, voice delivery metrics and report
   endpoint.
5. Interview ownership isolation, validation-before-quota and not-found
   handling.
6. Shared-quota exhaustion (402) and failed-validation quota preservation.

## 10. Verification checklist

- `pytest apps/api/tests -q` on a fresh SQLite database.
- `python -m compileall apps/api/app`.
- Alembic fresh upgrade → downgrade to `0007_career_development` → re-upgrade
  on SQLite; all Phase 10 tables created/dropped.
- `npm run typecheck` and `npm run build` in `apps/web`.
- Clean temporary databases/directories afterward.

## 11. Delivered status and verification

Implemented:

- **Data model and migration:** `Assessment`, `AssessmentQuestion`,
  `AssessmentAttempt` and `InterviewSession` models; guarded migration
  `0008_assessment_interview_platform` (revises `0007_career_development`).
- **Assessment services:** question validation, deterministic MCQ/technical/
  coding grading, hidden-key shaping, static coding fallback and restricted
  Python subprocess runner (`apps/api/app/code_runner.py`).
- **Recruiter assessment API and UI:** `/api/v1/recruiter/assessments*` CRUD,
  publish/archive, attempt list/detail; `/company` embeds
  `RecruiterAssessments.tsx` with a draft builder for MCQ/technical/coding
  questions, JSON hidden test cases, question lock after attempts, publish/
  archive actions and candidate attempt review.
- **Student assessment API and UI:** `/api/v1/assessments*` listing, detail,
  start/resume, submit and history; `AssessmentCentre.tsx` renders the
  countdown timer, MCQ radios, technical textareas, Python editor with starter
  code and per-question result breakdown. Listing-linked assessments are only
  visible/startable by students with an active application to that listing.
- **AI mock interview API and UI:** `/api/v1/ai-interviews*` start/list/detail/
  save-answer/complete/report; `AiInterviews.tsx` provides setup (role, type,
  difficulty, mode, count, optional linked internship), question navigation,
  browser TTS read-aloud, browser speech-to-text with typed fallback and
  transcript editing, per-answer save, report view with dimensions, delivery
  metrics, per-question feedback, resources and history. Only transcript text
  and timing are stored; no audio is uploaded or saved.
- **Quotas, privacy and reporting:** AI interviews share the legacy
  `mock_interview` monthly quota; failed validation/not-found requests do not
  consume quota; assessment submits and interview reports write
  `AIUsageLog` rows; assessment submit notifies the assessment creator.
- **Tests and docs:** `apps/api/tests/test_phase10.py`; documentation updated
  across the Phase 10 doc, README, BUILD-STATUS, API, DATABASE, PRD,
  IMPLEMENTATION_PLAN, ADMIN_GUIDE and SECURITY.

Verification performed in this build environment:

- `python -m compileall -q apps/api/app` — passed.
- `pytest apps/api/tests -q` on a fresh SQLite database with
  `CODE_RUNNER_ENABLED=true` — **54 passed** (48 pre-existing + 6 Phase 10
  tests).
- `python -m alembic upgrade head` → `downgrade 0007_career_development` →
  `upgrade head` on a fresh SQLite database — passed; all four Phase 10 tables
  were created, dropped on downgrade, and re-created on re-upgrade.
- `npm run typecheck` and `npm run build` in `apps/web` — passed.

Known boundaries and not verified here:

- Docker image builds and a live PostgreSQL migration rehearsal of `0008` were
  not run in this environment (SQLite migration only).
- Browser end-to-end testing against a running API was not performed,
  including real microphone speech recognition and browser TTS; typecheck and
  production build pass.
- The optional LLM `coach_note` path was not exercised against a real
  provider; the deterministic report path is covered by tests.
- The Python code runner is a restricted AST + isolated-flag subprocess with
  minimal environment, timeout and temp directory, not a container/seccomp
  sandbox. It defaults to disabled in production (`APP_ENV=production`)
  unless explicitly enabled; keep it disabled in production until isolated
  execution is available.
- No proctoring/anti-cheat, recruiter score override, audio capture storage
  or automated link-health checks are implemented in Phase 10.
