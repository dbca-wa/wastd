# WAStD test development plan

## Objective and scope

Provide reproducible evidence that dependency and runtime upgrades preserve
critical application behaviour. A green vulnerability scan or an existing
test suite alone is not a guarantee of compatibility. Reuse Django's test
runner, the existing PostGIS service, native CI runners and the production
Dockerfile; do not introduce a new test framework or production-data copies.

## Phase 0 — Dependency acceptance (this PR)

- [ ] Validate on hosted CI that the two Python base tags agree, the approved
  series guard rejects unapproved feature releases, and Django tests run with
  the interpreter selected from the candidate Dockerfile (not a fixed CI version).
- [ ] Verify locked installation and dependency consistency (uv).
- [ ] Build the actual candidate image on native AMD64 and ARM64 without pushing.
  Check Python, native GIS/Python libraries, Microsoft ODBC driver registration,
  Django system checks, Gunicorn startup and /livez + /readyz against disposable
  PostgreSQL in an internal Docker network. This is not a SQL Server connection
  or spatial database test; the Django suite continues to use PostGIS.
- [ ] Verify no cloud credentials, production endpoints, GHCR publish or deployment.
- [ ] Review Dependabot Python feature-release exclusions; keep patch updates and
  routine image rebuilds. Deliberately change the approved series only after
  official Django/native dependency compatibility review. Do not close security
  alerts without remediation or documented acceptance.

Acceptance: candidate commit and actual interpreter appear in CI evidence;
both native builds and smoke checks pass; existing Django and OSV checks pass.
PR #978 (3.13 → 3.15) is not an approved runtime upgrade; keep 3.13 until an
intentional upgrade PR verifies a supported target. Do not auto-merge.

## Phase 1 — Core regression baseline (highest priority after Phase 0)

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
