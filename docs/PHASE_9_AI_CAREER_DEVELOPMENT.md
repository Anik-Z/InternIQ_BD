# Phase 9 - AI Career Development

Phase 9 adds personalized career development on top of discovery and
application intelligence: role-targeted career roadmaps, explainable skill-gap
analysis, approved learning-resource recommendations, day-by-day study plans,
skill assessments and a consolidated progress view. Migration:
`0007_career_development`.

The generators are deterministic and provider-free by default. When an
OpenAI-compatible provider is configured (`AI_BASE_URL`, `AI_API_KEY`,
`AI_MODEL`), it is used only to enrich coaching text: a short roadmap
coaching note, a study-plan coaching tip and an assessment coach note.
Skill matching, scores, roadmap phases, task structure and resource ranking
stay deterministic and reproducible. The API returns `source` /
`evaluation_type` and a `notice` explaining whether an LLM was used. Provider
errors fall back to the deterministic text.

## Student features

### Career roadmap
- `POST /api/v1/career/roadmaps` takes `target_role`, optional
  `internship_id`, optional `required_skills` and `horizon_weeks` (2-24,
  default 8).
- Required skills resolve in this order: explicit `required_skills`; otherwise
  the internship listing's declared skills plus common skills detected in its
  description; otherwise a role preset (`software engineer`, `frontend`,
  `backend`, `full stack`, `data analyst`, `data scientist`, `qa`,
  `quality assurance`, `business`, `marketing`, `devops`, `cyber`, `mobile`);
  otherwise a generic fallback set. At most 20 requirements are used.
- Candidate skills merge profile skills, skills extracted from the latest
  uploaded CV (Phase 8; raw CV text is never read or stored here) and skills
  with at least 55% mastery in `skill_progress`. The response includes
  `candidate_skill_source`.
- Readiness is the share of required skills evidenced (`null` when there are
  no requirements). The roadmap contains 2 phases for a 2-week horizon,
  3 phases for 3 weeks and 4 phases for 4+ weeks, each with week range, focus
  skills, objectives, actions, deliverable, matched resource IDs and
  completion state. Resource IDs only include accessible approved resources.
- `PATCH /api/v1/career/roadmaps/{id}` updates `status`
  (`active|paused|completed`) or rebuilds the milestone schedule for a new
  horizon while preserving completed milestones by title.
- `PATCH /api/v1/career/roadmaps/{id}/milestones/{phase}` marks the 1-based
  milestone done/undone. Marking a milestone done records 25% mastery
  (`learning`) for each focus skill not already at higher mastery. The roadmap
  becomes `completed` when every milestone is done.

### Skill-gap analysis and recommendations
- `POST /api/v1/career/skill-gap` accepts the same role/listing/explicit-skills
  inputs and returns `matched_skills`, `missing_skills`, `skills_ready_percent`,
  prioritized gaps (`priorities`), a summary, up to 6 approved accessible
  resource recommendations and a disclaimer that readiness is not a hiring
  probability.
- `GET /api/v1/career/recommendations?target_role=...&internship_id=...&limit=`
  returns the same gap context plus ranked approved resources. Ranking is
  lexical: direct skill/title/description matches weigh more than token
  overlap over title, description, category, level and skills. With no
  lexical overlap it falls back to a stable alphabetical list. Recommendations
  never cross the student's plan access level.

### Learning library
- `GET /api/v1/career/resources?skill=&category=&role=&limit=` lists admin-approved
  resources the student's plan can access (Free < Plus < Pro). `skill` matches
  the canonical skill or raw text in the title, description and skills, and
  `category` is an exact, case-insensitive filter. `role` matches an exact,
  case-insensitive suggested role; resources without role tags remain general.
- `GET /api/v1/career/resources/{id}` returns resource detail. Unapproved
  resources are `404`; approved resources above the student's plan return
  `403` with `{"code": "PREMIUM_RESOURCE", "message": ...}`.
- The catalogue uses the existing `resources` table. Migration `0007` only
  adds missing `skills`, `is_approved`, `reviewed_by_user_id` and `reviewed_at`
  columns if an older database lacks them.

### AI study plans
- `POST /api/v1/career/study-plans` takes `target_role`, optional
  `roadmap_id`, `internship_id`, `duration_days` (1-30), `daily_minutes`
  (15-240) and `focus_skills`. Focus resolves from explicit focus skills,
  otherwise the roadmap's missing/required skills, otherwise auto-detected
  skill gaps. Up to 8 focus skills are used.
- Each day gets a task with type `learn`, `practice` or `build` (rotating),
  a weekly `checkpoint` on days 7/14/21/28 (not the final day) and a `review`
  on the final day. Tasks include focus skill, estimated minutes, resource IDs
  from the accessible catalogue, done state and completion timestamp.
- `PATCH /api/v1/career/study-plans/{id}/tasks/{day}` toggles a task.
  Completing a task records at least 25% mastery for its focus skill; the plan
  becomes `completed` when every task is done and returns to `active` if a
  task is reopened. `PATCH /api/v1/career/study-plans/{id}` updates `status`.

### Skill assessments
- `POST /api/v1/career/assessments` takes `target_role`, `skill`, `difficulty`
  (`basic|beginner|intermediate|advanced`) and `question_count` (3-8).
  Questions come from a deterministic skill question bank plus generic
  role/skill templates. Before submission, only id, prompt, question type and
  points are exposed; expected keywords, rubric text and model answers stay
  hidden.
- `POST /api/v1/career/assessments/{id}/submit` requires exactly one answer
  per question (`400` otherwise; `409` if already submitted). Each answer is
  scored against expected keywords: `round(points * (0.8 * keyword_coverage +
  0.2 * depth))`, where depth is answer tokens capped at 20. The result
  includes percent score, level (`advanced >= 80`, `intermediate >= 55`,
  `developing >= 30`, else `beginner`), `status_recommendation`, per-question
  feedback with matched/missing keywords and model answers, a transparent
  rubric, a scoring note, coach note if enriched, and up to 3 recommended
  resources.
- Completing an assessment upserts `skill_progress` for the skill/role using
  the score as mastery (never lowering an existing higher mastery) and records
  evidence. Assessment start does not consume the monthly plan quota; the
  submission is recorded in `ai_usage_logs` for admin usage counts.

### Progress tracking
- `GET /api/v1/career/progress?target_role=` aggregates the student's
  roadmaps, study plans, assessments and tracked skills, optionally filtered
  by exact role. Summary includes roadmap/milestone/study task/assessment
  counts, study task completion percent, assessment average score, skill
  counts by status and latest active (else latest) roadmap readiness.
- Skill status derives from mastery: `proficient >= 80`, `practicing >= 55`,
  `learning >= 25`, else `not_started`. Progress only moves up when evidence
  changes; milestone/task completion sets 25% if lower, and assessment scores
  set mastery if higher. The response carries a disclaimer that progress is
  not a prediction of hiring outcomes.

## Quotas and access control

- Roadmap and study-plan creation share the existing monthly `ai_plan`
  quota via `check_entitlement` (Free 2/month, Plus 15, Pro 60; usage is
  counted across preparation plans, career roadmaps and study plans).
  Validation failures such as an unknown internship ID return before quota
  consumption. Skill-gap, recommendations, resource browsing, assessments,
  progress and admin actions do not consume monthly entitlement quotas.
- All `/career/*` routes require an authenticated user and only expose or
  mutate records owned by that user; other users' roadmap, plan or assessment
  IDs return `404`. All `/admin/resources*` routes require an administrator.
- Creating or updating a resource with a non-HTTPS `source_url` returns
  `400`. New resources start unapproved and are invisible to students until
  an admin approves them.
- Roadmap, study-plan and assessment generation write `ai_usage_logs` rows
  with feature `career_roadmap`, `study_plan` and `skill_assessment` for
  aggregate admin usage counts. No raw CV text, assessment answers outside
  the owned assessment record, or provider prompts are stored in usage logs.

## Admin resource management

- `GET /api/v1/admin/resources` lists all resources including pending ones.
- `POST /api/v1/admin/resources` creates an unapproved resource with title,
  category, skill level, access level (`free|plus|pro`), HTTPS source URL,
  description and skills (max 30).
- `PATCH /api/v1/admin/resources/{id}` updates allowed fields.
- `PATCH /api/v1/admin/resources/{id}/approval` sets `is_approved` and records
  reviewer ID, review timestamp and optional reason.
- All mutations are logged through `record_admin_action`:
  `resource.created`, `resource.updated` and `resource.approval_changed`.
  There is no delete endpoint in this phase; unapproving hides a resource.

## Data model

New tables in migration `0007_career_development`:

- `career_roadmaps`: user, target role, optional internship, horizon weeks,
  current/required/matched/missing skills (JSON), readiness percent,
  milestones (JSON), recommended resource IDs (JSON), summary, source, status,
  timestamps. Indexed on user and status.
- `study_plans`: user, optional roadmap, target role, title, duration days,
  daily minutes, focus skills (JSON), tasks (JSON), coaching tip, source,
  status, timestamps. Indexed on user, roadmap and status.
- `skill_assessments`: user, target role, skill, difficulty, questions/answers
  (JSON), max score, score, level, feedback (JSON), source, status, created and
  completed timestamps. Indexed on user and status.
- `skill_progress`: user, skill and canonical skill key, target role and role
  key, status, mastery, evidence, timestamps, unique constraint
  `uq_skill_progress_user_skill_role` on `(user_id, skill_key,
  target_role_key)`, indexed on user and skill key.

`resources` metadata columns used by Phase 9: `skills`, `is_approved`,
`reviewed_by_user_id`, `reviewed_at`.

Development startup seeds 14 approved reference resources and adds a curated,
role-tagged set of free YouTube course searches idempotently; production does
not seed demo resources. YouTube search links open current results rather than
embedding or copying third-party course content. Migration
`0012_resource_target_roles` adds suggested-role metadata to resources.

## Frontend

- Student navigation adds **Career roadmap**, **Study plans** and
  **Assessments**, and replaces the placeholder **Learning library** and
  **My progress** views with live data.
- Career roadmap view: role/horizon/CSV skills inputs, generate roadmap,
  analyze skill gap, roadmap cards with readiness, milestone completion
  buttons, resource links and pause/resume.
- Study plans view: role/duration/minutes/focus inputs, task checkboxes,
  progress bars and coaching tip.
- Assessments view: start an assessment, answer each question, view rubric
  results and history.
- Learning library view: searchable list of approved resources for the
  student's plan.
- My progress view: live roadmap/study/assessment summary, skill mastery bars
  and latest roadmap/assessment.
- Admin console adds **Learning resources** with a create form, pending and
  approved list, approve/unapprove and edit via prompts.

## Migration and verification

- Migration `0007_career_development` (down_revision
  `0006_application_intelligence`) is guarded for SQLite/PostgreSQL: it checks
  existing tables/columns/indexes before creating tables or adding resource
  columns. `downgrade()` drops the four new tables and intentionally leaves
  the additive `resources` metadata columns in place so resource data is not
  lost if the migration is re-applied.
- Verified on a fresh SQLite database: upgrade to head, downgrade to
  `0006_application_intelligence` (Phase 9 tables removed) and re-upgrade.
- `pytest apps/api/tests -q` - **48 passed** (33 pre-existing + 9 Phase 8 +
  6 Phase 9 in `tests/test_phase9.py`).
- `python -m compileall`, `npm run typecheck` and `npm run build` - passed.
- No browser end-to-end run or live PostgreSQL migration rehearsal was
  performed in this environment.

## Not implemented / follow-up

- Payments and invoices remain unimplemented; plan assignment is still a
  manual admin action.
- Resource approval is an administrative review gate only; automatic link
  health checks, content licensing review, reporting workflow and delete
  endpoints are not implemented.
- Assessments are deterministic rubric practice, not accredited
  certifications or proctored exams, and the UI does not yet provide a
  resume flow for an in-progress assessment (the API returns in-progress
  assessment detail).
- No reminders/notifications for study plans, semantic/vector resource
  retrieval, or admin MFA enforcement on resource actions.
