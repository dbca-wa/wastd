# WAStD test development plan

## Objective and scope

Provide reproducible evidence that dependency and runtime upgrades preserve
critical application behaviour. A green vulnerability scan or an existing
test suite alone is not a guarantee of compatibility. Reuse Django's test
runner, the existing PostGIS service, native CI runners and the production
Dockerfile; do not introduce a new test framework or production-data copies.

## Phase 0 — Dependency acceptance (merged #982)

- [x] Validate the candidate Python version on hosted CI; verify rejected feature
  releases and mismatched tags with synthetic local checks (seven cases in #982).
- [x] Verify locked installation and dependency consistency (uv).
- [x] Build the actual candidate image on native AMD64 and ARM64 without pushing.
  Check Python, native GIS/Python libraries, Microsoft ODBC driver registration,
  Django system checks, Gunicorn startup and /livez + /readyz against disposable
  PostgreSQL in an internal Docker network. This is not a SQL Server connection
  or spatial database test; the Django suite continues to use PostGIS.
- [x] Verify no cloud credentials, production endpoints, GHCR publish or deployment.
- [x] Review Dependabot Python feature-release exclusions; keep patch updates and
  routine image rebuilds. Deliberately change the approved series only after
  official Django/native dependency compatibility review. Do not close security
  alerts without remediation or documented acceptance.

Acceptance: candidate commit and actual interpreter appear in CI evidence;
both native builds and smoke checks pass; existing Django and OSV checks pass.
PR #978 (3.13 → 3.15) is not an approved runtime upgrade; keep 3.13 until an
intentional upgrade PR verifies a supported target. Do not auto-merge.

## Phase 1 — Core regression baseline (highest priority after Phase 0)

### Baseline review — 31 December 2026

Reference: `main` at `32877a5c0a73be727dcd9fb8081c61ab3869b365`.
The merged #982 checks passed (Django tests, OSV and native Docker validation).
The following is a static inventory of the known test modules inspected at that
commit, not a measured line coverage report or a runner-discovered test count.

| Inspected area | Existing test methods | Coverage and gaps |
| --- | ---: | --- |
| Users / audit log | 9 | Deletion audit, actor metadata, retention, admin deletion, bulk/cascade cases; missing login/session and module access regression |
| Observations API | 25 | Representative list/detail and filters; missing broader mutation/validation and role boundaries |
| Observations views | 11 | Home, encounter views and survey merge; existing UI visibility checks do not cover all server-side permissions |
| Automated QA | 13 | Representative flagging/curation; retry/idempotence and import scenarios remain |
| WAMTRAM exports | 23 | Row construction, filters, date boundaries, query counts and chunking; real SQL Server and file-level export checks remain |
| WAMTRAM views | 1 | Bound data-entry form context only |
| Marine mammal incidents | 0 | Placeholder test module; CRUD, validation, permission and export scenarios remain |
| **Total inspected** | **82** | Prioritize meaningful assertions over test count |

The ordinary test settings omit the production module access
middleware. The first Phase 1 slice adds a dedicated module-policy test class
using real route resolution and user flags, plus HTTP login/logout, negative
login and access-denial tests with the real middleware enabled only for that
class. Existing tests retain their settings. The WAMTRAM and marine module
view bodies are not invoked for allowed-policy checks; no external database
connection is necessary. This does not establish API, per-record or write
authorization completeness; assess those separately without publishing
sensitive details. Local verification used the exact baseline User model and
middleware, SQLite and stub business routes in a disposable Django harness:
11 tests passed; a deliberately broken permission check caused failures. This
is not a full-project or PostGIS execution; hosted CI is the acceptance gate.

Phase 1 delivery checklist:

- [x] Static inventory and baseline hosted workflow status.
- [ ] Authentication and module access slice: run new tests and full suite on
  hosted CI; record outcome before marking complete.
- [ ] Observations mutations, validation and spatial filtering (reuse existing
  fixtures and view/API tests).
- [ ] Marine mammal incident CRUD, form validation and permissions.
- [ ] WAMTRAM file-level export and representative mocked query/view tests.
- [ ] Migration and additional role/record authorization tests as justified.

Extend existing Django TestCase/TransactionTestCase modules in each app.
First inventory tests and capture a clean baseline on main; add only missing
scenarios. Use deterministic synthetic users, observations and minimal
fixtures, and test outcomes (persisted state, permissions, status and exported
data) rather than implementation details.

| Area | Minimum acceptance evidence |
| --- | --- |
| Authentication and access | Login/logout, anonymous and unauthorized denial, representative viewer/curator/custodian permissions and audit event |
| Observations | Create/edit valid encounter, reject invalid input, retrieve expected values through views/API; verify spatial geometry and filtering with PostGIS |
| Marine mammal incidents | Create/read/edit with synthetic records; required fields and permissions |
| WAMTRAM | Representative read/query and export helper behaviour; mocked external backend for routine CI, with a separately approved isolated SQL Server integration test |
| Exports | Representative CSV, XLSX and existing report formats: parse output, check headers, rows, types, dates and expected values |
| Database migrations | Fresh PostGIS database migration; check unexpected model changes and migration plan; upgrade synthetic data snapshot for schema-changing PRs |

Acceptance: tests fail on a deliberately broken assertion and pass on baseline;
all scenarios work from clean fixtures without real records or credentials.
Record commands and test counts in the PR. Capture coverage as a baseline if
useful, not an arbitrary percentage gate.

## Phase 2 — Backend integrations and scheduled commands

- [ ] Automated QA: valid/invalid synthetic records, expected flags, idempotent rerun.
- [ ] ODK import: mock API responses including pagination, failure and duplicate
  records; avoid real ODK and verify no duplicate writes on repeat.
- [ ] Reconstruct missing surveys: test known missing/existing cases and repeat
  execution without data loss.
- [ ] SQL Server: agree on an isolated disposable/test database and synthetic
  schema/data before enabling a real integration job; verify connection, read
  queries, appropriate permissions and driver compatibility. Do not assume
  ODBC registration proves database connectivity.
- [ ] Storage/mail/Sentry: use local or mocked adapters, verify failures and
  avoid external calls. Exercise any relevant changed dependency.

Acceptance: deterministic success/failure/retry cases and no external writes;
document remaining representative integration gaps.

## Phase 3 — Targeted end-to-end validation

Use existing Django test client first. Add a small browser smoke suite only
for flows that cannot be tested adequately otherwise (login, observation form,
map/filter, export). Use isolated UAT and synthetic test records, with approved
access and cleanup. SSO, real SQL Server and deployment checks require explicit
UAT coordination. Record baseline and candidate image digest, expected and
actual outcomes and rollback reference. No broad UI automation or production
test jobs by default.

## Dependency PR review matrix

| Change | Required evidence beyond ordinary CI |
| --- | --- |
| Pure Python patch or minor | Locked install, existing suite, targeted tests for changed APIs; image validation when lockfile changes |
| Python runtime, Docker base, native packages | Compatibility/release notes, both native builds and smoke checks, relevant PostGIS/ODBC tests; targeted UAT for feature releases |
| Django/framework, ORM or database drivers | Above plus migration, permission, data and database integration tests; targeted UAT for significant changes |
| Data/format libraries | Relevant spatial, image, import/export fixtures and comparable expected output |
| GitHub Actions | Review release notes, permissions and pinned action changes; run the affected workflow safely; never dispatch a publishing workflow just for validation |
| Dev-only tooling | Relevant lint/test/build checks; distinguish dev from runtime impact |

Every review records dependency and old/new versions, affected paths, baseline
and candidate commit, checks/results, untested areas and approval. Security
impact is assessed separately with OSV/Trivy/CodeQL; expedite urgent fixes
without pretending missing functionality checks passed. Path-filtered Docker
checks are not universally required. Any change to branch protection, deployment
or production credentials is outside this plan.

## Completion and maintenance

Deliver Phase 1 by app in small reviewable PRs, then Phase 2 integrations,
then Phase 3 only when needed. Prefer deterministic tests and coverage of
business-critical paths over test counts. Update this plan as scenarios land,
with linked PRs and actual evidence; unchecked items remain pending. A green
suite reduces risk, but cannot prove absence of regressions.
